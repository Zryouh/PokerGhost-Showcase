import logging
import os
from audit_service import perform_audit
from fastapi import FastAPI, Depends, HTTPException, Request, BackgroundTasks, Body
from fastapi.security import HTTPBearer
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from sqlalchemy import func, desc, cast, Date, text
from sqlalchemy.dialects.postgresql import insert
from pydantic import BaseModel, field_validator, ValidationError
from typing import List, Any, Optional, Dict
from datetime import datetime, timedelta
import re
import math
import ast

logger = logging.getLogger("poker_ghost")

# Imports locaux
import models
from database import engine, get_db
from parser import UnibetParser
from config import settings
from middleware import AuthMiddleware, RateLimitMiddleware, get_cors_origins

# Configuration du logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S"
)

# Mise à jour des tables
models.Base.metadata.create_all(bind=engine)

# Migration légère : ajouter les nouvelles colonnes si elles n'existent pas encore
_NEW_VILLAIN_COLS = [
    ("faced_shove_bb_hu",       "INTEGER DEFAULT 0"),
    ("faced_open_raise_bb_hu",  "INTEGER DEFAULT 0"),
]
with engine.connect() as _conn:
    for _col, _type in _NEW_VILLAIN_COLS:
        try:
            _conn.execute(text(f"ALTER TABLE villains ADD COLUMN IF NOT EXISTS {_col} {_type}"))
            _conn.commit()
        except Exception:
            _conn.rollback()

# --- GHOST RADAR : Création des tables si absentes (migration légère) ---
_RADAR_TABLES_SQL = """
CREATE TABLE IF NOT EXISTS leaderboard_snapshots (
    id SERIAL PRIMARY KEY,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id),
    captured_at TIMESTAMP NOT NULL,
    players JSONB NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_lb_snapshots_user_captured ON leaderboard_snapshots(user_id, captured_at);

CREATE TABLE IF NOT EXISTS radar_player_states (
    id SERIAL PRIMARY KEY,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id),
    initials VARCHAR(10) NOT NULL,
    last_known_amount INTEGER,
    last_activity_at TIMESTAMP,
    current_status VARCHAR(10) DEFAULT 'UNKNOWN',
    last_alert_status VARCHAR(10),
    last_alert_at TIMESTAMP,
    updated_at TIMESTAMP DEFAULT NOW(),
    UNIQUE(user_id, initials)
);
CREATE INDEX IF NOT EXISTS idx_radar_state_user ON radar_player_states(user_id);

CREATE TABLE IF NOT EXISTS radar_target_players (
    id SERIAL PRIMARY KEY,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id),
    initials VARCHAR(10) NOT NULL,
    label VARCHAR(100),
    created_at TIMESTAMP DEFAULT NOW(),
    UNIQUE(user_id, initials)
);
CREATE INDEX IF NOT EXISTS idx_radar_target_user ON radar_target_players(user_id);

CREATE TABLE IF NOT EXISTS radar_configs (
    id SERIAL PRIMARY KEY,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id) UNIQUE,
    discord_webhook_url VARCHAR(500),
    offline_threshold_minutes INTEGER DEFAULT 15,
    polling_enabled BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);
"""
with engine.connect() as _conn:
    try:
        _conn.execute(text(_RADAR_TABLES_SQL))
        _conn.commit()
    except Exception as _e:
        _conn.rollback()
        logger.warning(f"[STARTUP] Radar tables migration skipped (SQLite?): {_e}")

# --- NOTIFICATIONS : Création de la table + migration notify_in_app ---
_NOTIFICATIONS_SQL = """
CREATE TABLE IF NOT EXISTS notifications (
    id SERIAL PRIMARY KEY,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id),
    type VARCHAR(50) NOT NULL,
    title VARCHAR(200) NOT NULL,
    body TEXT NOT NULL,
    metadata JSONB,
    read BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMP DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_notif_user_created ON notifications(user_id, created_at DESC);
ALTER TABLE radar_configs ADD COLUMN IF NOT EXISTS notify_in_app BOOLEAN DEFAULT TRUE;
"""
with engine.connect() as _conn:
    try:
        _conn.execute(text(_NOTIFICATIONS_SQL))
        _conn.commit()
    except Exception as _e:
        _conn.rollback()
        logger.warning(f"[STARTUP] Notifications migration skipped: {_e}")

# --- BACKFILL imported_days from existing hands (idempotent) ---
_BACKFILL_IMPORTED_DAYS_SQL = """
INSERT INTO imported_days (owner_id, day)
SELECT DISTINCT owner_id, date_played::date
FROM hands
WHERE owner_id IS NOT NULL AND date_played IS NOT NULL
ON CONFLICT (owner_id, day) DO NOTHING;
"""
with engine.connect() as _conn:
    try:
        _conn.execute(text(_BACKFILL_IMPORTED_DAYS_SQL))
        _conn.commit()
        logger.info("[STARTUP] Backfill imported_days completed")
    except Exception as _e:
        _conn.rollback()
        logger.warning(f"[STARTUP] Backfill imported_days skipped: {_e}")

app = FastAPI(
    title="Poker Ghost API",
    description="API pour le tracking de statistiques poker",
    version="1.0.0"
)

# Schéma de sécurité Bearer Token pour la documentation Swagger UI
security_scheme = HTTPBearer()

# --- MIDDLEWARE DE SÉCURITÉ ---
# 1. CORS (doit être avant AuthMiddleware)
cors_origins = get_cors_origins()
cors_debug = os.getenv("CORS_DEBUG", "false").lower() == "true"

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_origin_regex=r"(https://.*\.poker-ghost\.pages\.dev|chrome-extension://.*)",
    allow_credentials=not cors_debug,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 2. Authentification par clé API
app.add_middleware(AuthMiddleware)

# 3. Rate limiting par IP
app.add_middleware(RateLimitMiddleware)

# 4. Compression Gzip pour réduire la taille des réponses JSON (70-90% plus petit)
from fastapi.middleware.gzip import GZipMiddleware
app.add_middleware(GZipMiddleware, minimum_size=1000)  # Compress responses > 1KB

# --- SYNC SEQUENCES PostgreSQL (fix migration SQLite → Supabase) ---
# @app.on_event("startup")
# def sync_sequences():
#     """Resynchronise les séquences auto-increment avec les données existantes."""
#     try:
#         with engine.connect() as conn:
#             for table in ["actions", "players"]:
#                 conn.execute(text(
#                     f"SELECT setval('{table}_id_seq', COALESCE((SELECT MAX(id) FROM {table}), 0) + 1, false)"
#                 ))
#             conn.commit()
#         logger.info("[STARTUP] Séquences PostgreSQL synchronisées")
#     except Exception as e:
#         logger.warning(f"[STARTUP] Sync séquences ignorée: {e}")

# --- RÉCUPÉRATION DES TÂCHES STATS BLOQUÉES AU DÉMARRAGE ---
@app.on_event("startup")
def recover_stats_queue():
    """
    🔧 RÉCUPÉRATION AUTOMATIQUE : Remet à "pending" les tâches stats bloquées

    CAS D'USAGE :
    - Redémarrage du serveur Railway
    - Crash du worker pendant le traitement
    - Timeout de traitement

    Cette fonction s'exécute automatiquement au démarrage de l'app.
    """
    try:
        from stats_worker import recover_stuck_tasks
        recover_stuck_tasks()
        logger.info("[STARTUP] ✅ Récupération des tâches stats terminée")
    except Exception as e:
        logger.error(f"[STARTUP] Erreur récupération stats: {e}")


@app.on_event("startup")
def purge_radar_snapshots():
    """Purge des snapshots leaderboard de plus de 90 jours."""
    try:
        db = next(get_db())
        from radar_service import purge_old_snapshots
        deleted = purge_old_snapshots(db, retention_days=90)
        logger.info(f"[STARTUP] Radar purge: {deleted} snapshots supprimés")
    except Exception as e:
        logger.error(f"[STARTUP] Radar purge erreur: {e}")


@app.on_event("startup")
def purge_old_notifications_startup():
    """Purge des notifications de plus de 30 jours."""
    try:
        db = next(get_db())
        from notification_service import purge_old_notifications
        deleted = purge_old_notifications(db, retention_days=30)
        logger.info(f"[STARTUP] Notification purge: {deleted} notifications supprimées")
    except Exception as e:
        logger.error(f"[STARTUP] Notification purge erreur: {e}")

# --- ROUTE SANTÉ (publique) ---
@app.get("/health")
def health_check():
    """Verifie que l'API est en ligne"""
    return {"status": "ok"}


# --- MODÈLES ---

# Ghost Radar
class RadarSnapshotRequest(BaseModel):
    timestamp: str
    players: List[Dict[str, Any]]  # [{"initials": "P.V.", "amount": 814}]

class RadarTargetRequest(BaseModel):
    initials: str
    label: Optional[str] = None

class RadarConfigRequest(BaseModel):
    discord_webhook_url: Optional[str] = None
    offline_threshold_minutes: Optional[int] = 15
    polling_enabled: Optional[bool] = True
    notify_in_app: Optional[bool] = None

class HandListRequest(BaseModel):
    hands: List[List[Any]]
    refs: Dict[str, str] = {}

class TournamentDataRequest(BaseModel):
    updatetime: float
    updates: List[dict]

class UserIdentityRequest(BaseModel):
    playerId: str
    token: str

class NoteRequest(BaseModel):
    note: str

class ActivateLicenseRequest(BaseModel):
    email: str
    license_key: str
    fingerprint: str

    @field_validator('email')
    @classmethod
    def validate_email(cls, v: str) -> str:
        """Validation stricte de l'email avec regex"""
        v = v.strip()
        email_regex = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        if not re.match(email_regex, v):
            raise ValueError('Adresse email invalide - format requis: utilisateur@domaine.com')
        return v.lower()

class GenerateLicenseRequest(BaseModel):
    email: str
    duration_days: int = 30

    @field_validator('email')
    @classmethod
    def validate_email(cls, v: str) -> str:
        """Validation stricte de l'email avec regex"""
        v = v.strip()
        email_regex = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        if not re.match(email_regex, v):
            raise ValueError('Adresse email invalide - format requis: utilisateur@domaine.com')
        return v.lower()

class RenewLicenseRequest(BaseModel):
    duration_days: int = 30

class UpdatePlayerIdRequest(BaseModel):
    player_id: str

class SignupRequest(BaseModel):
    email: str

    @field_validator('email')
    @classmethod
    def validate_email(cls, v: str) -> str:
        """Validation stricte de l'email avec regex"""
        v = v.strip()
        email_regex = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        if not re.match(email_regex, v):
            raise ValueError('Adresse email invalide - format requis: utilisateur@domaine.com')
        return v.lower()

class LoginRequest(BaseModel):
    email: str
    license_key: str
    fingerprint: str

    @field_validator('email')
    @classmethod
    def validate_email(cls, v: str) -> str:
        """Validation stricte de l'email avec regex"""
        v = v.strip()
        email_regex = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        if not re.match(email_regex, v):
            raise ValueError('Adresse email invalide - format requis: utilisateur@domaine.com')
        return v.lower()

# --- HELPER : EXTRACTION BB_VALUE ---

# Format classique FR/EN : "Blindes 10/20", "Blinds 30/60", "Blindes: 10.00/20.00"
_REGEX_BLINDS_KW = re.compile(
    r"[Bb]lindes?s?\s*[:\s]\s*(\d+(?:\.\d+)?)/(\d+(?:\.\d+)?)"
)
# Format Hexapro : "- 20.00/40.00 - No Limit Hold'Em" (pas de mot-clé)
_REGEX_BLINDS_HEX = re.compile(
    r"-\s*(\d+(?:\.\d+)?)/(\d+(?:\.\d+)?)\s*-"
)

# Marqueurs pour extraction str.find() rapide de la clé 'hh' dans un str(dict)
# Python str(dict) alterne guillemets simples/doubles selon le contenu de la valeur.
_HH_MARKERS = ('"hh": "', "'hh': '", "'hh': \"", "\"hh\": '")


def _extract_hh_from_raw(raw: str) -> str:
    """
    Extrait la valeur de la clé 'hh' d'un str(dict) sans parsing complet.
    Utilise str.find() + slice (opérations C) pour isoler les ~500 premiers
    caractères du texte de la main, où se trouve toujours le header BB.
    Retourne raw tel quel si ce n'est pas un dict sérialisé.
    """
    if raw and raw.lstrip().startswith("{"):
        for marker in _HH_MARKERS:
            idx = raw.find(marker)
            if idx != -1:
                start = idx + len(marker)
                return raw[start:start + 500]
    return raw


def _extract_bb_from_hh(raw_hh: str) -> float | None:
    """
    Extrait la valeur de la Big Blind depuis le texte de la main.
    Supporte deux formats :
      - Classique  : "Blindes 10/20" / "Blinds 30/60" / "Blindes: 10.00/20.00"
      - Hexapro    : "- 20.00/40.00 - No Limit Hold'Em"
    Si raw_hh est un str(dict) (cas backfill), extrait d'abord la clé 'hh'
    pour éliminer les dates des autres champs avant d'appliquer le regex.
    Retourne None si non trouvé.
    """
    if not raw_hh:
        return None
    hh_text = _extract_hh_from_raw(raw_hh)
    if not hh_text:
        return None
    # Cherche dans le header uniquement (400 premiers chars)
    header = hh_text[:400]
    # Priorité 1 : format avec mot-clé (classique FR + EN)
    m = _REGEX_BLINDS_KW.search(header)
    if m:
        bb = float(m.group(2))
        if bb > 0:
            return bb
    # Priorité 2 : format Hexapro ("- SB/BB -")
    m = _REGEX_BLINDS_HEX.search(header)
    if m:
        bb = float(m.group(2))
        if bb > 0:
            return bb
    return None


# --- ROUTES AUTH (Licence) ---

@app.post("/api/v1/auth/signup")
def signup_trial(data: SignupRequest, db: Session = Depends(get_db)):
    """Inscription trial : genere une licence de 30 jours gratuite."""
    from auth_service import signup_trial as do_signup
    result = do_signup(db, data.email)
    if "error" in result:
        raise HTTPException(status_code=400, detail=result["error"])
    return result

@app.post("/api/v1/auth/login")
def login_user(data: LoginRequest, request: Request, db: Session = Depends(get_db)):
    """Login : verifie email + license_key + fingerprint. Retourne un JWT."""
    from auth_service import login as do_login

    # 🔥 Extraire player_id depuis le header si disponible
    player_id = request.headers.get("X-Player-Id")

    result = do_login(db, data.email, data.license_key, data.fingerprint, player_id)
    if "error" in result:
        status_code = 401
        if result.get("code") == "SUSPENDED":
            status_code = 403
        elif result.get("code") == "EXPIRED":
            status_code = 402
        raise HTTPException(status_code=status_code, detail=result["error"])
    return result

# --- ROUTES AUTH (Licence - Legacy) ---

@app.post("/api/v1/auth/activate")
def activate_license(data: ActivateLicenseRequest, db: Session = Depends(get_db)):
    """Active une licence. Retourne un JWT si valide."""
    from auth_service import activate_license as do_activate
    result = do_activate(db, data.email, data.license_key, data.fingerprint)
    if "error" in result:
        status_code = 401
        if result.get("code") == "SUSPENDED":
            status_code = 403
        elif result.get("code") == "EXPIRED":
            status_code = 402
        raise HTTPException(status_code=status_code, detail=result["error"])
    return result

@app.get("/api/v1/auth/status")
def get_auth_status(request: Request, db: Session = Depends(get_db)):
    """Retourne le statut de la licence de l'utilisateur courant."""
    from auth_service import get_user_status, verify_token
    user_payload = _get_user_from_request(request)
    if not user_payload:
        raise HTTPException(status_code=401, detail="Token manquant ou invalide")
    result = get_user_status(db, user_payload["user_id"])
    if not result:
        raise HTTPException(status_code=404, detail="Utilisateur introuvable")

    # 🔥 GOD MODE : Injecter le flag is_admin du JWT dans la réponse
    result["is_admin"] = user_payload.get("is_admin", False)
    result["email"] = user_payload.get("email", result.get("email", ""))

    # 🔥 OPTIMISATION : Plus de recalcul automatique (trop lent pour 200k+ mains)
    # Le compteur est maintenu lors de l'import uniquement
    # Si le compteur est à 0, c'est que les mains n'ont pas encore été importées

    return result

@app.post("/api/v1/auth/player-id")
def set_player_id(data: UpdatePlayerIdRequest, request: Request, db: Session = Depends(get_db)):
    """Met a jour le player_id Unibet de l'utilisateur."""
    from auth_service import update_player_id
    user_payload = _get_user_from_request(request)
    if not user_payload:
        raise HTTPException(status_code=401, detail="Token manquant ou invalide")
    update_player_id(db, user_payload["user_id"], data.player_id)
    return {"status": "ok"}

@app.post("/api/v1/users/sync-my-stats")
def sync_my_stats(request: Request, db: Session = Depends(get_db)):
    """
    🔧 RÉPARATION UTILISATEUR : Force le recalcul du compteur de mains.

    Utile si le compteur est désynchronisé (affiche 0 alors que l'utilisateur a des mains).
    Endpoint de secours pour débloquer l'accès en cas de bug du cache.
    """
    user_payload = _get_user_from_request(request)
    if not user_payload:
        raise HTTPException(status_code=401, detail="Token manquant ou invalide")

    user_id = user_payload["user_id"]
    logger.info(f"[SYNC-STATS] Demande de synchronisation pour user {user_id[:8]}")

    from auth_service import sync_user_hands_count
    real_count = sync_user_hands_count(db, user_id)

    return {
        "status": "ok",
        "total_hands": real_count,
        "message": f"Compteur synchronisé : {real_count} main(s) trouvée(s)"
    }

# --- ROUTES ADMIN ---

@app.post("/api/v1/admin/generate-license", dependencies=[Depends(security_scheme)])
def admin_generate_license(data: GenerateLicenseRequest, request: Request, db: Session = Depends(get_db)):
    """Genere une licence pour un email (admin only)."""
    _require_admin(request, db)
    from auth_service import generate_license
    result = generate_license(db, data.email, data.duration_days)
    if "error" in result:
        raise HTTPException(status_code=400, detail=result["error"])
    return result

@app.post("/api/v1/admin/renew/{user_id}", dependencies=[Depends(security_scheme)])
def admin_renew_license(user_id: str, data: RenewLicenseRequest, request: Request, db: Session = Depends(get_db)):
    """Renouvelle la licence d'un utilisateur (admin only)."""
    _require_admin(request, db)
    from auth_service import renew_license
    result = renew_license(db, user_id, data.duration_days)
    if "error" in result:
        raise HTTPException(status_code=400, detail=result["error"])
    return result

@app.post("/api/v1/admin/suspend/{user_id}", dependencies=[Depends(security_scheme)])
def admin_suspend(user_id: str, request: Request, db: Session = Depends(get_db)):
    """Suspend un compte (admin only)."""
    _require_admin(request, db)
    from auth_service import suspend_user
    result = suspend_user(db, user_id)
    if "error" in result:
        raise HTTPException(status_code=400, detail=result["error"])
    return result

@app.post("/api/v1/admin/migrate-owner-id", dependencies=[Depends(security_scheme)])
def admin_migrate_owner_id(request: Request, db: Session = Depends(get_db)):
    """Migre les mains avec owner_id=NULL vers le bon owner_id (admin only)."""
    _require_admin(request, db)

    # Compter les mains sans owner_id
    hands_without_owner = db.query(models.Hand).filter(models.Hand.owner_id == None).count()

    if hands_without_owner == 0:
        return {
            "status": "success",
            "message": "Aucune main à migrer",
            "migrated": 0,
            "total_hands": db.query(models.Hand).count()
        }

    # Récupérer tous les utilisateurs avec player_id
    users_with_player_id = db.query(models.User).filter(models.User.player_id != None).all()

    if len(users_with_player_id) == 0:
        raise HTTPException(
            status_code=400,
            detail="Aucun utilisateur avec player_id trouvé. Impossible de migrer."
        )

    # Si un seul utilisateur, assigner toutes les mains à cet utilisateur
    if len(users_with_player_id) == 1:
        user = users_with_player_id[0]
        db.query(models.Hand)\
            .filter(models.Hand.owner_id == None)\
            .update({"owner_id": user.id})
        db.commit()

        logger.info(f"[ADMIN] Migration owner_id : {hands_without_owner} mains assignées à {user.email}")

        return {
            "status": "success",
            "message": f"Migration réussie : {hands_without_owner} mains assignées à {user.email}",
            "migrated": hands_without_owner,
            "user_email": user.email,
            "user_id": user.id
        }

    # Si plusieurs utilisateurs, retourner une erreur avec la liste
    user_list = [{"email": u.email, "player_id": u.player_id, "user_id": u.id} for u in users_with_player_id]
    raise HTTPException(
        status_code=400,
        detail={
            "error": "Plusieurs utilisateurs trouvés. Migration manuelle requise.",
            "users": user_list,
            "hands_to_migrate": hands_without_owner
        }
    )

@app.post("/api/v1/admin/reactivate/{user_id}", dependencies=[Depends(security_scheme)])
def admin_reactivate(user_id: str, request: Request, db: Session = Depends(get_db)):
    """Reactive un compte (admin only)."""
    _require_admin(request, db)
    from auth_service import reactivate_user
    result = reactivate_user(db, user_id)
    if "error" in result:
        raise HTTPException(status_code=400, detail=result["error"])
    return result

@app.get("/api/v1/admin/users", dependencies=[Depends(security_scheme)])
def admin_list_users(request: Request, db: Session = Depends(get_db)):
    """Liste tous les utilisateurs (admin only)."""
    _require_admin(request, db)
    from auth_service import list_users
    return list_users(db)

@app.post("/api/v1/admin/create-admin-token", dependencies=[Depends(security_scheme)])
def admin_create_god_token(request: Request, db: Session = Depends(get_db)):
    """Genere un token admin sans verification de fingerprint (supervision)."""
    import hmac
    # Vérifier la clé admin spéciale configurée
    admin_key = request.headers.get("X-Admin-Key", "")
    if not admin_key or not hmac.compare_digest(admin_key.encode(), settings.ADMIN_GODMODE_KEY.encode()):
        raise HTTPException(status_code=403, detail="Cle admin invalide")

    from auth_service import create_admin_token
    token = create_admin_token()
    return {"status": "ok", "token": token, "expires": "365 days"}

def _run_backfill_bb():
    """
    Tâche de fond : backfill bb_value sur toutes les mains (mode streaming).

    ARCHITECTURE :
    - Session DB indépendante (SessionLocal) : la session du request est déjà fermée après le 202.
    - yield_per(1000) : SQLAlchemy streame les résultats par paquets de 1000 depuis Postgres,
      ce qui permet de commencer le parsing immédiatement sans attendre le chargement complet.
    - Commit toutes les 5000 mains : réduit la latence réseau Supabase (~43 commits pour 213k).
    - Sentinelle bb_value = 0.0 pour les mains sans pattern BB lisible.
    - Idempotent : un second run saute toutes les mains déjà à bb_value IS NOT NULL.
    """
    from database import SessionLocal
    import time

    db = SessionLocal()
    batch_num = 0
    total_processed = 0
    total_valid_bb = 0
    total_sentinel = 0
    commit_batch_size = 5000

    try:
        logger.info("[BACKFILL-BB] ▶ Démarrage du backfill bb_value en arrière-plan (mode Streaming DB)...")
        start = time.time()

        total_hands = db.query(models.Hand).filter(models.Hand.bb_value == None).count()
        logger.info(f"[BACKFILL-BB] {total_hands} mains à traiter (bb_value IS NULL)")

        query = (
            db.query(models.Hand.id, models.Hand.raw_history)
            .filter(models.Hand.bb_value == None)
            .yield_per(1000)
        )

        current_batch: list = []

        for hand_id, raw_history in query:
            total_processed += 1
            try:
                bb = _extract_bb_from_hh(raw_history)
                if bb:
                    current_batch.append({"id": hand_id, "bb_value": bb})
                    total_valid_bb += 1
                else:
                    current_batch.append({"id": hand_id, "bb_value": 0.0})
                    total_sentinel += 1
            except Exception as parse_err:
                logger.warning(f"[BACKFILL-BB] Skip main {hand_id} — parse error: {parse_err}")
                current_batch.append({"id": hand_id, "bb_value": 0.0})
                total_sentinel += 1

            if total_processed % 200 == 0:
                elapsed_so_far = round(time.time() - start, 1)
                speed = round(total_processed / elapsed_so_far) if elapsed_so_far > 0 else 0
                logger.info(f"[BACKFILL-BB]  -> {total_processed}/{total_hands} traitées... ({speed} mains/sec)")

            if len(current_batch) >= commit_batch_size:
                batch_num += 1
                db.bulk_update_mappings(models.Hand, current_batch)
                db.commit()
                elapsed_so_far = round(time.time() - start, 1)
                speed = round(total_processed / elapsed_so_far) if elapsed_so_far > 0 else 0
                pct = round(total_processed / total_hands * 100, 1) if total_hands else 0
                logger.info(
                    f"[BACKFILL-BB] Batch #{batch_num} ✔ | "
                    f"+{total_valid_bb} BB valides | +{total_sentinel} sentinelles | "
                    f"Cumul: {total_processed}/{total_hands} ({pct}%) — {speed} mains/sec | {elapsed_so_far}s"
                )
                current_batch = []

        # Flush du dernier batch partiel
        if current_batch:
            batch_num += 1
            db.bulk_update_mappings(models.Hand, current_batch)
            db.commit()
            elapsed_so_far = round(time.time() - start, 1)
            speed = round(total_processed / elapsed_so_far) if elapsed_so_far > 0 else 0
            pct = round(total_processed / total_hands * 100, 1) if total_hands else 0
            logger.info(
                f"[BACKFILL-BB] Dernier batch #{batch_num} ✔ | "
                f"+{total_valid_bb} BB valides | +{total_sentinel} sentinelles | "
                f"Cumul: {total_processed}/{total_hands} ({pct}%) — {speed} mains/sec | {elapsed_so_far}s"
            )

        elapsed = round(time.time() - start, 1)
        logger.info(
            f"[BACKFILL-BB] ✅ Terminé en {elapsed}s — "
            f"{total_valid_bb} BB trouvées, {total_sentinel} sentinelles (bb_value=0.0)"
        )

    except Exception as e:
        logger.error(f"[BACKFILL-BB] ❌ Erreur fatale batch #{batch_num}: {e}", exc_info=True)
        db.rollback()
    finally:
        db.close()


@app.post("/api/v1/admin/reset-bb-values", dependencies=[Depends(security_scheme)])
def admin_reset_bb_values(request: Request, db: Session = Depends(get_db)):
    """
    Remet bb_value = NULL sur toutes les mains pour permettre un re-backfill propre.
    À appeler avant /admin/backfill-bb-values quand le regex était défaillant.
    """
    _require_admin(request, db)
    result = db.execute(text("UPDATE hands SET bb_value = NULL"))
    db.commit()
    return {
        "status": "ok",
        "reset_count": result.rowcount,
        "message": "Toutes les bb_value remises à NULL. Relancez le backfill."
    }


@app.post("/api/v1/admin/backfill-bb-values", dependencies=[Depends(security_scheme)])
def admin_backfill_bb_values(request: Request, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    """
    🔧 MIGRATION PHASE 2 : Backfille bb_value pour toutes les mains existantes.

    Retourne 202 immédiatement. Le traitement tourne en arrière-plan (_run_backfill_bb).
    Suivre l'avancement dans les logs Railway : grep [BACKFILL-BB].
    SELECT COUNT(*) FROM hands WHERE bb_value IS NOT NULL pour monitorer en base.
    """
    _require_admin(request, db)
    background_tasks.add_task(_run_backfill_bb)
    return {
        "status": "accepted",
        "message": "Backfill démarré en arrière-plan. Consultez les logs Railway (grep [BACKFILL-BB]).",
        "monitor_query": "SELECT COUNT(*) FROM hands WHERE bb_value IS NOT NULL"
    }


@app.post("/api/v1/admin/backfill-hero", dependencies=[Depends(security_scheme)])
def admin_backfill_hero(request: Request, db: Session = Depends(get_db)):
    """
    🔧 BACKFILL is_hero : Met is_hero=TRUE pour tous les joueurs dont le nom
    correspond à un alias de l'owner de la main.
    À exécuter UNE SEULE FOIS pour réparer le FEED des mains historiques.
    Monitor : SELECT COUNT(*) FROM players WHERE is_hero = TRUE
    """
    _require_admin(request, db)
    from collections import defaultdict

    # --- ÉTAPE 0 : Identifier le vrai user joueur (non-test) ---
    # On prend l'user avec le plus de mains assignées (le vrai compte prod)
    main_user = db.execute(text("""
        SELECT h.owner_id, COUNT(*) as cnt
        FROM hands h
        WHERE h.owner_id IS NOT NULL
        GROUP BY h.owner_id
        ORDER BY cnt DESC
        LIMIT 1
    """)).first()
    main_owner_id = main_user[0] if main_user else None

    # --- ÉTAPE 1 : Charger toutes les mains avec leurs joueurs ---
    # On charge TOUTES les mains (owner_id NULL ou non) pour le set cover
    rows = db.execute(text("""
        SELECT h.id, COALESCE(h.owner_id, 'orphan') as owner_id, p.name
        FROM hands h
        JOIN players p ON p.hand_id = h.id
        WHERE h.is_empty = FALSE
    """)).fetchall()

    if not rows:
        return {"status": "ok", "updated_count": 0,
                "message": "Aucun joueur trouvé en base."}

    # Organiser : owner_id -> {hand_id -> [player_names]}
    hands_by_owner: dict = defaultdict(lambda: defaultdict(list))
    for hand_id, owner_id, name in rows:
        hands_by_owner[owner_id][hand_id].append(name)

    # --- ÉTAPE 2 : Set cover glouton — trouver TOUS les pseudos héros ---
    # Principe : le héros ne peut pas se jouer contre lui-même.
    # Deux pseudos héros ne se retrouvent JAMAIS dans la même main.
    # → On couvre les mains non couvertes en ajoutant le pseudo le plus fréquent,
    #   jusqu'à 95% de couverture ou que le meilleur candidat < 2%.
    hero_names_by_owner: dict = {}
    for owner_id, hands in hands_by_owner.items():
        total = len(hands)
        covered: set = set()
        heroes: set = set()

        # Pas de limite de couverture : on tourne jusqu'à ce qu'aucun candidat
        # ne dépasse le seuil minimum (30 mains). Cela capture les pseudos
        # récents ou peu utilisés comme "Tufoularage" (176 mains).
        while True:
            cov: dict = defaultdict(set)
            for hand_id, players in hands.items():
                if hand_id in covered:
                    continue
                for name in players:
                    if name not in heroes:
                        cov[name].add(hand_id)

            if not cov:
                break

            best = max(cov, key=lambda n: len(cov[n]))
            best_count = len(cov[best])

            # Stopper quand le meilleur candidat couvre < 30 mains
            if best_count < 30:
                break

            heroes.add(best)
            covered.update(cov[best])

        hero_names_by_owner[owner_id] = sorted(heroes)

    # Collecter tous les pseudos héros détectés (toutes sources confondues)
    all_heroes: set = set()
    for heroes in hero_names_by_owner.values():
        all_heroes.update(heroes)

    # --- ÉTAPE 3a : Assigner owner_id aux mains orphelines si on connaît le vrai user ---
    orphans_assigned = 0
    if main_owner_id and all_heroes:
        # Assigner les mains sans owner_id qui contiennent un pseudo héros connu
        r_orphan = db.execute(text("""
            UPDATE hands h
            SET owner_id = :owner_id
            FROM players p
            WHERE p.hand_id = h.id
              AND h.owner_id IS NULL
              AND h.is_empty = FALSE
              AND p.name = ANY(:heroes)
        """), {"owner_id": main_owner_id, "heroes": list(all_heroes)})
        orphans_assigned = r_orphan.rowcount
        db.commit()

    # --- ÉTAPE 3b : Mettre à jour is_hero pour TOUTES les mains (owner_id set ou non) ---
    total_updated = 0
    if all_heroes:
        result = db.execute(text("""
            UPDATE players p
            SET is_hero = TRUE
            FROM hands h
            WHERE p.hand_id = h.id
              AND h.is_empty = FALSE
              AND p.name = ANY(:heroes)
              AND p.is_hero = FALSE
        """), {"heroes": list(all_heroes)})
        total_updated = result.rowcount

    # Source bonus : user_aliases.pseudo (compatibilité future)
    r_alias = db.execute(text("""
        UPDATE players p
        SET is_hero = TRUE
        FROM user_aliases ua
        JOIN hands h ON h.owner_id = ua.user_id
        WHERE p.hand_id = h.id
          AND p.name = ua.pseudo
          AND p.is_hero = FALSE
    """))
    total_updated += r_alias.rowcount
    db.commit()

    report = {uid[:8]: {"pseudos": names,
                        "coverage_pct": round(
                            sum(1 for hid, players in hands_by_owner[uid].items()
                                if any(p in names for p in players))
                            * 100.0 / len(hands_by_owner[uid]), 1)
                        }
              for uid, names in hero_names_by_owner.items()}
    return {
        "status": "ok",
        "updated_count": total_updated,
        "orphans_assigned_owner": orphans_assigned,
        "hero_pseudos": report,
        "message": f"{total_updated} is_hero=TRUE | {orphans_assigned} mains orphelines assignées."
    }


def _run_backfill_winnings():
    """
    Tâche de fond : re-parse le raw_history de chaque main pour extraire
    les chip winnings du héros depuis la section Summary.
    Peuple Player.winnings → corrige le statut WIN/LOSE/NEUTRAL dans le feed.
    """
    import ast
    logger.info("[BACKFILL-WINNINGS] Démarrage...")
    try:
        from database import SessionLocal
        db = SessionLocal()
    except Exception as e:
        logger.error(f"[BACKFILL-WINNINGS] Impossible d'ouvrir la DB : {e}")
        return

    total = 0
    updated = 0
    skipped = 0
    try:
        logger.info("[BACKFILL-WINNINGS] Requête DB en cours...")
        # Traiter par pages de 5000 pour éviter un fetchall massif
        offset = 0
        page_size = 5000
        while True:
            rows = db.execute(text("""
                SELECT h.id, h.raw_history
                FROM hands h
                JOIN players p ON p.hand_id = h.id
                WHERE p.is_hero = TRUE
                  AND (p.winnings = 0 OR p.winnings IS NULL)
                  AND h.is_empty = FALSE
                  AND h.raw_history IS NOT NULL
                ORDER BY h.id
                LIMIT :lim OFFSET :off
            """), {"lim": page_size, "off": offset}).fetchall()

            if not rows:
                break

            logger.info(f"[BACKFILL-WINNINGS] Page offset={offset}, {len(rows)} mains...")
            batch = []
            for hand_id, raw_history in rows:
                total += 1
                try:
                    data = ast.literal_eval(raw_history)
                    hh_text = data.get("hh") if isinstance(data, dict) else None
                    if not hh_text or not isinstance(hh_text, str):
                        skipped += 1
                        continue
                    parsed = UnibetParser(hh_text).parse()
                    for p in parsed.get("players", []):
                        wins = p.get("winnings", 0.0)
                        if wins != 0.0:
                            batch.append({"hand_id": hand_id, "name": p["name"], "winnings": wins})
                except Exception as ex:
                    skipped += 1
                    continue

            for row in batch:
                db.execute(text("UPDATE players SET winnings = :w WHERE hand_id = :hid AND name = :name"),
                           {"w": row["winnings"], "hid": row["hand_id"], "name": row["name"]})
            updated += len(batch)
            db.commit()
            offset += page_size

        logger.info(f"[BACKFILL-WINNINGS] Done — total={total}, updated={updated}, skipped={skipped}")
    except Exception as e:
        db.rollback()
        logger.error(f"[BACKFILL-WINNINGS] Erreur : {e}", exc_info=True)
    finally:
        db.close()


@app.get("/api/v1/admin/diag-winnings", dependencies=[Depends(security_scheme)])
def admin_diag_winnings(request: Request, db: Session = Depends(get_db)):
    """Diagnostique le parsing winnings sur une main sample."""
    import ast
    _require_admin(request, db)
    row = db.execute(text("""
        SELECT h.id, h.raw_history
        FROM hands h
        JOIN players p ON p.hand_id = h.id
        WHERE p.is_hero = TRUE AND (p.winnings = 0 OR p.winnings IS NULL)
          AND h.is_empty = FALSE AND h.raw_history IS NOT NULL
        LIMIT 1
    """)).fetchone()
    if not row:
        return {"error": "Aucune main héro avec winnings=0 trouvée"}
    hand_id, raw_history = row
    try:
        data = ast.literal_eval(raw_history)
        hh_text = data.get("hh") if isinstance(data, dict) else None
    except Exception as e:
        return {"hand_id": hand_id, "error": f"ast.literal_eval failed: {e}", "raw_preview": raw_history[:300]}
    if not hh_text:
        return {"hand_id": hand_id, "error": "Pas de clé hh", "data_type": str(type(data)), "keys": list(data.keys()) if isinstance(data, dict) else None}
    # Extraire les lignes Summary
    lines = hh_text.split('\n')
    summary_lines = []
    in_summary = False
    for line in lines:
        if "*** Sommaire ***" in line or "*** Summary ***" in line:
            in_summary = True
        if in_summary:
            summary_lines.append(line)
    parsed = UnibetParser(hh_text).parse()
    return {
        "hand_id": hand_id,
        "summary_lines": summary_lines[:20],
        "parsed_players": parsed.get("players", []),
        "hh_last_50_lines": lines[-50:],
    }


@app.post("/api/v1/admin/backfill-winnings", dependencies=[Depends(security_scheme)])
def admin_backfill_winnings(request: Request, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    """
    🔧 BACKFILL Player.winnings : re-parse le Summary du raw_history pour
    peupler les chip winnings et corriger le statut WIN/LOSE dans le feed.
    Lance en arrière-plan. Suivre via logs Railway [BACKFILL-WINNINGS].
    """
    _require_admin(request, db)
    background_tasks.add_task(_run_backfill_winnings)
    return {"status": "accepted", "message": "Backfill winnings démarré en arrière-plan (logs: [BACKFILL-WINNINGS])."}


@app.post("/api/v1/admin/backfill-winnings-sync", dependencies=[Depends(security_scheme)])
def admin_backfill_winnings_sync(request: Request, db: Session = Depends(get_db)):
    """
    🔧 BACKFILL SYNCHRONE (debug) : retourne le résultat directement.
    Limité à 50 mains pour ne pas timeout.
    """
    import ast
    _require_admin(request, db)
    try:
        query = db.execute(text("""
            SELECT h.id, h.raw_history
            FROM hands h
            JOIN players p ON p.hand_id = h.id
            WHERE p.is_hero = TRUE
              AND (p.winnings = 0 OR p.winnings IS NULL)
              AND h.is_empty = FALSE
              AND h.raw_history IS NOT NULL
            LIMIT 100
        """)).fetchall()
    except Exception as e:
        return {"error": f"Query failed: {e}"}

    total = len(query)
    updated = 0
    skipped = 0
    errors = []

    for hand_id, raw_history in query:
        try:
            data = ast.literal_eval(raw_history)
            hh_text = data.get("hh") if isinstance(data, dict) else None
            if not hh_text:
                skipped += 1
                continue
            parsed = UnibetParser(hh_text).parse()
            player_winnings = {p["name"]: p.get("winnings", 0.0) for p in parsed.get("players", [])}
            for name, wins in player_winnings.items():
                if wins != 0.0:
                    db.execute(text("UPDATE players SET winnings = :w WHERE hand_id = :hid AND name = :name"),
                               {"w": wins, "hid": hand_id, "name": name})
                    updated += 1
        except Exception as e:
            skipped += 1
            errors.append({"hand_id": hand_id, "error": str(e)})
            continue

    db.commit()
    return {"total": total, "updated": updated, "skipped": skipped, "errors": errors[:10]}


@app.post("/api/v1/admin/backfill-winnings-sql", dependencies=[Depends(security_scheme)])
def admin_backfill_winnings_sql(request: Request, db: Session = Depends(get_db)):
    """
    Backfill winnings via UPDATE SQL + regexp_matches Postgres (tout en 1 requête).
    Extrait 'net result: X' depuis raw_history en matchant par numéro de siège.
    """
    _require_admin(request, db)
    try:
        result = db.execute(text(r"""
            UPDATE players upd
            SET winnings = sub.net
            FROM (
                SELECT
                    p.id,
                    CAST(
                        (SELECT m[1] FROM regexp_matches(
                            h.raw_history,
                            'Seat ' || CAST(p.seat AS text) || ': [^:]+:.*?net result: *([-]?[0-9]+(?:\.[0-9]+)?)'
                        ) AS m LIMIT 1)
                        AS FLOAT
                    ) AS net
                FROM players p
                JOIN hands h ON h.id = p.hand_id
                WHERE p.is_hero = TRUE
                  AND (p.winnings = 0 OR p.winnings IS NULL)
                  AND h.raw_history IS NOT NULL
                  AND h.is_empty = FALSE
            ) sub
            WHERE upd.id = sub.id
              AND sub.net IS NOT NULL
        """))
        db.commit()
        return {"updated": result.rowcount}
    except Exception as e:
        db.rollback()
        return {"error": str(e)}


@app.post("/api/v1/admin/backfill-showdown", dependencies=[Depends(security_scheme)])
def admin_backfill_showdown(request: Request, db: Session = Depends(get_db)):
    """
    Backfill went_to_showdown via 2 UPDATE SQL purs.
    Passe 1 : mains avec raw_history — détecte '*** Show?down ***' par regex Postgres.
    Passe 2 : reste (mains vides ou sans raw_history) — force FALSE.
    """
    _require_admin(request, db)
    try:
        # Passe 1 : mains avec raw_history
        res1 = db.execute(text(r"""
            UPDATE hands
            SET went_to_showdown = (raw_history ~* '\*\*\* Show.?[Dd]own \*\*\*')
            WHERE went_to_showdown IS NULL
              AND raw_history IS NOT NULL
              AND is_empty = FALSE
        """))
        # Passe 2 : reste (mains vides ou sans raw_history)
        res2 = db.execute(text("""
            UPDATE hands
            SET went_to_showdown = FALSE
            WHERE went_to_showdown IS NULL
        """))
        db.commit()
        return {
            "updated_with_raw": res1.rowcount,
            "updated_fallback": res2.rowcount,
            "total_updated": res1.rowcount + res2.rowcount
        }
    except Exception as e:
        db.rollback()
        return {"error": str(e)}


@app.post("/api/v1/admin/backfill-showdown-hands", dependencies=[Depends(security_scheme)])
def admin_backfill_showdown_hands(request: Request, db: Session = Depends(get_db)):
    """
    Backfill showdown_hands : re-parse le raw_history de chaque main pour extraire
    les cartes révélées au showdown (section *** Abattage *** / *** Showdown ***).
    Traite uniquement les mains avec raw_history non nul et showdown_hands nul.
    """
    _require_admin(request, db)
    try:
        # Charger uniquement les mains candidates (raw_history présent, showdown_hands manquant)
        rows = db.execute(text(
            "SELECT id, raw_history FROM hands "
            "WHERE raw_history IS NOT NULL AND showdown_hands IS NULL "
            "LIMIT 50000"
        )).fetchall()

        updated = 0
        skipped = 0
        batch = []

        for row in rows:
            try:
                parsed = UnibetParser(row.raw_history).parse()
                sd_hands = parsed.get("showdown_hands") or {}
                went_sd = parsed.get("went_to_showdown", False)
                batch.append({
                    "id": row.id,
                    "showdown_hands": sd_hands if sd_hands else None,
                    "went_to_showdown": went_sd,
                })
                if sd_hands:
                    updated += 1
                else:
                    skipped += 1
            except Exception:
                skipped += 1

            # Flush par batch de 2000
            if len(batch) >= 2000:
                db.bulk_update_mappings(models.Hand, batch)
                db.flush()
                batch = []

        if batch:
            db.bulk_update_mappings(models.Hand, batch)

        db.commit()
        return {
            "status": "ok",
            "hands_scanned": len(rows),
            "hands_with_showdown_cards": updated,
            "hands_without_showdown_cards": skipped,
        }
    except Exception as e:
        db.rollback()
        return {"error": str(e)}


@app.get("/api/v1/admin/diag-hero", dependencies=[Depends(security_scheme)])
def admin_diag_hero(request: Request, db: Session = Depends(get_db)):
    """Diagnostic : montre users.player_id et échantillon de noms de joueurs en base."""
    _require_admin(request, db)
    hero_count = db.execute(text("SELECT COUNT(*) FROM players WHERE is_hero = TRUE")).scalar()
    total_players = db.execute(text("SELECT COUNT(*) FROM players")).scalar()
    total_actions = db.execute(text("SELECT COUNT(*) FROM actions")).scalar()
    total_hands = db.execute(text("SELECT COUNT(*) FROM hands WHERE is_empty = FALSE")).scalar()

    # Mains avec joueurs vs sans joueurs
    hands_with_players = db.execute(text(
        "SELECT COUNT(DISTINCT hand_id) FROM players"
    )).scalar()

    # Les 10 mains les plus récentes avec noms des joueurs
    recent_hands = db.execute(text("""
        SELECT h.id, h.date_played, h.owner_id,
               BOOL_OR(p.is_hero) as has_hero,
               COUNT(DISTINCT a.id) as action_count
        FROM hands h
        LEFT JOIN players p ON p.hand_id = h.id
        LEFT JOIN actions a ON a.hand_id = h.id
        WHERE h.is_empty = FALSE
        GROUP BY h.id, h.date_played, h.owner_id
        ORDER BY h.date_played DESC
        LIMIT 10
    """)).fetchall()

    recent_hand_ids = [r[0] for r in recent_hands]
    players_in_recent = db.execute(text("""
        SELECT hand_id, name, is_hero FROM players
        WHERE hand_id = ANY(:hids)
        ORDER BY hand_id
    """), {"hids": recent_hand_ids}).fetchall() if recent_hand_ids else []

    players_map: dict = {}
    for hand_id, name, is_h in players_in_recent:
        players_map.setdefault(hand_id, []).append(f"{'★' if is_h else ''}{name}")

    # Actions du héros accessibles par la requête du feed
    hero_actions = db.execute(text("""
        SELECT COUNT(*)
        FROM actions a
        INNER JOIN players p ON p.hand_id = a.hand_id AND p.name = a.player_name
        WHERE p.is_hero = TRUE
    """)).scalar()

    return {
        "hero_count_in_db": hero_count,
        "total_players": total_players,
        "total_actions": total_actions,
        "total_hands_non_empty": total_hands,
        "hands_with_players": hands_with_players,
        "hero_actions_accessible": hero_actions,
        "recent_10_hands": [
            {
                "id": r[0], "date": str(r[1]),
                "owner_id": r[2][:8] if r[2] else None,
                "has_hero": r[3], "actions": r[4],
                "player_names": players_map.get(r[0], [])
            }
            for r in recent_hands
        ],
    }


@app.post("/api/v1/admin/migrate-is-empty", dependencies=[Depends(security_scheme)])
def admin_migrate_is_empty(request: Request, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    """
    🚀 SAUVETAGE SUPABASE : Migration is_empty
    Met à jour is_empty=TRUE pour toutes les mains sans joueurs.
    Version BATCH : Traite 10k mains à la fois pour éviter les timeouts.
    À exécuter UNE SEULE FOIS après le déploiement de la colonne is_empty.
    """
    _require_admin(request, db)

    logger.info("[MIGRATION] Début migration is_empty (version batch)...")

    from sqlalchemy import text
    import time

    # 1. Compter le nombre total de mains à migrer
    total_hands = db.query(models.Hand).count()

    logger.info(f"[MIGRATION] {total_hands} mains à scanner...")

    # 2. Migrer par batch de 10k pour éviter les timeouts
    batch_size = 10000
    total_marked_empty = 0
    batch_num = 0

    while True:
        batch_num += 1
        logger.info(f"[MIGRATION] Batch #{batch_num} : traitement...")

        # Marquer is_empty=TRUE pour les mains SANS joueurs
        result = db.execute(text(f"""
            UPDATE hands
            SET is_empty = TRUE
            WHERE id IN (
                SELECT h.id
                FROM hands h
                LEFT JOIN players p ON h.id = p.hand_id
                WHERE p.hand_id IS NULL
                  AND h.is_empty = FALSE
                LIMIT {batch_size}
            )
        """))

        updated_in_batch = result.rowcount
        db.commit()

        total_marked_empty += updated_in_batch
        logger.info(f"[MIGRATION] Batch #{batch_num} : {updated_in_batch} mains vides marquées")

        # Si moins de batch_size mains ont été traitées, on a fini
        if updated_in_batch < batch_size:
            break

        # Petite pause
        time.sleep(0.5)

    logger.info(f"[MIGRATION] Migration terminée : {total_marked_empty} mains vides marquées")

    # 3. Statistiques finales
    empty_count = db.query(models.Hand).filter(models.Hand.is_empty == True).count()
    complete_count = db.query(models.Hand).filter(models.Hand.is_empty == False).count()

    return {
        "status": "success",
        "total_hands": total_hands,
        "marked_empty": total_marked_empty,
        "empty_hands": empty_count,
        "complete_hands": complete_count,
        "total_batches": batch_num,
        "message": f"Migration terminée : {total_marked_empty} mains vides marquées en {batch_num} batch(s)"
    }


# --- HELPERS AUTH ---

def _get_user_from_request(request: Request) -> dict | None:
    """Extrait l'utilisateur du JWT dans le header Authorization."""
    from auth_service import verify_token
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header[7:]
        return verify_token(token)
    return None

def _require_admin(request: Request, db: Session):
    """Verifie que l'utilisateur est admin. Accepte JWT admin OU X-Ghost-Key."""
    # X-Ghost-Key = admin implicite
    import hmac
    api_key = request.headers.get("X-Ghost-Key", "")
    if api_key and hmac.compare_digest(api_key.encode(), settings.GHOST_API_SECRET.encode()):
        return

    # Sinon, JWT avec is_admin=True
    user_payload = _get_user_from_request(request)
    if not user_payload or not user_payload.get("is_admin"):
        raise HTTPException(status_code=403, detail="Acces admin requis")


def _apply_owner_filter(query, user: dict):
    """
    Applique le filtre owner_id seulement si l'utilisateur n'est PAS admin.
    Les admins voient TOUTES les mains (pas de filtre owner_id).
    """
    if not user.get("is_admin", False):
        # User normal → filtrer par owner_id
        user_id = user.get("user_id")
        if user_id:
            query = query.filter(models.Hand.owner_id == user_id)
    # Admin → pas de filtre (voir toutes les mains)
    return query


def get_current_user_secure(request: Request, db: Session = Depends(get_db)) -> dict:
    """
    Dépendance FastAPI qui vérifie le JWT ET le fingerprint.
    Anti-partage : si le fingerprint ne correspond plus, erreur 401.
    Admin bypass : Si le token contient skip_fingerprint=True, on skip la verification.
    """
    from auth_service import verify_fingerprint

    # Vérifier le JWT
    user_payload = _get_user_from_request(request)
    if not user_payload:
        raise HTTPException(status_code=401, detail="Token manquant ou invalide")

    # ADMIN BYPASS : Si le token a le flag skip_fingerprint, on skip
    if user_payload.get("skip_fingerprint"):
        logger.info(f"[AUTH] Admin bypass fingerprint check for {user_payload.get('email')}")
        return user_payload

    # Récupérer le fingerprint du client
    client_fingerprint = request.headers.get("X-Fingerprint", "")
    if not client_fingerprint:
        raise HTTPException(status_code=401, detail="Fingerprint manquant")

    # Vérifier que le fingerprint du token correspond à celui stocké en DB
    token_fingerprint = user_payload.get("fingerprint", "")
    user_id = user_payload.get("user_id")

    if not verify_fingerprint(db, user_id, token_fingerprint):
        raise HTTPException(
            status_code=401,
            detail="Session expirée ou ouverte sur un autre appareil"
        )

    # Vérifier que le fingerprint du client correspond au token
    if client_fingerprint != token_fingerprint:
        raise HTTPException(
            status_code=401,
            detail="Fingerprint invalide - reconnectez-vous"
        )

    return user_payload

# --- ROUTES D'IMPORTATION ---

@app.post("/api/v1/import/list")
def import_hand_list(data: HandListRequest, request: Request, db: Session = Depends(get_db)):
    # 🔥 AUTHENTIFICATION RÉSILIENTE : Ne pas crasher si échec
    owner_id = None
    player_id_from_request = None
    try:
        user = get_current_user_secure(request, db)
        owner_id = user.get("user_id")

        # 🔥 RÉSOLUTION PLAYER_ID : Essayer de récupérer depuis le header X-Player-ID (case-insensitive)
        player_id_from_request = request.headers.get("X-Player-ID") or request.headers.get("X-Player-Id")

        # Si le player_id est fourni et que l'utilisateur n'en a pas encore, le mettre à jour
        if player_id_from_request and owner_id:
            user_obj = db.query(models.User).filter(models.User.id == owner_id).first()
            if user_obj and not user_obj.player_id:
                user_obj.player_id = player_id_from_request
                db.commit()
                logger.info(f"[LISTE] player_id mis à jour pour user {owner_id[:8]}: {player_id_from_request}")

        logger.info(f"[LISTE] {len(data.hands)} mains reçues pour user {owner_id[:8] if owner_id else 'ANON'}... (player_id={player_id_from_request or 'N/A'})")
    except Exception as auth_error:
        # 🔥 MODE DÉGRADÉ : Continuer sans owner_id (mieux que de tout perdre)
        logger.error(f"[LISTE] Erreur auth (MODE DÉGRADÉ) : {auth_error}")
        logger.warning(f"[LISTE] Import en mode dégradé : {len(data.hands)} mains sans owner_id")

    # 🔥 OPTIMISATION PHASE 1 : UPSERT Atomique (pas de race condition)
    # Préparer toutes les mains à insérer/mettre à jour
    hands_to_upsert = []

    for h in data.hands:
        try:
            hand_id = str(h[0])

            # 1. DÉTECTION DU BUY-IN
            game_type_id = str(h[5]) if len(h) > 5 else str(h[2])
            game_label = data.refs.get(game_type_id, "Hexapro")

            buyin = 0.0
            match = re.search(r"€(\d+)", game_label)
            if match:
                buyin = float(match.group(1))
            else:
                if "100" in game_label: buyin = 100.0
                elif "50" in game_label: buyin = 50.0
                elif "25" in game_label: buyin = 25.0
                elif "10" in game_label: buyin = 10.0
                elif "5" in game_label: buyin = 5.0
                elif "2" in game_label: buyin = 2.0
                elif "1" in game_label: buyin = 1.0

            # 2. CALCUL PROFIT (PATCH ANTI-POLLUTION JETONS)
            profit = 0.0
            # On ne compte le profit que pour le Cash Game pour éviter le bug des 112M€
            if "Cash" in game_label or "NL" in game_label or "PL" in game_label:
                profit = float(h[1]) / 100.0
            else:
                profit = 0.0  # On ignore les jetons de tournoi pour le cash flow

            # 3. DATE RÉELLE depuis le timestamp Unibet (h[2] = stime)
            # 🔥 TIMEZONE FIX : Convertir le timestamp en UTC pour éviter les décalages
            real_date = datetime.utcnow()
            try:
                if len(h) > 2 and h[2]:
                    ts = float(h[2])
                    if ts > 10000000000: ts = ts / 1000
                    real_date = datetime.utcfromtimestamp(ts)
            except (ValueError, OverflowError, OSError):
                pass

            # Accumuler dans la liste
            hands_to_upsert.append({
                "id": hand_id,
                "date_played": real_date,
                "game_type": game_label,
                "buy_in": buyin,
                "profit": profit,
                "raw_history": str(h),
                "is_heads_up": False,
                "owner_id": owner_id
            })

        except (ValueError, IndexError, TypeError) as e:
            continue

    # 🔥 UPSERT ATOMIQUE : INSERT ... ON CONFLICT DO UPDATE (race-condition safe)
    count_new = 0
    if hands_to_upsert:
        try:
            # Compter les mains existantes AVANT l'upsert
            hand_ids = [h["id"] for h in hands_to_upsert]
            existing_count = db.query(func.count(models.Hand.id)).filter(models.Hand.id.in_(hand_ids)).scalar()

            # UPSERT en une seule requête
            stmt = insert(models.Hand).values(hands_to_upsert)
            stmt = stmt.on_conflict_do_update(
                index_elements=['id'],
                set_={
                    # Mettre à jour owner_id uniquement si NULL (migration progressive)
                    "owner_id": func.coalesce(models.Hand.owner_id, stmt.excluded.owner_id),
                    # Mettre à jour les autres champs (date, profit, etc.)
                    "date_played": stmt.excluded.date_played,
                    "game_type": stmt.excluded.game_type,
                    "buy_in": stmt.excluded.buy_in,
                    "profit": stmt.excluded.profit,
                    # FIX CRITIQUE : Ne pas écraser un raw_history déjà enrichi par le
                    # DETAIL import (qui contient le champ "hh" avec le texte complet).
                    # Le LIST import stocke un tuple brut sans "hh" — s'il écrase le DETAIL,
                    # le board et les hero_cards disparaissent du replayer.
                    "raw_history": func.coalesce(models.Hand.raw_history, stmt.excluded.raw_history),
                }
            )
            db.execute(stmt)

            # Calculer le nombre de nouvelles mains (total - existantes avant)
            count_new = len(hands_to_upsert) - existing_count

            # 🔥 COUNTER-CACHE : Incrémenter le compteur uniquement pour nouvelles mains
            if count_new > 0 and owner_id:
                user_obj = db.query(models.User).filter(models.User.id == owner_id).first()
                if user_obj:
                    user_obj.total_hands_count = (user_obj.total_hands_count or 0) + count_new

            db.commit()
            logger.info(f"[LISTE] UPSERT OK : {count_new} nouvelles mains sur {len(hands_to_upsert)} total")

            # Cache imported_days : insérer les jours distincts du batch
            if owner_id:
                days_in_batch = set()
                for h in hands_to_upsert:
                    dp = h.get("date_played")
                    if dp:
                        days_in_batch.add(dp.date())
                if days_in_batch:
                    for day in days_in_batch:
                        stmt = insert(models.ImportedDay).values(owner_id=owner_id, day=day)
                        stmt = stmt.on_conflict_do_nothing(constraint='uq_imported_days_owner_day')
                        db.execute(stmt)
                    db.commit()

        except Exception as e:
            db.rollback()
            logger.error(f"[LISTE] Erreur UPSERT : {e}")
            return {"status": "error", "message": str(e)}
    else:
        logger.info(f"[LISTE] Aucune main valide à importer")

    return {"status": "success", "new": count_new, "new_ids": [h["id"] for h in hands_to_upsert]}


@app.post("/api/v1/import/detail")
def import_hand_detail(data: dict, request: Request, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    try:
        if data.get("status") == "error":
            return {"status": "skipped", "reason": "API error response"}

        # 🔥 AUTHENTIFICATION RÉSILIENTE : Ne pas crasher si échec
        owner_id = None
        try:
            user = get_current_user_secure(request, db)
            owner_id = user.get("user_id")

            # 🔥 RÉSOLUTION PLAYER_ID : Mise à jour si header fourni (case-insensitive)
            player_id_from_request = request.headers.get("X-Player-ID") or request.headers.get("X-Player-Id")
            if player_id_from_request and owner_id:
                user_obj = db.query(models.User).filter(models.User.id == owner_id).first()
                if user_obj and not user_obj.player_id:
                    user_obj.player_id = player_id_from_request
                    db.commit()
                    logger.info(f"[DETAIL] player_id mis à jour: {player_id_from_request}")
        except Exception as auth_error:
            # 🔥 MODE DÉGRADÉ : Continuer sans owner_id
            logger.error(f"[DETAIL] Erreur auth (MODE DÉGRADÉ) : {auth_error}")

        # Charger les noms du joueur pour déterminer is_hero
        # Source 1 : user_aliases.pseudo  |  Source 2 : users.player_id
        owner_aliases: set = set()
        if owner_id:
            owner_aliases = {
                row.pseudo
                for row in db.query(models.UserAlias.pseudo)
                    .filter(models.UserAlias.user_id == owner_id)
                    .all()
            }
            user_obj = db.query(models.User.player_id).filter(models.User.id == owner_id).first()
            if user_obj and user_obj.player_id:
                owner_aliases.add(user_obj.player_id)

        hid = str(data.get("hid"))
        raw_hh = data.get("hh")
        timestamp = data.get("ts")

        # 🔥 DEBUG LIVE : Log si hh manquant
        if not raw_hh:
            logger.error(f"[IMPORT ERROR] ⚠️ Hand {hid} reçue SANS 'hh' (hand history). AUCUN JOUEUR NE SERA PARSÉ. Clés présentes: {list(data.keys())}")

        # Phase 2: Extraire la valeur de la BB (ex: "30.00/60.00" → 60.0)
        bb_value = _extract_bb_from_hh(raw_hh)

        # 1. DATE RÉELLE
        # 🔥 TIMEZONE FIX : Convertir le timestamp en UTC pour éviter les décalages
        real_date = None
        if timestamp:
            try:
                ts = float(timestamp)
                if ts > 10000000000: ts = ts / 1000
                # Utiliser UTC au lieu du fuseau local
                real_date = datetime.utcfromtimestamp(ts)
            except (ValueError, OverflowError, OSError) as e:
                logger.error(f"[DETAIL] ❌ Erreur parsing timestamp {timestamp} pour {hid}: {e}")
                pass

        if not real_date:
            real_date = datetime.utcnow()
            logger.warning(f"[DETAIL] Aucun timestamp valide pour {hid}, utilisation de datetime.utcnow()")

        # 2. PARSING
        try:
            parser = UnibetParser(raw_hh) if raw_hh else None
            parsed_data = parser.parse() if parser else {"players": [], "actions": []}
        except Exception as e:
            logger.error(f"[IMPORT ERROR] ⚠️ Erreur parsing hid={hid}: {e}")
            parsed_data = {"players": [], "actions": []}

        # 🔥 VÉRIFICATION CRITIQUE : Si aucun joueur parsé, logger l'erreur
        players_count = len(parsed_data.get("players", []))
        if players_count == 0:
            logger.error(f"[IMPORT ERROR] ⚠️ Hand {hid} has 0 players parsed! raw_hh={'présent' if raw_hh else 'MANQUANT'}, len={len(raw_hh) if raw_hh else 0}")

        # 3. UPSERT HAND (robuste contre les race conditions)
        is_hu = (len(parsed_data.get("players", [])) == 2)
        btn = parsed_data.get("button_seat", 1)
        is_empty_hand = len(parsed_data.get("players", [])) == 0  # 🔥 TRUE si aucun joueur

        def upsert_hand():
            hand = db.query(models.Hand).filter(models.Hand.id == hid).first()
            if hand:
                hand.date_played = real_date
                hand.raw_history = str(data)
                hand.is_heads_up = is_hu
                hand.button_seat = btn
                hand.is_empty = is_empty_hand  # 🔥 SAUVETAGE: Marquer comme vide si 0 joueurs
                hand.went_to_showdown = parsed_data.get("went_to_showdown", False)
                # Phase 2: Stocker la BB (ne pas écraser si déjà présente)
                if bb_value and not hand.bb_value:
                    hand.bb_value = bb_value
                # 🔥 Mettre à jour owner_id si non défini (migration progressive)
                if not hand.owner_id and owner_id:
                    hand.owner_id = owner_id
            else:
                db.add(models.Hand(
                    id=hid, date_played=real_date, raw_history=str(data),
                    is_heads_up=is_hu, button_seat=btn,
                    is_empty=is_empty_hand,  # 🔥 SAUVETAGE: Marquer comme vide si 0 joueurs
                    went_to_showdown=parsed_data.get("went_to_showdown", False),
                    owner_id=owner_id,  # 🔥 Assigner owner_id résolu depuis player_id
                    bb_value=bb_value   # Phase 2: BB value pour les stack buckets
                ))
                db.flush()

        try:
            upsert_hand()
        except Exception:
            db.rollback()
            try:
                upsert_hand()
            except Exception:
                db.rollback()

        # 4. REMPLACEMENT JOUEURS/ACTIONS
        db.query(models.Player).filter(models.Player.hand_id == hid).delete()
        db.query(models.Action).filter(models.Action.hand_id == hid).delete()
        db.flush()

        for p in parsed_data.get("players", []):
            db.add(models.Player(
                hand_id=hid, name=p["name"], seat=p["seat"], stack=p["stack"],
                position=p.get("position", ""),
                is_hero=p["name"] in owner_aliases,
                winnings=p.get("winnings", 0.0),
            ))

        for a in parsed_data.get("actions", []):
            db.add(models.Action(hand_id=hid, player_name=a["player"], street=a["street"], move=a["move"], amount=a.get("amount", 0.0)))

        try:
            db.commit()
        except Exception as commit_error:
            logger.error(f"[DETAIL] Erreur commit hid={hid}: {commit_error}")
            db.rollback()
            return {"status": "error", "message": str(commit_error)}

        # Cache imported_days
        if owner_id and real_date:
            stmt = insert(models.ImportedDay).values(owner_id=owner_id, day=real_date.date())
            stmt = stmt.on_conflict_do_nothing(constraint='uq_imported_days_owner_day')
            db.execute(stmt)
            db.commit()

        # --- CALCUL STATS ASYNC ---
        # 🔥 FIX TIMEOUT 408 : Ajouter à la queue au lieu de calculer immédiatement
        players_count = len(parsed_data.get("players", []))
        actions_count = len(parsed_data.get("actions", []))

        added_to_queue = False
        if players_count > 0 and actions_count > 0:
            try:
                stmt = insert(models.StatsProcessingQueue).values({
                    "hand_id": hid,
                    "status": "pending",
                    "priority": 0,
                    "created_at": datetime.utcnow()
                })
                stmt = stmt.on_conflict_do_nothing(index_elements=['hand_id'])
                db.execute(stmt)
                db.commit()  # Commit pour que le worker puisse récupérer la tâche
                added_to_queue = True
            except Exception as queue_error:
                logger.warning(f"[DETAIL] Erreur ajout queue {hid}: {queue_error}")
        else:
            logger.warning(f"[DETAIL] SKIP queue hid={hid} : parsing vide (players={players_count}, actions={actions_count})")

        # 🚀 LANCER LE WORKER EN ARRIÈRE-PLAN si une tâche a été ajoutée
        if added_to_queue:
            from stats_worker import process_stats_queue
            background_tasks.add_task(process_stats_queue)
        # ---------------------------------

        return {"status": "success", "date": real_date}

    except Exception as e:
        logger.error(f"[DETAIL] Erreur hid={data.get('hid')}: {e}")
        return {"status": "error", "message": str(e)}


@app.post("/api/v1/import/details-batch")
def import_hand_details_batch(request: Request, background_tasks: BackgroundTasks, hands: List[dict] = Body(...), db: Session = Depends(get_db)):
    """
    Import batch de détails de mains (10-20 mains).
    Optimisation : 10× moins de requêtes HTTP/DB que /import/detail.

    🔥 FIX 422 : Body(...) permet de recevoir directement un array JSON
    """
    logger.info(f"[BATCH] Payload reçu : type={type(hands)}, len={len(hands) if isinstance(hands, list) else 'N/A'}")

    if not hands or not isinstance(hands, list):
        logger.error(f"[BATCH] Payload invalide : type={type(hands)}, hands={hands}")
        return {"status": "error", "message": "Invalid payload: expected array of hands"}

    # 🔥 AUTHENTIFICATION RÉSILIENTE : Ne pas crasher si échec
    owner_id = None
    player_id_from_request = None
    try:
        user = get_current_user_secure(request, db)
        owner_id = user.get("user_id")

        # 🔥 RÉSOLUTION PLAYER_ID : Mise à jour si header fourni (case-insensitive)
        player_id_from_request = request.headers.get("X-Player-ID") or request.headers.get("X-Player-Id")
        logger.info(f"[BATCH] Headers: X-Player-ID={request.headers.get('X-Player-ID')}, X-Player-Id={request.headers.get('X-Player-Id')}")
        logger.info(f"[BATCH] owner_id={owner_id[:8] if owner_id else 'None'}, player_id={player_id_from_request or 'None'}")

        if player_id_from_request and owner_id:
            user_obj = db.query(models.User).filter(models.User.id == owner_id).first()
            if user_obj and not user_obj.player_id:
                user_obj.player_id = player_id_from_request
                db.commit()
                logger.info(f"[BATCH] player_id mis à jour: {player_id_from_request}")
    except Exception as auth_error:
        # 🔥 MODE DÉGRADÉ : Continuer sans owner_id
        logger.error(f"[BATCH] Erreur auth (MODE DÉGRADÉ) : {auth_error}")

    # Charger les noms du joueur pour déterminer is_hero
    # Source 1 : user_aliases.pseudo  |  Source 2 : users.player_id
    owner_aliases: set = set()
    if owner_id:
        owner_aliases = {
            row.pseudo
            for row in db.query(models.UserAlias.pseudo)
                .filter(models.UserAlias.user_id == owner_id)
                .all()
        }
        user_obj = db.query(models.User.player_id).filter(models.User.id == owner_id).first()
        if user_obj and user_obj.player_id:
            owner_aliases.add(user_obj.player_id)


    processed = 0
    errors = 0
    skipped = 0

    logger.info(f"[BATCH] Processing {len(hands)} hands...")

    # 🔥 OPTIMISATION PHASE 1 : Accumuler toutes les données en mémoire avant DB
    hands_data = []
    all_players = []
    all_actions = []
    stats_to_calculate = []

    for data in hands:
        try:
            # Skip erreurs API
            if data.get("status") == "error":
                skipped += 1
                continue

            hid = str(data.get("hid"))
            raw_hh = data.get("hh")
            timestamp = data.get("ts")

            # 🔥 LOG CRITIQUE si hh manquant
            if not raw_hh:
                logger.error(f"[BATCH IMPORT ERROR] ⚠️ Hand {hid} SANS 'hh' - AUCUN JOUEUR NE SERA PARSÉ")

            # Phase 2: Extraire la valeur de la BB
            bb_value = _extract_bb_from_hh(raw_hh)

            # 1. DATE RÉELLE
            # 🔥 TIMEZONE FIX : Convertir le timestamp en UTC pour éviter les décalages
            real_date = None
            if timestamp:
                try:
                    ts = float(timestamp)
                    if ts > 10000000000: ts = ts / 1000
                    # Utiliser UTC au lieu du fuseau local
                    real_date = datetime.utcfromtimestamp(ts)
                except (ValueError, OverflowError, OSError):
                    pass

            if not real_date:
                real_date = datetime.utcnow()

            # 2. PARSING
            try:
                parser = UnibetParser(raw_hh) if raw_hh else None
                parsed_data = parser.parse() if parser else {"players": [], "actions": []}
            except Exception as e:
                logger.error(f"[BATCH IMPORT ERROR] ⚠️ Erreur parsing hid={hid}: {e}")
                parsed_data = {"players": [], "actions": []}

            # 🔥 VÉRIFICATION CRITIQUE : Si aucun joueur parsé, logger l'erreur
            if len(parsed_data.get("players", [])) == 0:
                logger.error(f"[BATCH IMPORT ERROR] ⚠️ Hand {hid} has 0 players parsed!")

            # 3. Préparer données hand
            is_hu = (len(parsed_data.get("players", [])) == 2)
            btn = parsed_data.get("button_seat", 1)
            is_empty_hand = len(parsed_data.get("players", [])) == 0

            hands_data.append({
                "id": hid,
                "date_played": real_date,
                "raw_history": str(data),
                "is_heads_up": is_hu,
                "button_seat": btn,
                "is_empty": is_empty_hand,
                "owner_id": owner_id,
                "bb_value": bb_value   # Phase 2: BB value pour les stack buckets
            })

            # 4. Accumuler players/actions
            for p in parsed_data.get("players", []):
                all_players.append({
                    "hand_id": hid,
                    "name": p["name"],
                    "seat": p["seat"],
                    "stack": p["stack"],
                    "position": p.get("position", ""),
                    "is_hero": p["name"] in owner_aliases,
                    "winnings": p.get("winnings", 0.0),
                })

            for a in parsed_data.get("actions", []):
                all_actions.append({
                    "hand_id": hid,
                    "player_name": a["player"],
                    "street": a["street"],
                    "move": a["move"],
                    "amount": a.get("amount", 0.0),  # FIX: était absent → toutes les mises étaient à 0
                })

            # 5. Marquer pour stats si parsing réussi
            players_count = len(parsed_data.get("players", []))
            actions_count = len(parsed_data.get("actions", []))

            if players_count > 0 and actions_count > 0:
                stats_to_calculate.append(hid)
            else:
                logger.warning(f"[BATCH] SKIP stats hid={hid} : parsing vide (players={players_count}, actions={actions_count})")

            processed += 1

        except Exception as e:
            logger.error(f"[BATCH] Erreur main {data.get('hid')}: {e}")
            errors += 1
            continue

    # 🔥 BATCH OPERATIONS : Une seule transaction pour tout le batch
    try:
        # 1. UPSERT hands (atomic)
        count_new = 0
        if hands_data:
            # Compter les mains existantes AVANT l'upsert
            hand_ids = [h["id"] for h in hands_data]
            existing_count = db.query(func.count(models.Hand.id)).filter(models.Hand.id.in_(hand_ids)).scalar()

            stmt = insert(models.Hand).values(hands_data)
            stmt = stmt.on_conflict_do_update(
                index_elements=['id'],
                set_={
                    "date_played": stmt.excluded.date_played,
                    "raw_history": stmt.excluded.raw_history,
                    "is_heads_up": stmt.excluded.is_heads_up,
                    "button_seat": stmt.excluded.button_seat,
                    "is_empty": stmt.excluded.is_empty,
                    "owner_id": func.coalesce(models.Hand.owner_id, stmt.excluded.owner_id),
                    # Phase 2: conserver la valeur existante si déjà extraite
                    "bb_value": func.coalesce(models.Hand.bb_value, stmt.excluded.bb_value),
                }
            )
            db.execute(stmt)

            # Calculer le nombre de nouvelles mains
            count_new = len(hands_data) - existing_count

        # 2. BATCH DELETE players/actions (1 query pour tout le batch)
        hand_ids = [h["id"] for h in hands_data]
        if hand_ids:
            db.query(models.Player).filter(models.Player.hand_id.in_(hand_ids)).delete(synchronize_session=False)
            db.query(models.Action).filter(models.Action.hand_id.in_(hand_ids)).delete(synchronize_session=False)

        # 3. BULK INSERT players/actions
        if all_players:
            db.bulk_insert_mappings(models.Player, all_players)
        if all_actions:
            db.bulk_insert_mappings(models.Action, all_actions)

        # 4. STATS ASYNC : Ajouter à la queue au lieu de calculer immédiatement
        # 🔥 FIX TIMEOUT 408 : On ne calcule PLUS les stats dans la requête HTTP
        # Les stats seront calculées par le worker en arrière-plan
        queue_entries = []
        for hid in stats_to_calculate:
            queue_entries.append({
                "hand_id": hid,
                "status": "pending",
                "priority": 0,
                "created_at": datetime.utcnow()
            })

        # BULK INSERT dans la queue (1 seule requête)
        if queue_entries:
            try:
                stmt = insert(models.StatsProcessingQueue).values(queue_entries)
                stmt = stmt.on_conflict_do_nothing(index_elements=['hand_id'])
                db.execute(stmt)
                logger.info(f"[BATCH] {len(queue_entries)} mains ajoutées à la queue de calcul stats")
            except Exception as queue_error:
                logger.error(f"[BATCH] Erreur ajout queue: {queue_error}")

    except Exception as db_error:
        logger.error(f"[BATCH] Erreur DB operations: {db_error}")
        errors += len(hands_data)

    # 🔥 COUNTER-CACHE : Incrémenter le compteur pour les nouvelles mains
    if count_new > 0 and owner_id:
        try:
            user_obj = db.query(models.User).filter(models.User.id == owner_id).first()
            if user_obj:
                user_obj.total_hands_count = (user_obj.total_hands_count or 0) + count_new
                logger.info(f"[BATCH] Compteur incrémenté : +{count_new} mains (total={user_obj.total_hands_count})")
        except Exception as counter_error:
            logger.error(f"[BATCH] Erreur mise à jour compteur: {counter_error}")

    # Cache imported_days
    if owner_id and hands_data:
        days_in_batch = set()
        for h in hands_data:
            dp = h.get("date_played")
            if dp:
                days_in_batch.add(dp.date() if hasattr(dp, 'date') else dp)
        if days_in_batch:
            for day in days_in_batch:
                stmt = insert(models.ImportedDay).values(owner_id=owner_id, day=day)
                stmt = stmt.on_conflict_do_nothing(constraint='uq_imported_days_owner_day')
                db.execute(stmt)

    # COMMIT UNE SEULE FOIS pour tout le batch
    try:
        db.commit()
        logger.info(f"[BATCH] Commit OK : {processed} mains ({count_new} nouvelles), {errors} erreurs, {skipped} skipped")
    except Exception as commit_error:
        logger.error(f"[BATCH] Erreur commit : {commit_error}")
        db.rollback()
        return {"status": "error", "message": str(commit_error)}

    # 🚀 LANCER LE WORKER EN ARRIÈRE-PLAN (ne bloque pas la réponse HTTP)
    if len(queue_entries) > 0:
        from stats_worker import process_stats_queue
        background_tasks.add_task(process_stats_queue)
        logger.info(f"[BATCH] Worker stats lancé en arrière-plan ({len(queue_entries)} tâches)")

    return {
        "status": "success",
        "processed": processed,
        "errors": errors,
        "skipped": skipped,
        "total": len(hands)
    }


# --- ROUTES UTILITAIRES ---

@app.post("/api/v1/import/tournaments")
def import_tournaments(data: dict): return {"status": "success"}

@app.post("/api/v1/import/identity")
def import_identity(data: dict): return {"status": "success"}

@app.post("/api/v1/import/leaderboards")
def import_leaderboards(data: dict): return {"status": "success"}

@app.get("/api/v1/live/table")
def get_live_table(request: Request, db: Session = Depends(get_db)):
    # AUTHENTIFICATION REQUISE
    get_current_user_secure(request, db)
    from live_service import get_current_table_stats
    return get_current_table_stats(db)

# --- ROUTES GRAPHIQUE ---

@app.get("/api/v1/stats/graph")
def get_profit_graph(request: Request, period: str = "30d", db: Session = Depends(get_db)):
    # AUTHENTIFICATION REQUISE
    user = get_current_user_secure(request, db)

    is_admin = user.get("is_admin", False)
    owner_id = user.get("user_id")

    # Construction du filtre période
    date_filter = ""
    params: dict = {}
    if period == "30d":
        start_date = datetime.utcnow() - timedelta(days=30)
        date_filter = "AND date_played >= :start_date"
        params["start_date"] = start_date
    elif period == "90d":
        start_date = datetime.utcnow() - timedelta(days=90)
        date_filter = "AND date_played >= :start_date"
        params["start_date"] = start_date
    # period == "all" ou tout autre valeur → pas de filtre date

    # Filtre owner
    if is_admin:
        owner_filter = ""
    else:
        owner_filter = "AND owner_id = :owner_id"
        params["owner_id"] = owner_id

    # Agrégation par jour AVANT les window functions — O(days) au lieu de O(hands).
    # Réduit 213 000 lignes à ~365-730 points maximum, élimine le timeout 60s.
    sql = text(f"""
        WITH daily_stats AS (
            SELECT
                date_trunc('day', date_played)                                     AS day_ts,
                COUNT(*)                                                           AS hand_count,
                SUM(profit)                                                        AS daily_profit,
                SUM(CASE WHEN went_to_showdown = TRUE  THEN profit ELSE 0 END)    AS daily_sd,
                SUM(CASE WHEN went_to_showdown = FALSE THEN profit ELSE 0 END)    AS daily_nsd,
                BOOL_OR(went_to_showdown IS NOT NULL)                             AS has_sd
            FROM hands
            WHERE is_empty = FALSE
              AND profit IS NOT NULL
              {owner_filter}
              {date_filter}
            GROUP BY 1
        )
        SELECT
            day_ts                              AS date_played,
            has_sd,
            SUM(hand_count)   OVER w            AS cum_hands,
            SUM(daily_profit) OVER w            AS cum_total,
            SUM(daily_sd)     OVER w            AS cum_sd,
            SUM(daily_nsd)    OVER w            AS cum_nsd
        FROM daily_stats
        WINDOW w AS (ORDER BY day_ts ROWS UNBOUNDED PRECEDING)
        ORDER BY day_ts
    """)

    rows = db.execute(sql, params).fetchall()

    if not rows:
        return {
            "total_hands": 0, "net_won": 0, "net_sd": 0, "net_nsd": 0,
            "series": [
                {"name": "Total",         "data": []},
                {"name": "Showdown (SD)", "data": []},
                {"name": "Non-SD (NSD)",  "data": []}
            ]
        }

    # has_sd_data : au moins un jour où went_to_showdown a été renseigné
    has_sd_data = any(row[1] for row in rows)

    pts_total, pts_sd, pts_nsd = [], [], []

    for row in rows:
        date_played, has_sd, cum_hands, cum_total, cum_sd, cum_nsd = row
        try:
            ts = int(date_played.timestamp() * 1000)
        except (AttributeError, TypeError, OSError):
            ts = 0
        pts_total.append({"x": ts, "y": round(cum_total, 2)})
        if has_sd_data:
            pts_sd.append({"x": ts, "y": round(cum_sd, 2)})
            pts_nsd.append({"x": ts, "y": round(cum_nsd, 2)})

    last = rows[-1]
    _, _, cum_hands, cum_total, cum_sd, cum_nsd = last
    net_won  = round(cum_total, 2)
    net_sd   = round(cum_sd,   2) if has_sd_data else 0
    net_nsd  = round(cum_nsd,  2) if has_sd_data else 0

    return {
        "total_hands": int(cum_hands),
        "net_won":  net_won,
        "net_sd":   net_sd,
        "net_nsd":  net_nsd,
        "series": [
            {"name": "Total",         "data": pts_total},
            {"name": "Showdown (SD)", "data": pts_sd},
            {"name": "Non-SD (NSD)",  "data": pts_nsd}
        ]
    }

@app.get("/api/v1/history/hand/{hand_id}")
def get_hand_detail(hand_id: str, request: Request, db: Session = Depends(get_db)):
    """Ghost Replayer: Returns full hand detail for visual replay."""
    user = get_current_user_secure(request, db)

    hand = db.query(models.Hand).filter(models.Hand.id == hand_id).first()
    if not hand:
        raise HTTPException(404, "Hand not found")

    # Ownership check (non-admin must own the hand)
    if not user.get("is_admin", False):
        if hand.owner_id != user.get("user_id"):
            raise HTTPException(403, "Access denied")

    # Re-parse raw_history for board + hero cards
    raw_hh = ""
    if hand.raw_history:
        try:
            raw_data = ast.literal_eval(hand.raw_history)
            raw_hh = raw_data.get("hh", "") if isinstance(raw_data, dict) else ""
        except Exception:
            raw_hh = ""
    parsed = UnibetParser(raw_hh).parse() if raw_hh else {}

    players = db.query(models.Player).filter(models.Player.hand_id == hand_id).all()
    actions = db.query(models.Action).filter(models.Action.hand_id == hand_id).order_by(models.Action.id).all()

    # Villain stats for non-hero players (HUD mini-stats)
    villain_names = [p.name for p in players if not p.is_hero]
    villain_stats = {}
    if villain_names:
        villains = db.query(models.Villain).filter(models.Villain.name.in_(villain_names)).all()
        for v in villains:
            use_3m = (v.hands_3m or 0) > (v.hands_hu or 0)
            hands = v.hands_3m if use_3m else v.hands_hu
            vpip_raw = v.vpip_3m if use_3m else v.vpip_hu
            pfr_raw = v.pfr_3m if use_3m else v.pfr_hu
            if hands and hands > 0:
                vpip_pct = round((vpip_raw / hands) * 100, 0) if vpip_raw else 0
                pfr_pct = round((pfr_raw / hands) * 100, 0) if pfr_raw else 0
            else:
                vpip_pct, pfr_pct = 0, 0
            if vpip_pct > 50:
                tag, color = "WHALE", "#10b981"
            elif vpip_pct < 20:
                tag, color = "NIT", "#f59e0b"
            elif pfr_pct > 20:
                tag, color = "REG", "#ef4444"
            else:
                tag, color = "FISH", "#06b6d4"
            villain_stats[v.name] = {
                "vpip": int(vpip_pct), "pfr": int(pfr_pct),
                "hands": hands or 0, "tag": tag, "color": color
            }

    return {
        "id": hand.id,
        "date": hand.date_played,
        "game_type": hand.game_type,
        "bb_value": hand.bb_value,
        "button_seat": hand.button_seat,
        "players": [
            {"name": p.name, "seat": p.seat, "stack": p.stack,
             "position": p.position, "is_hero": p.is_hero, "winnings": p.winnings}
            for p in players
        ],
        "actions": [
            {"player": a.player_name, "street": a.street,
             "move": a.move, "amount": a.amount}
            for a in actions
        ],
        "board": parsed.get("board", {"flop": [], "turn": None, "river": None}),
        "hero_cards": parsed.get("hero_cards"),
        "showdown_hands": hand.showdown_hands or {},
        "went_to_showdown": hand.went_to_showdown,
        "villain_stats": villain_stats,
    }

@app.get("/api/v1/history/hands")
def get_hand_history(request: Request, skip: int = 0, limit: int = 50, db: Session = Depends(get_db)):
    # AUTHENTIFICATION REQUISE
    user = get_current_user_secure(request, db)

    # 🔥 COUNTER-CACHE : Utiliser le compteur au lieu de COUNT(*)
    if user.get("is_admin", False):
        # Admin voit toutes les mains : fallback sur COUNT (rare)
        count_query = db.query(func.count(models.Hand.id))
        total = count_query.scalar()
    else:
        # User normal : utiliser le counter-cache (ultra-rapide)
        user_id = user.get("user_id")
        user_obj = db.query(models.User).filter(models.User.id == user_id).first()
        total = user_obj.total_hands_count if user_obj else 0

    # SELECT uniquement les colonnes nécessaires (évite de charger raw_history)
    query = db.query(
            models.Hand.id,
            models.Hand.date_played,
            models.Hand.game_type,
            models.Hand.buy_in,
            models.Hand.profit,
            models.Hand.is_heads_up
        )
    query = _apply_owner_filter(query, user)
    hands = query\
        .order_by(desc(models.Hand.date_played))\
        .offset(skip)\
        .limit(limit)\
        .all()

    # Batch-fetch hero actions + winnings for all hands in two single queries (anti N+1)
    hand_ids = [h.id for h in hands]
    actions_by_hand: dict = {}
    winnings_by_hand: dict = {}
    if hand_ids:
        hero_rows = db.execute(text("""
            SELECT a.hand_id, a.street, a.move
            FROM actions a
            INNER JOIN players p ON p.hand_id = a.hand_id AND p.name = a.player_name
            WHERE p.is_hero = TRUE AND a.hand_id = ANY(:hids)
            ORDER BY a.hand_id, a.id
        """), {"hids": hand_ids}).fetchall()
        for row in hero_rows:
            # Normaliser street en UPPERCASE pour le frontend (parser stocke "Preflop"/"Flop")
            actions_by_hand.setdefault(row[0], []).append({"street": row[1].upper(), "move": row[2]})

        winnings_rows = db.execute(text("""
            SELECT hand_id, winnings
            FROM players
            WHERE is_hero = TRUE AND hand_id = ANY(:hids)
        """), {"hids": hand_ids}).fetchall()
        for row in winnings_rows:
            winnings_by_hand[row[0]] = row[1]

    res = []
    for h in hands:
        s_buyin = h.buy_in if h.buy_in is not None else 0.0
        s_profit = h.profit if h.profit is not None else 0.0
        # Utiliser les chip winnings du héros si disponibles (HEXAPRO + Cash via parser)
        # Fallback sur Hand.profit pour les mains Cash importées via getHands
        hero_chips = winnings_by_hand.get(h.id)
        display_amount = hero_chips if hero_chips is not None else s_profit
        status = "NEUTRAL"
        if display_amount > 0: status = "WIN"
        elif display_amount < 0: status = "LOSE"

        res.append({
            "id": h.id, "date": h.date_played, "game_type": h.game_type,
            "buy_in": round(s_buyin, 2), "profit": round(display_amount, 2),
            "status": status, "is_hu": h.is_heads_up,
            "actions": actions_by_hand.get(h.id, [])
        })
    return {"total": total, "page_size": limit, "skip": skip, "hands": res}

@app.get("/api/v1/history/last-hand")
def get_last_hand_date(request: Request, db: Session = Depends(get_db)):
    """Retourne UNIQUEMENT la date de la dernière main. Ultra-léger (< 100ms)."""
    user = get_current_user_secure(request, db)

    query = db.query(models.Hand.date_played)
    query = _apply_owner_filter(query, user)
    row = query\
        .order_by(models.Hand.date_played.desc())\
        .first()

    if not row or not row[0]:
        return {"last_hand_date": None, "total_hands": 0}

    # 🔥 COUNTER-CACHE : Utiliser le compteur au lieu de COUNT(*)
    if user.get("is_admin", False):
        # Admin voit toutes les mains : fallback sur COUNT (rare)
        count_query = db.query(func.count(models.Hand.id))
        count_query = _apply_owner_filter(count_query, user)
        total = count_query.scalar()
    else:
        # User normal : utiliser le counter-cache (ultra-rapide)
        user_id = user.get("user_id")
        user_obj = db.query(models.User).filter(models.User.id == user_id).first()
        total = user_obj.total_hands_count if user_obj else 0

    return {"last_hand_date": row[0].isoformat(), "total_hands": total}

@app.post("/api/v1/history/mark-empty-day")
def mark_empty_day(request: Request, day: str, db: Session = Depends(get_db)):
    """
    Marque un jour comme "Confirmé vide sur Unibet".
    Permet d'éviter de rescanner en boucle les jours qui n'ont vraiment aucune main sur Unibet.
    """
    user = get_current_user_secure(request, db)
    user_id = user.get("user_id")

    # Parser la date
    try:
        day_date = datetime.strptime(day, "%Y-%m-%d")
    except ValueError:
        raise HTTPException(status_code=400, detail="Format de date invalide (attendu: YYYY-MM-DD)")

    # Vérifier si déjà marqué
    existing = db.query(models.VerifiedEmptyDay)\
        .filter(models.VerifiedEmptyDay.user_id == user_id)\
        .filter(models.VerifiedEmptyDay.day == day_date)\
        .first()

    if not existing:
        # Créer l'entrée
        empty_day = models.VerifiedEmptyDay(user_id=user_id, day=day_date)
        db.add(empty_day)
        db.commit()
        logger.info(f"[EMPTY-DAY] Jour {day} marqué comme vide pour user {user_id[:8]}")

    # 🔥 TIMEZONE FIX : Utiliser UTC partout
    return {"status": "ok", "day": day, "marked_at": datetime.utcnow().isoformat()}

@app.get("/api/v1/history/missing-days")
def get_missing_days(request: Request, db: Session = Depends(get_db)):
    """
    🚀 ENDPOINT ULTRA-RAPIDE V2 - Client-Side Computing

    CHANGEMENT D'ARCHITECTURE :
    - Backend : Renvoie les jours EXISTANTS (léger)
    - Extension : Calcule les jours MANQUANTS (instant)

    RETOUR :
    {
        "existing_days": ["2024-01-15", "2024-01-16", ...],
        "verified_empty_days": ["2024-01-10", ...],
        "metadata": {
            "server_utc_now": "2024-02-15T19:30:00Z",
            "cutoff_date": "2023-11-15"
        }
    }

    COMPATIBILITÉ :
    - Extension V83+ : Utilise existing_days pour calcul client
    - Extension V82- : Reçoit existing_days mais attend missing_days → ERREUR SOFT

    OPTIMISATION :
    - 1 seule requête SQL (DISTINCT date_played)
    - Pas de GROUP BY COUNT (économie de 22.9s)
    - Temps de réponse : < 200ms garanti
    """
    user = get_current_user_secure(request, db)
    user_id = user.get("user_id")
    is_admin = user.get("is_admin", False)

    logger.info(f"[MISSING-DAYS V2] user_id={user_id[:8] if user_id else 'N/A'}")

    # TIMEZONE UTC
    cutoff = datetime.utcnow() - timedelta(days=90)
    today_utc = datetime.utcnow()

    # ÉTAPE 1 : Jours avec mains (via table cache imported_days — instantané)
    cutoff_date = cutoff.date()
    if is_admin:
        existing_days_rows = db.query(models.ImportedDay.day)\
            .filter(models.ImportedDay.day >= cutoff_date)\
            .distinct()\
            .all()
    else:
        existing_days_rows = db.query(models.ImportedDay.day)\
            .filter(models.ImportedDay.owner_id == user_id)\
            .filter(models.ImportedDay.day >= cutoff_date)\
            .all()

    existing_days = sorted([row[0].isoformat() for row in existing_days_rows if row[0] is not None])

    # ÉTAPE 2 : Jours vérifiés vides (blacklist backend)
    verified_empty_days = []
    if user_id and not is_admin:
        verified_rows = db.query(models.VerifiedEmptyDay.day)\
            .filter(models.VerifiedEmptyDay.user_id == user_id)\
            .all()
        verified_empty_days = sorted([row[0].date().isoformat() for row in verified_rows if row[0] is not None])

    logger.info(f"[MISSING-DAYS V2] {len(existing_days)} jours existants, {len(verified_empty_days)} vérifiés vides")

    # RETOUR JSON OPTIMISÉ
    return {
        "existing_days": existing_days,
        "verified_empty_days": verified_empty_days,
        "metadata": {
            "total_existing_days": len(existing_days),
            "total_verified_empty": len(verified_empty_days),
            "cutoff_date": cutoff.date().isoformat(),
            "server_utc_now": today_utc.isoformat()
        }
    }

@app.get("/api/v1/maintenance/empty-hands-stats")
def get_empty_hands_stats(request: Request, db: Session = Depends(get_db)):
    """
    DIAGNOSTIC : Affiche les statistiques des mains vides (is_empty=True).

    On ne supprime PLUS les mains vides, on les garde pour diagnostic.
    Cette route permet de voir combien de mains vides existent.
    """
    user = get_current_user_secure(request, db)
    user_id = user.get("user_id")
    is_admin = user.get("is_admin", False)

    logger.info(f"[DIAGNOSTIC] Stats mains vides pour user {user_id[:8] if user_id else 'N/A'}")

    # Compter les mains vides
    empty_query = db.query(models.Hand).filter(models.Hand.is_empty == True)
    empty_query = _apply_owner_filter(empty_query, user)
    total_empty = empty_query.count()

    # Compter les mains complètes
    complete_query = db.query(models.Hand).filter(models.Hand.is_empty == False)
    complete_query = _apply_owner_filter(complete_query, user)
    total_complete = complete_query.count()

    # Total
    total_hands = total_empty + total_complete

    logger.info(f"[DIAGNOSTIC] {total_empty} mains vides / {total_hands} total")

    return {
        "status": "success",
        "total_hands": total_hands,
        "complete_hands": total_complete,
        "empty_hands": total_empty,
        "empty_percentage": round(total_empty / total_hands * 100, 2) if total_hands > 0 else 0,
        "message": f"{total_empty} main(s) vide(s) détectée(s) (conservées pour diagnostic)"
    }

@app.get("/api/v1/history/coverage")
def get_history_coverage(request: Request, db: Session = Depends(get_db)):
    """Retourne les dates (90 derniers jours) avec le nombre de mains par jour (admin voit tout, user voit ses mains)."""
    user = get_current_user_secure(request, db)

    # 🔥 TIMEZONE FIX : Utiliser UTC
    cutoff = datetime.utcnow() - timedelta(days=90)
    day_col = cast(models.Hand.date_played, Date).label('day')
    query = db.query(day_col, func.count(models.Hand.id).label('count'))\
        .filter(models.Hand.date_played >= cutoff)\
        .group_by(day_col)
    query = _apply_owner_filter(query, user)
    results = query.all()
    coverage = {}
    for row in results:
        if row[0] is not None:
            coverage[row[0].isoformat()] = row[1]
    dates = sorted(coverage.keys())
    return {"dates": dates, "counts": coverage, "total_days": len(dates)}

# --- ROUTES GHOST SEARCH & VILLAIN (COMPLÈTES) ---

# Dans main.py, remplace cette fonction

@app.get("/api/v1/villains/search")
def search_villains(request: Request, q: str = "", min_hands: int = 0, skip: int = 0, limit: int = 50, db: Session = Depends(get_db)):
    # AUTHENTIFICATION REQUISE (villains partagés, mais accès protégé)
    get_current_user_secure(request, db)

    # 🔥 LOG ENTRÉE DE REQUÊTE
    logger.info(f"[SEARCH] Recherche villain : q='{q}', min_hands={min_hands}, skip={skip}, limit={limit}")

    try:
        # --- CONSTRUCTION DE LA REQUÊTE DE BASE ---
        base_query = db.query(models.Villain)\
            .filter(models.Villain.total_hands >= min_hands)

        # --- LOGIQUE DE TRI INTELLIGENTE ---
        if q:
            # Recherche par nom avec priorité
            from sqlalchemy import case
            priority = case(
                (models.Villain.name.ilike(f"{q}%"), 1), # Commence par 'q' -> Priorité 1
                else_=2                                   # Contient 'q' -> Priorité 2
            )
            base_query = base_query\
                .filter(models.Villain.name.ilike(f"%{q}%"))\
                .order_by(priority, models.Villain.total_hands.desc())
        else:
            # Exploration "aveugle" : tri alphabétique
            base_query = base_query.order_by(models.Villain.name.asc())

        # --- COMPTER LE TOTAL (avant pagination) ---
        total = base_query.count()

        # --- APPLIQUER LA PAGINATION ---
        results = base_query\
            .offset(skip)\
            .limit(limit)\
            .all()

        logger.info(f"[SEARCH] Query '{q}' -> {len(results)}/{total} résultats (skip={skip}, limit={limit})")

        # 🔥 LOG DÉTAILLÉ si aucun résultat
        if total == 0:
            total_villains = db.query(models.Villain).count()
            logger.warning(f"[SEARCH] ⚠️ AUCUN RÉSULTAT pour '{q}' avec min_hands={min_hands}")
            logger.warning(f"[SEARCH] Base totale: {total_villains} villains")

        # --- RETOUR AVEC MÉTADONNÉES DE PAGINATION ---
        return {
            "results": results,
            "total": total,
            "skip": skip,
            "limit": limit,
            "has_more": skip + len(results) < total
        }

    except Exception as e:
        logger.error(f"[SEARCH ERROR] Requête '{q}' échouée: {e}", exc_info=True)
        # Retourner structure vide
        return {
            "results": [],
            "total": 0,
            "skip": 0,
            "limit": limit,
            "has_more": False
        }  
@app.get("/api/v1/villains/list")
def get_all_villains(request: Request, db: Session = Depends(get_db)):
    # AUTHENTIFICATION REQUISE
    get_current_user_secure(request, db)
    villains = db.query(models.Villain.name).order_by(models.Villain.name.asc()).limit(1000).all()
    return [v[0] for v in villains]

# ROUTE POUR SAUVEGARDER LA NOTE
@app.post("/api/v1/villains/{name}/note")
def save_villain_note(request: Request, name: str, data: NoteRequest, db: Session = Depends(get_db)):
    # AUTHENTIFICATION REQUISE
    get_current_user_secure(request, db)
    villain = db.query(models.Villain).filter(models.Villain.name == name).first()
    if not villain:
        raise HTTPException(status_code=404, detail="Joueur introuvable")

    villain.note = data.note
    db.commit()
    return {"status": "success", "note": villain.note}

@app.get("/api/v1/villains/profile/{name}")
def get_villain_profile(request: Request, name: str, bucket: Optional[str] = None, db: Session = Depends(get_db)):
    # AUTHENTIFICATION REQUISE
    get_current_user_secure(request, db)
    villain = db.query(models.Villain).filter(models.Villain.name == name).first()
    if not villain: return {"error": "Joueur introuvable"}

    # 🔥 V18: Enrichissement des stats avec occurrences (X / Y)
    def calc(val, total):
        val = val or 0
        total = total or 0
        if total <= 0:
            return None
        pct = round((val / total) * 100, 0)
        return {"pct": int(pct), "raw": f"{int(val)} / {int(total)}"}

    def calc_af(agg, opp):
        agg = agg or 0
        opp = opp or 0
        if opp <= 0:
            return None
        ratio = round(agg / opp, 2)
        return {"pct": ratio, "raw": f"{int(agg)} / {int(opp)}"}

    # Phase 2: Réponse segmentée par bucket si paramètre fourni
    from stats_service import BUCKETS as BUCKET_KEYS
    if bucket and bucket in BUCKET_KEYS:
        hu_b  = (villain.stats_hu   or {}).get(bucket, {})
        m3_b  = (villain.stats_3max or {}).get(bucket, {})

        def bc(key, total_key="hands"):
            """Calcule pct pour une clé dans le bucket."""
            return calc(hu_b.get(key, 0), hu_b.get(total_key, 0))

        def bc3(key, total_key="hands"):
            return calc(m3_b.get(key, 0), m3_b.get(total_key, 0))

        # Stats agrégées HU+3M pour la vue GLOBAL en mode bucket
        _hu_h = hu_b.get("hands", 0)
        _m3_h = m3_b.get("hands", 0)
        _glob_h = _hu_h + _m3_h

        def bc_glob(key):
            return calc(hu_b.get(key, 0) + m3_b.get(key, 0), _glob_h)

        # Phase 3 — Fusion des matrices bucket HU + 3-Max
        _hu_hm = hu_b.get("hand_matrix", {})
        _m3_hm = m3_b.get("hand_matrix", {})
        _bkt_matrix = dict(_hu_hm)
        for _k, _v in _m3_hm.items():
            _bkt_matrix[_k] = _bkt_matrix.get(_k, 0) + _v

        return {
            "name": villain.name,
            "hands": _glob_h,
            "bucket": bucket,
            "bucket_available": bool(hu_b or m3_b),
            # Stats racine pour le contexte GLOBAL (HU + 3M combinés)
            "vpip":         bc_glob("vpip"),
            "pfr":          bc_glob("pfr"),
            "three_bet":    calc(
                                hu_b.get("three_bet", 0) + m3_b.get("three_bet", 0),
                                (hu_b.get("three_bet_opp", 0) or 0) + (m3_b.get("three_bet_opp", 0) or 0)
                            ),
            "af":           calc_af(
                                hu_b.get("postflop_agg", 0) + m3_b.get("postflop_agg", 0),
                                (hu_b.get("postflop_opp", 0) or 0) + (m3_b.get("postflop_opp", 0) or 0)
                            ),
            "cbet":         calc(
                                hu_b.get("cbet_flop", 0) + m3_b.get("cbet_flop", 0),
                                (hu_b.get("cbet_flop_opp", 0) or 0) + (m3_b.get("cbet_flop_opp", 0) or 0)
                            ),
            "fold_to_cbet": calc(
                                hu_b.get("fold_to_cbet", 0) + m3_b.get("fold_to_cbet", 0),
                                (hu_b.get("fold_to_cbet_opp", 0) or 0) + (m3_b.get("fold_to_cbet_opp", 0) or 0)
                            ),
            # Phase 5: Stats avancées (GLOBAL = HU + 3M combinés)
            "open_shove": calc(
                                hu_b.get("open_shove", 0) + m3_b.get("open_shove", 0),
                                (hu_b.get("open_shove_opp", 0) or 0) + (m3_b.get("open_shove_opp", 0) or 0)
                            ),
            "iso_shove":  calc(
                                hu_b.get("iso_shove", 0) + m3_b.get("iso_shove", 0),
                                (hu_b.get("iso_shove_opp", 0) or 0) + (m3_b.get("iso_shove_opp", 0) or 0)
                            ),
            "open_raise": calc(
                                hu_b.get("open_raise", 0) + m3_b.get("open_raise", 0),
                                (hu_b.get("open_raise_opp", 0) or 0) + (m3_b.get("open_raise_opp", 0) or 0)
                            ),
            "iso_raise":  calc(
                                hu_b.get("iso_raise", 0) + m3_b.get("iso_raise", 0),
                                (hu_b.get("iso_raise_opp", 0) or 0) + (m3_b.get("iso_raise_opp", 0) or 0)
                            ),
            "limp_fold":  calc(
                                hu_b.get("limp_fold", 0) + m3_b.get("limp_fold", 0),
                                (hu_b.get("limp_facing_raise_opp", 0) or 0) + (m3_b.get("limp_facing_raise_opp", 0) or 0)
                            ),
            "limp_call":  calc(
                                hu_b.get("limp_call", 0) + m3_b.get("limp_call", 0),
                                (hu_b.get("limp_facing_raise_opp", 0) or 0) + (m3_b.get("limp_facing_raise_opp", 0) or 0)
                            ),
            "limp_reraise": calc(
                                hu_b.get("limp_reraise", 0) + m3_b.get("limp_reraise", 0),
                                (hu_b.get("limp_facing_raise_opp", 0) or 0) + (m3_b.get("limp_facing_raise_opp", 0) or 0)
                            ),
            "limp_reshove": calc(
                                hu_b.get("limp_reshove", 0) + m3_b.get("limp_reshove", 0),
                                (hu_b.get("limp_facing_raise_opp", 0) or 0) + (m3_b.get("limp_facing_raise_opp", 0) or 0)
                            ),
            "iso_then_fold_to_3bet": calc(
                                hu_b.get("iso_then_fold_to_3bet", 0) + m3_b.get("iso_then_fold_to_3bet", 0),
                                (hu_b.get("iso_then_fold_to_3bet_opp", 0) or 0) + (m3_b.get("iso_then_fold_to_3bet_opp", 0) or 0)
                            ),
            "cbet_raise_flop": calc(
                                hu_b.get("cbet_raise_flop_made", 0) + m3_b.get("cbet_raise_flop_made", 0),
                                (hu_b.get("cbet_raise_flop_opp", 0) or 0) + (m3_b.get("cbet_raise_flop_opp", 0) or 0)
                            ) if hu_b.get("cbet_raise_flop_opp", 0) + m3_b.get("cbet_raise_flop_opp", 0) > 0 else None,
            "cbet_limp_flop": calc(
                                hu_b.get("cbet_limp_flop_made", 0) + m3_b.get("cbet_limp_flop_made", 0),
                                (hu_b.get("cbet_limp_flop_opp", 0) or 0) + (m3_b.get("cbet_limp_flop_opp", 0) or 0)
                            ) if hu_b.get("cbet_limp_flop_opp", 0) + m3_b.get("cbet_limp_flop_opp", 0) > 0 else None,
            "xr_flop":  calc(
                                hu_b.get("xr_flop", 0) + m3_b.get("xr_flop", 0),
                                (hu_b.get("xr_flop_opp", 0) or 0) + (m3_b.get("xr_flop_opp", 0) or 0)
                            ),
            "xr_turn":  calc(
                                hu_b.get("xr_turn", 0) + m3_b.get("xr_turn", 0),
                                (hu_b.get("xr_turn_opp", 0) or 0) + (m3_b.get("xr_turn_opp", 0) or 0)
                            ),
            "xr_river": calc(
                                hu_b.get("xr_river", 0) + m3_b.get("xr_river", 0),
                                (hu_b.get("xr_river_opp", 0) or 0) + (m3_b.get("xr_river_opp", 0) or 0)
                            ),
            "fold_vs_xr_flop":  calc(
                                hu_b.get("fold_vs_xr_flop", 0) + m3_b.get("fold_vs_xr_flop", 0),
                                (hu_b.get("fold_vs_xr_flop_opp", 0) or 0) + (m3_b.get("fold_vs_xr_flop_opp", 0) or 0)
                            ),
            "fold_vs_xr_turn":  calc(
                                hu_b.get("fold_vs_xr_turn", 0) + m3_b.get("fold_vs_xr_turn", 0),
                                (hu_b.get("fold_vs_xr_turn_opp", 0) or 0) + (m3_b.get("fold_vs_xr_turn_opp", 0) or 0)
                            ),
            "fold_vs_xr_river": calc(
                                hu_b.get("fold_vs_xr_river", 0) + m3_b.get("fold_vs_xr_river", 0),
                                (hu_b.get("fold_vs_xr_river_opp", 0) or 0) + (m3_b.get("fold_vs_xr_river_opp", 0) or 0)
                            ),
            "stats_hu": {
                "hands": hu_b.get("hands", 0),
                "vpip":         bc("vpip"),
                "pfr":          bc("pfr"),
                "three_bet":    calc(hu_b.get("three_bet", 0), hu_b.get("three_bet_opp", 0)),
                "limp":         bc("limp"),
                "cbet":         calc(hu_b.get("cbet_flop", 0), hu_b.get("cbet_flop_opp", 0)),
                "fold_to_cbet": calc(hu_b.get("fold_to_cbet", 0), hu_b.get("fold_to_cbet_opp", 0)),
                "af":           calc_af(hu_b.get("postflop_agg", 0), hu_b.get("postflop_opp", 0)),
                # Phase 5
                "open_shove":       bc("open_shove", "open_shove_opp"),
                "iso_shove":        bc("iso_shove",  "iso_shove_opp"),
                "open_raise":       bc("open_raise", "open_raise_opp"),
                "iso_raise":        bc("iso_raise",  "iso_raise_opp"),
                "xr_flop":          bc("xr_flop",  "xr_flop_opp"),
                "xr_turn":          bc("xr_turn",  "xr_turn_opp"),
                "xr_river":         bc("xr_river", "xr_river_opp"),
                "fold_vs_xr_flop":  bc("fold_vs_xr_flop",  "fold_vs_xr_flop_opp"),
                "fold_vs_xr_turn":  bc("fold_vs_xr_turn",  "fold_vs_xr_turn_opp"),
                "fold_vs_xr_river": bc("fold_vs_xr_river", "fold_vs_xr_river_opp"),
                # Phase 6
                "limp_fold":    calc(hu_b.get("limp_fold", 0), hu_b.get("limp_facing_raise_opp", 0)),
                "limp_call":    calc(hu_b.get("limp_call", 0), hu_b.get("limp_facing_raise_opp", 0)),
                "limp_reraise": calc(hu_b.get("limp_reraise", 0), hu_b.get("limp_facing_raise_opp", 0)),
                "limp_reshove": calc(hu_b.get("limp_reshove", 0), hu_b.get("limp_facing_raise_opp", 0)),
                "iso_then_fold_to_3bet": bc("iso_then_fold_to_3bet", "iso_then_fold_to_3bet_opp"),
                "fold_vs_shove_bb_hu": calc(hu_b.get("fold_vs_shove_bb_hu", 0), hu_b.get("faced_shove", 0)),
                "fold_vs_open_bb_hu":  calc(hu_b.get("fold_vs_open_bb_hu", 0), hu_b.get("faced_open_raise", 0)),
                # XR contextuel
                "xr_flop_limp":  bc("xr_flop_limp",  "xr_flop_limp_opp"),
                "xr_flop_raise": bc("xr_flop_raise", "xr_flop_raise_opp"),
                "xr_turn_limp":  bc("xr_turn_limp",  "xr_turn_limp_opp"),
                "xr_turn_raise": bc("xr_turn_raise", "xr_turn_raise_opp"),
            },
            "stats_3m": {
                "hands": m3_b.get("hands", 0),
                "vpip":         bc3("vpip"),
                "pfr":          bc3("pfr"),
                "three_bet":    calc(m3_b.get("three_bet", 0), m3_b.get("three_bet_opp", 0)),
                "limp":         bc3("limp"),
                "cbet":         calc(m3_b.get("cbet_flop", 0), m3_b.get("cbet_flop_opp", 0)),
                "fold_to_cbet": calc(m3_b.get("fold_to_cbet", 0), m3_b.get("fold_to_cbet_opp", 0)),
                "af":           calc_af(m3_b.get("postflop_agg", 0), m3_b.get("postflop_opp", 0)),
                # Phase 5
                "open_shove":       bc3("open_shove", "open_shove_opp"),
                "iso_shove":        bc3("iso_shove",  "iso_shove_opp"),
                "open_raise":       bc3("open_raise", "open_raise_opp"),
                "iso_raise":        bc3("iso_raise",  "iso_raise_opp"),
                "xr_flop":          bc3("xr_flop",  "xr_flop_opp"),
                "xr_turn":          bc3("xr_turn",  "xr_turn_opp"),
                "xr_river":         bc3("xr_river", "xr_river_opp"),
                "fold_vs_xr_flop":  bc3("fold_vs_xr_flop",  "fold_vs_xr_flop_opp"),
                "fold_vs_xr_turn":  bc3("fold_vs_xr_turn",  "fold_vs_xr_turn_opp"),
                "fold_vs_xr_river": bc3("fold_vs_xr_river", "fold_vs_xr_river_opp"),
                # Phase 6
                "limp_fold":    calc(m3_b.get("limp_fold", 0), m3_b.get("limp_facing_raise_opp", 0)),
                "limp_call":    calc(m3_b.get("limp_call", 0), m3_b.get("limp_facing_raise_opp", 0)),
                "limp_reraise": calc(m3_b.get("limp_reraise", 0), m3_b.get("limp_facing_raise_opp", 0)),
                "limp_reshove": calc(m3_b.get("limp_reshove", 0), m3_b.get("limp_facing_raise_opp", 0)),
                "iso_then_fold_to_3bet": bc3("iso_then_fold_to_3bet", "iso_then_fold_to_3bet_opp"),
                "xr_flop_limp":  bc3("xr_flop_limp",  "xr_flop_limp_opp"),
                "xr_flop_raise": bc3("xr_flop_raise", "xr_flop_raise_opp"),
                "xr_turn_limp":  bc3("xr_turn_limp",  "xr_turn_limp_opp"),
                "xr_turn_raise": bc3("xr_turn_raise", "xr_turn_raise_opp"),
            },
            # Distribution des mains par bucket pour diagnostique
            "bucket_distribution": {
                "hu":   {b: (villain.stats_hu   or {}).get(b, {}).get("hands", 0) for b in BUCKET_KEYS},
                "3max": {b: (villain.stats_3max or {}).get(b, {}).get("hands", 0) for b in BUCKET_KEYS},
            },
            # Phase 3: Spectral Matrix du bucket (fusion HU + 3-Max)
            "hand_matrix": _bkt_matrix,
        }

    # --- Profil complet (comportement existant inchangé) ---
    # V12: Renvoyer les 3 versions des stats (Global, HU, 3-Max)
    stats = {
        "name": villain.name,
        "hands": villain.total_hands,
        "note": villain.note,

        # === STATS GLOBALES (VUE PAR DÉFAUT) ===
        "vpip": calc((villain.vpip_hu or 0) + (villain.vpip_3m or 0), villain.total_hands),
        "pfr": calc((villain.pfr_hu or 0) + (villain.pfr_3m or 0), villain.total_hands),
        "three_bet": calc(
            (villain.three_bet_hu or 0) + (villain.three_bet_3m or 0),
            (villain.three_bet_opp_hu or 0) + (villain.three_bet_opp_3m or 0)
        ),
        "af": calc_af(villain.postflop_agg or 0, villain.postflop_opp or 0),
        "cbet": calc(villain.cbet_flop_made, villain.cbet_flop_opp),
        "fold_to_cbet": calc(villain.fold_to_cbet_flop, villain.fold_to_cbet_flop_opp),

        # === STATS HEADS-UP ===
        "stats_hu": {
            "hands": villain.hands_hu or 0,
            "vpip": calc(villain.vpip_hu or 0, villain.hands_hu or 0),
            "pfr": calc(villain.pfr_hu or 0, villain.hands_hu or 0),
            "three_bet": calc(villain.three_bet_hu or 0, villain.three_bet_opp_hu or 0),
            "af": calc_af(villain.postflop_agg_hu or 0, villain.postflop_opp_hu or 0),
            "cbet": calc(villain.cbet_flop_made_hu or 0, villain.cbet_flop_opp_hu or 0),
            "fold_to_cbet": calc(villain.fold_to_cbet_flop_hu or 0, villain.fold_to_cbet_flop_opp_hu or 0),

            # V13: Stats HU par position
            "btn": {
                "hands": villain.hands_btn_hu or 0,
                "vpip": calc(villain.vpip_btn_hu or 0, villain.hands_btn_hu or 0),
                "pfr": calc(villain.pfr_btn_hu or 0, villain.hands_btn_hu or 0),
                "limp": calc(villain.limp_btn_hu or 0, villain.hands_btn_hu or 0),
                "af": calc_af(villain.postflop_agg_btn_hu or 0, villain.postflop_opp_btn_hu or 0),
                "cbet": calc(villain.cbet_btn_hu_made or 0, villain.cbet_btn_hu_opp or 0),
                "fold_to_cbet": calc(villain.fold_cb_btn_hu_made or 0, villain.fold_cb_btn_hu_opp or 0),
            },
            "bb": {
                "hands": villain.hands_bb_hu or 0,
                "vpip": calc(villain.vpip_bb_hu or 0, villain.hands_bb_hu or 0),
                "pfr": calc(villain.pfr_bb_hu or 0, villain.hands_bb_hu or 0),
                "three_bet": calc(villain.three_bet_bb_hu or 0, villain.three_bet_opp_bb_hu or 0),
                "fold_vs_steal": calc(
                    villain.fold_vs_steal_bb_hu or 0,
                    (villain.faced_shove_bb_hu or 0) + (villain.faced_open_raise_bb_hu or 0)
                ),
                "fold_vs_shove": calc(villain.fold_vs_shove_bb_hu or 0, villain.faced_shove_bb_hu or 0),
                "fold_vs_open": calc(villain.fold_vs_open_bb_hu or 0, villain.faced_open_raise_bb_hu or 0),
                "af": calc_af(villain.postflop_agg_bb_hu or 0, villain.postflop_opp_bb_hu or 0),
                "cbet": calc(villain.cbet_bb_hu_made or 0, villain.cbet_bb_hu_opp or 0),
            }
        },

        # === PHASE 6: LIMP FOLLOW-UP ===
        "limp_fold": calc(villain.limp_fold or 0, villain.limp_facing_raise_opp or 0),
        "limp_call": calc(villain.limp_call or 0, villain.limp_facing_raise_opp or 0),
        "limp_reraise": calc(villain.limp_reraise or 0, villain.limp_facing_raise_opp or 0),
        "limp_reshove": calc(villain.limp_reshove or 0, villain.limp_facing_raise_opp or 0),
        "iso_then_fold_to_3bet": calc(villain.iso_then_fold_to_3bet or 0, villain.iso_then_fold_to_3bet_opp or 0),

        # === STATS 3-MAX ===
        "stats_3m": {
            "hands": villain.hands_3m or 0,
            "vpip": calc(villain.vpip_3m or 0, villain.hands_3m or 0),
            "pfr": calc(villain.pfr_3m or 0, villain.hands_3m or 0),
            "three_bet": calc(villain.three_bet_3m or 0, villain.three_bet_opp_3m or 0),
            "af": calc_af(villain.postflop_agg_3m or 0, villain.postflop_opp_3m or 0),
            "cbet": calc(villain.cbet_flop_made_3m or 0, villain.cbet_flop_opp_3m or 0),
            "fold_to_cbet": calc(villain.fold_to_cbet_flop_3m or 0, villain.fold_to_cbet_flop_opp_3m or 0),
        },

        # Stats Avancées
        "cbet_raise_flop": calc(villain.cbet_raise_flop_made, villain.cbet_raise_flop_opp),
        "cbet_raise_turn": calc(villain.cbet_raise_turn_made, villain.cbet_raise_turn_opp),
        "cbet_limp_flop": calc(villain.cbet_limp_flop_made, villain.cbet_limp_flop_opp),
        "cbet_limp_turn": calc(villain.cbet_limp_turn_made, villain.cbet_limp_turn_opp),

        # --- STATS COMPLÈTES PAR POSITION (VPIP, PFR, AF, CB, FC) ---
        "pos_btn": {
            "vpip": calc(villain.vpip_btn or 0, villain.hands_btn or 0),
            "pfr": calc(villain.pfr_btn or 0, villain.hands_btn or 0),
            "limp": calc(villain.limp_btn or 0, villain.hands_btn or 0),  # V13: LIMP
            "af": calc_af(villain.postflop_agg_btn or 0, villain.postflop_opp_btn or 0),
            "cbet": calc(villain.cbet_btn_made, villain.cbet_btn_opp),
            "fold_cb": calc(villain.fold_cb_btn_made, villain.fold_cb_btn_opp)
        },
        "pos_sb": {
            "vpip": calc(villain.vpip_sb or 0, villain.hands_sb or 0),
            "pfr": calc(villain.pfr_sb or 0, villain.hands_sb or 0),
            "limp": calc(villain.limp_sb or 0, villain.hands_sb or 0),  # V13: LIMP
            "af": calc_af(villain.postflop_agg_sb or 0, villain.postflop_opp_sb or 0),
            "cbet": calc(villain.cbet_sb_made, villain.cbet_sb_opp),
            "fold_cb": calc(villain.fold_cb_sb_made, villain.fold_cb_sb_opp)
        },
        "pos_bb": {
            "vpip": calc(villain.vpip_bb or 0, villain.hands_bb or 0),
            "pfr": calc(villain.pfr_bb or 0, villain.hands_bb or 0),
            "limp": calc(villain.limp_bb or 0, villain.hands_bb or 0),  # V13: LIMP
            "af": calc_af(villain.postflop_agg_bb or 0, villain.postflop_opp_bb or 0),
            "cbet": calc(villain.cbet_bb_made, villain.cbet_bb_opp),
            "fold_cb": calc(villain.fold_cb_bb_made, villain.fold_cb_bb_opp)
        },

        "tag": "UNKNOWN", "color": "gray",
        # Phase 3: Spectral Matrix — range au showdown
        "hand_matrix": villain.hand_matrix or {},
    }

    # 🔥 V18: Correction du tagging avec les nouveaux objets {pct, raw}
    vpip_pct = stats["vpip"]["pct"] if stats["vpip"] else 0
    pfr_pct = stats["pfr"]["pct"] if stats["pfr"] else 0
    if vpip_pct > 50: stats.update({"tag": "WHALE 🐋", "color": "#10b981"})
    elif vpip_pct < 20: stats.update({"tag": "NIT 🪨", "color": "#f59e0b"})
    elif pfr_pct > 20: stats.update({"tag": "REG 🦈", "color": "#ef4444"})
    else: stats.update({"tag": "FISH 🐠", "color": "#06b6d4"})

    return stats

@app.get("/api/v1/villains/graph/{name}")
def get_villain_graph(request: Request, name: str, db: Session = Depends(get_db)):
    # AUTHENTIFICATION REQUISE
    get_current_user_secure(request, db)
    player_entries = db.query(models.Player)\
        .filter(models.Player.name.ilike(name))\
        .join(models.Hand)\
        .order_by(models.Hand.date_played.asc())\
        .limit(1000)\
        .all()

    data_points = []
    for p in player_entries:
        if p.stack and p.stack > 0: data_points.append(p.stack)

    return {"name": name, "data": data_points}

# --- SHOWDOWN EXPLORER ---

@app.get("/api/v1/villains/{name}/showdowns/{combo}")
def get_villain_showdown_hands(name: str, combo: str, request: Request, db: Session = Depends(get_db)):
    """Liste les mains réelles derrière une case de la Spectral Matrix."""
    from stats_service import cards_to_matrix_key

    user = get_current_user_secure(request, db)

    # Valider le format du combo
    if not re.match(r'^[AKQJT98765432]{2}[so]?$', combo):
        raise HTTPException(status_code=400, detail="Format combo invalide (ex: AKs, JTo, AA)")

    # Requête : toutes les mains avec showdown pour ce villain
    query = db.query(models.Hand).filter(
        models.Hand.showdown_hands.has_key(name),
        models.Hand.went_to_showdown == True,
    )
    query = _apply_owner_filter(query, user)
    hands = query.order_by(models.Hand.date_played.desc()).all()

    # Filtrage Python : garder uniquement les mains dont le combo correspond
    results = []
    for hand in hands:
        raw_cards = (hand.showdown_hands or {}).get(name, "")
        if len(raw_cards) < 4:
            continue
        c1, c2 = raw_cards[:2], raw_cards[2:4]
        if cards_to_matrix_key(c1, c2) == combo:
            results.append({
                "hand_id": hand.id,
                "date": hand.date_played.isoformat() if hand.date_played else None,
                "game_type": hand.game_type,
                "bb_value": hand.bb_value,
                "profit": hand.profit,
                "raw_cards": raw_cards,
            })
        if len(results) >= 200:
            break

    return {
        "villain": name,
        "combo": combo,
        "total": len(results),
        "hands": results,
    }

# --- AUTOMATISATION ---

def run_stats_calculation():
    logger.info("[AUTO] Demarrage FULL IN-MEMORY BATCH")
    from database import SessionLocal
    from sqlalchemy import text
    from stats_service import analyze_hand_to_dict
    import models
    from datetime import datetime
    from types import SimpleNamespace
    import time

    db = SessionLocal()
    try:
        # 1. Supprimer tous les villains
        db.query(models.Villain).delete()
        db.commit()
        start_time = time.time()

        # 2. TROIS REQUÊTES SQL TOTAL pour charger TOUTE la base en RAM
        logger.info("[AUTO] Chargement des mains...")
        hands_rows = db.execute(text("SELECT id, button_seat, date_played, bb_value, showdown_hands FROM hands")).fetchall()
        logger.info(f"[AUTO] {len(hands_rows)} mains chargees en {round(time.time()-start_time, 1)}s")

        logger.info("[AUTO] Chargement des joueurs...")
        players_rows = db.execute(text("SELECT hand_id, name, seat, stack FROM players")).fetchall()
        logger.info(f"[AUTO] {len(players_rows)} joueurs charges en {round(time.time()-start_time, 1)}s")

        logger.info("[AUTO] Chargement des actions...")
        actions_rows = db.execute(text("SELECT hand_id, player_name, street, move, amount FROM actions")).fetchall()
        logger.info(f"[AUTO] {len(actions_rows)} actions chargees en {round(time.time()-start_time, 1)}s")

        # 3. Indexer par hand_id en Python (instantané)
        players_by_hand = {}
        for hand_id, name, seat, stack in players_rows:
            players_by_hand.setdefault(hand_id, []).append(SimpleNamespace(name=name, seat=seat, stack=stack))
        del players_rows  # Libérer RAM

        actions_by_hand = {}
        for hand_id, player_name, street, move, amount in actions_rows:
            actions_by_hand.setdefault(hand_id, []).append(SimpleNamespace(player_name=player_name, street=street, move=move, amount=amount))
        del actions_rows  # Libérer RAM

        logger.info(f"[AUTO] Indexation terminee en {round(time.time()-start_time, 1)}s")

        # 4. TRAITEMENT 100% EN MÉMOIRE (0 requête DB)
        results = {}
        total = len(hands_rows)

        for i, (hand_id, button_seat, date_played, bb_value, showdown_hands) in enumerate(hands_rows):
            hand = SimpleNamespace(
                id=hand_id,
                button_seat=button_seat,
                date_played=date_played,
                bb_value=bb_value,
                showdown_hands=showdown_hands or {},
                players=players_by_hand.get(hand_id, []),
                actions=actions_by_hand.get(hand_id, [])
            )
            analyze_hand_to_dict(hand, results)

            if (i + 1) % 50000 == 0:
                elapsed = time.time() - start_time
                speed = (i + 1) / elapsed
                eta = (total - i - 1) / speed
                logger.info(f"[AUTO] {i+1}/{total} ({round((i+1)/total*100, 1)}%) - {round(speed)} mains/s - ETA {round(eta)}s")

        del hands_rows  # Libérer RAM
        del players_by_hand
        del actions_by_hand

        elapsed_calc = round(time.time() - start_time, 1)
        logger.info(f"[AUTO] Calcul termine: {total} mains, {len(results)} villains en {elapsed_calc}s")

        # 5. BULK INSERT - 1 seule transaction
        logger.info(f"[AUTO] Insertion de {len(results)} villains...")
        now = datetime.utcnow()

        villain_objects = []
        for name, stats in results.items():
            villain = models.Villain(name=name, last_seen=stats.get("last_seen") or now)
            for col, val in stats.items():
                if col == "last_seen": continue
                # Phase 2: mapper les dicts de buckets vers les colonnes JSONB
                if col == "stats_hu_buckets":
                    villain.stats_hu = val
                    continue
                if col == "stats_3m_buckets":
                    villain.stats_3max = val
                    continue
                if hasattr(villain, col):
                    setattr(villain, col, val)
            villain_objects.append(villain)

        db.bulk_save_objects(villain_objects)
        db.commit()

        elapsed_total = round(time.time() - start_time)
        logger.info(f"[AUTO] TERMINE: {total} mains, {len(results)} villains en {elapsed_total}s total")
        perform_audit(db)

    except Exception as e:
        logger.error(f"[AUTO] Erreur: {e}")
        db.rollback()
    finally:
        db.close()

@app.post("/api/v1/system/regenerate")
def trigger_regeneration(request: Request, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    # ADMIN SEULEMENT
    _require_admin(request, db)
    background_tasks.add_task(run_stats_calculation)
    return {"status": "started", "message": "Calcul des stats lancé en arrière-plan"}

@app.get("/api/v1/system/stats-queue")
def get_stats_queue_status(request: Request, db: Session = Depends(get_db)):
    """
    📊 DIAGNOSTIC : Affiche l'état de la queue de traitement des stats

    ADMIN ONLY : Permet de monitorer :
    - Nombre de tâches en attente (pending)
    - Nombre de tâches en cours (processing)
    - Nombre de tâches terminées (completed)
    - Nombre de tâches en erreur (failed)
    - Si le worker est en cours d'exécution
    """
    _require_admin(request, db)
    from stats_worker import get_queue_stats
    return get_queue_stats()

@app.post("/api/v1/system/trigger-stats-worker")
def trigger_stats_worker(request: Request, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    """
    🚀 ADMIN TOOL : Lance manuellement le worker de traitement des stats

    Utile pour :
    - Débloquer une queue qui ne se vide pas
    - Forcer le traitement après un batch manuel
    - Tests et debug
    """
    _require_admin(request, db)
    from stats_worker import process_stats_queue
    background_tasks.add_task(process_stats_queue)
    return {"status": "started", "message": "Worker de stats lancé en arrière-plan"}


# =============================================================================
# GHOST RADAR — Endpoints /api/v1/radar/
# =============================================================================

@app.post("/api/v1/radar/snapshot")
async def radar_ingest_snapshot(
    data: RadarSnapshotRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Reçoit un snapshot du leaderboard Unibet depuis l'extension Chrome.
    Stocke le snapshot et déclenche la machine d'état ONLINE/OFFLINE pour les joueurs cibles.
    """
    from radar_service import process_snapshot_for_targets

    user = _get_user_from_request(request)
    if not user:
        raise HTTPException(status_code=401, detail="Token manquant ou invalide")
    user_id = user["user_id"]

    # Parser le timestamp ISO 8601
    try:
        captured_at = datetime.fromisoformat(data.timestamp.replace("Z", "+00:00")).replace(tzinfo=None)
    except Exception:
        captured_at = datetime.utcnow()

    # Stocker le snapshot brut
    logger.info(f"[RADAR] SNAPSHOT REÇU : {len(data.players)} joueurs détectés, user={user_id}, ts={captured_at}")
    sample_initials = [p.get("initials") for p in data.players[:5]]
    logger.info(f"[RADAR] Échantillon initiales reçues : {sample_initials}")
    snapshot = models.LeaderboardSnapshot(
        user_id=user_id,
        captured_at=captured_at,
        players=data.players,
    )
    db.add(snapshot)
    db.commit()

    # Machine d'état : détecter transitions ONLINE/OFFLINE et alertes (async dispatcher)
    alerts_sent = await process_snapshot_for_targets(db, user_id, captured_at, data.players)
    logger.info(f"[RADAR] Résultat machine d'état : {alerts_sent} alertes envoyées pour user={user_id}")

    return {"status": "ok", "snapshot_id": snapshot.id, "alerts_sent": alerts_sent}


@app.get("/api/v1/radar/heatmap")
def radar_heatmap(
    initials: str,
    days: int = 30,
    request: Request = None,
    db: Session = Depends(get_db),
    user: dict = Depends(get_current_user_secure),
):
    """
    Retourne une heatmap 7×24 (jours × heures) de l'activité d'un joueur cible.
    """
    from radar_service import get_heatmap

    if days < 1 or days > 365:
        raise HTTPException(status_code=400, detail="days doit être entre 1 et 365")

    return get_heatmap(db, user["user_id"], initials, days)


@app.get("/api/v1/radar/activity")
def radar_activity(
    initials: str,
    hours: int = 24,
    request: Request = None,
    db: Session = Depends(get_db),
    user: dict = Depends(get_current_user_secure),
):
    """
    Retourne la progression des points d'un joueur sur les N dernières heures.
    Utile pour un line chart.
    """
    from radar_service import get_activity_series

    if hours < 1 or hours > 720:
        raise HTTPException(status_code=400, detail="hours doit être entre 1 et 720")

    return get_activity_series(db, user["user_id"], initials, hours)


@app.get("/api/v1/radar/targets")
def radar_list_targets(
    request: Request,
    db: Session = Depends(get_db),
    user: dict = Depends(get_current_user_secure),
):
    """Liste les joueurs cibles du user avec leur statut actuel."""
    user_id = user["user_id"]

    targets = db.query(models.RadarTargetPlayer).filter_by(user_id=user_id).all()

    # Enrichir avec le statut courant
    result = []
    for t in targets:
        state = db.query(models.RadarPlayerState).filter_by(
            user_id=user_id, initials=t.initials
        ).first()
        result.append({
            "id": t.id,
            "initials": t.initials,
            "label": t.label,
            "status": state.current_status if state else "UNKNOWN",
            "last_known_amount": state.last_known_amount if state else None,
            "last_activity_at": state.last_activity_at.isoformat() if state and state.last_activity_at else None,
        })

    return result


@app.post("/api/v1/radar/targets")
def radar_add_target(
    data: RadarTargetRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: dict = Depends(get_current_user_secure),
):
    """Ajoute un joueur à la watchlist (max 20 cibles par user)."""
    user_id = user["user_id"]

    # Validation format initiales (ex: "P.V.")
    import re
    if not re.match(r'^[A-Z]\.[A-Z]\.$', data.initials):
        raise HTTPException(status_code=400, detail="Format invalide. Attendu: 'P.V.' (deux majuscules séparées par des points)")

    # Limite de 20 cibles
    count = db.query(models.RadarTargetPlayer).filter_by(user_id=user_id).count()
    if count >= 20:
        raise HTTPException(status_code=400, detail="Maximum 20 joueurs cibles atteint")

    # Vérifier doublon
    existing = db.query(models.RadarTargetPlayer).filter_by(
        user_id=user_id, initials=data.initials
    ).first()
    if existing:
        raise HTTPException(status_code=409, detail=f"{data.initials} est déjà dans la watchlist")

    target = models.RadarTargetPlayer(
        user_id=user_id,
        initials=data.initials,
        label=data.label,
    )
    db.add(target)
    db.commit()
    db.refresh(target)

    return {"id": target.id, "initials": target.initials, "label": target.label}


@app.delete("/api/v1/radar/targets/{initials}")
def radar_remove_target(
    initials: str,
    request: Request,
    db: Session = Depends(get_db),
    user: dict = Depends(get_current_user_secure),
):
    """Supprime un joueur de la watchlist et nettoie son état."""
    user_id = user["user_id"]

    target = db.query(models.RadarTargetPlayer).filter_by(
        user_id=user_id, initials=initials
    ).first()
    if not target:
        raise HTTPException(status_code=404, detail=f"{initials} introuvable dans la watchlist")

    # Supprimer aussi l'état associé
    db.query(models.RadarPlayerState).filter_by(user_id=user_id, initials=initials).delete()
    db.delete(target)
    db.commit()

    return {"status": "deleted", "initials": initials}


@app.get("/api/v1/radar/config")
def radar_get_config(
    request: Request,
    db: Session = Depends(get_db),
    user: dict = Depends(get_current_user_secure),
):
    """Récupère la configuration radar du user (webhook Discord, seuils)."""
    config = db.query(models.RadarConfig).filter_by(user_id=user["user_id"]).first()

    if not config:
        return {
            "discord_webhook_url": None,
            "offline_threshold_minutes": 15,
            "polling_enabled": True,
            "notify_in_app": True,
        }

    return {
        "discord_webhook_url": config.discord_webhook_url,
        "offline_threshold_minutes": config.offline_threshold_minutes,
        "polling_enabled": config.polling_enabled,
        "notify_in_app": config.notify_in_app if config.notify_in_app is not None else True,
    }


@app.put("/api/v1/radar/config")
def radar_update_config(
    data: RadarConfigRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: dict = Depends(get_current_user_secure),
):
    """
    Met à jour la configuration radar.
    Si un webhook Discord est fourni, envoie un message de test pour valider l'URL.
    """
    from radar_service import validate_discord_webhook_url, send_discord_alert_sync

    user_id = user["user_id"]

    # Validation de l'URL webhook
    if data.discord_webhook_url is not None and data.discord_webhook_url != "":
        if not validate_discord_webhook_url(data.discord_webhook_url):
            raise HTTPException(
                status_code=400,
                detail="URL webhook invalide. Format attendu: https://discord.com/api/webhooks/ID/TOKEN"
            )
        # Test de livraison
        ok = send_discord_alert_sync(data.discord_webhook_url, "✅ Poker Ghost Radar connecté !")
        if not ok:
            raise HTTPException(
                status_code=400,
                detail="Impossible de joindre le webhook Discord. Vérifiez l'URL."
            )

    # Validation du seuil d'inactivité
    if data.offline_threshold_minutes is not None:
        if not (5 <= data.offline_threshold_minutes <= 60):
            raise HTTPException(status_code=400, detail="Le seuil doit être entre 5 et 60 minutes")

    config = db.query(models.RadarConfig).filter_by(user_id=user_id).first()
    if not config:
        config = models.RadarConfig(user_id=user_id)
        db.add(config)

    if data.discord_webhook_url is not None:
        config.discord_webhook_url = data.discord_webhook_url or None
    if data.offline_threshold_minutes is not None:
        config.offline_threshold_minutes = data.offline_threshold_minutes
    if data.polling_enabled is not None:
        config.polling_enabled = data.polling_enabled
    if data.notify_in_app is not None:
        config.notify_in_app = data.notify_in_app

    config.updated_at = datetime.utcnow()
    db.commit()

    return {
        "status": "updated",
        "discord_webhook_url": config.discord_webhook_url,
        "offline_threshold_minutes": config.offline_threshold_minutes,
        "polling_enabled": config.polling_enabled,
        "notify_in_app": config.notify_in_app,
    }


# =============================================================================
# NOTIFICATIONS — Endpoints /api/v1/notifications/
# =============================================================================

@app.get("/api/v1/notifications")
def notifications_list(
    limit: int = 20,
    offset: int = 0,
    unread_only: bool = False,
    request: Request = None,
    db: Session = Depends(get_db),
    user: dict = Depends(get_current_user_secure),
):
    """Liste paginée des notifications du user."""
    user_id = user["user_id"]
    query = db.query(models.Notification).filter_by(user_id=user_id)
    if unread_only:
        query = query.filter_by(read=False)
    query = query.order_by(desc(models.Notification.created_at))
    notifications = query.offset(offset).limit(min(limit, 100)).all()
    return [
        {
            "id": n.id,
            "type": n.type,
            "title": n.title,
            "body": n.body,
            "metadata": n.metadata_,
            "read": n.read,
            "created_at": n.created_at.isoformat() if n.created_at else None,
        }
        for n in notifications
    ]


@app.get("/api/v1/notifications/unread-count")
def notifications_unread_count(
    request: Request = None,
    db: Session = Depends(get_db),
    user: dict = Depends(get_current_user_secure),
):
    """Retourne le nombre de notifications non lues."""
    count = db.query(func.count(models.Notification.id)).filter_by(
        user_id=user["user_id"], read=False
    ).scalar()
    return {"count": count}


@app.post("/api/v1/notifications/{notification_id}/read")
def notification_mark_read(
    notification_id: int,
    request: Request = None,
    db: Session = Depends(get_db),
    user: dict = Depends(get_current_user_secure),
):
    """Marque une notification comme lue."""
    notif = db.query(models.Notification).filter_by(
        id=notification_id, user_id=user["user_id"]
    ).first()
    if not notif:
        raise HTTPException(status_code=404, detail="Notification introuvable")
    notif.read = True
    db.commit()
    return {"status": "ok"}


@app.post("/api/v1/notifications/read-all")
def notifications_mark_all_read(
    request: Request = None,
    db: Session = Depends(get_db),
    user: dict = Depends(get_current_user_secure),
):
    """Marque toutes les notifications du user comme lues."""
    db.query(models.Notification).filter_by(
        user_id=user["user_id"], read=False
    ).update({"read": True})
    db.commit()
    return {"status": "ok"}


@app.get("/api/v1/notifications/stream")
async def notification_stream(
    request: Request,
    db: Session = Depends(get_db),
    user: dict = Depends(get_current_user_secure),
):
    """SSE stream pour les notifications temps réel."""
    import asyncio
    import json
    from starlette.responses import StreamingResponse
    from notification_service import sse_manager

    user_id = user["user_id"]
    queue = await sse_manager.subscribe(user_id)

    async def event_generator():
        try:
            while True:
                if await request.is_disconnected():
                    break
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=30.0)
                    yield f"data: {json.dumps(event)}\n\n"
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            sse_manager.unsubscribe(user_id, queue)

    return StreamingResponse(event_generator(), media_type="text/event-stream")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
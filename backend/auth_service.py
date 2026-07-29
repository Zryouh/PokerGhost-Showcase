"""
Service d'authentification pour Poker Ghost SaaS
- Activation de licence (email + license_key + fingerprint)
- Generation et verification de JWT
- Gestion du statut utilisateur
"""
import uuid
import logging
from datetime import datetime, timedelta
import jwt
from sqlalchemy.orm import Session

from config import settings
from models import User, UserAlias, UserStatus

logger = logging.getLogger("poker_ghost")


def activate_license(db: Session, email: str, license_key: str, fingerprint: str) -> dict:
    """
    Active une licence. Retourne un JWT si valide.
    Regle anti-partage : le fingerprint est ecrase (dernier poste = actif).
    """
    email = email.lower().strip()
    license_key = license_key.strip()

    user = db.query(User).filter(User.license_key == license_key).first()

    if not user:
        return {"error": "Cle de licence invalide", "code": "INVALID_KEY"}

    if user.email != email:
        # Premiere activation : l'email n'est pas encore set
        if user.email and user.email != email:
            return {"error": "Cette licence est liee a un autre email", "code": "EMAIL_MISMATCH"}

    if user.status == UserStatus.SUSPENDED.value:
        return {"error": "Compte suspendu. Contactez le support.", "code": "SUSPENDED"}

    if user.expiration_date < datetime.utcnow():
        user.status = UserStatus.EXPIRED.value
        db.commit()
        return {"error": "Licence expiree", "code": "EXPIRED"}

    # Mise a jour du fingerprint (anti-partage : dernier poste gagne)
    user.fingerprint = fingerprint
    user.last_seen = datetime.utcnow()
    user.status = UserStatus.ACTIVE.value
    db.commit()

    # Generer le JWT avec le fingerprint inclus
    token = _create_token_with_fingerprint(user, fingerprint)

    # 🔥 FIX CRITIQUE : Vérifier le compteur de mains lors de l'activation
    total_hands = user.total_hands_count or 0
    if total_hands == 0:
        logger.info(f"[ACTIVATE] Compteur à 0 pour {user.email}, vérification en base...")
        total_hands = sync_user_hands_count(db, user.id)
        logger.info(f"[ACTIVATE] Compteur réparé pour {user.email}: {total_hands} mains")

    return {
        "status": "ok",
        "token": token,
        "user": {
            "id": user.id,
            "email": user.email,
            "player_id": user.player_id,
            "status": user.status,
            "expiration_date": user.expiration_date.isoformat(),
            "is_admin": user.is_admin,
            "total_hands": total_hands,  # 🔥 Inclure le compteur réparé
        }
    }


def verify_token(token: str) -> dict | None:
    """
    Verifie un JWT. Retourne le payload si valide, None sinon.
    """
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
        return payload
    except jwt.ExpiredSignatureError:
        logger.warning("[AUTH] Token expire")
        return None
    except jwt.InvalidTokenError as e:
        logger.warning(f"[AUTH] Token invalide: {e}")
        return None


def verify_fingerprint(db: Session, user_id: str, fingerprint: str) -> bool:
    """
    Verifie que le fingerprint correspond au dernier enregistre.
    Anti-partage : si quelqu'un d'autre a active la licence, ce fingerprint ne match plus.
    """
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        return False
    return user.fingerprint == fingerprint


def signup_trial(db: Session, email: str) -> dict:
    """
    Inscription trial : genere une licence de 30 jours gratuite.
    """
    email = email.lower().strip()

    # Verifier si l'email existe deja
    existing = db.query(User).filter(User.email == email).first()
    if existing:
        return {"error": "Email deja enregistre", "code": "EMAIL_EXISTS"}

    # Creer un nouvel utilisateur
    user = User(
        id=str(uuid.uuid4()),
        email=email,
        license_key=str(uuid.uuid4()),
        status=UserStatus.ACTIVE.value,
        expiration_date=datetime.utcnow() + timedelta(days=30),
    )
    db.add(user)
    db.commit()

    logger.info(f"[AUTH] Trial cree pour {email}")
    return {
        "status": "ok",
        "license_key": user.license_key,
        "email": user.email,
        "expiration_date": user.expiration_date.isoformat(),
    }


def login(db: Session, email: str, license_key: str, fingerprint: str, player_id: str = None) -> dict:
    """
    Login : verifie email + license_key + fingerprint.
    Met a jour le fingerprint (dernier poste actif).
    Assigne player_id si fourni et non défini.
    Retourne un JWT.
    """
    email = email.lower().strip()
    license_key = license_key.strip()

    user = db.query(User).filter(User.email == email, User.license_key == license_key).first()

    if not user:
        return {"error": "Email ou cle de licence invalide", "code": "INVALID_CREDENTIALS"}

    if user.status == UserStatus.SUSPENDED.value:
        return {"error": "Compte suspendu. Contactez le support.", "code": "SUSPENDED"}

    if user.expiration_date < datetime.utcnow():
        user.status = UserStatus.EXPIRED.value
        db.commit()
        return {"error": "Licence expiree", "code": "EXPIRED"}

    # 🔥 ASSIGNATION PLAYER_ID lors du login (si fourni et non défini)
    if player_id and not user.player_id:
        # 🔥 SÉCURITÉ : Vérifier si un AUTRE utilisateur a déjà ce player_id
        existing_user = db.query(User).filter(User.player_id == player_id, User.id != user.id).first()
        if existing_user:
            logger.error(f"[AUTH] player_id {player_id} déjà utilisé par {existing_user.email}. Ignoré pour {user.email}")
        else:
            user.player_id = player_id
            logger.info(f"[AUTH] player_id assigné lors du login pour {user.email}: {player_id}")

    # Mise a jour du fingerprint (anti-partage : dernier poste gagne)
    user.fingerprint = fingerprint
    user.last_seen = datetime.utcnow()
    user.status = UserStatus.ACTIVE.value

    try:
        db.commit()
    except Exception as e:
        db.rollback()
        logger.error(f"[AUTH] Erreur commit login pour {user.email}: {e}")
        # 🔥 CRITIQUE : Même si le commit échoue, retourner un token valide
        # L'utilisateur doit pouvoir continuer à utiliser l'app

    # Generer le JWT avec le fingerprint inclus
    token = _create_token_with_fingerprint(user, fingerprint)

    # 🔥 FIX CRITIQUE : Vérifier le compteur de mains lors du login
    total_hands = user.total_hands_count or 0
    if total_hands == 0:
        logger.info(f"[LOGIN] Compteur à 0 pour {user.email}, vérification en base...")
        total_hands = sync_user_hands_count(db, user.id)
        logger.info(f"[LOGIN] Compteur réparé pour {user.email}: {total_hands} mains")

    return {
        "status": "ok",
        "token": token,
        "user": {
            "id": user.id,
            "email": user.email,
            "player_id": user.player_id,
            "status": user.status,
            "expiration_date": user.expiration_date.isoformat(),
            "is_admin": user.is_admin,
            "total_hands": total_hands,  # 🔥 Inclure le compteur réparé
        }
    }


def sync_user_hands_count(db: Session, user_id: str) -> int:
    """
    🔥 RÉPARATION AUTO : Recalcule le vrai nombre de mains depuis la DB.
    Corrige le compteur en cache si désynchronisé.

    Retourne le nombre réel de mains.
    """
    from models import Hand
    from sqlalchemy import func

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        logger.warning(f"[SYNC] User inconnu: {user_id}")
        return 0

    # Compter les vraies mains en DB
    real_count = db.query(func.count(Hand.id))\
        .filter(Hand.owner_id == user_id)\
        .scalar() or 0

    # Mettre à jour le cache si différent
    if user.total_hands_count != real_count:
        logger.warning(f"[SYNC] Désynchronisation détectée pour {user.email}: cache={user.total_hands_count} vs DB={real_count}")
        user.total_hands_count = real_count
        try:
            db.commit()
            logger.info(f"[SYNC] Compteur réparé pour {user.email}: {real_count} mains")
        except Exception as e:
            db.rollback()
            logger.error(f"[SYNC] Erreur commit pour {user.email}: {e}")

    return real_count


def get_user_status(db: Session, user_id: str) -> dict | None:
    """Retourne le statut complet d'un utilisateur."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        return None

    # Auto-expiration
    if user.status == UserStatus.ACTIVE.value and user.expiration_date < datetime.utcnow():
        user.status = UserStatus.EXPIRED.value
        db.commit()

    # 🔥 FIX CRITIQUE : Si le compteur est à 0, vérifier la vraie valeur en DB
    total_hands = user.total_hands_count or 0
    if total_hands == 0:
        logger.info(f"[AUTH] Compteur à 0 pour {user.email}, vérification en base...")
        total_hands = sync_user_hands_count(db, user_id)
        logger.info(f"[AUTH] Compteur réparé pour {user.email}: {total_hands} mains")

    return {
        "id": user.id,
        "email": user.email,
        "player_id": user.player_id,
        "status": user.status,
        "expiration_date": user.expiration_date.isoformat(),
        "is_admin": user.is_admin,
        "last_seen": user.last_seen.isoformat() if user.last_seen else None,
        "aliases": [a.pseudo for a in user.aliases],
        "total_hands": total_hands,  # 🔥 Compteur réparé si nécessaire
    }


def update_player_id(db: Session, user_id: str, player_id: str):
    """Met a jour le player_id Unibet de l'utilisateur."""
    if not player_id:
        return

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        logger.warning(f"[AUTH] update_player_id : user_id inconnu {user_id}")
        return

    # 🔥 SÉCURITÉ : Vérifier si un AUTRE utilisateur a déjà ce player_id
    existing_user = db.query(User).filter(User.player_id == player_id, User.id != user_id).first()
    if existing_user:
        logger.error(f"[AUTH] player_id {player_id} déjà utilisé par {existing_user.email}. Ignoré pour {user.email}")
        return

    # Si c'est le même player_id que celui déjà enregistré, pas de changement
    if user.player_id == player_id:
        return

    # Mise à jour seulement si le champ est vide ou différent
    old_player_id = user.player_id
    user.player_id = player_id

    try:
        db.commit()
        logger.info(f"[AUTH] player_id mis à jour pour {user.email}: {old_player_id} → {player_id}")
    except Exception as e:
        db.rollback()
        # 🔥 CRITIQUE : Si UniqueViolation malgré le check, rollback sans crasher
        logger.error(f"[AUTH] Erreur commit player_id pour {user.email}: {e}")
        # Ne pas lever l'exception - l'import des mains doit continuer


def get_user_id_from_player_id(db: Session, player_id: str) -> str | None:
    """Resout player_id Unibet -> user_id (UUID)."""
    if not player_id:
        return None
    user = db.query(User).filter(User.player_id == player_id).first()
    if user:
        return user.id
    logger.warning(f"[AUTH] player_id inconnu: {player_id}")
    return None


# --- ADMIN ---

def generate_license(db: Session, email: str, duration_days: int = 30) -> dict:
    """Genere une nouvelle licence pour un email."""
    email = email.lower().strip()

    existing = db.query(User).filter(User.email == email).first()
    if existing:
        return {"error": "Email deja enregistre", "code": "EMAIL_EXISTS"}

    user = User(
        id=str(uuid.uuid4()),
        email=email,
        license_key=str(uuid.uuid4()),
        status=UserStatus.ACTIVE.value,
        expiration_date=datetime.utcnow() + timedelta(days=duration_days),
    )
    db.add(user)
    db.commit()

    logger.info(f"[ADMIN] Licence generee pour {email}: {user.license_key}")
    return {
        "id": user.id,
        "email": user.email,
        "license_key": user.license_key,
        "expiration_date": user.expiration_date.isoformat(),
        "status": user.status,
    }


def renew_license(db: Session, user_id: str, duration_days: int = 30) -> dict:
    """Renouvelle une licence existante (prolonge de X jours)."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        return {"error": "Utilisateur introuvable", "code": "NOT_FOUND"}

    # Si expiree, on repart de maintenant. Sinon on prolonge.
    base = max(user.expiration_date, datetime.utcnow())
    user.expiration_date = base + timedelta(days=duration_days)
    user.status = UserStatus.ACTIVE.value
    db.commit()

    logger.info(f"[ADMIN] Licence renouvelee pour {user.email} -> {user.expiration_date}")
    return {
        "id": user.id,
        "email": user.email,
        "expiration_date": user.expiration_date.isoformat(),
        "status": user.status,
    }


def suspend_user(db: Session, user_id: str) -> dict:
    """Suspend un compte utilisateur."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        return {"error": "Utilisateur introuvable", "code": "NOT_FOUND"}

    user.status = UserStatus.SUSPENDED.value
    db.commit()
    logger.info(f"[ADMIN] Compte suspendu: {user.email}")
    return {"status": "suspended", "email": user.email}


def reactivate_user(db: Session, user_id: str) -> dict:
    """Reactive un compte suspendu."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        return {"error": "Utilisateur introuvable", "code": "NOT_FOUND"}

    # Si la licence est expiree, on ne reactive pas sans renouveler
    if user.expiration_date < datetime.utcnow():
        return {"error": "Licence expiree. Renouvelez d'abord.", "code": "EXPIRED"}

    user.status = UserStatus.ACTIVE.value
    db.commit()
    logger.info(f"[ADMIN] Compte reactive: {user.email}")
    return {"status": "active", "email": user.email}


def list_users(db: Session) -> list:
    """Liste tous les utilisateurs avec stats de base."""
    users = db.query(User).order_by(User.created_at.desc()).all()
    return [
        {
            "id": u.id,
            "email": u.email,
            "player_id": u.player_id,
            "status": u.status,
            "license_key": u.license_key,
            "expiration_date": u.expiration_date.isoformat(),
            "created_at": u.created_at.isoformat() if u.created_at else None,
            "last_seen": u.last_seen.isoformat() if u.last_seen else None,
            "is_admin": u.is_admin,
            "hands_count": len(u.hands),
            "aliases": [a.pseudo for a in u.aliases],
        }
        for u in users
    ]


# --- HELPERS PRIVES ---

def _create_token(user: User) -> str:
    """Genere un JWT pour un utilisateur (ancienne version sans fingerprint)."""
    payload = {
        "user_id": user.id,
        "email": user.email,
        "player_id": user.player_id,
        "is_admin": user.is_admin,
        "exp": user.expiration_date,  # Le token expire quand la licence expire
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def _create_token_with_fingerprint(user: User, fingerprint: str) -> str:
    """Genere un JWT pour un utilisateur avec le fingerprint inclus."""
    # Token valide 24 heures
    expiration = datetime.utcnow() + timedelta(hours=24)

    payload = {
        "user_id": user.id,
        "email": user.email,
        "player_id": user.player_id,
        "is_admin": user.is_admin,
        "fingerprint": fingerprint,  # Include fingerprint in token
        "exp": expiration,
        "iat": datetime.utcnow(),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def create_admin_token(email: str = "admin@pokerghost.com") -> str:
    """Genere un token admin sans verification de fingerprint (pour supervision)."""
    expiration = datetime.utcnow() + timedelta(days=365)  # Token admin long

    payload = {
        "user_id": "admin",
        "email": email,
        "is_admin": True,
        "skip_fingerprint": True,  # Flag special pour bypass
        "exp": expiration,
        "iat": datetime.utcnow(),
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)

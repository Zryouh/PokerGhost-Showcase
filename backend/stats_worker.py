"""
🔥 STATS WORKER - Traitement asynchrone des statistiques Villains
OBJECTIF : Éliminer les timeouts 408 en décalant le calcul des stats hors requête HTTP

ARCHITECTURE :
- L'import de mains ajoute des entrées dans `stats_processing_queue` (status=pending)
- Ce worker traite la queue en arrière-plan par lots de 100 mains
- Utilise FastAPI BackgroundTasks pour éviter les crashs serveur

SÉCURITÉ :
- Verrou global (_worker_running) pour éviter les doublons
- Auto-récupération des tâches bloquées (processing → pending au startup)
"""

import logging
import time
from datetime import datetime
from sqlalchemy.orm import Session
from sqlalchemy import text
import models
from database import SessionLocal
from stats_service import analyze_hand_to_dict
from types import SimpleNamespace

logger = logging.getLogger("poker_ghost")

# 🔒 VERROU GLOBAL : Empêche de lancer 2 workers simultanés
_worker_running = False

# 🛡️ LIMITES DE SÉCURITÉ : Évite que le worker ne tourne indéfiniment
MAX_ITERATIONS = 50  # Maximum 50 batchs par lancement
MAX_HANDS_PER_RUN = 5000  # Maximum 5000 mains par lancement

def process_stats_queue():
    """
    🚀 WORKER ASYNCHRONE AUTO-DRAINING : Traite toutes les mains en attente jusqu'à vidage complet

    WORKFLOW :
    1. Boucle while tant qu'il reste des tâches pending (avec limites de sécurité)
    2. Par batch de 100 : Charge en RAM → Calcule stats → Met à jour DB
    3. S'arrête quand la queue est vide OU que les limites sont atteintes

    PERFORMANCE :
    - Batch size : 100 mains → ~2-3 secondes de traitement
    - Auto-draining : Si 1000 mains importées, toutes traitées automatiquement
    - Sécurité : Max 50 itérations (5000 mains) pour éviter timeout Railway
    """
    global _worker_running

    # 🔒 ANTI-DOUBLON : Si un worker tourne déjà, skip
    if _worker_running:
        logger.info("[WORKER] Un worker est déjà en cours, skip")
        return

    _worker_running = True
    db = SessionLocal()

    try:
        global_start_time = time.time()
        iteration_count = 0
        total_hands_processed = 0

        # 🔄 BOUCLE AUTO-DRAINING : Continue jusqu'à queue vide ou limites atteintes
        while True:
            iteration_count += 1

            # 🛡️ SÉCURITÉ : Vérifier les limites
            if iteration_count > MAX_ITERATIONS:
                logger.warning(f"[WORKER] ⚠️ Limite d'itérations atteinte ({MAX_ITERATIONS}), arrêt préventif")
                break

            if total_hands_processed >= MAX_HANDS_PER_RUN:
                logger.warning(f"[WORKER] ⚠️ Limite de mains atteinte ({MAX_HANDS_PER_RUN}), arrêt préventif")
                break

            batch_start_time = time.time()

            # ÉTAPE 1 : Récupérer les tâches en attente (LIMIT 100)
            pending_tasks = db.query(models.StatsProcessingQueue)\
                .filter(models.StatsProcessingQueue.status == "pending")\
                .order_by(models.StatsProcessingQueue.priority.desc(), models.StatsProcessingQueue.created_at.asc())\
                .limit(100)\
                .all()

            if not pending_tasks:
                logger.info(f"[WORKER] ✅ Queue vidée ! {total_hands_processed} mains traitées en {iteration_count} batch(s)")
                break

            hand_ids = [task.hand_id for task in pending_tasks]
            logger.info(f"[WORKER] Batch {iteration_count} : Traitement de {len(hand_ids)} mains...")

            # ÉTAPE 2 : Marquer les tâches comme "processing"
            db.query(models.StatsProcessingQueue)\
                .filter(models.StatsProcessingQueue.hand_id.in_(hand_ids))\
                .update({"status": "processing", "started_at": datetime.utcnow()}, synchronize_session=False)
            db.commit()

            # ÉTAPE 3 : CHARGER EN RAM (3 requêtes SQL)
            # 3.1 Charger les mains (+ bb_value pour les stack buckets)
            hands_rows = db.execute(text(f"""
                SELECT id, button_seat, date_played, bb_value
                FROM hands
                WHERE id IN ({','.join([f"'{hid}'" for hid in hand_ids])})
            """)).fetchall()

            # 3.2 Charger les joueurs (+ stack pour les stack buckets)
            players_rows = db.execute(text(f"""
                SELECT hand_id, name, seat, stack
                FROM players
                WHERE hand_id IN ({','.join([f"'{hid}'" for hid in hand_ids])})
            """)).fetchall()

            # 3.3 Charger les actions
            actions_rows = db.execute(text(f"""
                SELECT hand_id, player_name, street, move, amount
                FROM actions
                WHERE hand_id IN ({','.join([f"'{hid}'" for hid in hand_ids])})
            """)).fetchall()

            # ÉTAPE 4 : INDEXER EN PYTHON (instantané)
            players_by_hand = {}
            for hand_id, name, seat, stack in players_rows:
                players_by_hand.setdefault(hand_id, []).append(SimpleNamespace(name=name, seat=seat, stack=stack))

            actions_by_hand = {}
            for hand_id, player_name, street, move, amount in actions_rows:
                actions_by_hand.setdefault(hand_id, []).append(
                    SimpleNamespace(player_name=player_name, street=street, move=move, amount=amount)
                )

            # ÉTAPE 5 : CALCUL STATS EN MÉMOIRE (0 requête DB)
            results = {}
            for hand_id, button_seat, date_played, bb_value in hands_rows:
                hand = SimpleNamespace(
                    id=hand_id,
                    button_seat=button_seat,
                    date_played=date_played,
                    bb_value=bb_value,
                    players=players_by_hand.get(hand_id, []),
                    actions=actions_by_hand.get(hand_id, [])
                )
                analyze_hand_to_dict(hand, results)

            # ÉTAPE 6 : MISE À JOUR DES VILLAINS (UPSERT)
            from sqlalchemy.dialects.postgresql import insert

            now = datetime.utcnow()
            for name, stats in results.items():
                # Construire les valeurs à insérer/mettre à jour
                values = {"name": name, "last_seen": stats.get("last_seen") or now}

                # Ajouter toutes les colonnes de stats
                update_dict = {}
                for col, val in stats.items():
                    if col == "last_seen":
                        continue
                    if hasattr(models.Villain, col):
                        values[col] = val
                        # Pour l'UPDATE : incrémenter la valeur existante
                        update_dict[col] = getattr(models.Villain, col) + val

                # Mise à jour de last_seen
                update_dict["last_seen"] = stats.get("last_seen") or now

                # UPSERT
                stmt = insert(models.Villain).values(values)
                stmt = stmt.on_conflict_do_update(
                    index_elements=['name'],
                    set_=update_dict
                )
                db.execute(stmt)

            # ÉTAPE 7 : Marquer les tâches comme "completed"
            db.query(models.StatsProcessingQueue)\
                .filter(models.StatsProcessingQueue.hand_id.in_(hand_ids))\
                .update({
                    "status": "completed",
                    "completed_at": datetime.utcnow()
                }, synchronize_session=False)

            db.commit()

            # Mise à jour des compteurs
            total_hands_processed += len(hand_ids)
            batch_elapsed = round(time.time() - batch_start_time, 2)
            logger.info(f"[WORKER] ✅ Batch {iteration_count} terminé : {len(hand_ids)} mains en {batch_elapsed}s ({len(results)} villains)")

        # Statistiques finales
        total_elapsed = round(time.time() - global_start_time, 2)
        if total_hands_processed > 0:
            logger.info(f"[WORKER] 🏁 TERMINÉ : {total_hands_processed} mains en {total_elapsed}s ({iteration_count} batchs)")

    except Exception as e:
        logger.error(f"[WORKER] ❌ Erreur critique: {e}", exc_info=True)
        db.rollback()

        # Marquer les tâches en erreur (retry possible)
        try:
            db.query(models.StatsProcessingQueue)\
                .filter(models.StatsProcessingQueue.status == "processing")\
                .update({
                    "status": "failed",
                    "last_error": str(e),
                    "retry_count": models.StatsProcessingQueue.retry_count + 1
                }, synchronize_session=False)
            db.commit()
        except:
            pass

    finally:
        db.close()
        _worker_running = False


def recover_stuck_tasks():
    """
    🔧 RÉCUPÉRATION AU STARTUP : Remet à "pending" les tâches restées en "processing"

    CAS D'USAGE :
    - Redémarrage du serveur Railway
    - Crash du worker pendant le traitement
    - Timeout de traitement (> 10 minutes)

    Cette fonction doit être appelée au démarrage de l'app via @app.on_event("startup")
    """
    db = SessionLocal()
    try:
        stuck_count = db.query(models.StatsProcessingQueue)\
            .filter(models.StatsProcessingQueue.status == "processing")\
            .count()

        if stuck_count > 0:
            logger.warning(f"[STARTUP] 🔧 {stuck_count} tâche(s) bloquée(s) détectée(s), remise à pending")

            db.query(models.StatsProcessingQueue)\
                .filter(models.StatsProcessingQueue.status == "processing")\
                .update({
                    "status": "pending",
                    "started_at": None
                }, synchronize_session=False)
            db.commit()

            logger.info(f"[STARTUP] ✅ {stuck_count} tâche(s) récupérée(s)")

    except Exception as e:
        logger.error(f"[STARTUP] Erreur récupération tâches: {e}")
        db.rollback()
    finally:
        db.close()


def get_queue_stats():
    """
    📊 DIAGNOSTIC : Retourne les statistiques de la queue de traitement

    Utile pour :
    - Monitorer la santé du système
    - Détecter les goulots d'étranglement
    - Vérifier que le worker fonctionne correctement
    """
    db = SessionLocal()
    try:
        total = db.query(models.StatsProcessingQueue).count()
        pending = db.query(models.StatsProcessingQueue)\
            .filter(models.StatsProcessingQueue.status == "pending")\
            .count()
        processing = db.query(models.StatsProcessingQueue)\
            .filter(models.StatsProcessingQueue.status == "processing")\
            .count()
        completed = db.query(models.StatsProcessingQueue)\
            .filter(models.StatsProcessingQueue.status == "completed")\
            .count()
        failed = db.query(models.StatsProcessingQueue)\
            .filter(models.StatsProcessingQueue.status == "failed")\
            .count()

        return {
            "total": total,
            "pending": pending,
            "processing": processing,
            "completed": completed,
            "failed": failed,
            "worker_running": _worker_running
        }
    finally:
        db.close()

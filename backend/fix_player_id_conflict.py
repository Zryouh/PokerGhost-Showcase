"""
SCRIPT D'URGENCE : Nettoyer le conflit player_id

Ce script supprime le player_id de admin@pokerghost.com si celui-ci
est en conflit avec le player_id d'un vrai utilisateur (Salah).

Exécution :
    python fix_player_id_conflict.py

Contexte :
    - admin@pokerghost.com a par erreur le player_id d'un client (42ccff81123e9402)
    - Cela provoque des UniqueViolation lors des imports
    - Les mains ne sont pas enregistrées à cause du crash
"""

import logging
from database import SessionLocal
import models

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("fix_player_id")


def fix_admin_player_id():
    """
    Supprime le player_id de admin@pokerghost.com pour éviter les conflits.
    """
    db = SessionLocal()
    try:
        # 1. Trouver l'admin
        admin = db.query(models.User).filter(models.User.email == "admin@pokerghost.com").first()

        if not admin:
            logger.info("✅ Aucun compte admin@pokerghost.com trouvé")
            return

        if not admin.player_id:
            logger.info("✅ Admin n'a pas de player_id, aucun conflit")
            return

        # 2. Vérifier si ce player_id est utilisé par un autre utilisateur
        conflicting_users = db.query(models.User)\
            .filter(models.User.player_id == admin.player_id, models.User.id != admin.id)\
            .all()

        if not conflicting_users:
            logger.info(f"✅ Aucun conflit pour player_id {admin.player_id}")
            return

        # 3. CONFLIT DÉTECTÉ - Nettoyer l'admin
        logger.warning(f"🚨 CONFLIT DÉTECTÉ : player_id {admin.player_id} utilisé par :")
        for u in conflicting_users:
            logger.warning(f"   - {u.email} (user_id={u.id})")

        logger.info(f"🔧 Suppression du player_id de admin@pokerghost.com...")
        old_player_id = admin.player_id
        admin.player_id = None
        db.commit()

        logger.info(f"✅ CONFLIT RÉSOLU : player_id {old_player_id} supprimé du compte admin")
        logger.info(f"✅ Les utilisateurs {[u.email for u in conflicting_users]} peuvent maintenant importer")

    except Exception as e:
        logger.error(f"❌ Erreur : {e}")
        db.rollback()
    finally:
        db.close()


def fix_all_player_id_conflicts():
    """
    Trouve et résout TOUS les conflits de player_id.
    """
    db = SessionLocal()
    try:
        # Trouver tous les player_id en double
        from sqlalchemy import func
        duplicates = db.query(models.User.player_id, func.count(models.User.id))\
            .filter(models.User.player_id != None)\
            .group_by(models.User.player_id)\
            .having(func.count(models.User.id) > 1)\
            .all()

        if not duplicates:
            logger.info("✅ Aucun conflit de player_id détecté")
            return

        logger.warning(f"🚨 {len(duplicates)} player_id en conflit détectés")

        for player_id, count in duplicates:
            logger.warning(f"\n🔍 player_id {player_id} utilisé par {count} utilisateurs :")

            users = db.query(models.User).filter(models.User.player_id == player_id).all()

            # Trier par priorité : admin en dernier
            def priority(u):
                if u.email == "admin@pokerghost.com":
                    return 999  # Admin en dernier
                if u.is_admin:
                    return 100  # Autres admins après
                return 0  # Users normaux en premier

            users_sorted = sorted(users, key=priority)

            # Garder le premier (priorité la plus haute), virer les autres
            keeper = users_sorted[0]
            logger.info(f"   ✅ GARDER : {keeper.email} (user_id={keeper.id})")

            for u in users_sorted[1:]:
                logger.warning(f"   🗑 SUPPRIMER : {u.email} (user_id={u.id})")
                u.player_id = None

            db.commit()
            logger.info(f"✅ Conflit résolu pour player_id {player_id}")

        logger.info("\n✅ TOUS LES CONFLITS RÉSOLUS")

    except Exception as e:
        logger.error(f"❌ Erreur : {e}")
        db.rollback()
    finally:
        db.close()


if __name__ == "__main__":
    logger.info("🚀 Démarrage fix player_id...")

    # Fix spécifique admin
    fix_admin_player_id()

    # Fix général (tous les conflits)
    fix_all_player_id_conflicts()

    logger.info("✅ Fix terminé")

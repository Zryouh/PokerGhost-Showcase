"""
Migration script : Assigner owner_id aux mains existantes

Ce script assigne automatiquement owner_id aux mains qui ont owner_id = NULL
en se basant sur le player_id de l'utilisateur.

Usage :
    python migrate_owner_id.py

Contexte :
    - Avant le fix, les mains étaient importées sans owner_id
    - Ces mains "orphelines" ne sont pas comptées dans /api/v1/history/missing-days
    - Ce script rattache les mains à leur propriétaire légitime
"""

import logging
from database import SessionLocal, engine
import models
from sqlalchemy import func

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("migration")


def migrate_owner_id():
    """
    Migre les mains avec owner_id=NULL vers le bon owner_id.
    """
    db = SessionLocal()
    try:
        # 1. Compter les mains sans owner_id
        hands_without_owner = db.query(models.Hand).filter(models.Hand.owner_id == None).count()

        if hands_without_owner == 0:
            logger.info("✅ Aucune main à migrer (toutes ont déjà un owner_id)")
            return

        logger.info(f"📊 {hands_without_owner} mains sans owner_id trouvées")

        # 2. Récupérer tous les utilisateurs avec player_id
        users_with_player_id = db.query(models.User).filter(models.User.player_id != None).all()

        if len(users_with_player_id) == 0:
            logger.error("❌ Aucun utilisateur avec player_id trouvé. Migration impossible.")
            return

        logger.info(f"👥 {len(users_with_player_id)} utilisateur(s) avec player_id trouvés")

        # 3. Si un seul utilisateur, assigner toutes les mains à cet utilisateur
        if len(users_with_player_id) == 1:
            user = users_with_player_id[0]
            logger.info(f"🎯 Migration vers {user.email} (player_id={user.player_id})")

            updated = db.query(models.Hand)\
                .filter(models.Hand.owner_id == None)\
                .update({"owner_id": user.id})

            db.commit()
            logger.info(f"✅ Migration terminée : {updated} mains assignées à {user.email}")
            return

        # 4. Si plusieurs utilisateurs, migration impossible automatiquement
        logger.error("❌ Plusieurs utilisateurs trouvés. Migration manuelle requise.")
        logger.info("Utilisateurs disponibles :")
        for u in users_with_player_id:
            user_hands = db.query(func.count(models.Hand.id))\
                .filter(models.Hand.owner_id == u.id)\
                .scalar()
            logger.info(f"  - {u.email} (player_id={u.player_id}) : {user_hands} mains")

        logger.info("\nPour migrer manuellement, utilisez l'endpoint admin :")
        logger.info("  POST /api/v1/admin/migrate-owner-id")

    except Exception as e:
        logger.error(f"❌ Erreur migration : {e}")
        db.rollback()
    finally:
        db.close()


if __name__ == "__main__":
    logger.info("🚀 Démarrage migration owner_id...")
    migrate_owner_id()
    logger.info("✅ Migration terminée")

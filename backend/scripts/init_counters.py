#!/usr/bin/env python3
"""
Script de maintenance : Initialisation du counter-cache total_hands_count.
À exécuter une seule fois après le déploiement de la nouvelle colonne.

Usage:
    python scripts/init_counters.py
"""

import sys
import os

# Ajouter le répertoire parent au path pour importer les modules
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import func
from database import SessionLocal
import models
import logging

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S"
)
logger = logging.getLogger(__name__)

def init_hand_counters():
    """Initialise le compteur total_hands_count pour tous les utilisateurs."""
    db = SessionLocal()
    try:
        logger.info("[INIT] Démarrage de l'initialisation des compteurs...")

        # Récupérer tous les utilisateurs
        users = db.query(models.User).all()
        logger.info(f"[INIT] {len(users)} utilisateurs trouvés")

        updated_count = 0
        total_hands = 0

        for user in users:
            # Compter les mains de cet utilisateur
            hand_count = db.query(func.count(models.Hand.id))\
                .filter(models.Hand.owner_id == user.id)\
                .scalar()

            # Mettre à jour le compteur
            user.total_hands_count = hand_count
            total_hands += hand_count
            updated_count += 1

            if updated_count % 10 == 0:
                logger.info(f"[INIT] Progression: {updated_count}/{len(users)} utilisateurs traités")

        # Commit final
        db.commit()

        logger.info(f"[INIT] ✅ TERMINÉ")
        logger.info(f"[INIT] {updated_count} utilisateurs mis à jour")
        logger.info(f"[INIT] {total_hands} mains comptabilisées au total")

        # Afficher un échantillon
        logger.info("\n[INIT] Échantillon des compteurs:")
        sample = db.query(models.User)\
            .filter(models.User.total_hands_count > 0)\
            .order_by(models.User.total_hands_count.desc())\
            .limit(5)\
            .all()

        for user in sample:
            logger.info(f"  - {user.email}: {user.total_hands_count} mains")

    except Exception as e:
        logger.error(f"[INIT] ❌ Erreur: {e}")
        db.rollback()
        raise
    finally:
        db.close()

if __name__ == "__main__":
    logger.info("=" * 60)
    logger.info("INITIALISATION DES COMPTEURS DE MAINS")
    logger.info("=" * 60)
    init_hand_counters()
    logger.info("=" * 60)

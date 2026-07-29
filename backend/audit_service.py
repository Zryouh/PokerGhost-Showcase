import logging
from sqlalchemy.orm import Session
from sqlalchemy import func, cast, Date
import models
from datetime import datetime, timedelta

logger = logging.getLogger("poker_ghost")

def perform_audit(db: Session):
    logger.info("=" * 60)
    logger.info("RAPPORT D'AUDIT JOURNALIER")
    logger.info("=" * 60)

    # 1. TOTAL GLOBAL
    total_hands = db.query(models.Hand).count()
    if total_hands == 0:
        logger.warning("[AUDIT] Base de donnees vide")
        return

    # 2. RECUPERATION DES DATES EXTRÊMES
    min_date = db.query(func.min(models.Hand.date_played)).scalar()
    max_date = db.query(func.max(models.Hand.date_played)).scalar()

    if not min_date or not max_date:
        logger.warning("[AUDIT] Dates invalides dans la base")
        return

    start_date = min_date.date() if hasattr(min_date, 'date') else min_date
    end_date = max_date.date() if hasattr(max_date, 'date') else max_date

    logger.info(f"[AUDIT] Total mains : {total_hands}")
    logger.info(f"[AUDIT] Periode : du {start_date} au {end_date}")

    # 3. RÉCUPÉRATION DES DONNÉES GROUPÉES PAR JOUR
    day_col = cast(models.Hand.date_played, Date).label('day')
    results = db.query(
        day_col,
        func.count(models.Hand.id)
    ).group_by(day_col).all()

    hands_by_day = {row[0]: row[1] for row in results}

    # 4. GÉNÉRATION DU CALENDRIER
    current = start_date
    delta = timedelta(days=1)
    missing_days_count = 0

    while current <= end_date:
        count = hands_by_day.get(current, 0)

        if count == 0:
            logger.warning(f"[AUDIT] {current} : 0 mains (MANQUANT)")
            missing_days_count += 1
        elif count < 10:
            logger.info(f"[AUDIT] {current} : {count} mains (faible)")

        current += delta

    logger.info(f"[AUDIT] Bilan : {missing_days_count} jours vides sur la periode")

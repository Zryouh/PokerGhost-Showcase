"""
Script de test pour la détection des jours vides
"""
from database import SessionLocal
from sqlalchemy import cast, Date, func
import models
from datetime import datetime, timedelta

db = SessionLocal()

print("=" * 60)
print("DIAGNOSTIC DES JOURS VIDES")
print("=" * 60)

# Compter les mains totales
total_hands = db.query(func.count(models.Hand.id)).scalar()
print(f"\nTotal mains en base : {total_hands}")

# Compter les mains sans joueurs
hands_without_players = db.query(models.Hand.id)\
    .outerjoin(models.Player, models.Hand.id == models.Player.hand_id)\
    .filter(models.Player.id == None)\
    .count()

print(f"Mains SANS joueurs : {hands_without_players} ({round(hands_without_players/total_hands*100, 1)}%)")

# Analyser les 7 derniers jours
cutoff = datetime.now() - timedelta(days=7)
day_col = cast(models.Hand.date_played, Date).label('day')

days_analysis = db.query(
    day_col,
    func.count(models.Hand.id).label('total_hands')
).filter(models.Hand.date_played >= cutoff)\
 .group_by(day_col)\
 .order_by(day_col.desc())\
 .all()

print(f"\nAnalyse des 7 derniers jours :")
print("-" * 60)

for day_date, hand_count in days_analysis:
    if day_date is None:
        continue

    # Récupérer les IDs des mains de ce jour
    hand_ids = [h[0] for h in db.query(models.Hand.id)
                .filter(cast(models.Hand.date_played, Date) == day_date)
                .all()]

    # Compter combien ont des joueurs
    hands_with_players = db.query(models.Player.hand_id)\
        .filter(models.Player.hand_id.in_(hand_ids))\
        .distinct()\
        .count()

    empty_hands = hand_count - hands_with_players
    status = "[OK]" if hands_with_players > 0 else "[VIDE]"

    print(f"{day_date.isoformat()} : {hand_count} mains | {hands_with_players} avec joueurs | {empty_hands} vides | {status}")

print("\n" + "=" * 60)

db.close()

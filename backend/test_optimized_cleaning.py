"""
Test de la logique optimisée : nettoyage de TOUTES les mains vides
"""
from database import SessionLocal
from sqlalchemy import cast, Date, func
import models
from datetime import datetime, timedelta

db = SessionLocal()

print("=" * 70)
print("TEST LOGIQUE OPTIMISEE : NETTOYAGE DE TOUTES LES MAINS VIDES")
print("=" * 70)

cutoff = datetime.now() - timedelta(days=7)

# Compter les mains vides AVANT nettoyage
total_before = db.query(func.count(models.Hand.id)).scalar()
hands_without_players_before = db.query(models.Hand.id)\
    .outerjoin(models.Player, models.Hand.id == models.Player.hand_id)\
    .filter(models.Player.id == None)\
    .filter(models.Hand.date_played >= cutoff)\
    .count()

print(f"\nAVANT NETTOYAGE :")
print(f"  Total mains (7 derniers jours) : {total_before}")
print(f"  Mains vides : {hands_without_players_before}")

# SIMULATION DE LA LOGIQUE OPTIMISÉE
day_col = cast(models.Hand.date_played, Date).label('day')
days_with_hands = db.query(day_col)\
    .filter(models.Hand.date_played >= cutoff)\
    .distinct()\
    .all()

print(f"\n{len(days_with_hands)} jours a analyser...")
print("-" * 70)

valid_days = set()
total_to_delete = 0

for row in days_with_hands:
    if row[0] is None:
        continue

    day_date = row[0]
    day_str = day_date.isoformat()

    # Récupérer les IDs des mains de ce jour
    hand_ids = [h[0] for h in db.query(models.Hand.id)
                .filter(cast(models.Hand.date_played, Date) == day_date)
                .all()]

    if not hand_ids:
        continue

    # Identifier les mains AVEC joueurs
    hands_with_players = db.query(models.Player.hand_id)\
        .filter(models.Player.hand_id.in_(hand_ids))\
        .distinct()\
        .all()

    valid_hand_ids = {h[0] for h in hands_with_players}
    empty_hand_ids = [hid for hid in hand_ids if hid not in valid_hand_ids]

    status = "OK" if valid_hand_ids else "VIDE"
    print(f"{day_str} : {len(hand_ids)} mains | {len(valid_hand_ids)} valides | {len(empty_hand_ids)} a supprimer | [{status}]")

    if empty_hand_ids:
        total_to_delete += len(empty_hand_ids)

    if valid_hand_ids:
        valid_days.add(day_str)

print("-" * 70)
print(f"\nRESULTAT :")
print(f"  {len(valid_days)} jours resteront apres nettoyage")
print(f"  {total_to_delete} mains vides seront supprimees")

print("\n" + "=" * 70)
response = input("Executer le nettoyage reel ? (oui/non) : ")

if response.lower() == "oui":
    print("\nNETTOYAGE EN COURS...")
    total_deleted = 0

    for row in days_with_hands:
        if row[0] is None:
            continue

        day_date = row[0]
        hand_ids = [h[0] for h in db.query(models.Hand.id)
                    .filter(cast(models.Hand.date_played, Date) == day_date)
                    .all()]

        if not hand_ids:
            continue

        hands_with_players = db.query(models.Player.hand_id)\
            .filter(models.Player.hand_id.in_(hand_ids))\
            .distinct()\
            .all()

        valid_hand_ids = {h[0] for h in hands_with_players}
        empty_hand_ids = [hid for hid in hand_ids if hid not in valid_hand_ids]

        if empty_hand_ids:
            deleted = db.query(models.Hand)\
                .filter(models.Hand.id.in_(empty_hand_ids))\
                .delete(synchronize_session=False)
            total_deleted += deleted
            print(f"  {day_date.isoformat()} : {deleted} mains supprimees")

    db.commit()
    print(f"\nSUCCES : {total_deleted} mains vides supprimees")

    # Vérifier après
    hands_without_players_after = db.query(models.Hand.id)\
        .outerjoin(models.Player, models.Hand.id == models.Player.hand_id)\
        .filter(models.Player.id == None)\
        .filter(models.Hand.date_played >= cutoff)\
        .count()

    print(f"\nAPRES NETTOYAGE :")
    print(f"  Mains vides restantes : {hands_without_players_after}")
else:
    print("\nNettoyage annule")

db.close()

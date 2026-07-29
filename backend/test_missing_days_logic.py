"""
Test de la logique /missing-days avec auto-nettoyage
"""
from database import SessionLocal
from sqlalchemy import cast, Date, func
import models
from datetime import datetime, timedelta

db = SessionLocal()

print("=" * 70)
print("TEST DE LA LOGIQUE /missing-days AVEC AUTO-NETTOYAGE")
print("=" * 70)

# Simuler la logique de l'endpoint
cutoff = datetime.now() - timedelta(days=7)  # 7 jours au lieu de 90 pour le test
user = {"user_id": None, "is_admin": True}  # Mode admin pour voir toutes les mains

# ÉTAPE 1 : Récupérer tous les jours avec des mains
day_col = cast(models.Hand.date_played, Date).label('day')
days_with_hands = db.query(day_col)\
    .filter(models.Hand.date_played >= cutoff)\
    .distinct()\
    .all()

print(f"\nETAPE 1: {len(days_with_hands)} jours avec des mains brutes")

# ÉTAPE 2 : Vérifier chaque jour
valid_days = set()
empty_days_to_clean = []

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

    # Vérifier s'il y a AU MOINS UNE main avec des joueurs
    has_valid_hand = db.query(models.Player.hand_id)\
        .filter(models.Player.hand_id.in_(hand_ids))\
        .first() is not None

    if has_valid_hand:
        valid_days.add(day_str)
        print(f"  {day_str} : OK ({len(hand_ids)} mains)")
    else:
        empty_days_to_clean.append((day_date, hand_ids))
        print(f"  {day_str} : VIDE ({len(hand_ids)} mains a supprimer)")

print(f"\nETAPE 2: {len(valid_days)} jours valides, {len(empty_days_to_clean)} jours a nettoyer")

# ÉTAPE 3 : Simuler le nettoyage (DRY RUN)
print(f"\nETAPE 3: Simulation du nettoyage (DRY RUN)")
total_to_delete = 0
for day_date, hand_ids in empty_days_to_clean:
    print(f"  Jour {day_date.isoformat()} : {len(hand_ids)} mains a supprimer")
    total_to_delete += len(hand_ids)

print(f"\nTOTAL A SUPPRIMER : {total_to_delete} mains vides")

# ÉTAPE 4 : Demander confirmation
print("\n" + "=" * 70)
response = input("Executer le nettoyage reel ? (oui/non) : ")

if response.lower() == "oui":
    print("\nNETTOYAGE EN COURS...")
    total_deleted = 0
    for day_date, hand_ids in empty_days_to_clean:
        deleted = db.query(models.Hand)\
            .filter(models.Hand.id.in_(hand_ids))\
            .delete(synchronize_session=False)
        total_deleted += deleted
        print(f"  {day_date.isoformat()} : {deleted} mains supprimees")

    db.commit()
    print(f"\nSUCCES : {total_deleted} mains vides supprimees")
else:
    print("\nNettoyage annule (aucune modification)")

db.close()

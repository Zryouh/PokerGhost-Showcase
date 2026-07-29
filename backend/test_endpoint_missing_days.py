"""
Test de l'endpoint /api/v1/history/missing-days (simulation sans HTTP)
"""
from database import SessionLocal
from sqlalchemy import cast, Date, func
import models
from datetime import datetime, timedelta

# Simuler un utilisateur admin
user = {"user_id": "test-admin", "is_admin": True}

def _apply_owner_filter(query, user):
    """Copie de la fonction de main.py"""
    if not user.get("is_admin", False):
        user_id = user.get("user_id")
        if user_id:
            query = query.filter(models.Hand.owner_id == user_id)
    return query

db = SessionLocal()

print("=" * 70)
print("TEST ENDPOINT /api/v1/history/missing-days (SIMULATION)")
print("=" * 70)

cutoff = datetime.now() - timedelta(days=7)  # 7 jours pour test

print(f"\nCONFIG :")
print(f"  Utilisateur : {user['user_id']} (admin={user['is_admin']})")
print(f"  Periode : 7 derniers jours")
print(f"  Cutoff : {cutoff.isoformat()}")

# 🔥 ÉTAPE 1 : Récupérer les jours vérifiés comme vides
verified_empty_days = set()
user_id = user.get("user_id")
if user_id and not user.get("is_admin"):
    verified_rows = db.query(models.VerifiedEmptyDay.day)\
        .filter(models.VerifiedEmptyDay.user_id == user_id)\
        .all()
    verified_empty_days = {row[0].date().isoformat() for row in verified_rows if row[0] is not None}

print(f"\n  Jours verifies vides : {len(verified_empty_days)}")

# 🔥 ÉTAPE 2 : Récupérer tous les jours avec des mains
day_col = cast(models.Hand.date_played, Date).label('day')
query = db.query(day_col)\
    .filter(models.Hand.date_played >= cutoff)\
    .distinct()
query = _apply_owner_filter(query, user)
days_with_hands = query.all()

print(f"\n  Jours avec des mains : {len(days_with_hands)}")

# 🔥 ÉTAPE 3 : Analyser et nettoyer (DRY RUN)
print("\nANALYSE DES JOURS :")
print("-" * 70)

valid_days = set()
total_to_delete = 0

for row in days_with_hands:
    if row[0] is None:
        continue

    day_date = row[0]
    day_str = day_date.isoformat()

    hands_query = db.query(models.Hand.id)\
        .filter(cast(models.Hand.date_played, Date) == day_date)
    hands_query = _apply_owner_filter(hands_query, user)
    hand_ids = [h[0] for h in hands_query.all()]

    if not hand_ids:
        continue

    hands_with_players = db.query(models.Player.hand_id)\
        .filter(models.Player.hand_id.in_(hand_ids))\
        .distinct()\
        .all()

    valid_hand_ids = {h[0] for h in hands_with_players}
    empty_hand_ids = [hid for hid in hand_ids if hid not in valid_hand_ids]

    if empty_hand_ids:
        total_to_delete += len(empty_hand_ids)
        print(f"  {day_str} : {len(empty_hand_ids)}/{len(hand_ids)} mains vides (a supprimer)")

    if valid_hand_ids:
        valid_days.add(day_str)
        print(f"  {day_str} : {len(valid_hand_ids)} mains valides (jour OK)")

print("-" * 70)

# 🔥 ÉTAPE 4 : Générer tous les jours
all_days = []
today = datetime.now().date()
for i in range(7):  # 7 jours au lieu de 90
    day = today - timedelta(days=i)
    all_days.append(day.isoformat())

# 🔥 ÉTAPE 5 : Calculer les jours manquants
missing_days = [
    day for day in all_days
    if day not in valid_days and day not in verified_empty_days
]
missing_days.sort()

print(f"\nRESULTAT FINAL :")
print(f"  Tous les jours (7j) : {len(all_days)}")
print(f"  Jours valides : {len(valid_days)}")
print(f"  Jours verifies vides : {len(verified_empty_days)}")
print(f"  Jours manquants : {len(missing_days)}")
print(f"  Mains vides a supprimer : {total_to_delete}")

if missing_days:
    print(f"\nJOURS MANQUANTS : {missing_days}")

print("\n" + "=" * 70)

db.close()

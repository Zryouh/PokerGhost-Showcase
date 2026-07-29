from database import SessionLocal
import models
from datetime import datetime

db = SessionLocal()

# Toutes les mains d'octobre
october_hands = db.query(models.Hand).filter(
    models.Hand.date_played.like('2025-10%')
).order_by(models.Hand.date_played).all()

print(f"=== ANALYSE OCTOBRE 2025 ({len(october_hands)} mains) ===\n")

if october_hands:
    first_date = datetime.fromisoformat(october_hands[0].date_played)
    last_date = datetime.fromisoformat(october_hands[-1].date_played)

    print(f"Premiere main : {first_date.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Derniere main : {last_date.strftime('%Y-%m-%d %H:%M:%S')}")

    duration = last_date - first_date
    print(f"\nDuree couverte : {duration}")
    print(f"                 ({duration.total_seconds() / 60:.0f} minutes)")
    print(f"                 ({duration.total_seconds() / 3600:.1f} heures)")

    # Distribution par jour
    days = {}
    for h in october_hands:
        date_obj = datetime.fromisoformat(h.date_played)
        day_key = date_obj.strftime("%Y-%m-%d")
        days[day_key] = days.get(day_key, 0) + 1

    print(f"\n=== DISTRIBUTION PAR JOUR ===")
    for day in sorted(days.keys()):
        print(f"{day}: {days[day]} mains")

    print(f"\n=== DIAGNOSTIC ===")
    if len(days) == 1:
        print("PROBLEME : Toutes les mains sont du meme jour !")
        print("Le scan n'a recupere qu'une INFIME partie de l'historique.")
    elif duration.total_seconds() < 7200:  # Moins de 2h
        print("PROBLEME : Duree trop courte (moins de 2h)")
        print("Le scan s'est arrete prematurement !")

db.close()

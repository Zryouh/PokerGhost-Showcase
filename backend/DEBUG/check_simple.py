from database import SessionLocal
import models
from datetime import datetime

db = SessionLocal()

# Compte
total_hands = db.query(models.Hand).count()
total_villains = db.query(models.Villain).count()
total_players = db.query(models.Player).count()

print(f"\n=== BASE DE DONNEES ===")
print(f"Mains totales    : {total_hands}")
print(f"Villains         : {total_villains}")
print(f"Players          : {total_players}")

if total_hands > 0:
    # Dates
    oldest = db.query(models.Hand).order_by(models.Hand.date_played.asc()).first()
    newest = db.query(models.Hand).order_by(models.Hand.date_played.desc()).first()

    print(f"\nPlus ancienne    : {oldest.date_played}")
    print(f"Plus recente     : {newest.date_played}")

    # Profit
    total_profit = db.query(models.func.sum(models.Hand.profit)).scalar() or 0
    print(f"\nProfit total     : {total_profit:.2f} EUR")

    # Echantillon de 5 mains
    print(f"\n=== ECHANTILLON (5 premieres mains) ===")
    sample = db.query(models.Hand).limit(5).all()
    for h in sample:
        print(f"ID: {h.id} | Date: {h.date_played} | Buy-in: {h.buy_in} | Profit: {h.profit}")

db.close()

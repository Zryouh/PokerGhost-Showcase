from database import SessionLocal
import models
from datetime import datetime

db = SessionLocal()

# Compte par mois
hands = db.query(models.Hand).order_by(models.Hand.date_played).all()

months = {}
for h in hands:
    try:
        date_obj = datetime.fromisoformat(h.date_played)
        month_key = date_obj.strftime("%Y-%m")
        months[month_key] = months.get(month_key, 0) + 1
    except:
        pass

print("=== REPARTITION PAR MOIS ===")
for month in sorted(months.keys()):
    print(f"{month}: {months[month]} mains")

print("\n=== ANALYSE ===")
if "2025-10" in months:
    print(f"Octobre 2025: {months['2025-10']} mains (PARTIEL - devrait etre plus)")
if "2025-11" not in months:
    print("Novembre 2025: MANQUANT !")
if "2025-12" not in months:
    print("Decembre 2025: MANQUANT !")
if "2026-01" in months:
    print(f"Janvier 2026: {months['2026-01']} mains")

db.close()

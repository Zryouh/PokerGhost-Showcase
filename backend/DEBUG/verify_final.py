from sqlalchemy.orm import Session
from database import SessionLocal
import models

def verify_final():
    db = SessionLocal()
    print("\n📊 VÉRIFICATION FINALE (TOP 5 REGULARS)")
    print(f"{'JOUEUR':<15} | {'TOT':<5} | {'3M VPIP':<7} | {'HU VPIP':<7} | {'CBET (M/O)':<10}")
    print("-" * 60)

    # On cherche les joueurs avec le plus de mains
    regs = db.query(models.Villain).order_by(models.Villain.total_hands.desc()).limit(10).all()

    for v in regs:
        # Calcul du % CBet à la volée pour l'affichage
        cbet_pct = 0
        if v.cbet_flop_opp and v.cbet_flop_opp > 0:
            cbet_pct = round((v.cbet_flop_made / v.cbet_flop_opp) * 100, 1)
        
        print(f"{v.name:<15} | {v.total_hands:<5} | {v.vpip_3m:<7} | {v.vpip_hu:<7} | {cbet_pct}% ({v.cbet_flop_made}/{v.cbet_flop_opp})")

    print("-" * 60)
    db.close()

if __name__ == "__main__":
    verify_final()
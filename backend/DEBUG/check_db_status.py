from sqlalchemy.orm import Session
from database import SessionLocal
import models
from sqlalchemy import func

def check_status():
    db = SessionLocal()
    
    print("📊 INSPECTION EN TEMPS RÉEL...")
    
    # 1. COMPTE TOTAL
    total_hands = db.query(models.Hand).count()
    
    if total_hands == 0:
        print("❌ Base vide.")
        return

    # 2. PLAGE DE DATES (Le plus important pour savoir si on a tout)
    min_date = db.query(func.min(models.Hand.date_played)).scalar()
    max_date = db.query(func.max(models.Hand.date_played)).scalar()

    # 3. ESTIMATION DU VOLUME
    # On considère une moyenne de 15-20 mains par partie Hexapro
    est_parties = int(total_hands / 18)

    print(f"\n✅ STATISTIQUES ACTUELLES :")
    print(f"🃏 Mains stockées   : {total_hands:,}".replace(",", " "))
    print(f"🎟️ Parties estimées : ~{est_parties}")
    print("-" * 30)
    print(f"📅 Plus ancienne    : {min_date}")
    print(f"📅 Plus récente     : {max_date}")
    print("-" * 30)
    
    # 4. TOP 5 DES MOIS (Pour voir la répartition)
    print("📈 Top Mois importés :")
    try:
        # Extraction du mois YYYY-MM
        query = db.query(
            func.substr(models.Hand.date_played, 1, 7).label('month'),
            func.count(models.Hand.id)
        ).group_by('month').order_by(func.count(models.Hand.id).desc()).limit(5)
        
        for row in query.all():
            print(f"   - {row[0]} : {row[1]} mains")
    except:
        print("   (Détail par mois indisponible pendant l'écriture massive)")

    db.close()

if __name__ == "__main__":
    check_status()
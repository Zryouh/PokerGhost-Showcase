from sqlalchemy import func
from datetime import datetime, timedelta
import models
from database import SessionLocal

def run_audit():
    db = SessionLocal()
    
    # 1. TOTAL GLOBAL
    total_hands = db.query(models.Hand).count()
    
    # Si la base est vide, on arrête tout de suite
    if total_hands == 0:
        print("❌ BASE DE DONNÉES VIDE.")
        return

    # 2. RECUPERATION DES DATES (Début et Fin réels)
    min_date_str = db.query(func.min(models.Hand.date_played)).scalar()
    max_date_str = db.query(func.max(models.Hand.date_played)).scalar()

    # Conversion en objets Date Python
    start_date = datetime.fromisoformat(min_date_str[:10]).date()
    end_date = datetime.fromisoformat(max_date_str[:10]).date()

    # --- ENTÊTE DU RAPPORT ---
    print(f"🕵️‍♂️  RAPPORT D'AUDIT JOURNALIER (DÉTAIL COMPLET)")
    print(f"💎 TOTAL MAINS : {total_hands}")
    print(f"📅 PÉRIODE     : du {start_date} au {end_date}")

    # 3. RECUPÉRATION DES DONNÉES (Groupées par jour)
    results = db.query(
        func.substr(models.Hand.date_played, 1, 10).label('day'),
        func.count(models.Hand.id)
    ).group_by('day').all()

    # On transforme en dictionnaire pour accès rapide : {'2025-11-04': 120, ...}
    hands_map = {row[0]: row[1] for row in results}

    # 4. BOUCLE D'AFFICHAGE DU CALENDRIER
    current = start_date
    missing_days_count = 0
    current_month = ""

    while current <= end_date:
        day_str = current.isoformat() # Format YYYY-MM-DD
        month_str = day_str[:7]       # Format YYYY-MM

        # Séparateur de mois
        if month_str != current_month:
            print(f"\n🗓️  --- {month_str} ---")
            current_month = month_str

        # Vérification du jour
        count = hands_map.get(day_str, 0)

        if count == 0:
            print(f"❌ {day_str} : 0 mains  <-- MANQUANT")
            missing_days_count += 1
        else:
            print(f"✅ {day_str} : {count} mains")

        # Jour suivant
        current += timedelta(days=1)

    # --- PIED DE PAGE ---
    print("-" * 60)
    print(f"📊 BILAN : {missing_days_count} jours vides sur la période.")
    
    if missing_days_count > 0:
        print("💡 CONSEIL : Relancez le Crawler spécifiquement sur les dates marquées ❌.")
    else:
        print("✨ PARFAIT : Aucun jour manquant !")
        
    db.close()

if __name__ == "__main__":
    run_audit()
from sqlalchemy.orm import Session
from database import SessionLocal
import models
from sqlalchemy import func
import sys

def generate_report():
    print("📊 ANALYSE DE LA BASE DE DONNÉES...")
    db = SessionLocal()
    
    # 1. Total des mains
    total = db.query(models.Hand).count()
    if total == 0:
        print("❌ La base de données est vide.")
        return

    # 2. Répartition par Année-Mois
    # SQLite permet de substr la chaine de date (YYYY-MM-DD...)
    # On groupe par les 7 premiers caractères (YYYY-MM)
    query = db.query(
        func.substr(models.Hand.date_played, 1, 7).label('month'),
        func.count(models.Hand.id)
    ).group_by('month').order_by('month')
    
    results = query.all()

    print(f"\n✅ TOTAL MAINS ENREGISTRÉES : {total}")
    print("-" * 40)
    print(f"{'MOIS':<15} | {'QUANTITÉ':<10}")
    print("-" * 40)
    
    for row in results:
        month = row[0] if row[0] else "Date Inconnue"
        count = row[1]
        print(f"{month:<15} | {count:<10}")
    
    print("-" * 40)
    
    # 3. Demander si on veut le détail par jour pour un mois
    print("\n💡 Pour voir le détail d'un mois (ex: 2025-12), tapez-le ci-dessous.")
    print("   Sinon, appuyez sur Entrée pour quitter.")
    target_month = input(">> ")
    
    if target_month:
        day_query = db.query(
            func.substr(models.Hand.date_played, 1, 10).label('day'),
            func.count(models.Hand.id)
        ).filter(models.Hand.date_played.like(f"{target_month}%"))\
         .group_by('day').order_by('day')
        
        days = day_query.all()
        print(f"\n📅 DÉTAIL POUR {target_month}")
        for d in days:
            print(f"   - {d[0]} : {d[1]} mains")

    db.close()

if __name__ == "__main__":
    generate_report()
from sqlalchemy import text
from database import SessionLocal

def analyze():
    db = SessionLocal()
    print("\n" + "="*60)
    print("🕵️‍♂️ ANALYSE DE LA POLLUTION (JETONS vs EUROS)")
    print("="*60)

    # On compte combien de mains ont un profit "normal" vs "suspect"
    # Pour un Hexapro à 1€, 2€, 5€, gagner > 100€ est très rare (Jackpot x20+)
    
    suspicious = db.execute(text("SELECT COUNT(*) FROM hands WHERE profit > 200")).scalar()
    total = db.execute(text("SELECT COUNT(*) FROM hands")).scalar()
    
    print(f"💎 Total mains : {total}")
    print(f"⚠️ Mains suspectes (> 200€) : {suspicious}")
    
    if suspicious > 0:
        ratio = (suspicious / total) * 100
        print(f"📉 Taux de pollution : {round(ratio, 1)}%")
    
    # Voir des exemples
    print("\nEXEMPLES DE MAINS SUSPECTES :")
    rows = db.execute(text("SELECT id, profit, game_type FROM hands WHERE profit > 200 LIMIT 5")).fetchall()
    for r in rows:
        print(f" - ID: {r[0]} | Gain: {r[1]} | Jeu: {r[2]}")

    print("-" * 60)
    print("💡 Si vous voyez beaucoup de gains à 500, 1000, 1500...")
    print("   C'est que le parser a pris les JETONS pour de l'ARGENT.")
    
    # PROPOSITION DE SOLUTION RADICALE
    print("\n💀 SOLUTION RADICALE :")
    print("   Si le taux de pollution est > 50%, il vaut mieux vider la table 'hands'")
    print("   et relancer l'import (le parser a été corrigé depuis).")
    
    confirm = input("\n🗑️ Voulez-vous TOUT VIDER pour repartir à zéro ? (y/n) : ")
    if confirm.lower() == 'y':
        print("💥 VIDAGE COMPLET EN COURS...")
        db.execute(text("DELETE FROM hands"))
        db.execute(text("DELETE FROM players"))
        db.execute(text("DELETE FROM actions"))
        db.execute(text("DELETE FROM villains"))
        db.commit()
        print("✅ Base de données vierge. Vous pouvez relancer 'injected.js' sur Unibet.")
    else:
        print("❌ Annulé.")

    db.close()

if __name__ == "__main__":
    analyze()
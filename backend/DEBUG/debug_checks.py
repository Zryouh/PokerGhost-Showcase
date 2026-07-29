from sqlalchemy import text
from database import SessionLocal

def investigate_fishhhland():
    db = SessionLocal()
    print("\n" + "="*60)
    print("🕵️‍♂️ ENQUÊTE : OÙ SONT LES CHECKS ?")
    print("="*60)

    # 1. Total actions
    total = db.execute(text("SELECT COUNT(*) FROM actions WHERE player_name = 'Fishhhland'")).scalar()
    print(f"Total Actions enregistrées : {total}")

    # 2. Détail par type de move
    print("\n--- DÉTAIL DES MOUVEMENTS ---")
    rows = db.execute(text("SELECT move, COUNT(*) FROM actions WHERE player_name = 'Fishhhland' GROUP BY move")).fetchall()
    
    check_count = 0
    bet_count = 0
    
    for row in rows:
        move = row[0]
        count = row[1]
        print(f"👉 {move:<10} : {count}")
        
        if str(move).upper() in ['CHECK', 'CHECKS']:
            check_count += count
        if str(move).upper() in ['BET', 'RAISE', 'ALL-IN']:
            bet_count += count

    print("-" * 60)
    print(f"🛑 TOTAL CHECKS : {check_count}")
    print(f"🔥 TOTAL AGRO   : {bet_count}")
    
    if check_count == 0 or check_count < (bet_count * 0.1):
        print("\n🚨 DIAGNOSTIC : LES CHECKS SONT ABSENTS DE LA BASE !")
        print("   Le problème ne vient pas du calcul, mais de l'IMPORT (Parser).")
        print("   Il faut relancer le 'fast_import.py' (celui qui relit le Raw History) avec un parser corrigé.")
    else:
        print("\n✅ Les checks sont là. Le problème vient du script de stats V11.")

    db.close()

if __name__ == "__main__":
    investigate_fishhhland()
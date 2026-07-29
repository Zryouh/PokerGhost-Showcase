from sqlalchemy import text
from database import SessionLocal

def investigate_streets():
    db = SessionLocal()
    print("\n" + "="*60)
    print("🕵️‍♂️ ENQUÊTE : SUR QUELLE RUE SONT LES CHECKS ?")
    print("="*60)

    # On regarde la répartition des CHECKS par Street pour Fishhhland
    sql = text("""
        SELECT street, COUNT(*) 
        FROM actions 
        WHERE player_name = 'Fishhhland' 
          AND (move = 'CHECK' OR move = 'CHECK') 
        GROUP BY street
    """)
    
    rows = db.execute(sql).fetchall()

    print(f"{'RUE (STREET)':<20} | {'NB CHECKS':<10}")
    print("-" * 35)
    
    total_flop_checks = 0
    
    for r in rows:
        street = r[0]
        count = r[1]
        print(f"{str(street):<20} | {count:<10}")
        
        if street and 'flop' in street.lower():
            total_flop_checks += count

    print("-" * 35)
    print(f"🛑 TOTAL CHECKS SUR LE FLOP : {total_flop_checks}")

    if total_flop_checks < 100:
        print("\n🚨 DIAGNOSTIC : LE PROBLÈME EST TROUVÉ !")
        print("   Les Checks existent mais ne sont PAS marqués 'Flop'.")
        print("   Le Parser a un défaut : il perd le fil de la 'Rue'.")
    else:
        print("\n✅ Les Checks sont bien sur le Flop. Le mystère s'épaissit.")
    
    db.close()

if __name__ == "__main__":
    investigate_streets()
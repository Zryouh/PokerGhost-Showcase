"""
DIAGNOSTIC C-BET : Vérifie les données en base
"""
import sqlite3

# Connexion directe à la DB
db = sqlite3.connect("C:/Dev/PokerStats/poker_ghost_backend/poker_ghost.db")
cursor = db.cursor()

print("="*60)
print("DIAGNOSTIC C-BET FLOP")
print("="*60)

# 1. Valeurs distinctes de street
print("\n1. VALEURS DISTINCTES DE 'street' DANS ACTIONS:")
try:
    cursor.execute("SELECT DISTINCT street FROM actions")
    streets = cursor.fetchall()
    for s in streets:
        print(f"   - '{s[0]}'")
except Exception as e:
    print(f"   ERREUR: {e}")

# 2. Comptage par street
print("\n2. COMPTAGE PAR STREET:")
try:
    cursor.execute("SELECT street, COUNT(*) FROM actions GROUP BY street")
    counts = cursor.fetchall()
    for s, c in counts:
        print(f"   - {s}: {c} actions")
except Exception as e:
    print(f"   ERREUR: {e}")

# 3. Comptage des CHECK par street
print("\n3. ACTIONS 'CHECK' PAR STREET:")
try:
    cursor.execute("SELECT street, COUNT(*) FROM actions WHERE LOWER(move) = 'check' GROUP BY street")
    checks = cursor.fetchall()
    if checks:
        for s, c in checks:
            print(f"   - {s}: {c} checks")
    else:
        print("   ⚠️ AUCUN CHECK TROUVÉ !")
except Exception as e:
    print(f"   ERREUR: {e}")

# 4. Exemple d'une main avec actions Flop
print("\n4. EXEMPLE D'ACTIONS FLOP (10 premières):")
try:
    cursor.execute("""
        SELECT hand_id, player_name, street, move
        FROM actions
        WHERE LOWER(street) LIKE '%flop%'
        LIMIT 10
    """)
    flop_actions = cursor.fetchall()
    if flop_actions:
        for a in flop_actions:
            print(f"   Hand {a[0]}: {a[1]} -> {a[3]} ({a[2]})")
    else:
        print("   ⚠️ AUCUNE ACTION FLOP TROUVÉE !")
except Exception as e:
    print(f"   ERREUR: {e}")

# 5. Stats C-Bet actuelles
print("\n5. TOP 10 JOUEURS PAR OPPORTUNITÉS C-BET:")
try:
    cursor.execute("""
        SELECT name, cbet_flop_made, cbet_flop_opp,
               CASE WHEN cbet_flop_opp > 0
                    THEN ROUND(cbet_flop_made * 100.0 / cbet_flop_opp, 1)
                    ELSE 0 END as cbet_pct
        FROM villains
        WHERE cbet_flop_opp > 10
        ORDER BY cbet_flop_opp DESC
        LIMIT 10
    """)
    cbet_stats = cursor.fetchall()
    for v in cbet_stats:
        print(f"   {v[0]}: {v[1]}/{v[2]} = {v[3]}%")
except Exception as e:
    print(f"   ERREUR: {e}")

# 6. Recherche spécifique : combien de fois l'agresseur check au flop?
print("\n6. EXEMPLE DE MAINS AVEC CHECK AU FLOP:")
try:
    cursor.execute("""
        SELECT hand_id, player_name, move
        FROM actions
        WHERE LOWER(street) LIKE '%flop%' AND LOWER(move) = 'check'
        LIMIT 5
    """)
    flop_checks = cursor.fetchall()
    if flop_checks:
        for a in flop_checks:
            print(f"   Hand {a[0]}: {a[1]} -> {a[2]}")
    else:
        print("   ⚠️ AUCUN CHECK AU FLOP !")
except Exception as e:
    print(f"   ERREUR: {e}")

db.close()
print("\n" + "="*60)

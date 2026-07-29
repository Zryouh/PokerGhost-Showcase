"""
DIAGNOSTIC C-BET V2 : Analyse de mains spécifiques
"""
import sqlite3

db = sqlite3.connect("C:/Dev/PokerStats/poker_ghost_backend/poker_ghost.db")
cursor = db.cursor()

print("="*60)
print("DIAGNOSTIC C-BET V2 : ANALYSE DÉTAILLÉE")
print("="*60)

# Trouver une main où quelqu'un CHECK au flop après avoir été l'agresseur preflop
print("\n1. RECHERCHE D'UNE MAIN OÙ L'AGRESSEUR CHECK AU FLOP...")

# D'abord, trouvons les mains avec un RAISE preflop suivi d'un CHECK flop par le même joueur
cursor.execute("""
    SELECT DISTINCT a1.hand_id, a1.player_name
    FROM actions a1
    JOIN actions a2 ON a1.hand_id = a2.hand_id AND a1.player_name = a2.player_name
    WHERE a1.street = 'Preflop' AND UPPER(a1.move) = 'RAISE'
      AND a2.street = 'Flop' AND UPPER(a2.move) = 'CHECK'
    LIMIT 5
""")
hands_with_aggressor_check = cursor.fetchall()

if hands_with_aggressor_check:
    print(f"   Trouvé {len(hands_with_aggressor_check)} mains!")

    for hand_id, aggressor_name in hands_with_aggressor_check[:2]:
        print(f"\n--- ANALYSE MAIN {hand_id} (Agresseur: {aggressor_name}) ---")

        # Récupérer toutes les actions de cette main
        cursor.execute("""
            SELECT player_name, street, move, id
            FROM actions
            WHERE hand_id = ?
            ORDER BY id
        """, (hand_id,))
        actions = cursor.fetchall()

        print("\n   TOUTES LES ACTIONS (dans l'ordre):")
        for player, street, move, action_id in actions:
            marker = " <-- AGRESSEUR" if player == aggressor_name and move == 'RAISE' else ""
            marker = " <-- CHECK AU FLOP!" if player == aggressor_name and street == 'Flop' and move == 'CHECK' else marker
            print(f"      [{action_id}] {street}: {player} -> {move}{marker}")

        # Identifier le vrai agresseur preflop (dernier à raise)
        print("\n   IDENTIFICATION AGRESSEUR PREFLOP:")
        preflop_actions = [a for a in actions if a[1] == 'Preflop']
        real_aggressor = None
        raise_count = 0
        for player, street, move, _ in preflop_actions:
            if move in ['RAISE', 'ALL-IN']:
                real_aggressor = player
                raise_count += 1
                print(f"      RAISE #{raise_count} par {player}")
        print(f"      => Agresseur final: {real_aggressor}")

        # Analyser le flop
        print("\n   ANALYSE FLOP:")
        flop_actions = [a for a in actions if a[1] == 'Flop']

        if flop_actions:
            first_flop_action = flop_actions[0]
            print(f"      Première action: {first_flop_action[0]} -> {first_flop_action[2]}")

            # Vérifier si l'agresseur est le premier à agir
            if first_flop_action[0] == real_aggressor:
                print(f"      ✅ L'agresseur agit en premier au flop")
                if first_flop_action[2] == 'CHECK':
                    print(f"      ⚠️ L'agresseur CHECK -> Devrait être un ÉCHEC de C-Bet")
                elif first_flop_action[2] in ['BET', 'RAISE', 'ALL-IN']:
                    print(f"      ✅ L'agresseur mise -> C-Bet RÉUSSI")
            else:
                # Vérifier si c'est un donk bet
                if first_flop_action[2] in ['BET', 'RAISE', 'ALL-IN']:
                    print(f"      ❌ DONK BET par {first_flop_action[0]} -> Pas d'opportunité C-Bet")
                else:
                    print(f"      {first_flop_action[0]} check -> L'agresseur agira ensuite")
                    # Trouver l'action de l'agresseur
                    for player, street, move, _ in flop_actions:
                        if player == real_aggressor:
                            print(f"      Action de l'agresseur: {move}")
                            if move == 'CHECK':
                                print(f"      ⚠️ CHECK -> ÉCHEC de C-Bet")
                            else:
                                print(f"      ✅ {move} -> C-Bet RÉUSSI")
                            break
        else:
            print("      ❌ Pas d'actions au flop!")
else:
    print("   ⚠️ Aucune main trouvée où l'agresseur check au flop!")

# 2. Vérifier les statistiques de cbet pour un joueur spécifique
print("\n" + "="*60)
print("2. STATISTIQUES DÉTAILLÉES POUR 'Fishhhland':")
cursor.execute("""
    SELECT name, cbet_flop_made, cbet_flop_opp, total_hands
    FROM villains
    WHERE name = 'Fishhhland'
""")
villain = cursor.fetchone()
if villain:
    print(f"   Nom: {villain[0]}")
    print(f"   Mains totales: {villain[3]}")
    print(f"   C-Bet Made: {villain[1]}")
    print(f"   C-Bet Opp: {villain[2]}")
    print(f"   C-Bet %: {round(villain[1]/villain[2]*100, 1) if villain[2] > 0 else 0}%")

    # Compter combien de fois ce joueur a RAISE preflop puis CHECK flop
    cursor.execute("""
        SELECT COUNT(DISTINCT a1.hand_id)
        FROM actions a1
        JOIN actions a2 ON a1.hand_id = a2.hand_id AND a1.player_name = a2.player_name
        WHERE a1.player_name = 'Fishhhland'
          AND a1.street = 'Preflop' AND UPPER(a1.move) = 'RAISE'
          AND a2.street = 'Flop' AND UPPER(a2.move) = 'CHECK'
    """)
    check_after_raise = cursor.fetchone()[0]
    print(f"\n   Mains où Fishhhland RAISE preflop puis CHECK flop: {check_after_raise}")
    print(f"   => Ce devrait être environ le nombre d'ÉCHECS de C-Bet")

db.close()
print("\n" + "="*60)

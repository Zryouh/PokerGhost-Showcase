#!/usr/bin/env python3
"""
run_backfill_v4.py — Lance backfill_amounts_for_hand_v6() main par main.

Contourne le statement timeout de Supabase (60s) en commitant chaque main
individuellement (autocommit), exactement comme des SELECT manuels dans le
SQL Editor.

Usage :
    python run_backfill_v4.py [--batch 500]

Prérequis :
    pip install psycopg2-binary
    Les fonctions backfill_amounts_for_hand_v6 et extract_hh_from_raw
    doivent être créées (Parties 1+2 de backfill_action_amounts_v6.sql).
"""

import os
import sys
import time


# ---------------------------------------------------------------------------
# Lecture du .env
# ---------------------------------------------------------------------------

def load_env_file(env_path: str) -> dict:
    env = {}
    try:
        with open(env_path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, _, val = line.partition("=")
                env[key.strip()] = val.strip().strip('"').strip("'")
    except FileNotFoundError:
        pass
    return env


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    batch_size = 500
    for i, arg in enumerate(sys.argv[1:]):
        if arg == "--batch" and i + 2 < len(sys.argv):
            batch_size = int(sys.argv[i + 2])

    script_dir = os.path.dirname(os.path.abspath(__file__))
    env_path = os.path.join(script_dir, "..", ".env")
    env = load_env_file(env_path)
    db_url = os.environ.get("DATABASE_URL") or env.get("DATABASE_URL")

    if not db_url:
        print("[ERREUR] DATABASE_URL introuvable dans .env")
        sys.exit(1)

    try:
        import psycopg2
    except ImportError:
        print("[ERREUR] psycopg2 non installé : pip install psycopg2-binary")
        sys.exit(1)

    conn = psycopg2.connect(db_url)
    conn.autocommit = True
    cur = conn.cursor()

    # --- Récupérer les hand_ids à backfiller ---
    print("Récupération des mains à backfiller...", flush=True)
    cur.execute("""
        SELECT DISTINCT a.hand_id
        FROM actions a
        JOIN hands h ON h.id = a.hand_id
        WHERE a.move IN ('BET', 'RAISE', 'CALL', 'ALL-IN', 'POST')
          AND (a.amount IS NULL OR a.amount = 0)
          AND LEFT(h.raw_history, 1) = '{'
          AND (   position('"hh": "'    IN h.raw_history) > 0
               OR position('''hh'': ''' IN h.raw_history) > 0
               OR position('''hh'': "'  IN h.raw_history) > 0
               OR position('"hh": '''   IN h.raw_history) > 0)
        ORDER BY a.hand_id
    """)
    hand_ids = [row[0] for row in cur.fetchall()]
    total_hands = len(hand_ids)
    print(f"  → {total_hands:,} mains à traiter\n", flush=True)

    if total_hands == 0:
        print("Rien à faire.")
        cur.close()
        conn.close()
        return

    # --- Backfill main par main (chaque appel = transaction autocommitée) ---
    t0 = time.time()
    total_updated = 0
    skipped = 0

    def get_connection():
        c = psycopg2.connect(db_url)
        c.autocommit = True
        return c

    for i, hand_id in enumerate(hand_ids, start=1):
        # Reconnexion automatique si le serveur coupe la connexion
        for attempt in range(3):
            try:
                cur.execute("SELECT backfill_amounts_for_hand_v6(%s)", (hand_id,))
                n = cur.fetchone()[0]
                break
            except psycopg2.OperationalError:
                if attempt == 2:
                    raise
                print(f"\n  [reconnexion...] tentative {attempt + 2}/3", flush=True)
                time.sleep(2)
                conn = get_connection()
                cur = conn.cursor()

        total_updated += n
        if n == 0:
            skipped += 1

        if i % batch_size == 0 or i == total_hands:
            elapsed = time.time() - t0
            rate = i / elapsed if elapsed > 0 else 0
            remaining = (total_hands - i) / rate if rate > 0 else 0
            print(
                f"  [{i:>7,}/{total_hands:,}]  "
                f"mis à jour: {total_updated:,}  "
                f"skip(0): {skipped:,}  "
                f"vitesse: {rate:.0f}/s  "
                f"restant: {remaining/60:.1f} min",
                flush=True
            )

    elapsed = time.time() - t0
    print()
    print(f"=== Terminé en {elapsed/60:.1f} min ===")
    print(f"  Mains traitées       : {total_hands:,}")
    print(f"  Montants mis à jour  : {total_updated:,}")
    print(f"  Mains sans match (0) : {skipped:,}")
    print()
    print("Prochaine étape : POST /api/v1/system/regenerate")

    cur.close()
    conn.close()


if __name__ == "__main__":
    main()

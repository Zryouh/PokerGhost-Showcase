#!/usr/bin/env python3
"""
import_recovery_csv.py — Import recovery.csv dans hands_recovery sans psql.

Équivalent de :
    \\COPY hands_recovery (id, raw_history) FROM 'recovery.csv'
      WITH (FORMAT CSV, HEADER, ENCODING 'UTF8');

Lit DATABASE_URL depuis le .env du projet.
Stratégie : COPY FROM STDIN (rapide) avec fallback batch INSERT si PgBouncer refuse.

Usage :
    python import_recovery_csv.py [recovery.csv]

Prérequis :
    pip install psycopg2-binary
    La table hands_recovery doit exister (exécuter PARTIE 1 de data_recovery_final.sql)
"""

import csv
import os
import sys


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
                # Retirer les guillemets optionnels
                val = val.strip().strip('"').strip("'")
                env[key.strip()] = val
    except FileNotFoundError:
        pass
    return env


# ---------------------------------------------------------------------------
# Import via COPY FROM STDIN (méthode rapide)
# ---------------------------------------------------------------------------

def import_via_copy(cur, csv_path: str) -> int:
    """
    Utilise le protocole COPY PostgreSQL pour un import massif.
    Environ 30-60s pour 200K lignes / 200 Mo.
    Peut échouer si PgBouncer est en Transaction Mode strict.
    """
    sql = (
        "COPY hands_recovery (id, raw_history) FROM STDIN "
        "WITH (FORMAT CSV, HEADER, ENCODING 'UTF8')"
    )
    with open(csv_path, "r", encoding="utf-8") as f:
        cur.copy_expert(sql, f)
    cur.execute("SELECT COUNT(*) FROM hands_recovery")
    return cur.fetchone()[0]


# ---------------------------------------------------------------------------
# Import via batch INSERT (méthode compatible PgBouncer)
# ---------------------------------------------------------------------------

def import_via_insert(cur, csv_path: str, batch_size: int = 500) -> int:
    """
    Insère les lignes par lots de batch_size.
    Plus lent (~5-10 min pour 200K lignes) mais fonctionne partout.
    ON CONFLICT DO NOTHING : idempotent (relançable sans risque).
    """
    sql = "INSERT INTO hands_recovery (id, raw_history) VALUES (%s, %s) ON CONFLICT DO NOTHING"

    total = 0
    batch = []

    with open(csv_path, "r", encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        next(reader)  # skip header

        for row in reader:
            if len(row) < 2:
                continue
            batch.append((row[0], row[1]))

            if len(batch) >= batch_size:
                cur.executemany(sql, batch)
                total += len(batch)
                batch = []
                if total % 10_000 == 0:
                    print(f"  ... {total:,} lignes insérées", flush=True)

        if batch:
            cur.executemany(sql, batch)
            total += len(batch)

    return total


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    csv_path = sys.argv[1] if len(sys.argv) > 1 else "recovery.csv"

    # Localiser le .env (remonte d'un niveau depuis migrations/)
    script_dir = os.path.dirname(os.path.abspath(__file__))
    env_path = os.path.join(script_dir, "..", ".env")

    env = load_env_file(env_path)
    db_url = os.environ.get("DATABASE_URL") or env.get("DATABASE_URL")

    if not db_url:
        print("[ERREUR] DATABASE_URL introuvable dans .env ni dans l'environnement.")
        sys.exit(1)

    print("=== import_recovery_csv.py ===")
    print(f"CSV source : {csv_path}")
    masked = db_url[:40] + "..." if len(db_url) > 40 else db_url
    print(f"DB         : {masked}")
    print()

    try:
        import psycopg2
    except ImportError:
        print("[ERREUR] psycopg2 non installé.")
        print("  Installer : pip install psycopg2-binary")
        sys.exit(1)

    conn = psycopg2.connect(db_url)
    conn.autocommit = True
    cur = conn.cursor()

    # Vérifier que la table existe
    cur.execute("""
        SELECT COUNT(*) FROM information_schema.tables
        WHERE table_schema = 'public' AND table_name = 'hands_recovery'
    """)
    if cur.fetchone()[0] == 0:
        print("[ERREUR] La table hands_recovery n'existe pas.")
        print("  Exécuter d'abord PARTIE 1 de data_recovery_final.sql")
        cur.close()
        conn.close()
        sys.exit(1)

    # Vérifier que la table est vide (sécurité)
    cur.execute("SELECT COUNT(*) FROM hands_recovery")
    existing = cur.fetchone()[0]
    if existing > 0:
        print(f"[ATTENTION] hands_recovery contient déjà {existing:,} lignes.")
        print("  Continuer quand même (ON CONFLICT DO NOTHING — idempotent) ? [o/N] ", end="")
        answer = input().strip().lower()
        if answer not in ("o", "oui", "y", "yes"):
            print("Import annulé.")
            cur.close()
            conn.close()
            sys.exit(0)

    # Tentative 1 : COPY FROM STDIN (rapide)
    print("Tentative 1 : COPY FROM STDIN (rapide)...")
    try:
        count = import_via_copy(cur, csv_path)
        print(f"[OK] Import COPY réussi — {count:,} lignes dans hands_recovery")
    except Exception as e:
        print(f"[AVERTISSEMENT] COPY échoué ({e})")
        print("  Bascule vers batch INSERT (compatible PgBouncer)...")
        print()

        # Tentative 2 : batch INSERT
        count = import_via_insert(cur, csv_path)
        cur.execute("SELECT COUNT(*) FROM hands_recovery")
        count_db = cur.fetchone()[0]
        print(f"[OK] Import INSERT réussi — {count:,} lignes insérées, {count_db:,} en DB")

    cur.close()
    conn.close()
    print()
    print("=== Terminé ===")
    print("Prochaine étape : exécuter PARTIE 3 de data_recovery_final.sql")
    print("  (relancer en boucle jusqu'à '0 rows affected')")


if __name__ == "__main__":
    main()

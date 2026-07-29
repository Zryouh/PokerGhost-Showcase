#!/usr/bin/env python3
"""
backfill_showdown_hands.py — Phase 3: Spectral Matrix Backfill

PHASE 1 : Extrait showdown_hands depuis raw_history pour chaque main existante.
          → Met à jour hands.showdown_hands (JSONB) pour toutes les mains.

PHASE 2 : Agrège les showdown_hands pour reconstruire villains.hand_matrix
          depuis zéro (reset complet + rebuild).

Usage:
    python backfill_showdown_hands.py [--batch 500] [--phase 1|2|all]

Prérequis:
    pip install psycopg2-binary
    Avoir exécuté migrations/phase3_showdown_matrix.sql sur Supabase d'abord.
"""

import os
import sys
import ast
import json
import time

# Accès aux modules du backend (parser, stats_service)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from parser import UnibetParser
    from stats_service import cards_to_matrix_key
except ImportError as e:
    print(f"[ERREUR] Import backend : {e}")
    print("Lancez le script depuis le dossier migrations/ ou ajustez sys.path.")
    sys.exit(1)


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
# Utilitaire : extraire le texte brut Unibet depuis raw_history
# ---------------------------------------------------------------------------

def extract_hh(raw_history: str) -> str | None:
    """
    raw_history est une string Python-dict : "{'hid': '...', 'hh': 'Game #...', ...}"
    On récupère la valeur de la clé 'hh'.
    Fallback : si raw_history EST directement un texte de main, on le retourne tel quel.
    """
    if not raw_history:
        return None
    try:
        data = ast.literal_eval(raw_history)
        if isinstance(data, dict):
            hh = data.get("hh") or data.get("hand_history")
            if hh and isinstance(hh, str):
                return hh
    except Exception:
        pass
    # Fallback : le texte brut directement
    stripped = raw_history.lstrip()
    if stripped.startswith(("Game #", "Partie #")):
        return raw_history
    return None


# ---------------------------------------------------------------------------
# PHASE 1 : Backfill hands.showdown_hands
# ---------------------------------------------------------------------------

def phase1(conn, batch_size: int):
    print("\n" + "=" * 60, flush=True)
    print("PHASE 1 : Extraction des showdown_hands", flush=True)
    print("=" * 60, flush=True)

    with conn.cursor() as cur:
        cur.execute("""
            SELECT COUNT(*)
            FROM hands
            WHERE showdown_hands IS NULL
              AND is_empty = FALSE
              AND raw_history IS NOT NULL
              AND LEFT(raw_history, 1) = '{'
        """)
        total = cur.fetchone()[0]

    print(f"  Mains à traiter : {total:,}\n", flush=True)
    if total == 0:
        print("  Rien à faire pour la Phase 1.")
        return 0

    # Récupération des IDs seuls (léger en mémoire même pour 600k mains)
    with conn.cursor() as cur:
        cur.execute("""
            SELECT id
            FROM hands
            WHERE showdown_hands IS NULL
              AND is_empty = FALSE
              AND raw_history IS NOT NULL
              AND LEFT(raw_history, 1) = '{'
            ORDER BY date_played DESC
        """)
        hand_ids = [row[0] for row in cur.fetchall()]

    t0 = time.time()
    processed = 0
    with_showdown = 0
    errors = 0

    for batch_start in range(0, len(hand_ids), batch_size):
        batch_ids = hand_ids[batch_start: batch_start + batch_size]

        # Charger le raw_history pour ce seul batch
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, raw_history FROM hands WHERE id = ANY(%s)",
                (batch_ids,)
            )
            rows = cur.fetchall()

        updates = []  # [(showdown_json, hand_id), ...]

        for hand_id, raw_history in rows:
            hh = extract_hh(raw_history)
            showdown = {}

            if hh:
                try:
                    parsed = UnibetParser(hh).parse()
                    showdown = parsed.get("showdown_hands", {})
                except Exception:
                    errors += 1

            updates.append((json.dumps(showdown), hand_id))
            if showdown:
                with_showdown += 1
            processed += 1

        # Écriture du batch (autocommit → chaque UPDATE est immédiat)
        with conn.cursor() as cur:
            cur.executemany(
                "UPDATE hands SET showdown_hands = %s::jsonb WHERE id = %s",
                updates
            )

        # Progression
        elapsed = time.time() - t0
        rate = processed / elapsed if elapsed > 0 else 0
        remaining = (total - processed) / rate if rate > 0 else 0
        print(
            f"  [{processed:>7,}/{total:,}]  "
            f"showdowns: {with_showdown:,}  "
            f"erreurs: {errors}  "
            f"vitesse: {rate:.0f}/s  "
            f"restant: {remaining / 60:.1f} min",
            flush=True
        )

    elapsed = time.time() - t0
    print(f"\nPhase 1 terminée en {elapsed / 60:.1f} min")
    print(f"  Mains traitées   : {processed:,}")
    print(f"  Avec showdown    : {with_showdown:,} ({with_showdown/processed*100:.1f}%)" if processed else "")
    print(f"  Erreurs de parse : {errors}")
    return with_showdown


# ---------------------------------------------------------------------------
# PHASE 2 : Rebuild villains.hand_matrix
# ---------------------------------------------------------------------------

def phase2(conn, batch_size: int):
    print("\n" + "=" * 60, flush=True)
    print("PHASE 2 : Reconstruction de villains.hand_matrix", flush=True)
    print("=" * 60, flush=True)

    # 2a. Nombre de mains avec des showdown non vides
    with conn.cursor() as cur:
        cur.execute("""
            SELECT COUNT(*)
            FROM hands
            WHERE showdown_hands IS NOT NULL
              AND showdown_hands != '{}'::jsonb
        """)
        total_sd = cur.fetchone()[0]

    print(f"  Mains avec showdown à agréger : {total_sd:,}", flush=True)

    # 2b. Accumulation en mémoire : {villain_name: {"AA": N, "AKs": M, ...}}
    matrix_acc = {}
    processed = 0
    parse_errors = 0
    t0 = time.time()

    with conn.cursor() as cur:
        cur.execute("""
            SELECT id, showdown_hands
            FROM hands
            WHERE showdown_hands IS NOT NULL
              AND showdown_hands != '{}'::jsonb
            ORDER BY date_played DESC
        """)

        rows = cur.fetchmany(batch_size)
        while rows:
            for hand_id, showdown_hands in rows:
                if not showdown_hands:
                    continue
                # showdown_hands est déjà un dict Python (psycopg2 parse le JSONB)
                if isinstance(showdown_hands, str):
                    try:
                        showdown_hands = json.loads(showdown_hands)
                    except Exception:
                        continue

                for player_name, cards_str in showdown_hands.items():
                    if not cards_str or len(cards_str) != 4:
                        continue
                    try:
                        key = cards_to_matrix_key(cards_str[:2], cards_str[2:])
                        if player_name not in matrix_acc:
                            matrix_acc[player_name] = {}
                        matrix_acc[player_name][key] = (
                            matrix_acc[player_name].get(key, 0) + 1
                        )
                    except Exception:
                        parse_errors += 1

                processed += 1

            elapsed = time.time() - t0
            rate = processed / elapsed if elapsed > 0 else 0
            print(
                f"  [{processed:>7,}/{total_sd:,}]  "
                f"villains accumulés: {len(matrix_acc):,}  "
                f"vitesse: {rate:.0f}/s",
                flush=True
            )
            rows = cur.fetchmany(batch_size)

    print(f"\n  Agrégation terminée : {len(matrix_acc):,} villains avec données showdown", flush=True)

    # 2c. Reset complet de hand_matrix sur tous les villains
    print("  Reset hand_matrix sur tous les villains...", flush=True)
    with conn.cursor() as cur:
        cur.execute("UPDATE villains SET hand_matrix = NULL")
    print("  Reset OK.", flush=True)

    # 2d. Écriture batch dans villains
    print("  Écriture en base...", flush=True)
    written = 0
    not_found = 0
    villain_names = list(matrix_acc.keys())

    for batch_start in range(0, len(villain_names), batch_size):
        batch = villain_names[batch_start: batch_start + batch_size]
        updates = [
            (json.dumps(matrix_acc[name]), name)
            for name in batch
        ]
        with conn.cursor() as cur:
            cur.executemany(
                "UPDATE villains SET hand_matrix = %s::jsonb WHERE name = %s",
                updates
            )
            # Compter les lignes réellement mises à jour
            written += cur.rowcount if cur.rowcount >= 0 else len(updates)

    elapsed = time.time() - t0
    print(f"\nPhase 2 terminée en {elapsed / 60:.1f} min")
    print(f"  Mains avec showdown traitées : {processed:,}")
    print(f"  Villains mis à jour          : {written:,}")
    print(f"  Erreurs de conversion cartes : {parse_errors}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    batch_size = 500
    run_phase = "all"

    args = sys.argv[1:]
    i = 0
    while i < len(args):
        if args[i] == "--batch" and i + 1 < len(args):
            batch_size = int(args[i + 1])
            i += 2
        elif args[i] == "--phase" and i + 1 < len(args):
            run_phase = args[i + 1]
            i += 2
        else:
            i += 1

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

    print(f"Connexion à la base... (batch={batch_size}, phase={run_phase})", flush=True)
    conn = psycopg2.connect(db_url)
    conn.autocommit = True  # Commit immédiat après chaque statement (pas de timeout Supabase)

    try:
        if run_phase in ("1", "all"):
            phase1(conn, batch_size)

        if run_phase in ("2", "all"):
            phase2(conn, batch_size)

        print("\n=== Backfill Phase 3 terminé avec succès ===", flush=True)

    except KeyboardInterrupt:
        print("\n[INTERROMPU] Le script a été arrêté. Relancez-le : il est idempotent.")
    finally:
        conn.close()


if __name__ == "__main__":
    main()

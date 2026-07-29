"""
Script de migration SQLite → Supabase (COPY optimisé)
Utilise PostgreSQL COPY pour un transfert ultra-rapide
"""
import sqlite3
import psycopg
from io import StringIO
import csv
import time
from config import settings

# Connexion SQLite (source)
SQLITE_PATH = "poker_ghost.db"

# Connexion Supabase (destination)
SUPABASE_URL = settings.DATABASE_URL

# Colonnes booléennes par table
BOOLEAN_COLUMNS = {
    "hands": ["is_heads_up"],
    "players": ["is_hero"],
    "actions": [],
    "villains": []
}

# Ordre des colonnes pour chaque table (doit matcher le schéma PostgreSQL)
TABLE_COLUMNS = {
    "hands": ["id", "date_played", "game_type", "buy_in", "profit", "raw_history", "is_heads_up", "button_seat"],
    "players": ["id", "hand_id", "name", "seat", "stack", "position", "is_hero", "winnings"],
    "actions": ["id", "hand_id", "player_name", "street", "move", "amount"],
    "villains": ["name", "last_seen", "total_hands", "agg_factor", "note",
                 "hands_3m", "vpip_3m", "pfr_3m", "three_bet_3m", "three_bet_opp_3m",
                 "hands_hu", "vpip_hu", "pfr_hu", "three_bet_hu", "three_bet_opp_hu",
                 "cbet_flop_made", "cbet_flop_opp", "cbet_turn_made", "cbet_turn_opp",
                 "fold_to_cbet_flop", "fold_to_cbet_flop_opp",
                 "cbet_raise_flop_made", "cbet_raise_flop_opp", "cbet_raise_turn_made", "cbet_raise_turn_opp",
                 "cbet_limp_flop_made", "cbet_limp_flop_opp", "cbet_limp_turn_made", "cbet_limp_turn_opp",
                 "hands_btn", "vpip_btn", "pfr_btn", "af_btn", "cbet_btn_made", "cbet_btn_opp", "fold_cb_btn_made", "fold_cb_btn_opp",
                 "hands_sb", "vpip_sb", "pfr_sb", "af_sb", "cbet_sb_made", "cbet_sb_opp", "fold_cb_sb_made", "fold_cb_sb_opp",
                 "hands_bb", "vpip_bb", "pfr_bb", "af_bb", "cbet_bb_made", "cbet_bb_opp", "fold_cb_bb_made", "fold_cb_bb_opp"]
}

def get_sqlite_connection():
    return sqlite3.connect(SQLITE_PATH)

def get_supabase_connection():
    """Connexion directe avec psycopg3"""
    return psycopg.connect(SUPABASE_URL)

def count_records(sqlite_conn, table):
    cursor = sqlite_conn.cursor()
    cursor.execute(f"SELECT COUNT(*) FROM {table}")
    return cursor.fetchone()[0]

def count_supabase_records(pg_conn, table):
    """Compte les enregistrements déjà migrés"""
    try:
        with pg_conn.cursor() as cur:
            cur.execute(f"SELECT COUNT(*) FROM {table}")
            return cur.fetchone()[0]
    except:
        return 0

def convert_value(value, col, bool_cols):
    """Convertit une valeur pour PostgreSQL"""
    if value is None:
        return ""  # NULL en CSV
    if col in bool_cols:
        return "true" if value else "false"
    if isinstance(value, str):
        # Échappe les caractères spéciaux CSV
        return value.replace("\\", "\\\\").replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t")
    return str(value)

def migrate_table_copy(sqlite_conn, pg_conn, table, batch_size=10000):
    """Migre une table avec COPY (ultra-rapide)"""

    columns = TABLE_COLUMNS.get(table)
    if not columns:
        print(f"  ❌ Colonnes non définies pour {table}")
        return 0

    # Vérifie combien sont déjà migrés
    sqlite_count = count_records(sqlite_conn, table)
    supa_count = count_supabase_records(pg_conn, table)

    if supa_count >= sqlite_count:
        print(f"\n[{table}] ✅ Déjà migré ({supa_count:,} enregistrements)")
        return 0

    remaining = sqlite_count - supa_count
    print(f"\n[{table}] Migration de {remaining:,} enregistrements (COPY mode)...")

    bool_cols = BOOLEAN_COLUMNS.get(table, [])
    cols_str = ", ".join(columns)

    # Récupère les données SQLite
    cursor = sqlite_conn.cursor()
    # On sélectionne seulement les colonnes qu'on veut dans l'ordre
    cursor.execute(f"SELECT {cols_str} FROM {table} LIMIT -1 OFFSET {supa_count}")

    count = 0
    start_time = time.time()

    while True:
        rows = cursor.fetchmany(batch_size)
        if not rows:
            break

        # Crée un buffer CSV en mémoire
        buffer = StringIO()
        writer = csv.writer(buffer, delimiter='\t', quoting=csv.QUOTE_MINIMAL)

        for row in rows:
            converted_row = [convert_value(val, columns[i], bool_cols) for i, val in enumerate(row)]
            writer.writerow(converted_row)

        buffer.seek(0)

        # COPY depuis le buffer
        try:
            with pg_conn.cursor() as cur:
                with cur.copy(f"COPY {table} ({cols_str}) FROM STDIN WITH (FORMAT csv, DELIMITER E'\\t', NULL '')") as copy:
                    while data := buffer.read(8192):
                        copy.write(data)
            pg_conn.commit()
        except Exception as e:
            print(f"\n  ⚠️ Erreur COPY: {e}")
            pg_conn.rollback()
            # Fallback: on skip ce batch
            continue

        count += len(rows)
        elapsed = time.time() - start_time
        rate = count / elapsed if elapsed > 0 else 0
        print(f"\r  [{table}] {count + supa_count:,}/{sqlite_count:,} ({(count + supa_count)*100//sqlite_count}%) - {rate:.0f} rows/sec", end="", flush=True)

    elapsed = time.time() - start_time
    print(f"\n  [{table}] ✅ Terminé: +{count:,} en {elapsed:.1f}s")

    return count

def main():
    print("=" * 60)
    print("MIGRATION SQLite → Supabase (COPY Ultra-Rapide)")
    print("=" * 60)

    sqlite_conn = get_sqlite_connection()

    # Test connexion Supabase avec psycopg3
    try:
        pg_conn = get_supabase_connection()
        pg_conn.execute("SELECT 1")
        print("\n✅ Connexion Supabase OK (psycopg3 + COPY)")
    except Exception as e:
        print(f"\n❌ Erreur connexion: {e}")
        return

    # Stats
    print("\n📊 Analyse:")
    tables = ["hands", "players", "actions", "villains"]
    for table in tables:
        try:
            sqlite_count = count_records(sqlite_conn, table)
            supa_count = count_supabase_records(pg_conn, table)
            remaining = sqlite_count - supa_count
            status = "✅" if remaining == 0 else f"🔄 {remaining:,} restants"
            print(f"  - {table}: {sqlite_count:,} SQLite | {supa_count:,} Supabase | {status}")
        except Exception as e:
            print(f"  - {table}: erreur - {e}")

    print("\n⚡ Mode COPY activé (10-100x plus rapide)")
    confirm = input("Continuer? (oui/non): ")
    if confirm.lower() != "oui":
        print("Migration annulée.")
        return

    total_migrated = 0
    start = time.time()

    # Migration dans l'ordre (foreign keys)
    for table in ["hands", "players", "actions", "villains"]:
        try:
            total_migrated += migrate_table_copy(sqlite_conn, pg_conn, table)
        except Exception as e:
            print(f"\n❌ Erreur sur {table}: {e}")
            continue

    elapsed = time.time() - start
    print("\n" + "=" * 60)
    print(f"✅ MIGRATION TERMINÉE!")
    print(f"   Total ajouté: {total_migrated:,} enregistrements")
    print(f"   Durée: {elapsed/60:.1f} minutes")
    print("=" * 60)

    sqlite_conn.close()
    pg_conn.close()

if __name__ == "__main__":
    main()

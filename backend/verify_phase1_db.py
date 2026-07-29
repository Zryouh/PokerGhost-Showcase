"""
Vérifier que les optimisations Phase 1 sont bien appliquées en base
"""
from database import engine
from sqlalchemy import text

def verify_indexes():
    """Vérifier que les index redondants ont été supprimés"""
    print("\n" + "="*60)
    print("VÉRIFICATION INDEX")
    print("="*60)

    with engine.connect() as conn:
        # Lister tous les index sur les tables critiques
        query = text("""
            SELECT
                tablename,
                indexname,
                indexdef
            FROM pg_indexes
            WHERE schemaname = 'public'
                AND tablename IN ('hands', 'villains', 'players', 'actions')
            ORDER BY tablename, indexname;
        """)

        result = conn.execute(query)
        indexes = result.fetchall()

        # Index attendus APRÈS Phase 1
        expected_indexes = {
            'hands': ['hands_pkey', 'idx_hands_owner_date_empty'],
            'villains': ['villains_pkey', 'idx_villains_last_seen'],
            'players': ['players_pkey', 'idx_players_hand_id', 'idx_players_name'],
            'actions': ['actions_pkey', 'idx_actions_hand_id', 'idx_actions_player']
        }

        # Index à NE PLUS voir (supprimés en Phase 1)
        removed_indexes = [
            'idx_hands_owner_date',      # Redondant avec idx_hands_owner_date_empty
            'idx_villains_total_hands',  # Rarement utilisé
            'idx_hands_game_type'        # Pas dans hot path
        ]

        current_indexes = {}
        for row in indexes:
            tablename = row[0]
            indexname = row[1]
            if tablename not in current_indexes:
                current_indexes[tablename] = []
            current_indexes[tablename].append(indexname)

        print("\nIndex actuels par table:")
        for table, indexes_list in current_indexes.items():
            print(f"\n  {table}:")
            for idx in indexes_list:
                # Vérifier si c'est un index supprimé
                if idx in removed_indexes:
                    print(f"    ❌ {idx} (DEVRAIT ÊTRE SUPPRIMÉ)")
                else:
                    print(f"    ✅ {idx}")

        # Vérifier suppressions
        found_removed = [idx for idx in removed_indexes if any(idx in indexes_list for indexes_list in current_indexes.values())]

        if found_removed:
            print(f"\n⚠️  Index non supprimés: {found_removed}")
            print("   → Exécutez: DROP INDEX IF EXISTS " + ", ".join(found_removed))
            return False
        else:
            print("\n✅ Tous les index redondants ont été supprimés")
            return True


def verify_pooling():
    """Vérifier la configuration du pooling"""
    print("\n" + "="*60)
    print("VÉRIFICATION POOLING")
    print("="*60)

    # Vérifier que NullPool est utilisé
    from database import engine as db_engine

    pool_class = db_engine.pool.__class__.__name__

    print(f"\n  Pool class: {pool_class}")

    if pool_class == "NullPool":
        print("  ✅ NullPool configuré (PgBouncer compatible)")
        return True
    else:
        print(f"  ❌ {pool_class} détecté (devrait être NullPool)")
        print("     → Vérifiez database.py ligne 18-25")
        return False


def verify_connection_settings():
    """Vérifier les paramètres de connexion PostgreSQL"""
    print("\n" + "="*60)
    print("VÉRIFICATION PARAMÈTRES CONNEXION")
    print("="*60)

    with engine.connect() as conn:
        # Vérifier statement_timeout
        result = conn.execute(text("SHOW statement_timeout;"))
        timeout = result.fetchone()[0]
        print(f"\n  statement_timeout: {timeout}")

        if "30s" in timeout or "30000" in timeout:
            print("  ✅ statement_timeout configuré (30s)")
        else:
            print("  ⚠️  statement_timeout différent de 30s")

        # Vérifier idle_in_transaction_session_timeout
        result = conn.execute(text("SHOW idle_in_transaction_session_timeout;"))
        idle_timeout = result.fetchone()[0]
        print(f"  idle_in_transaction_session_timeout: {idle_timeout}")

        if "60s" in idle_timeout or "60000" in idle_timeout or "1min" in idle_timeout:
            print("  ✅ idle_in_transaction_session_timeout configuré (60s)")
        else:
            print("  ⚠️  idle_in_transaction_session_timeout différent de 60s")

    return True


def verify_table_stats():
    """Vérifier que ANALYZE a été exécuté"""
    print("\n" + "="*60)
    print("STATISTIQUES TABLES")
    print("="*60)

    with engine.connect() as conn:
        query = text("""
            SELECT
                schemaname,
                tablename,
                n_live_tup as row_count,
                last_analyze,
                last_autoanalyze
            FROM pg_stat_user_tables
            WHERE schemaname = 'public'
                AND tablename IN ('hands', 'villains', 'players', 'actions')
            ORDER BY n_live_tup DESC;
        """)

        result = conn.execute(query)
        stats = result.fetchall()

        print("\n  Table           Rows      Last Analyze")
        print("  " + "-"*50)
        for row in stats:
            tablename = row[1]
            row_count = row[2]
            last_analyze = row[3]
            print(f"  {tablename:15} {row_count:8,}  {last_analyze or 'Never'}")

        # Vérifier si ANALYZE a été fait récemment (< 1 jour)
        from datetime import datetime, timedelta
        recent_analyze = any(
            row[3] and (datetime.now() - row[3]) < timedelta(days=1)
            for row in stats
        )

        if recent_analyze:
            print("\n  ✅ ANALYZE récent détecté")
        else:
            print("\n  ⚠️  ANALYZE pas récent, exécutez:")
            print("     ANALYZE hands;")
            print("     ANALYZE players;")
            print("     ANALYZE actions;")
            print("     ANALYZE villains;")

    return True


def generate_report():
    """Rapport complet"""
    print("""
    ╔════════════════════════════════════════════════════════════╗
    ║     VÉRIFICATION PHASE 1 - OPTIMISATIONS DATABASE          ║
    ╚════════════════════════════════════════════════════════════╝
    """)

    checks = [
        ("Index redondants supprimés", verify_indexes),
        ("NullPool configuré", verify_pooling),
        ("Paramètres connexion", verify_connection_settings),
        ("Statistiques tables", verify_table_stats)
    ]

    results = {}
    for name, check_func in checks:
        try:
            results[name] = check_func()
        except Exception as e:
            print(f"\n❌ Erreur '{name}': {e}")
            results[name] = False

    # Résumé
    print("\n" + "="*60)
    print("RÉSUMÉ VÉRIFICATION")
    print("="*60)

    for name, success in results.items():
        status = "✅" if success else "❌"
        print(f"  {status} {name}")

    passed = sum(1 for v in results.values() if v)
    total = len(results)

    print(f"\n{passed}/{total} vérifications OK")

    if passed == total:
        print("\n🎉 DATABASE PHASE 1 OPTIMISÉE")
        print("   → Prêt pour tests applicatifs (test_phase1_optimizations.py)")
    else:
        print("\n⚠️  Corrections nécessaires")

    return passed == total


if __name__ == "__main__":
    try:
        success = generate_report()
        exit(0 if success else 1)
    except Exception as e:
        print(f"\n❌ Erreur critique: {e}")
        print("\nVérifiez que:")
        print("  1. La base de données est accessible")
        print("  2. Les credentials sont corrects dans .env")
        print("  3. Les migrations ont été exécutées")
        exit(1)

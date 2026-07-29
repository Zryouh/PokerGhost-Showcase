#!/usr/bin/env python3
"""
Script de migration : is_parsed
Version BATCH : Évite les timeouts en traitant 10k mains à la fois

Usage:
  python migrate_is_parsed_batch.py
"""

import sys
import time
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from config import settings

def migrate_is_parsed_batch():
    """Migre is_parsed=True pour les mains avec joueurs (par batch)"""

    print("=" * 70)
    print("🔄 MIGRATION : is_parsed (VERSION BATCH)")
    print("=" * 70)

    # Connexion à la DB
    try:
        engine = create_engine(settings.DATABASE_URL)
        Session = sessionmaker(bind=engine)
        db = Session()
        print("\n✅ Connexion à la base de données établie")
    except Exception as e:
        print(f"\n❌ Erreur de connexion : {e}")
        return False

    try:
        # 1. Vérifier que la colonne is_parsed existe
        result = db.execute(text("""
            SELECT column_name
            FROM information_schema.columns
            WHERE table_name = 'hands' AND column_name = 'is_parsed'
        """))

        if not result.fetchone():
            print("\n❌ ERREUR : La colonne 'is_parsed' n'existe pas encore")
            print("   → Exécutez d'abord : migrations/add_is_parsed_column_v2_batch.sql")
            return False

        print("✅ Colonne 'is_parsed' détectée")

        # 2. Compter les mains à migrer
        result = db.execute(text("""
            SELECT COUNT(*) FROM hands WHERE is_parsed = FALSE
        """))
        total_hands = result.scalar()

        if total_hands == 0:
            print("\n✅ Aucune main à migrer (toutes déjà parsées)")
            return True

        print(f"\n📊 {total_hands} main(s) à traiter...")

        # 3. Migrer par batch
        batch_size = 10000
        total_updated = 0
        batch_num = 0

        while True:
            batch_num += 1
            start_time = time.time()

            print(f"\n🔄 Batch #{batch_num}...")

            # UPDATE par batch (10k à la fois)
            result = db.execute(text(f"""
                UPDATE hands
                SET is_parsed = TRUE
                WHERE id IN (
                    SELECT h.id
                    FROM hands h
                    INNER JOIN players p ON h.id = p.hand_id
                    WHERE h.is_parsed = FALSE
                    LIMIT {batch_size}
                )
            """))

            updated_in_batch = result.rowcount
            db.commit()

            elapsed = time.time() - start_time
            total_updated += updated_in_batch

            print(f"  ✅ {updated_in_batch} main(s) mise(s) à jour en {elapsed:.1f}s")
            print(f"  📈 Progression : {total_updated}/{total_hands} ({total_updated*100//total_hands}%)")

            # Si moins de batch_size mains ont été traitées, on a fini
            if updated_in_batch < batch_size:
                break

            # Petite pause pour ne pas surcharger la DB
            time.sleep(0.5)

        # 4. Statistiques finales
        print("\n" + "=" * 70)
        print("✅ MIGRATION TERMINÉE")
        print("=" * 70)

        result = db.execute(text("""
            SELECT
                COUNT(*) FILTER (WHERE is_parsed = TRUE) as parsed,
                COUNT(*) FILTER (WHERE is_parsed = FALSE) as empty,
                COUNT(*) as total
            FROM hands
        """))

        stats = result.fetchone()
        print(f"\n📊 Statistiques finales :")
        print(f"  - Total mains : {stats[2]}")
        print(f"  - Mains parsées (is_parsed=TRUE) : {stats[0]}")
        print(f"  - Mains vides (is_parsed=FALSE) : {stats[1]}")
        print(f"\n✅ {total_updated} main(s) migrée(s) en {batch_num} batch(s)")

        return True

    except Exception as e:
        print(f"\n❌ Erreur durant la migration : {e}")
        db.rollback()
        return False

    finally:
        db.close()


if __name__ == "__main__":
    print("\n🚀 SCRIPT DE MIGRATION : is_parsed")
    print(f"Base de données : {settings.DATABASE_URL.split('@')[1] if '@' in settings.DATABASE_URL else 'local'}")

    # Confirmation
    print("\n⚠️  ATTENTION : Cette opération va modifier la base de données")
    response = input("Continuer ? (oui/non) : ").strip().lower()

    if response not in ["oui", "o", "yes", "y"]:
        print("\n❌ Migration annulée")
        sys.exit(0)

    # Lancer la migration
    success = migrate_is_parsed_batch()

    if success:
        print("\n✅ Migration réussie !")
        print("\n📝 Prochaines étapes :")
        print("  1. Redémarrer le backend")
        print("  2. Tester /api/v1/history/missing-days")
        print("  3. Vérifier que le temps de réponse est < 100ms")
        sys.exit(0)
    else:
        print("\n❌ Migration échouée")
        sys.exit(1)

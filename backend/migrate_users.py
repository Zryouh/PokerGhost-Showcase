"""
Migration : Ajout du systeme multi-utilisateur (SaaS)
- Cree les tables 'users' et 'user_aliases'
- Ajoute la colonne 'owner_id' a la table 'hands'
- Cree le compte Admin
- Assigne toutes les mains existantes a l'Admin

Usage: python migrate_users.py
"""
import uuid
from datetime import datetime, timedelta
from sqlalchemy import text, inspect
from database import engine, SessionLocal
import models  # Force l'import pour que Base.metadata connaisse les modeles

ADMIN_EMAIL = "admin@pokerghost.com"
ADMIN_LICENSE_DURATION_DAYS = 3650  # 10 ans pour l'admin


def run_migration():
    print("=" * 60)
    print("MIGRATION : Systeme multi-utilisateur")
    print("=" * 60)

    inspector = inspect(engine)
    existing_tables = inspector.get_table_names()

    with engine.begin() as conn:
        # --- 1. Creer les nouvelles tables ---
        if "users" not in existing_tables:
            print("[1/4] Creation table 'users'...")
            conn.execute(text("""
                CREATE TABLE users (
                    id VARCHAR(36) PRIMARY KEY,
                    email VARCHAR UNIQUE NOT NULL,
                    player_id VARCHAR,
                    license_key VARCHAR(36) UNIQUE NOT NULL,
                    fingerprint VARCHAR,
                    status VARCHAR DEFAULT 'ACTIVE',
                    expiration_date TIMESTAMP NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    last_seen TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    is_admin BOOLEAN DEFAULT FALSE
                )
            """))
            conn.execute(text("CREATE INDEX ix_users_email ON users(email)"))
            conn.execute(text("CREATE INDEX ix_users_license_key ON users(license_key)"))
            print("       Table 'users' creee.")
        else:
            print("[1/4] Table 'users' existe deja. Skip.")

        if "user_aliases" not in existing_tables:
            print("[2/4] Creation table 'user_aliases'...")
            conn.execute(text("""
                CREATE TABLE user_aliases (
                    id SERIAL PRIMARY KEY,
                    user_id VARCHAR(36) NOT NULL REFERENCES users(id),
                    pseudo VARCHAR NOT NULL,
                    platform VARCHAR DEFAULT 'unibet',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """))
            conn.execute(text("CREATE INDEX ix_user_aliases_pseudo ON user_aliases(pseudo)"))
            print("       Table 'user_aliases' creee.")
        else:
            print("[2/4] Table 'user_aliases' existe deja. Skip.")

        # --- 2. Ajouter owner_id a hands ---
        hands_columns = [col["name"] for col in inspector.get_columns("hands")]
        if "owner_id" not in hands_columns:
            print("[3/4] Ajout colonne 'owner_id' a 'hands'...")
            conn.execute(text(
                "ALTER TABLE hands ADD COLUMN owner_id VARCHAR(36) REFERENCES users(id)"
            ))
            print("       Colonne 'owner_id' ajoutee.")
        else:
            print("[3/4] Colonne 'owner_id' existe deja. Skip.")

        # --- 3. Creer le compte Admin + assigner les mains ---
        result = conn.execute(text(
            "SELECT id FROM users WHERE email = :email"
        ), {"email": ADMIN_EMAIL})
        admin_row = result.fetchone()

        if not admin_row:
            print("[4/4] Creation compte Admin...")
            admin_id = str(uuid.uuid4())
            admin_license = str(uuid.uuid4())
            conn.execute(text("""
                INSERT INTO users (id, email, license_key, status, expiration_date, is_admin, created_at, last_seen)
                VALUES (:id, :email, :license, 'ACTIVE', :exp, TRUE, :now, :now)
            """), {
                "id": admin_id,
                "email": ADMIN_EMAIL,
                "license": admin_license,
                "exp": datetime.utcnow() + timedelta(days=ADMIN_LICENSE_DURATION_DAYS),
                "now": datetime.utcnow(),
            })
            print(f"       Admin cree : {ADMIN_EMAIL}")
            print(f"       Admin ID   : {admin_id}")
            print(f"       License    : {admin_license}")
        else:
            admin_id = admin_row[0]
            print(f"[4/4] Admin existe deja (ID: {admin_id})")

        # Assigner les mains orphelines a l'admin
        result = conn.execute(text(
            "SELECT COUNT(*) FROM hands WHERE owner_id IS NULL"
        ))
        orphan_count = result.scalar()

        if orphan_count > 0:
            print(f"       Assignation de {orphan_count} mains a l'Admin...")
            conn.execute(text(
                "UPDATE hands SET owner_id = :admin_id WHERE owner_id IS NULL"
            ), {"admin_id": admin_id})
            print(f"       {orphan_count} mains assignees.")
        else:
            print("       Aucune main orpheline.")

    print()
    print("=" * 60)
    print("MIGRATION TERMINEE")
    print("=" * 60)


if __name__ == "__main__":
    run_migration()

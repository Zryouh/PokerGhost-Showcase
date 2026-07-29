"""
MIGRATION DATA & COMPTE PRO (FINAL)

Ce script :
1. Crée le compte utilisateur Pro pour Salah30128@gmail.com
2. Crée le compte Admin avec une clé fixe
3. Migre toutes les mains existantes vers le compte Pro
4. Affiche les clés générées
"""

import sys
import os
from pathlib import Path

# Ajouter le dossier parent au path pour les imports
sys.path.insert(0, str(Path(__file__).parent.parent))

import uuid
import datetime
from sqlalchemy.orm import Session
from database import SessionLocal, engine
from models import User, Hand, Base

# ============================================================
# DÉFINITIONS
# ============================================================
PRO_EMAIL = "Salah30128@gmail.com"
ADMIN_EMAIL = "admin@pokerghost.com"
ADMIN_LICENSE_KEY = "PG-ADMIN-GODMODE"


def migrate_pro_account():
    """Exécute la migration complète"""

    print("=" * 60)
    print(">> MIGRATION DATA & COMPTE PRO")
    print("=" * 60)

    db: Session = SessionLocal()

    try:
        # ============================================================
        # 1. CRÉATION COMPTE PRO (SALAH)
        # ============================================================
        print(f"\n[EMAIL] Verification du compte Pro : {PRO_EMAIL}")

        pro_user = db.query(User).filter(User.email == PRO_EMAIL).first()

        if pro_user:
            print(f"[OK] Compte Pro existe deja (ID: {pro_user.id})")
            pro_id = pro_user.id
            pro_license = pro_user.license_key
        else:
            print("[NEW] Creation du compte Pro...")
            pro_id = str(uuid.uuid4())
            pro_license = str(uuid.uuid4())

            pro_user = User(
                id=pro_id,
                email=PRO_EMAIL,
                license_key=pro_license,
                status="ACTIVE",
                expiration_date=datetime.datetime(2099, 12, 31),
                is_admin=False,
                created_at=datetime.datetime.utcnow(),
                last_seen=datetime.datetime.utcnow()
            )

            db.add(pro_user)
            db.commit()
            print(f"[OK] Compte Pro cree (ID: {pro_id})")

        # ============================================================
        # 2. CRÉATION COMPTE ADMIN
        # ============================================================
        print(f"\n[KEY] Verification du compte Admin : {ADMIN_EMAIL}")

        admin_user = db.query(User).filter(User.email == ADMIN_EMAIL).first()

        if admin_user:
            print(f"[OK] Compte Admin existe deja (ID: {admin_user.id})")
            admin_id = admin_user.id
            # Mettre à jour la license_key si elle est différente
            if admin_user.license_key != ADMIN_LICENSE_KEY:
                admin_user.license_key = ADMIN_LICENSE_KEY
                db.commit()
                print(f"[UPDATE] License key Admin mise a jour")
        else:
            print("[NEW] Creation du compte Admin...")
            admin_id = str(uuid.uuid4())

            admin_user = User(
                id=admin_id,
                email=ADMIN_EMAIL,
                license_key=ADMIN_LICENSE_KEY,
                status="ACTIVE",
                expiration_date=datetime.datetime(2099, 12, 31),
                is_admin=True,
                created_at=datetime.datetime.utcnow(),
                last_seen=datetime.datetime.utcnow()
            )

            db.add(admin_user)
            db.commit()
            print(f"[OK] Compte Admin cree (ID: {admin_id})")

        # ============================================================
        # 3. MIGRATION DES MAINS
        # ============================================================
        print("\n[DATA] Migration des mains...")

        # Compter les mains orphelines
        orphan_hands = db.query(Hand).filter(Hand.owner_id == None).count()
        print(f"   Mains orphelines (owner_id = NULL): {orphan_hands:,}")

        # Compter les mains de l'ancien admin (si différent du compte Pro)
        old_admin_hands = 0
        if admin_id != pro_id:
            old_admin_hands = db.query(Hand).filter(Hand.owner_id == admin_id).count()
            print(f"   Mains de l'ancien admin: {old_admin_hands:,}")

        total_to_migrate = orphan_hands + old_admin_hands
        print(f"   [TOTAL] A migrer: {total_to_migrate:,}")

        # Migration des mains orphelines
        if orphan_hands > 0:
            db.query(Hand).filter(Hand.owner_id == None).update(
                {Hand.owner_id: pro_id},
                synchronize_session=False
            )
            print(f"   [OK] {orphan_hands:,} mains orphelines migrees")

        # Migration des mains de l'ancien admin (si applicable)
        if old_admin_hands > 0:
            db.query(Hand).filter(Hand.owner_id == admin_id).update(
                {Hand.owner_id: pro_id},
                synchronize_session=False
            )
            print(f"   [OK] {old_admin_hands:,} mains admin migrees")

        db.commit()

        # Vérification finale
        pro_hands_count = db.query(Hand).filter(Hand.owner_id == pro_id).count()
        print(f"\n[STATS] Verification finale: {pro_hands_count:,} mains attribuees a {PRO_EMAIL}")

        # ============================================================
        # 4. AFFICHAGE DES CLÉS
        # ============================================================
        print("\n" + "=" * 60)
        print(">> MIGRATION TERMINEE AVEC SUCCES <<")
        print("=" * 60)
        print("\n>> CLES GENEREES :\n")
        print(f"[PRO] COMPTE PRO (Salah)")
        print(f"   Email       : {PRO_EMAIL}")
        print(f"   License Key : {pro_license}")
        print(f"   User ID     : {pro_id}")
        print(f"   Mains       : {pro_hands_count:,}")
        print()
        print(f"[ADMIN] COMPTE ADMIN")
        print(f"   Email       : {ADMIN_EMAIL}")
        print(f"   License Key : {ADMIN_LICENSE_KEY}")
        print(f"   User ID     : {admin_id}")
        print()
        print("=" * 60)

        return {
            "pro": {
                "email": PRO_EMAIL,
                "license_key": pro_license,
                "user_id": pro_id,
                "hands": pro_hands_count
            },
            "admin": {
                "email": ADMIN_EMAIL,
                "license_key": ADMIN_LICENSE_KEY,
                "user_id": admin_id
            }
        }

    except Exception as e:
        print(f"\n[ERROR] ERREUR: {e}")
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    migrate_pro_account()

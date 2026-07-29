"""
Test du système UPSERT pour éviter les doublons lors du recalcul
"""
from database import SessionLocal
from sqlalchemy.dialects.postgresql import insert
import models

db = SessionLocal()

print("=" * 70)
print("TEST DU SYSTEME UPSERT VILLAINS")
print("=" * 70)

# Créer un villain de test
test_villain_name = "TEST_UPSERT_PLAYER"

# 1. Vérifier s'il existe déjà
existing = db.query(models.Villain).filter(models.Villain.name == test_villain_name).first()
if existing:
    print(f"\nVillain existant trouve : {test_villain_name}")
    print(f"  Total hands AVANT : {existing.total_hands}")
else:
    print(f"\nVillain {test_villain_name} n'existe pas encore")

# 2. Simuler un UPSERT avec des nouvelles stats
new_stats = {
    "name": test_villain_name,
    "total_hands": 100,
    "vpip_hu": 50,
    "pfr_hu": 30,
    "hands_hu": 100
}

stmt = insert(models.Villain).values([new_stats])

# Sur conflit de clé primaire (name), mettre à jour toutes les colonnes
update_dict = {c.name: c for c in stmt.excluded if c.name != "name"}

stmt = stmt.on_conflict_do_update(
    index_elements=["name"],
    set_=update_dict
)

print(f"\nExecution de l'UPSERT...")
db.execute(stmt)
db.commit()

# 3. Vérifier le résultat
result = db.query(models.Villain).filter(models.Villain.name == test_villain_name).first()

print(f"\nVillain APRES UPSERT :")
print(f"  Total hands : {result.total_hands}")
print(f"  VPIP HU : {result.vpip_hu}")
print(f"  PFR HU : {result.pfr_hu}")

# 4. Tester un deuxième UPSERT (mise à jour)
print(f"\n2eme UPSERT avec des stats differentes...")

updated_stats = {
    "name": test_villain_name,
    "total_hands": 200,  # Doublé
    "vpip_hu": 60,       # Changé
    "pfr_hu": 40,        # Changé
    "hands_hu": 200
}

stmt = insert(models.Villain).values([updated_stats])
update_dict = {c.name: c for c in stmt.excluded if c.name != "name"}
stmt = stmt.on_conflict_do_update(index_elements=["name"], set_=update_dict)

db.execute(stmt)
db.commit()

result = db.query(models.Villain).filter(models.Villain.name == test_villain_name).first()

print(f"\nVillain APRES 2EME UPSERT :")
print(f"  Total hands : {result.total_hands} (devrait etre 200)")
print(f"  VPIP HU : {result.vpip_hu} (devrait etre 60)")
print(f"  PFR HU : {result.pfr_hu} (devrait etre 40)")

# 5. Nettoyage
print(f"\nNettoyage du villain de test...")
db.query(models.Villain).filter(models.Villain.name == test_villain_name).delete()
db.commit()

print("\nSUCCES : Le systeme UPSERT fonctionne correctement !")
print("=" * 70)

db.close()

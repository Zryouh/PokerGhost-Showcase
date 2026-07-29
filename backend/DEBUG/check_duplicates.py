from database import SessionLocal
import models

db = SessionLocal()

# IDs des mains qu'on voit dans les logs récents
test_ids = ['1351319431', '1351319309', '1351319356', '1351319458', '1351319236']

print("=== VERIFICATION DES DOUBLONS ===")
for hid in test_ids:
    existing = db.query(models.Hand).filter(models.Hand.id == hid).first()
    if existing:
        print(f"{hid}: EXISTE DEJA (date={existing.date_played})")
    else:
        print(f"{hid}: N'EXISTE PAS")

# Compte combien de mains 1351 on a au total
count_1351 = db.query(models.Hand).filter(models.Hand.id.like('1351%')).count()
print(f"\nTotal mains 1351xxxxxx dans la BDD: {count_1351}")

db.close()

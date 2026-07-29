from database import SessionLocal
import models

db = SessionLocal()

# Compte avant
total_before = db.query(models.Hand).count()
players_before = db.query(models.Player).count()
actions_before = db.query(models.Action).count()

print(f"AVANT : {total_before} mains, {players_before} players, {actions_before} actions")

# Suppression
db.query(models.Action).delete()
db.query(models.Player).delete()
db.query(models.Hand).delete()
db.query(models.Villain).delete()

db.commit()

# Compte apres
total_after = db.query(models.Hand).count()
print(f"APRES : {total_after} mains")
print("\n[OK] Base de donnees reinitialisee !")

db.close()

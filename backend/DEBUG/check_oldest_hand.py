from sqlalchemy.orm import Session
from database import SessionLocal
import models
from datetime import datetime

def check_oldest():
    db = SessionLocal()

    # Récupère la main la plus ancienne
    oldest = db.query(models.Hand).order_by(models.Hand.date_played.asc()).first()

    if oldest:
        print(f"📅 Main la plus ancienne:")
        print(f"   ID: {oldest.id}")
        print(f"   Date: {oldest.date_played}")
        print(f"   Game: {oldest.game_type}")

        # Convertir en timestamp Unix
        try:
            dt = datetime.fromisoformat(oldest.date_played)
            timestamp = int(dt.timestamp())
            print(f"   Timestamp Unix: {timestamp}")
        except:
            print("   (Impossible de calculer le timestamp)")
    else:
        print("❌ Aucune main dans la base")

    db.close()

if __name__ == "__main__":
    check_oldest()

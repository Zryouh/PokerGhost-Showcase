import time
import os
import sys
from sqlalchemy.orm import Session
from database import SessionLocal
import models
from sqlalchemy import func

def monitor():
    db = SessionLocal()
    last_count = -1
    start_time = time.time()
    
    print("📊 INITIALISATION DU MONITORING...")

    while True:
        try:
            # 1. Récupération des métriques
            current_count = db.query(models.Hand).count()
            
            # Date de la main la plus récente importée (pas la date de jeu, mais d'import)
            # On regarde plutôt la date de jeu max et min pour voir la couverture
            min_date = db.query(func.min(models.Hand.date_played)).scalar() or "N/A"
            max_date = db.query(func.max(models.Hand.date_played)).scalar() or "N/A"

            # 2. Affichage
            os.system('cls' if os.name == 'nt' else 'clear')
            
            elapsed = int(time.time() - start_time)
            speed = 0
            if elapsed > 0:
                speed = int(current_count / elapsed)

            print("========================================")
            print("   🕵️‍♂️ POKER GHOST - LIVE MONITOR")
            print("========================================")
            print(f"🃏 TOTAL MAINS    : {current_count}")
            print(f"⏱️ Temps écoulé   : {elapsed} sec")
            print(f"🚀 Vitesse        : ~{speed} mains/sec")
            print("----------------------------------------")
            print(f"📅 Plus ancienne  : {min_date}")
            print(f"📅 Plus récente   : {max_date}")
            print("========================================")
            
            if current_count == last_count and current_count > 0:
                print("⚠️ ATTENTION : Le compteur ne bouge plus !")
            else:
                print("🟢 En cours d'écriture...")

            last_count = current_count
            
            # On ferme et on rouvre pour ne pas garder le cache
            db.close()
            db = SessionLocal()
            
            time.sleep(1)

        except KeyboardInterrupt:
            print("\nArrêt du monitoring.")
            break
        except Exception as e:
            print(f"Erreur: {e}")
            time.sleep(1)

if __name__ == "__main__":
    monitor()
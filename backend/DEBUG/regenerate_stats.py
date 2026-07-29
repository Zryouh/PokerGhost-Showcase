from sqlalchemy.orm import Session
from database import SessionLocal, engine
import models
import stats_service # Le moteur V3 qu'on a codé

# S'assurer que les tables existent
models.Base.metadata.create_all(bind=engine)

def regenerate():
    db = SessionLocal()
    print("🔄 Démarrage de la régénération des profils joueurs...")
    
    # 1. On vide la table Villains pour éviter les doublons/erreurs
    try:
        db.query(models.Villain).delete()
        db.commit()
        print("🗑️ Table 'villains' nettoyée.")
    except Exception as e:
        print(f"⚠️ Pas de nettoyage nécessaire ou erreur: {e}")
        db.rollback()

    # 2. On récupère toutes les mains
    hands = db.query(models.Hand).all()
    total = len(hands)
    print(f"📂 {total} mains trouvées à analyser.")

    if total == 0:
        print("❌ Aucune main dans la base. Lancez le Crawler d'abord.")
        return

    # 3. On recalcule les stats pour chaque main
    count = 0
    for hand in hands:
        try:
            stats_service.update_villain_stats(db, hand.id)
            count += 1
            if count % 100 == 0:
                print(f"   ... {count}/{total} mains traitées")
        except Exception as e:
            print(f"❌ Erreur main {hand.id}: {e}")

    print(f"✅ TERMINÉ ! {count} mains analysées.")
    
    # Vérification
    villain_count = db.query(models.Villain).count()
    print(f"👥 Nombre de joueurs identifiés : {villain_count}")
    
    db.close()

if __name__ == "__main__":
    regenerate()
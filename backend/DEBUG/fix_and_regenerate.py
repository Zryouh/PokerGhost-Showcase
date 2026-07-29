import json
import ast
from sqlalchemy.orm import Session
from database import SessionLocal, engine
import models
from parser import UnibetParser
from stats_service import update_villain_stats

# S'assurer que les tables existent
models.Base.metadata.create_all(bind=engine)

def fix_and_regenerate():
    db = SessionLocal()
    print("🛠️ RÉPARATION ET GÉNÉRATION TOTALE...")
    
    # 1. On vide les tables dépendantes pour repartir propre
    print("🧹 Nettoyage des tables Players, Actions et Villains...")
    db.query(models.Player).delete()
    db.query(models.Action).delete()
    db.query(models.Villain).delete()
    db.commit()

    # 2. On récupère toutes les mains brutes
    hands = db.query(models.Hand).all()
    total = len(hands)
    print(f"📂 {total} mains brutes trouvées. Démarrage du re-parsing...")

    count_fixed = 0
    
    for i, hand in enumerate(hands):
        try:
            # A. Récupération du texte HH
            raw_data_str = hand.raw_history
            if not raw_data_str: continue

            # Le format peut être un dict stringifié ou du JSON
            try:
                # On essaie d'abord en tant que dictionnaire Python stringifié
                data_dict = ast.literal_eval(raw_data_str)
            except:
                try:
                    # Sinon en JSON standard
                    data_dict = json.loads(raw_data_str)
                except:
                    continue
            
            raw_hh = data_dict.get("hh", "")
            if not raw_hh: continue

            # B. Re-Parsing avec le NOUVEAU Parser Bilingue
            parser = UnibetParser(raw_hh)
            parsed = parser.parse()

            # C. Réinsertion des Joueurs et Actions
            # Mise à jour contextuelle de la main
            hand.is_heads_up = (len(parsed["players"]) == 2)
            hand.button_seat = parsed.get("button_seat", 1)

            # Insertion Joueurs
            for p in parsed["players"]:
                db.add(models.Player(
                    hand_id=hand.id,
                    name=p["name"],
                    seat=p["seat"],
                    stack=p["stack"]
                ))

            # Insertion Actions
            for a in parsed["actions"]:
                db.add(models.Action(
                    hand_id=hand.id,
                    player_name=a["player"],
                    street=a["street"],
                    move=a["move"]
                ))
            
            # Sauvegarde intermédiaire des joueurs (Vital pour que update_stats les voie)
            db.commit()

            # D. Calcul des Stats Villain
            update_villain_stats(db, hand.id)
            
            count_fixed += 1
            
            if count_fixed % 100 == 0:
                print(f"   ⚡ {count_fixed}/{total} mains réparées et analysées")

        except Exception as e:
            print(f"❌ Erreur main {hand.id}: {e}")
            db.rollback()

    print(f"✅ OPÉRATION TERMINÉE !")
    print(f"📝 {count_fixed} mains ont été entièrement reconstruites.")
    
    # Vérification finale
    v_count = db.query(models.Villain).count()
    print(f"👥 Nombre de joueurs identifiés : {v_count}")
    
    db.close()

if __name__ == "__main__":
    fix_and_regenerate()
from database import SessionLocal
import models
from parser import UnibetParser
import ast # Pour lire le format texte stocké

def debug():
    db = SessionLocal()
    print("🕵️‍♂️ DIAGNOSTIC DU PARSER...")
    
    # 1. On prend une main qui a une date (donc qui a été touchée par le détail)
    hand = db.query(models.Hand).filter(models.Hand.raw_history.like("%hh%")).first()
    
    if not hand:
        print("❌ Aucune main avec historique textuel (HH) trouvée dans la BDD.")
        return

    print(f"✅ Main trouvée : {hand.id}")
    
    try:
        # La colonne raw_history contient le JSON complet en string. On le convertit.
        # Note: Si c'est stocké en format python string, on utilise ast.literal_eval
        # Si c'est du vrai JSON, json.loads. On tente le plus permissif.
        try:
            data = ast.literal_eval(hand.raw_history)
        except:
            import json
            data = json.loads(hand.raw_history)
            
        raw_text = data.get("hh", "")
        
        print("\n--- 1. TEXTE BRUT REÇU D'UNIBET ---")
        print(raw_text[:300] + "...") # On affiche le début
        print("-----------------------------------")
        
        if not raw_text:
            print("❌ ERREUR : Le champ 'hh' est vide !")
            return

        # 2. Test du Parser actuel
        parser = UnibetParser(raw_text)
        result = parser.parse()
        
        print(f"\n--- 2. RÉSULTAT DU PARSING ---")
        print(f"Joueurs trouvés : {len(result['players'])}")
        print(f"Actions trouvées : {len(result['actions'])}")
        print(f"Bouton (Siège)  : {result.get('button_seat')}")
        
        if len(result['players']) == 0:
            print("\n❌ ÉCHEC : Le parser n'arrive pas à lire les joueurs.")
            print("👉 Vérifie si c'est écrit 'Siège' ou 'Seat' dans le texte brut ci-dessus.")
        else:
            print("\n✅ SUCCÈS : Le parser fonctionne. Le problème vient d'ailleurs.")
            print("Exemple joueur:", result['players'][0])

    except Exception as e:
        print(f"❌ Erreur critique pendant le debug : {e}")

    db.close()

if __name__ == "__main__":
    debug()
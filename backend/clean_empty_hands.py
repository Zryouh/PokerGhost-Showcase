"""
SCRIPT DE NETTOYAGE MANUEL DES MAINS VIDES

Ce script supprime TOUTES les mains vides (sans joueurs) de la base de données.
À utiliser si vous voulez nettoyer immédiatement sans attendre le prochain scan.

ATTENTION : Cette opération est IRRÉVERSIBLE !
"""
from database import SessionLocal
from sqlalchemy import func
import models

def clean_empty_hands():
    db = SessionLocal()
    try:
        print("=" * 70)
        print("NETTOYAGE MANUEL DES MAINS VIDES")
        print("=" * 70)

        # Compter les mains vides
        print("\nRecherche des mains vides...")
        hands_without_players = db.query(models.Hand.id)\
            .outerjoin(models.Player, models.Hand.id == models.Player.hand_id)\
            .filter(models.Player.id == None)\
            .all()

        total_to_delete = len(hands_without_players)

        if total_to_delete == 0:
            print("\nAucune main vide trouvée. Base de données propre !")
            return

        print(f"\n{total_to_delete} mains vides détectées")

        # Demander confirmation
        print("\nATTENTION : Cette opération est IRRÉVERSIBLE !")
        response = input(f"Voulez-vous supprimer ces {total_to_delete} mains ? (oui/non) : ")

        if response.lower() != "oui":
            print("\nNettoyage annulé.")
            return

        # Suppression
        print("\nSuppression en cours...")
        hand_ids_to_delete = [h[0] for h in hands_without_players]

        deleted = db.query(models.Hand)\
            .filter(models.Hand.id.in_(hand_ids_to_delete))\
            .delete(synchronize_session=False)

        db.commit()

        print(f"\nSUCCÈS : {deleted} mains vides supprimées !")

        # Vérification
        remaining = db.query(models.Hand.id)\
            .outerjoin(models.Player, models.Hand.id == models.Player.hand_id)\
            .filter(models.Player.id == None)\
            .count()

        if remaining == 0:
            print("✓ Base de données nettoyée avec succès")
        else:
            print(f"⚠ Il reste encore {remaining} mains vides (possible race condition)")

    except Exception as e:
        print(f"\nERREUR : {e}")
        db.rollback()
    finally:
        db.close()

if __name__ == "__main__":
    clean_empty_hands()

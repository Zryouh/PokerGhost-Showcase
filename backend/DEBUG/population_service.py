from sqlalchemy.orm import Session
from sqlalchemy import func
import models

def get_population_stats(db: Session, game_type: str = "Hexapro"):
    """
    Calcule les statistiques MOYENNES de tous les joueurs (le Field).
    C'est l'intelligence globale que PokerTracker ne peut pas donner.
    """
    print(f"🌍 Calcul des stats de population pour {game_type}...")

    # 1. On récupère toutes les mains de ce type
    # (Optimisation : Dans le futur, on fera ça en SQL pur pour la vitesse)
    hands_query = db.query(models.Hand).filter(models.Hand.game_type.contains(game_type))
    total_hands = hands_query.count()

    if total_hands == 0:
        return {"error": "Pas assez de données"}

    # 2. On compte les actions agressives globales
    # Combien de fois un joueur (n'importe lequel) a misé ou relancé ?
    
    # Compte total des actions Préflop
    total_preflop_actions = db.query(models.Action).filter(
        models.Action.street == "Preflop"
    ).count()

    # Compte des VPIP (Mise volontaire : Call, Bet, Raise)
    vpip_actions = db.query(models.Action).filter(
        models.Action.street == "Preflop",
        models.Action.move.in_(["CALL", "BET", "RAISE", "ALL-IN"])
    ).count()

    # Compte des PFR (Relance : Raise, All-in préflop si ouverture)
    pfr_actions = db.query(models.Action).filter(
        models.Action.street == "Preflop",
        models.Action.move.in_(["RAISE", "ALL-IN"]) # Simplifié pour l'exemple
    ).count()

    # 3. Calcul des % Moyens du Field
    # Attention : C'est une approximation macro. 
    # Pour être précis, il faudrait diviser par le nombre d'opportunités, 
    # mais pour une V1, le ratio sur les actions totales donne une tendance.
    
    # Estimation : En 3-max (Hexapro), il y a 3 joueurs.
    # Donc total_hands * 3 = nombre d'opportunités de jouer une main.
    opportunities = total_hands * 3 

    avg_vpip = (vpip_actions / opportunities) * 100 if opportunities > 0 else 0
    avg_pfr = (pfr_actions / opportunities) * 100 if opportunities > 0 else 0

    return {
        "total_hands_analyzed": total_hands,
        "population_vpip": round(avg_vpip, 1),
        "population_pfr": round(avg_pfr, 1),
        "analysis": f"Sur Unibet {game_type}, le joueur moyen joue {round(avg_vpip, 1)}% des mains."
    }

def get_hero_vs_population(db: Session, hero_name: str):
    """
    Compare le Hero à la Population.
    C'est ça que le client veut voir : "Suis-je trop serré ?"
    """
    pop_stats = get_population_stats(db)
    
    # Récupérer les stats du Villain "Hero" (notre client)
    # Note: On suppose que le client a un pseudo principal enregistré
    hero = db.query(models.Villain).filter(models.Villain.name == hero_name).first()
    
    if not hero:
        return {"error": "Hero non trouvé (joue une main d'abord !)"}

    hero_vpip = (hero.vpip_count / hero.total_hands * 100) if hero.total_hands > 0 else 0
    
    diff = hero_vpip - pop_stats["population_vpip"]
    
    advice = ""
    if diff > 5:
        advice = "Tu es beaucoup plus large (Loose) que la moyenne. Attention aux bluffs."
    elif diff < -5:
        advice = "Tu es trop serré (Nit). Tu rates des occasions de voler les blindes."
    else:
        advice = "Tu joues standard, aligné avec le field."

    return {
        "hero_vpip": round(hero_vpip, 1),
        "population_vpip": pop_stats["population_vpip"],
        "comparison": advice
    }
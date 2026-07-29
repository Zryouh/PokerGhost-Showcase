from sqlalchemy.orm import Session
from sqlalchemy import desc
import models
from datetime import datetime, timedelta

def get_current_table_stats(db: Session):
    """
    MOTEUR V6 LIVE - UNIFIÉ avec get_villain_profile :
    - Fenêtre courte (2 min)
    - Calculs identiques à la Recherche (VPIP, PFR, AF, CBET, FOLD_CB, 3-BET)
    - Affichage du compteur de mains
    """

    # 🔥 V18: Helper enrichi avec sample size (identique à get_villain_profile)
    def calc(val, total):
        """Retourne {pct: X, raw: 'Y / Z'} pour afficher sample size"""
        pct = round((val / (total or 1)) * 100, 0)
        return {"pct": int(pct), "raw": f"{int(val)} / {int(total or 0)}"}

    def calc_af(agg, opp):
        """Aggression Factor : ratio d'actions agressives (pas un pourcentage)"""
        ratio = round(agg / (opp or 1), 2) if opp > 0 else 0
        return {"pct": ratio, "raw": f"{int(agg)} / {int(opp or 0)}"}

    # 1. Fenêtre de temps réduite à 2 minutes (Nettoyage rapide des tables fermées)
    time_window = datetime.now() - timedelta(minutes=2)

    recent_hands = db.query(models.Hand)\
        .filter(models.Hand.date_played >= time_window)\
        .order_by(desc(models.Hand.date_played))\
        .limit(50)\
        .all()

    if not recent_hands:
        return {"active": False, "count": 0, "tables": []}

    active_tables = []
    seen_tables = set()

    for hand in recent_hands:
        current_players = hand.players
        if not current_players: continue

        # Signature unique de la table
        table_sig = "_".join(sorted([p.name for p in current_players]))
        if table_sig in seen_tables: continue
        seen_tables.add(table_sig)

        is_heads_up = (len(current_players) == 2)
        opponents_stats = []

        for player in current_players:
            villain = db.query(models.Villain).filter(models.Villain.name == player.name).first()

            # Structure par défaut (Valeurs à 0)
            p_data = {
                "name": player.name,
                "seat": player.seat,
                "stack": player.stack,
                "hands": 0,
                # Les 5 stats majeures demandées
                "vpip": 0, "pfr": 0, "af": 0, "cbet": 0, "fold_cb": 0,
                # Extra
                "three_bet": 0,
                "note": None,
                "tag": "UNKNOWN", "color": "gray"
            }

            if villain and villain.total_hands > 0:
                p_data["hands"] = villain.total_hands
                p_data["note"] = villain.note

                # 🔥 LOGIQUE UNIFIÉE : Choisir le contexte avec le plus de mains (3-max ou HU)
                use_3m = villain.hands_3m > villain.hands_hu
                hands_context = villain.hands_3m if use_3m else villain.hands_hu
                vpip_count = villain.vpip_3m if use_3m else villain.vpip_hu
                pfr_count = villain.pfr_3m if use_3m else villain.pfr_hu
                three_bet_count = villain.three_bet_3m if use_3m else villain.three_bet_hu
                three_bet_opp = villain.three_bet_opp_3m if use_3m else villain.three_bet_opp_hu

                # Calcul VPIP, PFR, 3-BET (identique à get_villain_profile)
                p_data["vpip"] = calc(vpip_count, hands_context)
                p_data["pfr"] = calc(pfr_count, hands_context)
                p_data["three_bet"] = calc(three_bet_count, three_bet_opp or 1)

                # Calcul AF (Aggression Factor) - Ratio, pas un pourcentage
                p_data["af"] = calc_af(villain.postflop_agg or 0, villain.postflop_opp or 1)

                # Calcul C-Bet & Fold to C-Bet
                p_data["cbet"] = calc(villain.cbet_flop_made, villain.cbet_flop_opp)
                p_data["fold_cb"] = calc(villain.fold_to_cbet_flop, villain.fold_to_cbet_flop_opp)

                # 🔥 V18: Tagging Automatique (avec objets enrichis)
                vpip_pct = p_data["vpip"]["pct"]
                pfr_pct = p_data["pfr"]["pct"]
                if vpip_pct > 50: p_data.update({"tag": "WHALE", "color": "#10b981"})
                elif vpip_pct < 20: p_data.update({"tag": "NIT", "color": "#f59e0b"})
                elif pfr_pct > 20: p_data.update({"tag": "REG", "color": "#ef4444"})
                else: p_data.update({"tag": "FISH", "color": "#06b6d4"})

            opponents_stats.append(p_data)

        opponents_stats.sort(key=lambda x: x['seat'])

        active_tables.append({
            "hand_id": hand.id,
            "game": hand.game_type,
            "time": hand.date_played,
            "players": opponents_stats
        })

    return {
        "active": len(active_tables) > 0,
        "count": len(active_tables),
        "tables": active_tables
    }
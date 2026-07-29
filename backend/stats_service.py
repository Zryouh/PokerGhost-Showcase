from sqlalchemy.orm import Session
import models
from datetime import datetime

# --- CONSTANTES STACK BUCKETS ---
BUCKETS = ["20bb+", "16-20bb", "13-16bb", "10-13bb", "8-10bb", "3-8bb"]

# --- PHASE 3: SPECTRAL MATRIX ---
RANK_ORDER = {'2': 2, '3': 3, '4': 4, '5': 5, '6': 6, '7': 7, '8': 8,
              '9': 9, 'T': 10, 'J': 11, 'Q': 12, 'K': 13, 'A': 14}

def cards_to_matrix_key(c1: str, c2: str) -> str:
    """
    Convertit deux cartes (ex: 'Ah', 'Ks') en clé matrice (ex: 'AKs').
    - Paire  : 'AA', 'KK', ...
    - Suited : 'AKs', 'T9s', ...
    - Offsuit: 'AKo', 'T9o', ...
    La carte la plus haute est toujours en premier.
    """
    r1, s1 = c1[0].upper(), c1[1].lower()
    r2, s2 = c2[0].upper(), c2[1].lower()
    if r1 == r2:
        return r1 + r2
    if RANK_ORDER.get(r1, 0) < RANK_ORDER.get(r2, 0):
        r1, r2, s1, s2 = r2, r1, s2, s1
    return r1 + r2 + ('s' if s1 == s2 else 'o')

def _empty_bucket() -> dict:
    """Compteurs vides pour un bucket de profondeur de tapis."""
    return {
        "hands": 0,
        "vpip": 0, "pfr": 0,
        "three_bet": 0, "three_bet_opp": 0,
        "limp": 0,
        "cbet_flop": 0, "cbet_flop_opp": 0,
        "fold_to_cbet": 0, "fold_to_cbet_opp": 0,
        "postflop_agg": 0, "postflop_opp": 0,
        # Phase 5: Stats avancées Preflop
        "open_shove": 0, "open_shove_opp": 0,
        "open_raise": 0, "open_raise_opp": 0,
        "iso_shove":  0, "iso_shove_opp":  0,
        "iso_raise":  0, "iso_raise_opp":  0,
        # Phase 6: Limp follow-up
        "limp_facing_raise_opp": 0,
        "limp_fold": 0, "limp_call": 0, "limp_reraise": 0, "limp_reshove": 0,
        # Phase 6: BB fold vs shove / fold vs open
        "faced_shove": 0, "faced_open_raise": 0,
        "fold_vs_shove_bb_hu": 0, "fold_vs_open_bb_hu": 0,
        # Phase 6: ISO then fold to 3-bet
        "iso_then_fold_to_3bet": 0, "iso_then_fold_to_3bet_opp": 0,
        # Phase 5: Check-Raise par street
        "xr_flop": 0, "xr_flop_opp": 0,
        "xr_turn": 0, "xr_turn_opp": 0,
        "xr_river": 0, "xr_river_opp": 0,
        # Phase 5: Fold vs Check-Raise par street (perspective du bettor)
        "fold_vs_xr_flop": 0,  "fold_vs_xr_flop_opp": 0,
        "fold_vs_xr_turn": 0,  "fold_vs_xr_turn_opp": 0,
        "fold_vs_xr_river": 0, "fold_vs_xr_river_opp": 0,
        # Phase 6: XR contextuel (limped vs raised pot)
        "xr_flop_limp": 0, "xr_flop_limp_opp": 0,
        "xr_flop_raise": 0, "xr_flop_raise_opp": 0,
        "xr_turn_limp": 0, "xr_turn_limp_opp": 0,
        "xr_turn_raise": 0, "xr_turn_raise_opp": 0,
        "xr_river_limp": 0, "xr_river_limp_opp": 0,
        "xr_river_raise": 0, "xr_river_raise_opp": 0,
        "fold_vs_xr_flop_limp": 0, "fold_vs_xr_flop_limp_opp": 0,
        "fold_vs_xr_flop_raise": 0, "fold_vs_xr_flop_raise_opp": 0,
        "fold_vs_xr_turn_limp": 0, "fold_vs_xr_turn_limp_opp": 0,
        "fold_vs_xr_turn_raise": 0, "fold_vs_xr_turn_raise_opp": 0,
        "fold_vs_xr_river_limp": 0, "fold_vs_xr_river_limp_opp": 0,
        "fold_vs_xr_river_raise": 0, "fold_vs_xr_river_raise_opp": 0,
        # Phase 3: Spectral Matrix — mains vues au showdown dans ce bucket
        "hand_matrix": {},
    }

def get_stack_bucket(stack_chips: float, bb_value: float) -> str:
    """
    Classe un tapis en chips dans son bucket Big Blind (6 buckets).
    """
    if not stack_chips or not bb_value or bb_value <= 0:
        return "20bb+"
    bb_count = stack_chips / bb_value
    if bb_count >= 20: return "20bb+"
    if bb_count >= 16: return "16-20bb"
    if bb_count >= 13: return "13-16bb"
    if bb_count >= 10: return "10-13bb"
    if bb_count >= 8:  return "8-10bb"
    return "3-8bb"


# --- FONCTION UTILITAIRE DE POSITION ---
def get_position(seat, btn_seat, total_players, seats_in_game):
    """
    Calcule la position relative (BTN, SB, BB) :
    - Le dealer (btn_seat) est TOUJOURS le BTN.
    - En HU (2 joueurs) : BTN et BB uniquement (pas de SB).
    - En 3-Max : BTN, SB, BB.
    """
    try:
        if btn_seat not in seats_in_game: return "UNKNOWN"

        btn_idx = seats_in_game.index(btn_seat)
        p_idx = seats_in_game.index(seat)

        # Distance dans le sens des aiguilles d'une montre
        dist = (p_idx - btn_idx) % total_players

        if dist == 0: return "BTN"  # Le dealer est toujours BTN

        # V13 FIX: En HU, il n'y a que BTN et BB (pas de SB)
        if total_players == 2:
            if dist == 1: return "BB"  # En HU, l'autre joueur est BB
        else:
            # 3-Max : 0 = BTN, 1 = SB, 2 = BB
            if dist == 1: return "SB"
            if dist == 2: return "BB"

        return "UNKNOWN"

    except (ValueError, IndexError, TypeError): return "UNKNOWN"


# ================================================================
# BATCH PROCESSING - Analyse en mémoire pure (0 requête DB)
# ================================================================

def _empty_villain_stats():
    """Crée un dictionnaire vide pour accumuler les stats d'un villain."""
    return {
        "total_hands": 0, "last_seen": None,
        "hands_hu": 0, "vpip_hu": 0, "pfr_hu": 0, "three_bet_hu": 0, "three_bet_opp_hu": 0,
        "hands_3m": 0, "vpip_3m": 0, "pfr_3m": 0, "three_bet_3m": 0, "three_bet_opp_3m": 0,

        # V12: Stats post-flop par contexte
        "cbet_flop_made_hu": 0, "cbet_flop_opp_hu": 0, "cbet_flop_made_3m": 0, "cbet_flop_opp_3m": 0,
        "fold_to_cbet_flop_hu": 0, "fold_to_cbet_flop_opp_hu": 0,
        "fold_to_cbet_flop_3m": 0, "fold_to_cbet_flop_opp_3m": 0,
        "postflop_agg_hu": 0, "postflop_opp_hu": 0, "postflop_agg_3m": 0, "postflop_opp_3m": 0,

        "hands_btn": 0, "vpip_btn": 0, "pfr_btn": 0, "postflop_agg_btn": 0, "postflop_opp_btn": 0,
        "cbet_btn_made": 0, "cbet_btn_opp": 0, "fold_cb_btn_made": 0, "fold_cb_btn_opp": 0,
        "hands_sb": 0, "vpip_sb": 0, "pfr_sb": 0, "postflop_agg_sb": 0, "postflop_opp_sb": 0,
        "cbet_sb_made": 0, "cbet_sb_opp": 0, "fold_cb_sb_made": 0, "fold_cb_sb_opp": 0,
        "hands_bb": 0, "vpip_bb": 0, "pfr_bb": 0, "postflop_agg_bb": 0, "postflop_opp_bb": 0,
        "cbet_bb_made": 0, "cbet_bb_opp": 0, "fold_cb_bb_made": 0, "fold_cb_bb_opp": 0,
        "cbet_flop_made": 0, "cbet_flop_opp": 0, "cbet_turn_made": 0, "cbet_turn_opp": 0,
        "cbet_raise_flop_made": 0, "cbet_raise_flop_opp": 0, "cbet_raise_turn_made": 0, "cbet_raise_turn_opp": 0,
        "cbet_limp_flop_made": 0, "cbet_limp_flop_opp": 0, "cbet_limp_turn_made": 0, "cbet_limp_turn_opp": 0,
        "fold_to_cbet_flop": 0, "fold_to_cbet_flop_opp": 0,
        "postflop_agg": 0, "postflop_opp": 0,

        # V13: Stats LIMP par position + HU par position
        "limp_btn": 0, "limp_sb": 0, "limp_bb": 0, "limp_btn_hu": 0,
        # Phase 2: Stack Buckets (peuplés dans analyze_hand_to_dict si bb_value disponible)
        "stats_hu_buckets": {b: _empty_bucket() for b in BUCKETS},
        "stats_3m_buckets": {b: _empty_bucket() for b in BUCKETS},
        "hands_btn_hu": 0, "vpip_btn_hu": 0, "pfr_btn_hu": 0,
        "postflop_agg_btn_hu": 0, "postflop_opp_btn_hu": 0,
        "cbet_btn_hu_made": 0, "cbet_btn_hu_opp": 0,
        "fold_cb_btn_hu_made": 0, "fold_cb_btn_hu_opp": 0,
        "hands_bb_hu": 0, "vpip_bb_hu": 0, "pfr_bb_hu": 0,
        "three_bet_bb_hu": 0, "three_bet_opp_bb_hu": 0,
        "postflop_agg_bb_hu": 0, "postflop_opp_bb_hu": 0,
        "cbet_bb_hu_made": 0, "cbet_bb_hu_opp": 0,
        "fold_cb_bb_hu_made": 0, "fold_cb_bb_hu_opp": 0,
        "fold_vs_steal_bb_hu": 0,
        "fold_vs_shove_bb_hu": 0, "fold_vs_open_bb_hu": 0,
        "faced_shove_bb_hu": 0, "faced_open_raise_bb_hu": 0,
        # Phase 6: Limp follow-up
        "limp_facing_raise_opp": 0,
        "limp_fold": 0, "limp_call": 0, "limp_reraise": 0, "limp_reshove": 0,
        # Phase 6: ISO then fold to 3-bet
        "iso_then_fold_to_3bet": 0, "iso_then_fold_to_3bet_opp": 0,
        # Phase 3: Spectral Matrix globale — {"AA": 5, "AKs": 3, ...}
        "hand_matrix": {},
    }


def analyze_hand_to_dict(hand, results):
    """Analyse une main et accumule les stats dans le dict results. Aucune requête DB."""
    players = hand.players
    actions = hand.actions
    if not players or not actions: return

    is_hu = (len(players) == 2)
    btn_seat = hand.button_seat if hand.button_seat is not None else 1
    seats_in_game = sorted([p.seat for p in players])

    # Valeur de la BB (None si non disponible → bucket désactivé)
    hand_bb = getattr(hand, 'bb_value', None)

    # Stacks de départ (filet de sécurité pour détecter les shoves mal tagués RAISE)
    player_stacks = {p.name: (getattr(p, 'stack', 0) or 0) for p in players}

    # Stats temporaires pour cette main
    hand_stats = { p.name: {
        "is_hu": is_hu,
        "position": get_position(p.seat, btn_seat, len(players), seats_in_game),
        "vpip": 0, "pfr": 0, "3bet": 0, "3bet_opp": 0,
        "limp": 0,  # V13: Flag LIMP (0 ou 1)
        "cbet_type": None,
        "cbet_flop": 0, "cbet_flop_opp": 0,
        "cbet_turn": 0, "cbet_turn_opp": 0,
        "fold_to_cbet": 0, "fold_to_cbet_opp": 0,
        "postflop_agg": 0, "postflop_opp": 0,
        # Phase 2: bucket pour ce joueur dans cette main
        "bucket": get_stack_bucket(getattr(p, 'stack', 0) or 0, hand_bb) if hand_bb else None,
        # Phase 5: Stats avancées
        "open_shove": 0, "open_shove_opp": 0,
        "open_raise": 0, "open_raise_opp": 0,
        "iso_shove":  0, "iso_shove_opp":  0,
        "iso_raise":  0, "iso_raise_opp":  0,
        "xr_flop": 0, "xr_flop_opp": 0,
        "xr_turn": 0, "xr_turn_opp": 0,
        "xr_river": 0, "xr_river_opp": 0,
        "fold_vs_xr_flop": 0,  "fold_vs_xr_flop_opp": 0,
        "fold_vs_xr_turn": 0,  "fold_vs_xr_turn_opp": 0,
        "fold_vs_xr_river": 0, "fold_vs_xr_river_opp": 0,
        # Phase 6: XR contextuel (limped vs raised pot)
        "xr_flop_limp": 0, "xr_flop_limp_opp": 0,
        "xr_flop_raise": 0, "xr_flop_raise_opp": 0,
        "xr_turn_limp": 0, "xr_turn_limp_opp": 0,
        "xr_turn_raise": 0, "xr_turn_raise_opp": 0,
        "xr_river_limp": 0, "xr_river_limp_opp": 0,
        "xr_river_raise": 0, "xr_river_raise_opp": 0,
        "fold_vs_xr_flop_limp": 0, "fold_vs_xr_flop_limp_opp": 0,
        "fold_vs_xr_flop_raise": 0, "fold_vs_xr_flop_raise_opp": 0,
        "fold_vs_xr_turn_limp": 0, "fold_vs_xr_turn_limp_opp": 0,
        "fold_vs_xr_turn_raise": 0, "fold_vs_xr_turn_raise_opp": 0,
        "fold_vs_xr_river_limp": 0, "fold_vs_xr_river_limp_opp": 0,
        "fold_vs_xr_river_raise": 0, "fold_vs_xr_river_raise_opp": 0,
        # Phase 6: BB context — what type of open did BB face?
        "faced_shove": 0, "faced_open_raise": 0,
        # Phase 6: Limp follow-up
        "limp_facing_raise_opp": 0,
        "limp_fold": 0, "limp_call": 0, "limp_reraise": 0, "limp_reshove": 0,
        # Phase 6: ISO then fold to 3-bet
        "iso_then_fold_to_3bet": 0, "iso_then_fold_to_3bet_opp": 0,
        # Phase 3: clé matrice pour cette main (None si pas de showdown)
        "showdown_key": None,
    } for p in players }

    # --- 1. PRÉ-FLOP ---
    last_aggressor = None
    raises_count = 0
    limpers_count = 0  # Phase 5: nb de limpers avant l'action courante
    is_limped_pot = True

    for action in actions:
        if action.street not in ("Preflop", "PREFLOP"): continue
        p_name = action.player_name
        if not action.move or p_name not in hand_stats: continue
        move = action.move.upper()

        # --- CORRECTION CRITIQUE VPIP/PFR ---

        # 1. PFR STRICT : Uniquement RAISE ou ALL-IN.
        # ON RETIRE "BET" car sur Unibet, "BETS" est souvent un Limp (Call).
        # IMPORTANT : Chercher "ALL-IN" et non "ALL" (sinon "CALL" matche !)
        is_pfr_action = any(x in move for x in ("RAISE", "ALL-IN"))

        # 2. VPIP LARGE : PFR + CALL + BET (Limp)
        is_vpip_action = is_pfr_action or any(x in move for x in ("CALL", "BET"))

        # 3. V17: LIMP DETECTION - LOGIQUE UNIVERSELLE (3-MAX & HEADS-UP)
        # ═════════════════════════════════════════════════════════════════
        # OBJECTIF MATHÉMATIQUE : VPIP = PFR + LIMP + COLD CALL
        #
        # Un LIMP = Entrer volontairement dans le pot en payant la BB (sans raise avant)
        #
        # RÈGLES UNIVERSELLES:
        #   ✓ Heads-Up (2 joueurs):
        #       - BTN peut "complete" (compléter de SB à BB) = LIMP
        #       - BB ne peut JAMAIS limp (déjà dans le pot)
        #
        #   ✓ 3-Max (3 joueurs):
        #       - BTN peut limp (premier à parler)
        #       - SB peut limp/complete (après BTN fold ou limp)
        #       - BB ne peut JAMAIS limp (déjà dans le pot, elle CHECK)
        #
        # ACTIONS COMPTÉES: CALL ou BET (sans raise préalable)
        # EXCLUT: RAISE, ALL-IN, actions après un raise, position BB
        # ═════════════════════════════════════════════════════════════════

        player_position = hand_stats[p_name]["position"]

        # Étape 1: Type d'action (CALL/BET, pas RAISE/ALL-IN)
        is_limp_action_type = (
            ("CALL" in move or "BET" in move) and
            not is_pfr_action and
            raises_count == 0 and
            hand_stats[p_name]["pfr"] == 0
        )

        # Étape 2: Position autorisée (JAMAIS la BB, BTN en HU, BTN/SB en 3-Max)
        if player_position == "BB":
            # RÈGLE ABSOLUE: La BB ne peut JAMAIS limp (elle est déjà dedans)
            can_limp_from_position = False
        elif is_hu:
            # Heads-Up: SEULEMENT le BTN peut complete
            can_limp_from_position = (player_position == "BTN")
        else:
            # 3-Max: BTN et SB peuvent limp (BB exclu ci-dessus)
            can_limp_from_position = (player_position in ("BTN", "SB"))

        # Résultat final
        is_limp_action = is_limp_action_type and can_limp_from_position

        # Exclusion absolue des Blindes
        if "POST" in move: continue

        # Phase 5 : Open Shove / ISO Shove
        # is_all_in : tag ALL-IN du parser OU montant >= stack de départ (filet pour données legacy)
        is_all_in = (
            "ALL-IN" in move or (
                is_pfr_action and
                action.amount > 0 and
                player_stacks.get(p_name, 0) > 0 and
                action.amount >= player_stacks[p_name] * 0.95
            )
        )

        # État du pot AVANT l'action courante (raises_count et limpers_count non encore mis à jour)
        if raises_count == 0 and limpers_count == 0:
            hand_stats[p_name]["open_shove_opp"] = 1
            hand_stats[p_name]["open_raise_opp"] = 1
            if is_all_in:
                hand_stats[p_name]["open_shove"] = 1
            elif is_pfr_action:
                hand_stats[p_name]["open_raise"] = 1
        elif raises_count >= 1 or limpers_count >= 1:
            hand_stats[p_name]["iso_shove_opp"] = 1
            hand_stats[p_name]["iso_raise_opp"] = 1
            if is_all_in:
                hand_stats[p_name]["iso_shove"] = 1
            elif is_pfr_action:
                hand_stats[p_name]["iso_raise"] = 1

        # Application des stats
        if is_limp_action and hand_stats[p_name]["limp"] == 0:
            hand_stats[p_name]["limp"] = 1
            limpers_count += 1  # Phase 5: mise à jour après le limp détecté  # Premier limp du joueur

        if is_vpip_action:
            hand_stats[p_name]["vpip"] = 1

        if is_pfr_action:
            hand_stats[p_name]["pfr"] = 1
            last_aggressor = p_name
            raises_count += 1
            is_limped_pot = False
            if raises_count >= 2:
                hand_stats[p_name]["3bet"] = 1

        if raises_count >= 1 and not is_pfr_action:
            # Si quelqu'un a relancé avant, et que je n'ai pas relancé (donc j'ai Call), c'est une opportunité de 3Bet manquée
            hand_stats[p_name]["3bet_opp"] = 1

    if last_aggressor:
        hand_stats[last_aggressor]["cbet_type"] = "LIMP" if is_limped_pot else "RAISE"

    # --- 1B. PROPAGATION BTN→BB : faced_shove / faced_open_raise (HU only) ---
    if is_hu:
        for p_name, s in hand_stats.items():
            if s["position"] == "BB":
                # Find the BTN player
                for other_name, other_s in hand_stats.items():
                    if other_s["position"] == "BTN":
                        if other_s["open_shove"] == 1:
                            s["faced_shove"] = 1
                        elif other_s["open_raise"] == 1:
                            s["faced_open_raise"] = 1
                        break
                break

    # --- 1C. LIMP FOLLOW-UP : re-scan preflop pour les limpers ---
    for p_name, s in hand_stats.items():
        if s["limp"] != 1:
            continue
        # Find actions of this player AFTER their limp
        found_limp = False
        for action in actions:
            if action.street not in ("Preflop", "PREFLOP"):
                continue
            if not action.move:
                continue
            a_move = action.move.upper()
            if "POST" in a_move:
                continue
            if action.player_name == p_name:
                if not found_limp:
                    # This is the limp action itself — skip it
                    if ("CALL" in a_move or "BET" in a_move) and "RAISE" not in a_move and "ALL-IN" not in a_move:
                        found_limp = True
                    continue
                # This is a post-limp action by the limper
                if s["limp_facing_raise_opp"] == 1:
                    is_allin_resp = "ALL-IN" in a_move
                    is_raise_resp = "RAISE" in a_move or is_allin_resp
                    if a_move == "FOLD":
                        s["limp_fold"] = 1
                    elif is_raise_resp and is_allin_resp:
                        s["limp_reshove"] = 1
                    elif is_raise_resp:
                        s["limp_reraise"] = 1
                    elif "CALL" in a_move:
                        s["limp_call"] = 1
                break  # Only process first post-limp action
            elif found_limp and action.player_name != p_name:
                # Another player acted after the limp — check if it's a raise
                if "RAISE" in a_move or "ALL-IN" in a_move:
                    s["limp_facing_raise_opp"] = 1

    # --- 1D. ISO THEN FOLD TO 3-BET ---
    for p_name, s in hand_stats.items():
        if s["iso_raise"] != 1:
            continue
        # This player iso-raised (non-allin). Did they face a 3-bet and fold?
        found_iso = False
        faced_3bet = False
        for action in actions:
            if action.street not in ("Preflop", "PREFLOP"):
                continue
            if not action.move:
                continue
            a_move = action.move.upper()
            if "POST" in a_move:
                continue
            if action.player_name == p_name:
                if not found_iso and ("RAISE" in a_move or "ALL-IN" in a_move):
                    found_iso = True
                    continue
                if found_iso and faced_3bet:
                    s["iso_then_fold_to_3bet_opp"] = 1
                    if a_move == "FOLD":
                        s["iso_then_fold_to_3bet"] = 1
                    break
            elif found_iso and ("RAISE" in a_move or "ALL-IN" in a_move):
                faced_3bet = True

    # --- 2. FLOP (C-Bet) ---
    aggressor_acted_flop = False
    if last_aggressor:
        for action in actions:
            if action.street not in ("Flop", "FLOP"): continue
            p_name = action.player_name
            if not action.move or p_name not in hand_stats: continue
            move = action.move.upper()

            if p_name == last_aggressor and not aggressor_acted_flop:
                hand_stats[p_name]["cbet_flop_opp"] = 1
                if any(x in move for x in ("BET", "RAISE", "ALL-IN")) and "POST" not in move:
                    hand_stats[p_name]["cbet_flop"] = 1
                aggressor_acted_flop = True

            if aggressor_acted_flop and hand_stats[last_aggressor].get("cbet_flop") == 1:
                if p_name != last_aggressor:
                    hand_stats[p_name]["fold_to_cbet_opp"] = 1
                    if move == "FOLD":
                        hand_stats[p_name]["fold_to_cbet"] = 1

    # --- 3. TURN (C-Bet Turn) ---
    aggressor_acted_turn = False
    if last_aggressor and hand_stats[last_aggressor].get("cbet_flop") == 1:
        for action in actions:
            if action.street not in ("Turn", "TURN"): continue
            p_name = action.player_name
            if not action.move or p_name not in hand_stats: continue
            move = action.move.upper()

            if p_name == last_aggressor and not aggressor_acted_turn:
                hand_stats[p_name]["cbet_turn_opp"] = 1
                if any(x in move for x in ("BET", "RAISE", "ALL-IN")) and "POST" not in move:
                    hand_stats[p_name]["cbet_turn"] = 1
                aggressor_acted_turn = True

    # --- 4. XR (Check-Raise) et Fold vs XR ---
    for street_key, street_aliases in [
        ("flop",  {"Flop", "FLOP"}),
        ("turn",  {"Turn", "TURN"}),
        ("river", {"River", "RIVER", "Rivière"}),
    ]:
        checked_players   = set()  # Ont check sur cette street
        players_with_xr_opp = set()  # Ont check + été bet into → peuvent XR
        active_bettors    = set()  # Ont bet sans avoir check → peuvent subir fold_vs_xr
        bettors_facing_xr = set()  # Ont reçu xr_opp et attendent le fold éventuel

        for action in actions:
            if action.street not in street_aliases: continue
            pname = action.player_name
            if not action.move or pname not in hand_stats: continue
            move = action.move.upper()
            if "POST" in move: continue

            # Phase 6: Contextual suffix for limped/raised pot
            pot_ctx = "limp" if is_limped_pot else "raise"

            if move == "CHECK":
                checked_players.add(pname)

            elif any(x in move for x in ("BET", "RAISE", "ALL-IN")):
                if pname in players_with_xr_opp:
                    # ✅ CHECK-RAISE confirmé
                    players_with_xr_opp.discard(pname)
                    hand_stats[pname][f"xr_{street_key}"] += 1
                    hand_stats[pname][f"xr_{street_key}_{pot_ctx}"] += 1
                    # Les bettors actifs reçoivent fold_vs_xr_opp
                    for bettor in active_bettors:
                        hand_stats[bettor][f"fold_vs_xr_{street_key}_opp"] += 1
                        hand_stats[bettor][f"fold_vs_xr_{street_key}_{pot_ctx}_opp"] += 1
                        bettors_facing_xr.add(bettor)
                    active_bettors.clear()
                else:
                    # Mise/relance normale : les checkers ont désormais une opp XR
                    for checker in checked_players:
                        hand_stats[checker][f"xr_{street_key}_opp"] += 1
                        hand_stats[checker][f"xr_{street_key}_{pot_ctx}_opp"] += 1
                        players_with_xr_opp.add(checker)
                    checked_players.clear()
                    active_bettors.add(pname)

            elif move in ("FOLD", "CALL"):
                players_with_xr_opp.discard(pname)  # Opp XR manquée ou absente
                if pname in bettors_facing_xr:
                    if move == "FOLD":
                        hand_stats[pname][f"fold_vs_xr_{street_key}"] += 1
                        hand_stats[pname][f"fold_vs_xr_{street_key}_{pot_ctx}"] += 1
                    bettors_facing_xr.discard(pname)

    # --- 5. AF (Toutes streets post-flop) ---
    for action in actions:
        if action.street not in ("Flop", "FLOP", "Turn", "TURN", "River", "RIVER", "Rivière"): continue
        p_name = action.player_name
        if not action.move or p_name not in hand_stats: continue
        move = action.move.upper()

        if "POST" not in move:
            hand_stats[p_name]["postflop_opp"] += 1
            if any(x in move for x in ("BET", "RAISE", "ALL-IN")):
                hand_stats[p_name]["postflop_agg"] += 1

    # --- 5. PHASE 3: SHOWDOWN — Conversion cartes → clé matrice ---
    showdown_raw = getattr(hand, 'showdown_hands', None) or {}
    for p_name, cards_str in showdown_raw.items():
        if p_name in hand_stats and len(cards_str) == 4:
            try:
                matrix_key = cards_to_matrix_key(cards_str[:2], cards_str[2:])
                hand_stats[p_name]["showdown_key"] = matrix_key
            except (IndexError, KeyError):
                pass

    # --- 6. ACCUMULATION DANS LE DICT GLOBAL (0 requête DB) ---
    hand_date = hand.date_played or datetime.utcnow()

    for name, s in hand_stats.items():
        if name not in results:
            results[name] = _empty_villain_stats()
        v = results[name]

        v["total_hands"] += 1
        v["last_seen"] = hand_date

        # A. HU / 3-Way (VPIP, PFR, 3-Bet)
        if s["is_hu"]:
            v["hands_hu"] += 1; v["vpip_hu"] += s["vpip"]; v["pfr_hu"] += s["pfr"]
            v["three_bet_hu"] += s["3bet"]; v["three_bet_opp_hu"] += s["3bet_opp"]

            # V12: Stats post-flop contextuelles HU
            v["cbet_flop_made_hu"] += s["cbet_flop"]; v["cbet_flop_opp_hu"] += s["cbet_flop_opp"]
            v["fold_to_cbet_flop_hu"] += s["fold_to_cbet"]; v["fold_to_cbet_flop_opp_hu"] += s["fold_to_cbet_opp"]
            v["postflop_agg_hu"] += s["postflop_agg"]; v["postflop_opp_hu"] += s["postflop_opp"]

            # V13: Stats HU par position (BTN et BB uniquement en HU)
            pos = s["position"]
            if pos == "BTN":
                v["hands_btn_hu"] += 1
                v["vpip_btn_hu"] += s["vpip"]
                v["pfr_btn_hu"] += s["pfr"]
                v["limp_btn_hu"] += s["limp"]
                v["postflop_agg_btn_hu"] += s["postflop_agg"]
                v["postflop_opp_btn_hu"] += s["postflop_opp"]
                v["cbet_btn_hu_made"] += s["cbet_flop"]
                v["cbet_btn_hu_opp"] += s["cbet_flop_opp"]
                v["fold_cb_btn_hu_made"] += s["fold_to_cbet"]
                v["fold_cb_btn_hu_opp"] += s["fold_to_cbet_opp"]
            elif pos == "BB":
                v["hands_bb_hu"] += 1
                v["vpip_bb_hu"] += s["vpip"]
                v["pfr_bb_hu"] += s["pfr"]
                v["three_bet_bb_hu"] += s["3bet"]
                v["three_bet_opp_bb_hu"] += s["3bet_opp"]
                v["postflop_agg_bb_hu"] += s["postflop_agg"]
                v["postflop_opp_bb_hu"] += s["postflop_opp"]
                v["cbet_bb_hu_made"] += s["cbet_flop"]
                v["cbet_bb_hu_opp"] += s["cbet_flop_opp"]
                v["fold_cb_bb_hu_made"] += s["fold_to_cbet"]
                v["fold_cb_bb_hu_opp"] += s["fold_to_cbet_opp"]
                # Track shove/open-raise opportunities regardless of BB's action
                if s["faced_shove"]:
                    v["faced_shove_bb_hu"] += 1
                elif s["faced_open_raise"]:
                    v["faced_open_raise_bb_hu"] += 1
                # Fold vs Steal : Si BB ne raise pas et ne défend pas (vpip=0)
                if s["vpip"] == 0 and s["3bet_opp"] > 0:
                    v["fold_vs_steal_bb_hu"] += 1
                    if s["faced_shove"]:
                        v["fold_vs_shove_bb_hu"] += 1
                    elif s["faced_open_raise"]:
                        v["fold_vs_open_bb_hu"] += 1
        else:
            v["hands_3m"] += 1; v["vpip_3m"] += s["vpip"]; v["pfr_3m"] += s["pfr"]
            v["three_bet_3m"] += s["3bet"]; v["three_bet_opp_3m"] += s["3bet_opp"]

            # V12: Stats post-flop contextuelles 3-Max
            v["cbet_flop_made_3m"] += s["cbet_flop"]; v["cbet_flop_opp_3m"] += s["cbet_flop_opp"]
            v["fold_to_cbet_flop_3m"] += s["fold_to_cbet"]; v["fold_to_cbet_flop_opp_3m"] += s["fold_to_cbet_opp"]
            v["postflop_agg_3m"] += s["postflop_agg"]; v["postflop_opp_3m"] += s["postflop_opp"]

        # B. Position (tous contextes)
        pos = s["position"]
        if pos == "BTN":
            v["hands_btn"] += 1; v["vpip_btn"] += s["vpip"]; v["pfr_btn"] += s["pfr"]
            v["limp_btn"] += s["limp"]  # V13: LIMP tracking
            v["postflop_agg_btn"] += s["postflop_agg"]; v["postflop_opp_btn"] += s["postflop_opp"]
            v["cbet_btn_made"] += s["cbet_flop"]; v["cbet_btn_opp"] += s["cbet_flop_opp"]
            v["fold_cb_btn_made"] += s["fold_to_cbet"]; v["fold_cb_btn_opp"] += s["fold_to_cbet_opp"]
        elif pos == "SB":
            v["hands_sb"] += 1; v["vpip_sb"] += s["vpip"]; v["pfr_sb"] += s["pfr"]
            v["limp_sb"] += s["limp"]  # V13: LIMP tracking
            v["postflop_agg_sb"] += s["postflop_agg"]; v["postflop_opp_sb"] += s["postflop_opp"]
            v["cbet_sb_made"] += s["cbet_flop"]; v["cbet_sb_opp"] += s["cbet_flop_opp"]
            v["fold_cb_sb_made"] += s["fold_to_cbet"]; v["fold_cb_sb_opp"] += s["fold_to_cbet_opp"]
        elif pos == "BB":
            v["hands_bb"] += 1; v["vpip_bb"] += s["vpip"]; v["pfr_bb"] += s["pfr"]
            v["limp_bb"] += s["limp"]  # V13: LIMP tracking
            v["postflop_agg_bb"] += s["postflop_agg"]; v["postflop_opp_bb"] += s["postflop_opp"]
            v["cbet_bb_made"] += s["cbet_flop"]; v["cbet_bb_opp"] += s["cbet_flop_opp"]
            v["fold_cb_bb_made"] += s["fold_to_cbet"]; v["fold_cb_bb_opp"] += s["fold_to_cbet_opp"]

        # C. C-Bet Contextuel
        if s["cbet_type"] == "RAISE":
            v["cbet_raise_flop_made"] += s["cbet_flop"]; v["cbet_raise_flop_opp"] += s["cbet_flop_opp"]
            v["cbet_raise_turn_made"] += s["cbet_turn"]; v["cbet_raise_turn_opp"] += s["cbet_turn_opp"]
        elif s["cbet_type"] == "LIMP":
            v["cbet_limp_flop_made"] += s["cbet_flop"]; v["cbet_limp_flop_opp"] += s["cbet_flop_opp"]
            v["cbet_limp_turn_made"] += s["cbet_turn"]; v["cbet_limp_turn_opp"] += s["cbet_turn_opp"]

        # D. C-Bet Global
        v["cbet_flop_made"] += s["cbet_flop"]; v["cbet_flop_opp"] += s["cbet_flop_opp"]
        v["cbet_turn_made"] += s["cbet_turn"]; v["cbet_turn_opp"] += s["cbet_turn_opp"]
        v["fold_to_cbet_flop"] += s["fold_to_cbet"]; v["fold_to_cbet_flop_opp"] += s["fold_to_cbet_opp"]

        # E. AF Global
        v["postflop_agg"] += s["postflop_agg"]; v["postflop_opp"] += s["postflop_opp"]

        # E2. Limp follow-up
        v["limp_facing_raise_opp"] += s["limp_facing_raise_opp"]
        v["limp_fold"] += s["limp_fold"]; v["limp_call"] += s["limp_call"]
        v["limp_reraise"] += s["limp_reraise"]; v["limp_reshove"] += s["limp_reshove"]

        # E3. ISO then fold to 3-bet
        v["iso_then_fold_to_3bet"] += s["iso_then_fold_to_3bet"]
        v["iso_then_fold_to_3bet_opp"] += s["iso_then_fold_to_3bet_opp"]

        # F. Stack Buckets (Phase 2) — ignoré si bb_value non disponible
        bucket = s.get("bucket")
        if bucket:
            ctx_key = "stats_hu_buckets" if s["is_hu"] else "stats_3m_buckets"
            bv = v[ctx_key][bucket]
            bv["hands"]           += 1
            bv["vpip"]            += s["vpip"]
            bv["pfr"]             += s["pfr"]
            bv["three_bet"]       += s["3bet"]
            bv["three_bet_opp"]   += s["3bet_opp"]
            bv["limp"]            += s["limp"]
            bv["cbet_flop"]       += s["cbet_flop"]
            bv["cbet_flop_opp"]   += s["cbet_flop_opp"]
            bv["fold_to_cbet"]    += s["fold_to_cbet"]
            bv["fold_to_cbet_opp"] += s["fold_to_cbet_opp"]
            bv["postflop_agg"]    += s["postflop_agg"]
            bv["postflop_opp"]    += s["postflop_opp"]
            # Phase 5: Stats avancées
            bv["open_shove"]           += s["open_shove"]
            bv["open_shove_opp"]       += s["open_shove_opp"]
            bv["open_raise"]           += s["open_raise"]
            bv["open_raise_opp"]       += s["open_raise_opp"]
            bv["iso_shove"]            += s["iso_shove"]
            bv["iso_shove_opp"]        += s["iso_shove_opp"]
            bv["iso_raise"]            += s["iso_raise"]
            bv["iso_raise_opp"]        += s["iso_raise_opp"]
            bv["xr_flop"]              += s["xr_flop"]
            bv["xr_flop_opp"]          += s["xr_flop_opp"]
            bv["xr_turn"]              += s["xr_turn"]
            bv["xr_turn_opp"]          += s["xr_turn_opp"]
            bv["xr_river"]             += s["xr_river"]
            bv["xr_river_opp"]         += s["xr_river_opp"]
            bv["fold_vs_xr_flop"]      += s["fold_vs_xr_flop"]
            bv["fold_vs_xr_flop_opp"]  += s["fold_vs_xr_flop_opp"]
            bv["fold_vs_xr_turn"]      += s["fold_vs_xr_turn"]
            bv["fold_vs_xr_turn_opp"]  += s["fold_vs_xr_turn_opp"]
            bv["fold_vs_xr_river"]     += s["fold_vs_xr_river"]
            bv["fold_vs_xr_river_opp"] += s["fold_vs_xr_river_opp"]
            # Phase 6: Limp follow-up
            bv["limp_facing_raise_opp"] += s["limp_facing_raise_opp"]
            bv["limp_fold"]    += s["limp_fold"]
            bv["limp_call"]    += s["limp_call"]
            bv["limp_reraise"] += s["limp_reraise"]
            bv["limp_reshove"] += s["limp_reshove"]
            # Phase 6: BB fold vs shove / fold vs open
            bv["faced_shove"]       += s["faced_shove"]
            bv["faced_open_raise"]  += s["faced_open_raise"]
            if s["is_hu"] and s["position"] == "BB" and s["vpip"] == 0 and s["3bet_opp"] > 0:
                if s["faced_shove"]:
                    bv["fold_vs_shove_bb_hu"] += 1
                elif s["faced_open_raise"]:
                    bv["fold_vs_open_bb_hu"] += 1
            # Phase 6: ISO then fold to 3-bet
            bv["iso_then_fold_to_3bet"]     += s["iso_then_fold_to_3bet"]
            bv["iso_then_fold_to_3bet_opp"] += s["iso_then_fold_to_3bet_opp"]
            # Phase 6: XR contextuel (limped vs raised pot)
            for _sk in ("flop", "turn", "river"):
                for _ctx in ("limp", "raise"):
                    bv[f"xr_{_sk}_{_ctx}"]             += s[f"xr_{_sk}_{_ctx}"]
                    bv[f"xr_{_sk}_{_ctx}_opp"]         += s[f"xr_{_sk}_{_ctx}_opp"]
                    bv[f"fold_vs_xr_{_sk}_{_ctx}"]     += s[f"fold_vs_xr_{_sk}_{_ctx}"]
                    bv[f"fold_vs_xr_{_sk}_{_ctx}_opp"] += s[f"fold_vs_xr_{_sk}_{_ctx}_opp"]
            # Phase 3: Spectral Matrix dans le bucket
            sd_key = s.get("showdown_key")
            if sd_key:
                bv["hand_matrix"][sd_key] = bv["hand_matrix"].get(sd_key, 0) + 1

        # G. Hand Matrix globale (Phase 3)
        sd_key = s.get("showdown_key")
        if sd_key:
            v["hand_matrix"][sd_key] = v["hand_matrix"].get(sd_key, 0) + 1


# ================================================================
# LEGACY - Mise à jour individuelle (utilisé pendant le jeu live)
# ================================================================

def update_villain_stats(db: Session, hand_id: str):
    hand = db.query(models.Hand).filter(models.Hand.id == hand_id).first()
    if not hand: return

    # On réutilise le batch engine avec un dict temporaire
    results = {}
    analyze_hand_to_dict(hand, results)

    # Puis on écrit en base
    for name, stats in results.items():
        villain = db.query(models.Villain).filter(models.Villain.name == name).first()
        if not villain:
            try:
                villain = models.Villain(name=name)
                db.add(villain)
                db.flush()
            except Exception:
                db.rollback()
                villain = db.query(models.Villain).filter(models.Villain.name == name).first()
                if not villain: continue

        # Initialiser les colonnes None à 0
        for col in stats.keys():
            if col == "last_seen": continue
            if hasattr(villain, col) and getattr(villain, col) is None:
                setattr(villain, col, 0)

        # Incrémenter toutes les colonnes
        for col, val in stats.items():
            if col == "last_seen":
                villain.last_seen = val
            elif isinstance(val, dict):
                # Phase 3: Merge JSONB dicts (hand_matrix, stats_hu_buckets, etc.)
                if hasattr(villain, col):
                    existing = getattr(villain, col) or {}
                    merged = {**existing}
                    for k, cnt in val.items():
                        merged[k] = merged.get(k, 0) + cnt if isinstance(cnt, (int, float)) else cnt
                    setattr(villain, col, merged)
            elif hasattr(villain, col):
                setattr(villain, col, getattr(villain, col) + val)

    try: db.commit()
    except Exception: db.rollback()

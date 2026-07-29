import re
from datetime import datetime, timezone
import logging

logger = logging.getLogger("poker_ghost")

# 🚀 OPTIMISATION : Pre-compiled regex (compilé une seule fois au startup)
REGEX_ID = re.compile(r"(?:Partie|Game #)(\d+)")
REGEX_DATE = re.compile(r"(\d{2}:\d{2}:\d{2} \d{4}/\d{2}/\d{2})")
# Robuste : accepte espace optionnel autour du ":", nom sans "(", FR et EN
REGEX_PLAYER = re.compile(r"(?:Siège|Seat)\s+(\d+)\s*:\s*([^(]+?)\s*\(([\d\.]+)\)")
REGEX_BUTTON_FR = re.compile(r"(.+) possède le bouton")
REGEX_BUTTON_EN = re.compile(r"(.+) has the button")

# V3 SPECTRAL: Amount extraction patterns
REGEX_BET_AMOUNT = re.compile(r"(?:bets?|mise) ([\d\.]+)")
REGEX_RAISE_AMOUNT = re.compile(r"(?:raises?|relance) ([\d\.]+)(?: (?:to|à) ([\d\.]+))?")
REGEX_CALL_AMOUNT = re.compile(r"(?:calls?|suit|Suit) ([\d\.]+)")
REGEX_ALLIN_AMOUNT = re.compile(r"(?:all-?in|tapis)(?: (?:with|avec))? ([\d\.]+)")
REGEX_POST_AMOUNT = re.compile(r"(?:posts?|place) (?:small blind|big blind|ante|small|big)? ([\d\.]+)")

# Ghost Replayer: Board cards & hero hole cards
REGEX_BOARD = re.compile(r'\*\*\* (?:Flop|Tournant|Turn|Rivière|River) \*\*\*.*?\[([2-9TJQKA][hdcs](?:\s+[2-9TJQKA][hdcs])*)\]')
REGEX_DEALT = re.compile(r'(?:Dealt to|Distribué à) (.+?) \[([2-9TJQKA][hdcs])\s+([2-9TJQKA][hdcs])\]')

# Phase 3: Showdown detection
# FR: "*** Abattage ***" | EN: "*** Showdown ***" / "*** Show Down ***"
REGEX_SHOWDOWN_SECTION = re.compile(r"\*\*\* (?:Show.?[Dd]own|Abattage) \*\*\*", re.IGNORECASE)
# [^\[]* = accepte "les cartes" ou tout autre texte entre "montre"/"shows" et le crochet
REGEX_SHOWS_CARDS = re.compile(
    r"(?:montre|shows)[^\[]*\[([2-9TJQKA][hdcs])\s+([2-9TJQKA][hdcs])\]",
    re.IGNORECASE
)

# Summary: format Unibet réel — "net result: -20" / "net result: 20"
REGEX_SUMMARY_NET_RESULT = re.compile(r'net result:\s*([+-]?[\d\.]+)')
# Summary: net chip result — "(net +1410)" / "(net -750)"
REGEX_SUMMARY_NET  = re.compile(r'\(net ([+-]?[\d\.]+)\)')
# Summary: explicit win amount — "won (2910)" / "gagne (2910)" / "collected 2910"
REGEX_SUMMARY_WON  = re.compile(r'(?:wins?\s*\(|gagne\s*\(|collected\s+)([\d\.]+)', re.IGNORECASE)
# Summary: explicit loss amount — "lost (-750)"
REGEX_SUMMARY_LOST = re.compile(r'(?:lost|perd)\s*\(?([+-]?[\d\.]+)\)?', re.IGNORECASE)

class UnibetParser:
    def __init__(self, raw_text):
        self.text = raw_text
        self.lines = raw_text.split('\n')

    def parse(self):
        data = {
            "hand_id": None,
            "date": None,
            "buy_in": 0.0,
            "game_type": "HEXAPRO", # Valeur par défaut
            "players": [],
            "actions": [],
            "button_seat": 1, # Valeur par défaut si non trouvé
            "showdown_hands": {},  # Phase 3: {PlayerName: "AhKs"}
            "went_to_showdown": False,  # SD/NSD: True si section *** Showdown *** détectée
            "board": {"flop": [], "turn": None, "river": None},  # Ghost Replayer
            "hero_cards": None  # Ghost Replayer: "AhKs" format
        }

        # Dictionnaire temporaire pour lier Nom -> Siège (Vital pour le bouton)
        player_map = {}
        # Résultats financiers extraits du Summary : {name: net_chips}
        player_winnings = {}

        # 1. ANALYSE DU HEADER (Compatible FR/EN)
        if len(self.lines) > 0:
            header = self.lines[0]

            # ID (Supporte "Partie" et "Game #")
            # Ex: "Game #1353551307: Table..."
            id_match = REGEX_ID.search(header)
            if id_match: data["hand_id"] = id_match.group(1)

            # Date (Format: 09:19:44 2025/12/30)
            # 🔥 TIMEZONE FIX : Unibet envoie du temps local FR (CET/CEST = UTC+1/+2)
            # On parse en naïve puis on traite comme UTC pour éviter les décalages
            date_match = REGEX_DATE.search(header)
            if date_match:
                try:
                    # Parse la date naïve
                    dt_naive = datetime.strptime(date_match.group(1), "%H:%M:%S %Y/%m/%d")

                    # 🔥 CRITIQUE : On assume que Unibet envoie du temps CET/CEST (Europe/Paris)
                    # Pour éviter les conversions hasardeuses, on traite la date comme UTC
                    # Cela garantit que Backend et Extension parlent la même langue
                    dt_utc = dt_naive.replace(tzinfo=timezone.utc)
                    data["date"] = dt_utc.isoformat()
                except (ValueError, AttributeError) as e:
                    logger.error(f"[PARSER] ❌ Erreur parsing date '{date_match.group(1)}' : {e}")
                    pass

            # Game Type
            if "Hexapro" in header: data["game_type"] = "HEXAPRO"
            elif "Cash" in header: data["game_type"] = "CASH"
            elif "Tournoi" in header or "Tournament" in header: data["game_type"] = "MTT"

        # 2. ANALYSE DES LIGNES
        phase = None # Preflop, Flop, etc.

        for line in self.lines:
            line = line.strip()
            if not line: continue

            # --- A. DÉTECTION JOUEURS (Siège ou Seat) ---
            # GUARD: phase is None = avant le Pre-Flop → on est dans la section
            # "Seated players". Ça évite de matcher les lignes du Summary
            # (ex: "Seat 1: Player won (2166)") qui ont le même format.
            if phase is None and (line.startswith("Siège") or line.startswith("Seat")) and ":" in line:
                p_match = REGEX_PLAYER.search(line)
                if p_match:
                    seat = int(p_match.group(1))
                    name = p_match.group(2)
                    stack = float(p_match.group(3))

                    data["players"].append({"name": name, "stack": stack, "seat": seat})
                    # On mémorise le siège pour le bouton plus tard
                    player_map[name] = seat
                    continue

            # --- B. DÉTECTION DU BOUTON (CRUCIAL) ---
            # Ex: "QuestionPieg possède le bouton" OU "QuestionPieg has the button"
            btn_match = REGEX_BUTTON_FR.search(line) or REGEX_BUTTON_EN.search(line)
            if btn_match:
                btn_name = btn_match.group(1).strip()
                # On retrouve son siège grâce à notre map
                if btn_name in player_map:
                    data["button_seat"] = player_map[btn_name]
                continue

            # --- C. DÉTECTION DES RUES (BILINGUE) + BOARD CARDS ---
            if ("*** Pr" in line or "*** PRE" in line) and "flop" in line.lower(): phase = "PREFLOP"
            elif "*** Flop ***" in line:
                phase = "FLOP"
                bm = REGEX_BOARD.search(line)
                if bm:
                    data["board"]["flop"] = bm.group(1).split()
            elif "*** Tournant ***" in line or "*** Turn ***" in line:
                phase = "TURN"
                bm = REGEX_BOARD.search(line)
                if bm:
                    data["board"]["turn"] = bm.group(1).split()[-1]
            elif "*** Rivière ***" in line or "*** River ***" in line:
                phase = "RIVER"
                bm = REGEX_BOARD.search(line)
                if bm:
                    data["board"]["river"] = bm.group(1).split()[-1]
            elif REGEX_SHOWDOWN_SECTION.search(line):
                phase = "Showdown"
                data["went_to_showdown"] = True
            elif "*** Sommaire ***" in line or "*** Summary ***" in line: phase = "Summary"

            # --- D. CARTES AU SHOWDOWN (Phase 3) ---
            if phase == "Showdown" and not line.startswith("***"):
                sorted_names = sorted(player_map.keys(), key=len, reverse=True)
                for p_name in sorted_names:
                    if line.startswith(p_name):
                        shows_match = REGEX_SHOWS_CARDS.search(line)
                        if shows_match:
                            c1 = shows_match.group(1)[0].upper() + shows_match.group(1)[1].lower()
                            c2 = shows_match.group(2)[0].upper() + shows_match.group(2)[1].lower()
                            data["showdown_hands"][p_name] = c1 + c2
                        break

            # --- D2. RÉSULTATS FINANCIERS (Summary) ---
            if phase == "Summary" and not line.startswith("***"):
                sorted_names = sorted(player_map.keys(), key=len, reverse=True)
                for p_name in sorted_names:
                    if p_name in line:
                        # Priorité 0 : "net result: -20" (format Unibet réel)
                        net_result_match = REGEX_SUMMARY_NET_RESULT.search(line)
                        if net_result_match:
                            player_winnings[p_name] = float(net_result_match.group(1))
                            break
                        # Priorité 1 : "(net +1410)" ou "(net -750)"
                        net_match = REGEX_SUMMARY_NET.search(line)
                        if net_match:
                            player_winnings[p_name] = float(net_match.group(1))
                            break
                        # Priorité 2 : "won (2910)" / "gagne (2910)" / "collected 2910"
                        won_match = REGEX_SUMMARY_WON.search(line)
                        if won_match:
                            player_winnings[p_name] = float(won_match.group(1))
                            break
                        # Priorité 3 : "lost (-750)" / "perd 750" → valeur négative
                        lost_match = REGEX_SUMMARY_LOST.search(line)
                        if lost_match:
                            val = float(lost_match.group(1))
                            player_winnings[p_name] = -abs(val)
                            break

            # --- E0. HERO HOLE CARDS (Ghost Replayer) ---
            if phase == "PREFLOP" and data["hero_cards"] is None:
                dealt_match = REGEX_DEALT.search(line)
                if dealt_match:
                    c1 = dealt_match.group(2)[0].upper() + dealt_match.group(2)[1].lower()
                    c2 = dealt_match.group(3)[0].upper() + dealt_match.group(3)[1].lower()
                    data["hero_cards"] = c1 + c2
                    continue

            # --- E. DÉTECTION DES ACTIONS (FR + EN) ---
            if phase and phase not in ("Summary", "Showdown") and not line.startswith("***"):
                # On cherche quel joueur a fait l'action
                player = None
                # On trie par longueur de nom décroissante pour éviter les confusions
                sorted_names = sorted(player_map.keys(), key=len, reverse=True)
                
                for name in sorted_names:
                    if line.startswith(name + " "):
                        player = name
                        break
                
                if player:
                    move = None
                    amount = 0.0  # V3: Amount extraction

                    # --- MAPPING FRANÇAIS ---
                    if "se couche" in line:
                        move = "FOLD"
                    elif "fait tapis" in line:
                        move = "ALL-IN"
                        match = REGEX_ALLIN_AMOUNT.search(line)
                        if match: amount = float(match.group(1))
                    elif "relance" in line:
                        move = "RAISE"
                        match = REGEX_RAISE_AMOUNT.search(line)
                        if match:
                            # Prefer "to X" amount if present, else raise amount
                            amount = float(match.group(2) if match.group(2) else match.group(1))
                    elif "suit" in line or "Suit" in line:
                        move = "CALL"
                        match = REGEX_CALL_AMOUNT.search(line)
                        if match: amount = float(match.group(1))
                    elif "place" in line:
                        move = "BET" # Blinds / Ante
                        match = REGEX_POST_AMOUNT.search(line)
                        if match: amount = float(match.group(1))
                    elif "mise" in line:
                        move = "BET"
                        match = REGEX_BET_AMOUNT.search(line)
                        if match: amount = float(match.group(1))
                    elif "parole" in line:
                        move = "CHECK"

                    # --- MAPPING ANGLAIS (VITAL POUR TOI) ---
                    elif " folds" in line:
                        move = "FOLD"
                    elif " is all-in" in line:
                        move = "ALL-IN"
                        match = REGEX_ALLIN_AMOUNT.search(line)
                        if match: amount = float(match.group(1))
                    elif " raises" in line:
                        move = "RAISE"
                        match = REGEX_RAISE_AMOUNT.search(line)
                        if match:
                            amount = float(match.group(2) if match.group(2) else match.group(1))
                    elif " calls" in line:
                        move = "CALL"
                        match = REGEX_CALL_AMOUNT.search(line)
                        if match: amount = float(match.group(1))
                    elif " bets" in line:
                        move = "BET"
                        match = REGEX_BET_AMOUNT.search(line)
                        if match: amount = float(match.group(1))
                    elif " checks" in line:
                        move = "CHECK"
                    elif " posts " in line:
                        move = "POST"  # 🔥 Blinds isolées (NON volontaires)
                        match = REGEX_POST_AMOUNT.search(line)
                        if match: amount = float(match.group(1))

                    if move:
                        data["actions"].append({
                            "player": player,
                            "street": phase,
                            "move": move,
                            "amount": amount  # V3: Amount field
                        })

        # Injecter les winnings extraits du Summary dans chaque joueur
        for p in data["players"]:
            p["winnings"] = player_winnings.get(p["name"], 0.0)

        # ── Calcul des positions (BTN / SB / BB) ──────────────────────────────
        # Déterminé par la position du bouton et l'ordre des sièges (croissant).
        if data["players"] and data["button_seat"]:
            seats = sorted(p["seat"] for p in data["players"])
            n = len(seats)
            try:
                btn_idx = seats.index(data["button_seat"])
            except ValueError:
                btn_idx = 0  # fallback : bouton introuvable → siège le plus bas

            if n == 2:
                # Heads-Up : BTN = SB
                seat_pos = {
                    seats[btn_idx]:           "BTN",
                    seats[(btn_idx + 1) % 2]: "BB",
                }
            else:
                seat_pos = {
                    seats[btn_idx]:           "BTN",
                    seats[(btn_idx + 1) % n]: "SB",
                    seats[(btn_idx + 2) % n]: "BB",
                }

            for p in data["players"]:
                p["position"] = seat_pos.get(p["seat"], "")

        return data
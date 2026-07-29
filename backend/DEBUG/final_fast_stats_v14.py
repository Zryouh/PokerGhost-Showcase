import time
from collections import defaultdict
from sqlalchemy import text
from database import SessionLocal, engine
import models

def calculate_v14_fixed_order():
    db = SessionLocal()
    db.execute(text("PRAGMA synchronous = OFF"))
    db.execute(text("PRAGMA journal_mode = MEMORY"))

    print("\n" + "="*60)
    print("🚀 V14 : CORRECTION ORDRE DE CALCUL (Positions avant Stats)")
    print("="*60)

    # 1. NOTES
    existing_notes = {}
    try:
        rows = db.execute(text("SELECT name, note FROM villains WHERE note IS NOT NULL")).fetchall()
        for r in rows: existing_notes[r[0]] = r[1]
    except: pass

    # 2. RESET
    models.Base.metadata.drop_all(bind=engine, tables=[models.Villain.__table__])
    models.Base.metadata.create_all(bind=engine)

    # 3. LOAD
    print("📥 Chargement...")
    start_time = time.time()
    
    btn_map = {h.id: (h.button_seat or 1) for h in db.query(models.Hand.id, models.Hand.button_seat).yield_per(20000)}
    players = db.query(models.Player.hand_id, models.Player.name, models.Player.seat).yield_per(20000)
    actions = db.query(models.Action.hand_id, models.Action.player_name, models.Action.street, models.Action.move).order_by(models.Action.id).yield_per(20000)

    hand_data = defaultdict(lambda: {'seats': {}, 'actions': []})
    for p in players: hand_data[p.hand_id]['seats'][p.seat] = p.name
    for a in actions: hand_data[a.hand_id]['actions'].append(a)

    print(f"✅ Chargé en {int(time.time() - start_time)}s.")

    # 4. STATS
    stats = defaultdict(lambda: {
        'total': 0, 'h_3m': 0, 'v_3m': 0, 'p_3m': 0, '3b_3m': 0, 'h_hu': 0, 'v_hu': 0, 'p_hu': 0, '3b_hu': 0,
        'cb_opp': 0, 'cb_made': 0, 'fcb_opp': 0, 'fcb_made': 0,
        'btn_h': 0, 'btn_v': 0, 'btn_p': 0,
        'sb_h': 0, 'sb_v': 0, 'sb_p': 0,
        'bb_h': 0, 'bb_v': 0, 'bb_p': 0,
        'af_num': 0, 'af_den': 0,
        'pos': {
            'BTN': {'h':0, 'v':0, 'p':0, 'af_n':0, 'af_d':0, 'cb_m':0, 'cb_o':0, 'fcb_m':0, 'fcb_o':0},
            'SB':  {'h':0, 'v':0, 'p':0, 'af_n':0, 'af_d':0, 'cb_m':0, 'cb_o':0, 'fcb_m':0, 'fcb_o':0},
            'BB':  {'h':0, 'v':0, 'p':0, 'af_n':0, 'af_d':0, 'cb_m':0, 'cb_o':0, 'fcb_m':0, 'fcb_o':0}
        }
    })

    print(f"🧠 Calcul CPU (Ordre Correct)...")
    
    AGG_PRE = ['raise', 'raises', 'all-in'] 
    AGG_POST = ['bet', 'raise', 'bets', 'raises', 'all-in']
    VPIP_MOVES = ['call', 'bet', 'raise', 'calls', 'bets', 'raises', 'all-in']
    PASSIVE = ['call', 'calls', 'check', 'checks', 'fold', 'folds']

    processed = 0
    for hand_id, data in hand_data.items():
        seats = data['seats']
        acts = data['actions']
        if not seats or not acts: continue
        processed += 1

        # --- ETAPE 1 : QUI EST OU ? (D'ABORD !) ---
        sorted_seats = sorted(seats.keys())
        nb = len(sorted_seats)
        is_hu = (nb == 2)
        btn_val = btn_map.get(hand_id, 1)
        role_map = {} 

        if is_hu:
            sb = btn_val if btn_val in seats else sorted_seats[0]
            bb = next((s for s in sorted_seats if s != sb), None)
            if sb in seats: role_map[seats[sb]] = 'SB'
            if bb in seats: role_map[seats[bb]] = 'BB'
        else:
            try:
                idx = sorted_seats.index(btn_val) if btn_val in sorted_seats else 0
                role_map[seats[sorted_seats[idx]]] = 'BTN'
                role_map[seats[sorted_seats[(idx+1)%nb]]] = 'SB'
                role_map[seats[sorted_seats[(idx+2)%nb]]] = 'BB'
            except: pass

        # --- ETAPE 2 : AF (MAINTENANT QU'ON A LES ROLES) ---
        for a in acts:
            m = str(a.move).lower().strip()
            name = a.player_name.strip()
            role = role_map.get(name)
            
            if m in AGG_POST:
                stats[name]['af_num'] += 1; stats[name]['af_den'] += 1
                if role: 
                    stats[name]['pos'][role]['af_n'] += 1
                    stats[name]['pos'][role]['af_d'] += 1
            elif m in PASSIVE:
                stats[name]['af_den'] += 1
                if role: 
                    stats[name]['pos'][role]['af_d'] += 1

        # --- ETAPE 3 : PREFLOP ---
        pre = [a for a in acts if 'preflop' in str(a.street).lower()]
        actives, raisers = set(), set()
        aggressor = None
        raise_count = 0
        three_betters = set()

        for a in pre:
            m = str(a.move).lower().strip()
            name = a.player_name.strip()
            if m in VPIP_MOVES: actives.add(name)
            if m in AGG_PRE: 
                raisers.add(name); aggressor = name; raise_count += 1
                if raise_count >= 2: three_betters.add(name)

        # --- ETAPE 4 : C-BET STRICT ---
        # CORRECTION BUG : 'flop' in "preflop" = True ! On utilise == pour éviter ça
        flop = [a for a in acts if str(a.street).lower().strip() == 'flop']
        cbet_maker = None
        cbet_opp_valid = None 
        facing_cb = set()
        folders_cb = set()

        if aggressor and flop:
            cbet_resolved = False
            for a in flop:
                m = str(a.move).lower().strip()
                n = a.player_name.strip()
                
                if not cbet_resolved:
                    if n == aggressor:
                        cbet_opp_valid = aggressor; cbet_resolved = True 
                        if m in AGG_POST: cbet_maker = aggressor
                    elif m in AGG_POST:
                        cbet_resolved = True; break 
                
                if cbet_maker and n != cbet_maker:
                    facing_cb.add(n)
                    if 'fold' in m: folders_cb.add(n)

        # --- ETAPE 5 : UPDATE FINALE ---
        for seat, name in seats.items():
            name = name.strip()
            s = stats[name]
            s['total'] += 1
            has_v, has_p = (name in actives), (name in raisers)
            
            if is_hu:
                s['h_hu']+=1; 
                if has_v: s['v_hu']+=1; 
                if has_p: s['p_hu']+=1; 
                if name in three_betters: s['3b_hu']+=1
            else:
                s['h_3m']+=1; 
                if has_v: s['v_3m']+=1; 
                if has_p: s['p_3m']+=1; 
                if name in three_betters: s['3b_3m']+=1
            
            # Global C-Bet
            if name == cbet_opp_valid: s['cb_opp']+=1
            if name == cbet_maker: s['cb_made']+=1
            if name in facing_cb: s['fcb_opp']+=1
            if name in folders_cb: s['fcb_made']+=1

            # Position Stats (VPIP/PFR/CBet/Fold)
            role = role_map.get(name)
            if role:
                p = s['pos'][role]
                p['h']+=1; 
                if has_v: p['v']+=1
                if has_p: p['p']+=1
                
                if name == cbet_opp_valid: p['cb_o']+=1
                if name == cbet_maker: p['cb_m']+=1
                if name in facing_cb: p['fcb_o']+=1
                if name in folders_cb: p['fcb_m']+=1

        if processed % 50000 == 0: print(f"   ⚡ {processed} mains...")

    # 6. SAVE
    print("💾 Sauvegarde...")
    db_villains = []
    def pct(n, d): return round((n/d)*100, 1) if d > 0 else 0

    for name, s in stats.items():
        if s['total'] == 0: continue
        
        btn, sb, bb = s['pos']['BTN'], s['pos']['SB'], s['pos']['BB']

        db_villains.append({
            "name": name, "total_hands": s['total'], 
            "agg_factor": pct(s['af_num'], s['af_den']), 
            "note": existing_notes.get(name),

            "hands_3m": s['h_3m'], "vpip_3m": pct(s['v_3m'],s['h_3m']), "pfr_3m": pct(s['p_3m'],s['h_3m']),
            "hands_hu": s['h_hu'], "vpip_hu": pct(s['v_hu'],s['h_hu']), "pfr_hu": pct(s['p_hu'],s['h_hu']),
            "three_bet_3m": pct(s['3b_3m'],s['h_3m']), "three_bet_hu": pct(s['3b_hu'],s['h_hu']),
            
            "cbet_flop_made": s['cb_made'], "cbet_flop_opp": s['cb_opp'],
            "fold_to_cbet_flop": s['fcb_made'], "fold_to_cbet_flop_opp": s['fcb_opp'],
            
            # STATS POSITIONS (AF/CB/FCB enfin remplis)
            "hands_btn": btn['h'], "vpip_btn": pct(btn['v'],btn['h']), "pfr_btn": pct(btn['p'],btn['h']),
            "af_btn": pct(btn['af_n'], btn['af_d']),
            "cbet_btn_made": btn['cb_m'], "cbet_btn_opp": btn['cb_o'],
            "fold_cb_btn_made": btn['fcb_m'], "fold_cb_btn_opp": btn['fcb_o'],

            "hands_sb": sb['h'], "vpip_sb": pct(sb['v'],sb['h']), "pfr_sb": pct(sb['p'],sb['h']),
            "af_sb": pct(sb['af_n'], sb['af_d']),
            "cbet_sb_made": sb['cb_m'], "cbet_sb_opp": sb['cb_o'],
            "fold_cb_sb_made": sb['fcb_m'], "fold_cb_sb_opp": sb['fcb_o'],

            "hands_bb": bb['h'], "vpip_bb": pct(bb['v'],bb['h']), "pfr_bb": pct(bb['p'],bb['h']),
            "af_bb": pct(bb['af_n'], bb['af_d']),
            "cbet_bb_made": bb['cb_m'], "cbet_bb_opp": bb['cb_o'],
            "fold_cb_bb_made": bb['fcb_m'], "fold_cb_bb_opp": bb['fcb_o'],

            "three_bet_opp_3m":0,"three_bet_opp_hu":0,"cbet_turn_made":0,"cbet_turn_opp":0,"cbet_raise_flop_made":0,"cbet_raise_flop_opp":0,"cbet_raise_turn_made":0,"cbet_raise_turn_opp":0,"cbet_limp_flop_made":0,"cbet_limp_flop_opp":0,"cbet_limp_turn_made":0,"cbet_limp_turn_opp":0,
        })

    chunk = 3000
    for i in range(0, len(db_villains), chunk):
        db.bulk_insert_mappings(models.Villain, db_villains[i:i+chunk])
    db.commit()
    print("🏆 V14 TERMINÉE : STATS PAR POSITION REMPLIES.")
    db.close()

if __name__ == "__main__":
    calculate_v14_fixed_order()
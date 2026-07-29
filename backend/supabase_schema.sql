-- =============================================
-- POKER GHOST - Schema PostgreSQL pour Supabase
-- =============================================
-- Exécute ce script dans: Supabase Dashboard > SQL Editor > New Query

-- 1. TABLE HANDS (Historique des mains)
CREATE TABLE IF NOT EXISTS hands (
    id VARCHAR(255) PRIMARY KEY,
    date_played VARCHAR(50),
    game_type VARCHAR(50),
    buy_in FLOAT DEFAULT 0.0,
    profit FLOAT DEFAULT 0.0,
    raw_history TEXT,
    is_heads_up BOOLEAN DEFAULT FALSE,
    button_seat INTEGER DEFAULT 1
);

-- Index pour les requêtes fréquentes
CREATE INDEX IF NOT EXISTS idx_hands_date ON hands(date_played);
CREATE INDEX IF NOT EXISTS idx_hands_game_type ON hands(game_type);

-- 2. TABLE PLAYERS (Joueurs par main)
CREATE TABLE IF NOT EXISTS players (
    id SERIAL PRIMARY KEY,
    hand_id VARCHAR(255) REFERENCES hands(id) ON DELETE CASCADE,
    name VARCHAR(255),
    seat INTEGER,
    stack FLOAT,
    position VARCHAR(10),
    is_hero BOOLEAN DEFAULT FALSE,
    winnings FLOAT DEFAULT 0.0
);

-- Index pour recherche par joueur
CREATE INDEX IF NOT EXISTS idx_players_hand_id ON players(hand_id);
CREATE INDEX IF NOT EXISTS idx_players_name ON players(name);

-- 3. TABLE ACTIONS (Actions par street)
CREATE TABLE IF NOT EXISTS actions (
    id SERIAL PRIMARY KEY,
    hand_id VARCHAR(255) REFERENCES hands(id) ON DELETE CASCADE,
    player_name VARCHAR(255),
    street VARCHAR(20),
    move VARCHAR(20),
    amount FLOAT DEFAULT 0.0
);

-- Index pour analyse des actions
CREATE INDEX IF NOT EXISTS idx_actions_hand_id ON actions(hand_id);
CREATE INDEX IF NOT EXISTS idx_actions_player ON actions(player_name);
CREATE INDEX IF NOT EXISTS idx_actions_street ON actions(street);

-- 4. TABLE VILLAINS (Intelligence / Profiling)
CREATE TABLE IF NOT EXISTS villains (
    name VARCHAR(255) PRIMARY KEY,
    last_seen TIMESTAMP DEFAULT NOW(),

    -- Stats globales
    total_hands INTEGER DEFAULT 0,
    agg_factor FLOAT DEFAULT 0.0,
    note TEXT,

    -- Contexte 3-MAX
    hands_3m INTEGER DEFAULT 0,
    vpip_3m FLOAT DEFAULT 0.0,
    pfr_3m FLOAT DEFAULT 0.0,
    three_bet_3m FLOAT DEFAULT 0.0,
    three_bet_opp_3m INTEGER DEFAULT 0,

    -- Contexte HEADS-UP
    hands_hu INTEGER DEFAULT 0,
    vpip_hu FLOAT DEFAULT 0.0,
    pfr_hu FLOAT DEFAULT 0.0,
    three_bet_hu FLOAT DEFAULT 0.0,
    three_bet_opp_hu INTEGER DEFAULT 0,

    -- Post-flop général
    cbet_flop_made INTEGER DEFAULT 0,
    cbet_flop_opp INTEGER DEFAULT 0,
    cbet_turn_made INTEGER DEFAULT 0,
    cbet_turn_opp INTEGER DEFAULT 0,
    fold_to_cbet_flop INTEGER DEFAULT 0,
    fold_to_cbet_flop_opp INTEGER DEFAULT 0,

    -- Scénarios spécifiques
    cbet_raise_flop_made INTEGER DEFAULT 0,
    cbet_raise_flop_opp INTEGER DEFAULT 0,
    cbet_raise_turn_made INTEGER DEFAULT 0,
    cbet_raise_turn_opp INTEGER DEFAULT 0,
    cbet_limp_flop_made INTEGER DEFAULT 0,
    cbet_limp_flop_opp INTEGER DEFAULT 0,
    cbet_limp_turn_made INTEGER DEFAULT 0,
    cbet_limp_turn_opp INTEGER DEFAULT 0,

    -- Stats par position: BOUTON (BTN)
    hands_btn INTEGER DEFAULT 0,
    vpip_btn FLOAT DEFAULT 0.0,
    pfr_btn FLOAT DEFAULT 0.0,
    af_btn FLOAT DEFAULT 0.0,
    cbet_btn_made INTEGER DEFAULT 0,
    cbet_btn_opp INTEGER DEFAULT 0,
    fold_cb_btn_made INTEGER DEFAULT 0,
    fold_cb_btn_opp INTEGER DEFAULT 0,

    -- Stats par position: SMALL BLIND (SB)
    hands_sb INTEGER DEFAULT 0,
    vpip_sb FLOAT DEFAULT 0.0,
    pfr_sb FLOAT DEFAULT 0.0,
    af_sb FLOAT DEFAULT 0.0,
    cbet_sb_made INTEGER DEFAULT 0,
    cbet_sb_opp INTEGER DEFAULT 0,
    fold_cb_sb_made INTEGER DEFAULT 0,
    fold_cb_sb_opp INTEGER DEFAULT 0,

    -- Stats par position: BIG BLIND (BB)
    hands_bb INTEGER DEFAULT 0,
    vpip_bb FLOAT DEFAULT 0.0,
    pfr_bb FLOAT DEFAULT 0.0,
    af_bb FLOAT DEFAULT 0.0,
    cbet_bb_made INTEGER DEFAULT 0,
    cbet_bb_opp INTEGER DEFAULT 0,
    fold_cb_bb_made INTEGER DEFAULT 0,
    fold_cb_bb_opp INTEGER DEFAULT 0,

    -- V13: Stats BTN en HU
    hands_btn_hu INTEGER DEFAULT 0,
    vpip_btn_hu FLOAT DEFAULT 0.0,
    pfr_btn_hu FLOAT DEFAULT 0.0,
    limp_btn_hu INTEGER DEFAULT 0,
    af_btn_hu FLOAT DEFAULT 0.0,
    postflop_agg_btn_hu INTEGER DEFAULT 0,
    postflop_opp_btn_hu INTEGER DEFAULT 0,
    cbet_btn_hu_made INTEGER DEFAULT 0,
    cbet_btn_hu_opp INTEGER DEFAULT 0,
    fold_cb_btn_hu_made INTEGER DEFAULT 0,
    fold_cb_btn_hu_opp INTEGER DEFAULT 0,

    -- V13: Stats BB en HU
    hands_bb_hu INTEGER DEFAULT 0,
    vpip_bb_hu FLOAT DEFAULT 0.0,
    pfr_bb_hu FLOAT DEFAULT 0.0,
    three_bet_bb_hu INTEGER DEFAULT 0,
    three_bet_opp_bb_hu INTEGER DEFAULT 0,
    af_bb_hu FLOAT DEFAULT 0.0,
    postflop_agg_bb_hu INTEGER DEFAULT 0,
    postflop_opp_bb_hu INTEGER DEFAULT 0,
    cbet_bb_hu_made INTEGER DEFAULT 0,
    cbet_bb_hu_opp INTEGER DEFAULT 0,
    fold_cb_bb_hu_made INTEGER DEFAULT 0,
    fold_cb_bb_hu_opp INTEGER DEFAULT 0,
    fold_vs_steal_bb_hu INTEGER DEFAULT 0,

    -- V13: Stats LIMP par position
    limp_btn INTEGER DEFAULT 0,
    limp_sb INTEGER DEFAULT 0,
    limp_bb INTEGER DEFAULT 0
);

-- Index pour recherche villain
CREATE INDEX IF NOT EXISTS idx_villains_last_seen ON villains(last_seen);
CREATE INDEX IF NOT EXISTS idx_villains_total_hands ON villains(total_hands);

-- =============================================
-- VÉRIFICATION
-- =============================================
-- Exécute cette requête pour vérifier que tout est créé:
-- SELECT table_name FROM information_schema.tables WHERE table_schema = 'public';

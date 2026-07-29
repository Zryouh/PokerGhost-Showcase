-- =============================================================
-- PHASE 3 : SPECTRAL MATRIX — Capture des ranges au showdown
-- =============================================================
-- Nouvelles colonnes :
--   hands.showdown_hands   : JSONB — mains révélées dans cette main
--   villains.hand_matrix   : JSONB — compteur global des mains vues
-- =============================================================

-- 1. Colonne showdown_hands sur la table hands
ALTER TABLE hands
    ADD COLUMN IF NOT EXISTS showdown_hands JSONB;

-- 2. Colonne hand_matrix sur la table villains
ALTER TABLE villains
    ADD COLUMN IF NOT EXISTS hand_matrix JSONB;

-- Index GIN optionnel pour requêtes futures sur la matrice
-- (à activer si tu fais des recherches par clé de main, ex: "AA")
-- CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_villains_hand_matrix
--     ON villains USING gin (hand_matrix);

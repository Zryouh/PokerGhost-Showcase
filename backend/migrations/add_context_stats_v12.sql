-- =========================================================
-- MIGRATION V12 : AJOUT DES STATS POST-FLOP PAR CONTEXTE (HU/3M)
-- =========================================================
-- Date: 2026-02-10
-- Description: Ajoute les colonnes pour C-Bet, Fold-to-CBet et AF
--              séparées par contexte (Heads-Up vs 3-Max)
-- =========================================================

-- 1. C-BET FLOP PAR CONTEXTE
ALTER TABLE villains ADD COLUMN IF NOT EXISTS cbet_flop_made_hu INTEGER DEFAULT 0;
ALTER TABLE villains ADD COLUMN IF NOT EXISTS cbet_flop_opp_hu INTEGER DEFAULT 0;
ALTER TABLE villains ADD COLUMN IF NOT EXISTS cbet_flop_made_3m INTEGER DEFAULT 0;
ALTER TABLE villains ADD COLUMN IF NOT EXISTS cbet_flop_opp_3m INTEGER DEFAULT 0;

-- 2. FOLD TO C-BET PAR CONTEXTE
ALTER TABLE villains ADD COLUMN IF NOT EXISTS fold_to_cbet_flop_hu INTEGER DEFAULT 0;
ALTER TABLE villains ADD COLUMN IF NOT EXISTS fold_to_cbet_flop_opp_hu INTEGER DEFAULT 0;
ALTER TABLE villains ADD COLUMN IF NOT EXISTS fold_to_cbet_flop_3m INTEGER DEFAULT 0;
ALTER TABLE villains ADD COLUMN IF NOT EXISTS fold_to_cbet_flop_opp_3m INTEGER DEFAULT 0;

-- 3. AGGRESSION FACTOR PAR CONTEXTE
ALTER TABLE villains ADD COLUMN IF NOT EXISTS postflop_agg_hu INTEGER DEFAULT 0;
ALTER TABLE villains ADD COLUMN IF NOT EXISTS postflop_opp_hu INTEGER DEFAULT 0;
ALTER TABLE villains ADD COLUMN IF NOT EXISTS postflop_agg_3m INTEGER DEFAULT 0;
ALTER TABLE villains ADD COLUMN IF NOT EXISTS postflop_opp_3m INTEGER DEFAULT 0;

-- =========================================================
-- VERIFICATION
-- =========================================================
-- Vérifiez que les colonnes ont été créées avec cette requête :
-- SELECT column_name, data_type, column_default
-- FROM information_schema.columns
-- WHERE table_name = 'villains'
--   AND column_name LIKE '%_hu' OR column_name LIKE '%_3m'
-- ORDER BY column_name;

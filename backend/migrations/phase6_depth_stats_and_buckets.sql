-- Phase 6: Depth Stats + 6 Buckets Migration
-- Run BEFORE batch recalculation

-- 1. New columns on villains table
ALTER TABLE villains ADD COLUMN IF NOT EXISTS fold_vs_shove_bb_hu INTEGER DEFAULT 0;
ALTER TABLE villains ADD COLUMN IF NOT EXISTS fold_vs_open_bb_hu INTEGER DEFAULT 0;
ALTER TABLE villains ADD COLUMN IF NOT EXISTS limp_facing_raise_opp INTEGER DEFAULT 0;
ALTER TABLE villains ADD COLUMN IF NOT EXISTS limp_fold INTEGER DEFAULT 0;
ALTER TABLE villains ADD COLUMN IF NOT EXISTS limp_call INTEGER DEFAULT 0;
ALTER TABLE villains ADD COLUMN IF NOT EXISTS limp_reraise INTEGER DEFAULT 0;
ALTER TABLE villains ADD COLUMN IF NOT EXISTS limp_reshove INTEGER DEFAULT 0;
ALTER TABLE villains ADD COLUMN IF NOT EXISTS iso_then_fold_to_3bet INTEGER DEFAULT 0;
ALTER TABLE villains ADD COLUMN IF NOT EXISTS iso_then_fold_to_3bet_opp INTEGER DEFAULT 0;

-- 2. Clear old JSONB bucket data (will be repopulated by batch recalc with new 6-bucket structure)
-- Old buckets: "20bb+", "15-20bb", "10-15bb", "sub10bb"
-- New buckets: "20bb+", "16-20bb", "13-16bb", "10-13bb", "8-10bb", "3-8bb"
UPDATE villains SET stats_hu = NULL, stats_3max = NULL;

-- 3. After running this migration, trigger a full batch recalculation
-- to repopulate all stats with the new bucket structure and new stat fields.

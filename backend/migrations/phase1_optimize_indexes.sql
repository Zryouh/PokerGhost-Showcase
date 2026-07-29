-- ================================================================
-- PHASE 1 OPTIMIZATION : Cleanup Index Redondants
-- Objectif : Réduire write I/O de 20% en supprimant index inutiles
-- ================================================================

-- 1. Supprimer index redondant idx_hands_owner_date
--    Raison : idx_hands_owner_date_empty couvre déjà (owner_id, date_played)
--    Impact : -33% overhead sur INSERT hands
DROP INDEX IF EXISTS idx_hands_owner_date;

-- 2. Supprimer index idx_villains_total_hands
--    Raison : Rarement utilisé pour filtrage (seulement ORDER BY)
--    Alternative : Utiliser table scan pour queries rares
DROP INDEX IF EXISTS idx_villains_total_hands;

-- 3. Supprimer index idx_hands_game_type
--    Raison : Pas dans hot path (queries rares par game_type)
DROP INDEX IF EXISTS idx_hands_game_type;

-- 4. Vérifier les index restants
SELECT
    schemaname,
    tablename,
    indexname,
    pg_size_pretty(pg_relation_size(schemaname||'.'||indexname)) as index_size
FROM pg_indexes
WHERE schemaname = 'public'
ORDER BY tablename, indexname;

-- 5. ANALYZE tables pour mettre à jour query planner
ANALYZE hands;
ANALYZE players;
ANALYZE actions;
ANALYZE villains;

-- ================================================================
-- RÉSULTAT ATTENDU :
-- - Index hands : 2 → 1 (idx_hands_owner_date_empty uniquement)
-- - Index villains : 2 → 1 (idx_villains_last_seen uniquement)
-- - Write latency : -20%
-- ================================================================

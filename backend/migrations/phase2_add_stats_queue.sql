-- ================================================================
-- PHASE 2 : Stats Processing Queue (Async Background Tasks)
-- Objectif : Découpler calcul stats de l'import pour response < 3s
-- ================================================================

-- 1. Créer table de queue persistante
CREATE TABLE IF NOT EXISTS stats_processing_queue (
    id SERIAL PRIMARY KEY,
    hand_id VARCHAR(255) UNIQUE NOT NULL REFERENCES hands(id) ON DELETE CASCADE,
    status VARCHAR(20) DEFAULT 'pending' NOT NULL,
    priority INTEGER DEFAULT 0,
    retry_count INTEGER DEFAULT 0,
    last_error TEXT,
    created_at TIMESTAMP DEFAULT NOW(),
    started_at TIMESTAMP,
    completed_at TIMESTAMP
);

-- 2. Index pour queries efficaces
CREATE INDEX idx_stats_queue_status_priority
ON stats_processing_queue(status, priority DESC, created_at ASC);

CREATE INDEX idx_stats_queue_created
ON stats_processing_queue(created_at);

CREATE INDEX idx_stats_queue_status
ON stats_processing_queue(status);

-- 3. Contrainte pour éviter doublons
-- Already handled by UNIQUE constraint on hand_id

-- 4. Commentaires
COMMENT ON TABLE stats_processing_queue IS 'Queue persistante pour calcul asynchrone des stats villains (Phase 2)';
COMMENT ON COLUMN stats_processing_queue.status IS 'pending, processing, completed, failed';
COMMENT ON COLUMN stats_processing_queue.priority IS 'Higher value = processed first (0 = normal, 1 = high)';

-- 5. Vérifier création
SELECT
    table_name,
    column_name,
    data_type
FROM information_schema.columns
WHERE table_name = 'stats_processing_queue'
ORDER BY ordinal_position;

-- ================================================================
-- UTILISATION :
-- 1. Import hand → INSERT INTO stats_processing_queue (hand_id, priority=1)
-- 2. BackgroundTask → SELECT ... WHERE status='pending' FOR UPDATE SKIP LOCKED
-- 3. Process → UPDATE status='processing', calculate stats, UPDATE status='completed'
-- 4. Restart recovery → UPDATE status='pending' WHERE status='processing' AND started_at < NOW() - INTERVAL '5 minutes'
-- ================================================================

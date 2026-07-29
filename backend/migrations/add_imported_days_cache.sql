-- Table cache pour les jours importes (elimine le scan de 200k+ lignes)
CREATE TABLE IF NOT EXISTS imported_days (
    id SERIAL PRIMARY KEY,
    owner_id VARCHAR(36) REFERENCES users(id),
    day DATE NOT NULL,
    CONSTRAINT uq_imported_days_owner_day UNIQUE(owner_id, day)
);

CREATE INDEX IF NOT EXISTS idx_imported_days_owner_day
    ON imported_days(owner_id, day);

-- Peupler depuis les donnees existantes
INSERT INTO imported_days (owner_id, day)
SELECT DISTINCT owner_id, date_played::date
FROM hands
WHERE is_empty = FALSE
  AND owner_id IS NOT NULL
  AND date_played IS NOT NULL
ON CONFLICT DO NOTHING;

-- =====================================================
-- MIGRATION : Ajout de la colonne is_parsed
-- Date : 2026-02-13
-- Objectif : Optimiser /missing-days en évitant les JOINs coûteux
-- =====================================================

-- ÉTAPE 1 : Ajouter la colonne is_parsed si elle n'existe pas
ALTER TABLE hands
ADD COLUMN IF NOT EXISTS is_parsed BOOLEAN NOT NULL DEFAULT FALSE;

-- ÉTAPE 2 : Créer l'index sur is_parsed (pour performance)
CREATE INDEX IF NOT EXISTS idx_hands_is_parsed ON hands(is_parsed);

-- ÉTAPE 3 : Créer l'index composite (owner_id, date_played, is_parsed)
CREATE INDEX IF NOT EXISTS idx_hands_owner_date_parsed ON hands(owner_id, date_played, is_parsed);

-- ÉTAPE 4 : Mettre à jour is_parsed=TRUE pour toutes les mains existantes avec des joueurs
UPDATE hands
SET is_parsed = TRUE
WHERE id IN (
    SELECT DISTINCT hand_id FROM players
)
AND is_parsed = FALSE;

-- ÉTAPE 5 : Afficher le résultat de la migration
DO $$
DECLARE
    total_hands INTEGER;
    parsed_hands INTEGER;
    empty_hands INTEGER;
BEGIN
    SELECT COUNT(*) INTO total_hands FROM hands;
    SELECT COUNT(*) INTO parsed_hands FROM hands WHERE is_parsed = TRUE;
    SELECT COUNT(*) INTO empty_hands FROM hands WHERE is_parsed = FALSE;

    RAISE NOTICE 'Migration terminée !';
    RAISE NOTICE 'Total mains : %', total_hands;
    RAISE NOTICE 'Mains parsées (is_parsed=TRUE) : %', parsed_hands;
    RAISE NOTICE 'Mains vides (is_parsed=FALSE) : %', empty_hands;
END $$;

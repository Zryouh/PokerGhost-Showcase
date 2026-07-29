-- =====================================================
-- 🚨 SAUVETAGE SUPABASE : Ajout de la colonne is_empty
-- Date : 2026-02-13
-- Objectif : Éliminer les JOINs coûteux sur players (600k+ lignes)
-- =====================================================

-- =========================================================
-- PARTIE 1 : SCHÉMA (Rapide, < 5 secondes)
-- =========================================================

-- ÉTAPE 1 : Ajouter la colonne is_empty
-- TRUE = Main vide (0 joueurs) | FALSE = Main complète
ALTER TABLE hands
ADD COLUMN IF NOT EXISTS is_empty BOOLEAN NOT NULL DEFAULT FALSE;

-- ÉTAPE 2 : Créer l'index simple sur is_empty
CREATE INDEX IF NOT EXISTS idx_hands_is_empty ON hands(is_empty);

-- ÉTAPE 3 : Créer l'index composite (owner_id, date_played, is_empty)
CREATE INDEX IF NOT EXISTS idx_hands_owner_date_empty ON hands(owner_id, date_played, is_empty);

-- =========================================================
-- PARTIE 2 : DONNÉES (Par batch via route admin)
-- =========================================================

-- ⚠️ NE PAS EXÉCUTER CETTE PARTIE DIRECTEMENT DANS SUPABASE
-- Elle causera un timeout sur gros volumes.
--
-- À la place, utiliser :
-- curl -X POST "https://your-api.com/api/v1/admin/migrate-is-empty" \
--   -H "Authorization: Bearer YOUR_ADMIN_TOKEN"

-- =========================================================
-- VÉRIFICATION (Après migration)
-- =========================================================

-- Vérifier que la colonne existe
SELECT column_name, data_type, is_nullable, column_default
FROM information_schema.columns
WHERE table_name = 'hands' AND column_name = 'is_empty';

-- Vérifier que les index existent
SELECT indexname, indexdef
FROM pg_indexes
WHERE tablename = 'hands'
AND (indexname = 'idx_hands_is_empty' OR indexname = 'idx_hands_owner_date_empty');

-- Compter les mains vides vs complètes
SELECT
  COUNT(*) FILTER (WHERE is_empty = FALSE) as complete_hands,
  COUNT(*) FILTER (WHERE is_empty = TRUE) as empty_hands,
  COUNT(*) as total_hands,
  ROUND(COUNT(*) FILTER (WHERE is_empty = TRUE)::numeric / COUNT(*)::numeric * 100, 2) as empty_percentage
FROM hands;

-- Analyser la table pour optimiser les index
ANALYZE hands;

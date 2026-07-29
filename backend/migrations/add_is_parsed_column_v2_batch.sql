-- =====================================================
-- MIGRATION V2 : Ajout de is_parsed (VERSION BATCH - ANTI-TIMEOUT)
-- Date : 2026-02-13
-- Problème : L'UPDATE massif cause un timeout sur Supabase
-- Solution : Découper en plusieurs étapes + utiliser la route admin
-- =====================================================

-- =========================================================
-- PARTIE 1 : SCHÉMA SEULEMENT (Rapide, < 5 secondes)
-- =========================================================

-- ÉTAPE 1 : Ajouter la colonne is_parsed
ALTER TABLE hands
ADD COLUMN IF NOT EXISTS is_parsed BOOLEAN NOT NULL DEFAULT FALSE;

-- ÉTAPE 2 : Créer l'index simple sur is_parsed
CREATE INDEX IF NOT EXISTS idx_hands_is_parsed ON hands(is_parsed);

-- ÉTAPE 3 : Créer l'index composite (owner_id, date_played, is_parsed)
CREATE INDEX IF NOT EXISTS idx_hands_owner_date_parsed ON hands(owner_id, date_played, is_parsed);

-- =========================================================
-- PARTIE 2 : DONNÉES (À faire via route admin ou script Python)
-- =========================================================

-- ⚠️ NE PAS EXÉCUTER CETTE PARTIE DANS SUPABASE SQL EDITOR
-- Elle causera un timeout sur de gros volumes.
--
-- À la place, utiliser l'une de ces méthodes :
--
-- MÉTHODE 1 (RECOMMANDÉ) : Via route admin
-- curl -X POST "https://your-api.com/api/v1/admin/migrate-is-parsed" \
--   -H "Authorization: Bearer YOUR_ADMIN_TOKEN"
--
-- MÉTHODE 2 : Via script Python (voir migrate_is_parsed_batch.py)
-- python migrate_is_parsed_batch.py

-- =========================================================
-- VÉRIFICATION (Après migration)
-- =========================================================

-- Vérifier que la colonne existe
SELECT column_name, data_type, is_nullable, column_default
FROM information_schema.columns
WHERE table_name = 'hands' AND column_name = 'is_parsed';

-- Vérifier que les index existent
SELECT indexname, indexdef
FROM pg_indexes
WHERE tablename = 'hands'
AND (indexname = 'idx_hands_is_parsed' OR indexname = 'idx_hands_owner_date_parsed');

-- Compter les mains
SELECT
  COUNT(*) FILTER (WHERE is_parsed = TRUE) as parsed_hands,
  COUNT(*) FILTER (WHERE is_parsed = FALSE) as empty_hands,
  COUNT(*) as total_hands
FROM hands;

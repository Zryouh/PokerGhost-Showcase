-- =====================================================
-- MIGRATION : Backfill bb_value via SQL direct Supabase
-- Date : 2026-02-18
-- Problème : Backfill Python (Railway → Supabase) bloqué par latence réseau
-- Solution : Exécuter directement dans Supabase SQL Editor (zéro aller-retour réseau)
--
-- INSTRUCTIONS D'EXÉCUTION :
--   Supabase Dashboard → SQL Editor → New Query
--   Exécuter chaque PARTIE séparément dans l'ordre indiqué.
-- =====================================================


-- =========================================================
-- PARTIE 1 : Créer la fonction helper extract_bb_from_raw
-- (Exécuter une fois, < 1 seconde)
-- =========================================================

CREATE OR REPLACE FUNCTION extract_bb_from_raw(raw TEXT)
RETURNS NUMERIC AS $$
DECLARE
  markers TEXT[] := ARRAY['"hh": "', '''hh'': ''', '''hh'': "', '"hh": '''];
  m       TEXT;
  pos     INT;
  hh_text TEXT;
  bb_arr  TEXT[];
BEGIN
  -- Extrait le fragment 'hh' si raw est un str(dict) Python (commence par '{')
  IF raw IS NOT NULL AND LEFT(raw, 1) = '{' THEN
    hh_text := NULL;
    FOREACH m IN ARRAY markers LOOP
      pos := position(m IN raw);
      IF pos > 0 THEN
        hh_text := substring(raw FROM pos + length(m) FOR 500);
        EXIT;
      END IF;
    END LOOP;
    IF hh_text IS NULL THEN
      hh_text := raw;  -- fallback : aucun marqueur hh trouvé, chercher dans tout raw
    END IF;
  ELSE
    hh_text := COALESCE(raw, '');
  END IF;

  -- Priorité 1 : format classique FR/EN ("Blindes 10/20", "Blinds 30/60")
  bb_arr := regexp_match(hh_text, '[Bb]lindes?s?\s*[:\s]\s*(\d+(?:\.\d+)?)/(\d+(?:\.\d+)?)');
  IF bb_arr IS NOT NULL AND bb_arr[2]::NUMERIC > 0 THEN
    RETURN bb_arr[2]::NUMERIC;
  END IF;

  -- Priorité 2 : format Hexapro ("- 20.00/40.00 -")
  bb_arr := regexp_match(hh_text, '-\s*(\d+(?:\.\d+)?)/(\d+(?:\.\d+)?)\s*-');
  IF bb_arr IS NOT NULL AND bb_arr[2]::NUMERIC > 0 THEN
    RETURN bb_arr[2]::NUMERIC;
  END IF;

  RETURN 0.0;  -- sentinelle : bb_value = 0.0 si aucun pattern trouvé
END;
$$ LANGUAGE plpgsql IMMUTABLE;


-- =========================================================
-- PARTIE 2 : Test sur 5 mains (vérification avant UPDATE)
-- Vérifier que les valeurs sont cohérentes (10.0, 20.0, 50.0…)
-- et non 0.0 sur toutes les lignes.
-- =========================================================

SELECT id, extract_bb_from_raw(raw_history) AS bb_extracted
FROM hands
WHERE bb_value IS NULL
LIMIT 5;


-- =========================================================
-- PARTIE 3 : Bulk UPDATE (relancer si timeout Supabase)
--
-- Si Supabase SQL Editor timeout (>30s), relancer cette même
-- requête autant de fois que nécessaire. Chaque exécution
-- auto-commit les lignes traitées. Le filtre `bb_value IS NULL`
-- avance automatiquement : pas de doublons, pas de boucle manuelle.
-- =========================================================

UPDATE hands
SET bb_value = extract_bb_from_raw(raw_history)
WHERE bb_value IS NULL;


-- =========================================================
-- PARTIE 4 : Vérification finale
-- =========================================================

SELECT
  COUNT(*) FILTER (WHERE bb_value IS NOT NULL AND bb_value > 0) AS bb_valides,
  COUNT(*) FILTER (WHERE bb_value = 0.0)                        AS sentinelles,
  COUNT(*) FILTER (WHERE bb_value IS NULL)                      AS restantes
FROM hands;


-- =========================================================
-- PARTIE 5 (optionnel) : Nettoyage de la fonction helper
-- À exécuter APRÈS avoir confirmé que tout est correct.
-- =========================================================

-- DROP FUNCTION IF EXISTS extract_bb_from_raw(TEXT);

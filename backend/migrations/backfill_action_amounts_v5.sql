-- =====================================================
-- MIGRATION V5 : Backfill de la colonne amount (table actions)
-- Date : 2026-02-22
-- Version : 5 — Fix RAISE-ALLIN composite + fix BET ' mise'
--
-- ┌──────────────────────────────────────────────────────────────────┐
-- │             ANALYSE DIAGNOSTIC 0A / 0B                          │
-- ├──────────────────────────────────────────────────────────────────┤
-- │ 0A (RAISE amount=0) → 3 patterns confirmés :                    │
-- │   "raises 345 to 345, and is all-in"  (X=Y, open shove)        │
-- │   "raises 470 to 470, and is all-in"  (X=Y, open shove)        │
-- │   "raises 368 to 418, and is all-in"  (X<Y, iso shove)         │
-- │                                                                  │
-- │ 0B (ALL-IN amount=0) → 0 lignes : ALL-IN purs déjà remplis.    │
-- │                                                                  │
-- │ CAUSE RÉELLE (corrigée vs plan initial) :                       │
-- │   Le DB stocke "raises X to Y, and is all-in" comme RAISE       │
-- │   (parser.py détecte "raises" en premier).                      │
-- │   Le SQL V4 détectait ' is all-in' EN PREMIER → émettait ALL-IN │
-- │   → mismatch positionnel RAISE(DB) vs ALL-IN(parsé) → amount=0  │
-- │                                                                  │
-- │ FIX V5 (corrigé) :                                              │
-- │   Priorité 1 : ligne contient "raises/relance" ET "all-in/tapis"│
-- │                → émettre RAISE (pas ALL-IN) + montant "to Y"    │
-- │   Priorité 2 : ligne contient seulement "all-in/tapis"          │
-- │                → émettre ALL-IN (comportement V4 inchangé)      │
-- └──────────────────────────────────────────────────────────────────┘
--
-- CORRECTIONS V5 :
--   #6 → RAISE-ALLIN : nouveau branchement prioritaire
--        Si "raises/relance" ET "all-in/tapis" → RAISE (pas ALL-IN)
--        Extrait le montant total avec la regex deux-nombres V4
--   #7 → BET : ' mise' sans espace trailing (rate "mise 100" fin de ligne)
--
-- INSTRUCTIONS :
--   1. Exécuter PARTIE 1 (CREATE FUNCTION extract_hh_from_raw).
--   2. Exécuter PARTIE 2 (CREATE FUNCTION backfill_amounts_for_hand_v5).
--   3. Exécuter PARTIE 3 (test sur 5 mains, vérifier updated_count > 0).
--   4. Lancer run_backfill_v4.py (déjà mis à jour pour appeler v5).
--   5. Exécuter PARTIE 4 (vérification finale des taux).
-- =====================================================


-- =====================================================
-- PARTIE 1 : Conserver extract_hh_from_raw (inchangé)
-- =====================================================

CREATE OR REPLACE FUNCTION extract_hh_from_raw(raw TEXT)
RETURNS TEXT AS $$
DECLARE
  markers TEXT[] := ARRAY['"hh": "', '''hh'': ''', '''hh'': "', '"hh": '''];
  m       TEXT;
  pos     INT;
BEGIN
  IF raw IS NULL THEN RETURN NULL; END IF;

  IF LEFT(raw, 1) = '{' THEN
    FOREACH m IN ARRAY markers LOOP
      pos := position(m IN raw);
      IF pos > 0 THEN
        RETURN substring(raw FROM pos + length(m));
      END IF;
    END LOOP;
  END IF;

  -- Liste Python ['...'] ou format inconnu → pas de HH extractable
  RETURN NULL;
END;
$$ LANGUAGE plpgsql IMMUTABLE;


-- =====================================================
-- PARTIE 2 : Fonction principale V5
--            backfill_amounts_for_hand_v5
-- =====================================================

CREATE OR REPLACE FUNCTION backfill_amounts_for_hand_v5(p_hand_id TEXT)
RETURNS INTEGER AS $$
DECLARE
  v_raw        TEXT;
  v_hh         TEXT;
  v_lines      TEXT[];
  v_line       TEXT;
  v_phase      TEXT := NULL;

  v_names      TEXT[];
  v_name       TEXT;
  v_found_name TEXT;

  v_move       TEXT;
  v_amount     FLOAT;
  v_rgx        TEXT[];

  v_parsed     JSONB[];
  v_entry      JSONB;

  v_action     RECORD;
  v_counters   JSONB := '{}';
  v_key        TEXT;
  v_seen       INTEGER;
  v_occ        INTEGER;
  v_match_amt  FLOAT;
  v_updated    INTEGER := 0;
  i            INTEGER;

  v_ids        INT[];
  v_amounts    FLOAT[];
BEGIN
  -- 1. Récupérer raw_history
  SELECT raw_history INTO v_raw FROM hands WHERE id = p_hand_id;
  IF v_raw IS NULL THEN RETURN 0; END IF;

  -- 2. Extraire le texte HH
  v_hh := extract_hh_from_raw(v_raw);
  IF v_hh IS NULL OR length(v_hh) < 10 THEN
    RETURN 0;
  END IF;

  -- Normaliser les newlines littéraux en vrais newlines
  v_hh    := replace(v_hh, E'\\n', E'\n');
  v_lines := string_to_array(v_hh, E'\n');

  IF array_length(v_lines, 1) IS NULL OR array_length(v_lines, 1) <= 1 THEN
    RETURN 0;
  END IF;

  -- 3. Récupérer les noms de joueurs (triés longueur décroissante)
  SELECT ARRAY_AGG(name ORDER BY length(name) DESC, name)
  INTO v_names
  FROM players
  WHERE hand_id = p_hand_id;

  IF v_names IS NULL THEN RETURN 0; END IF;

  -- 4. Parser le texte ligne par ligne
  v_parsed  := ARRAY[]::JSONB[];
  v_ids     := ARRAY[]::INT[];
  v_amounts := ARRAY[]::FLOAT[];

  FOREACH v_line IN ARRAY v_lines LOOP
    v_line := trim(both E' \t\r' FROM v_line);
    IF v_line = '' THEN CONTINUE; END IF;

    -- ---- Détection de la rue ----
    IF (position('*** Pr' IN v_line) > 0 OR position('*** PRE' IN v_line) > 0)
       AND lower(v_line) LIKE '%flop%'
    THEN
      v_phase := 'Preflop'; CONTINUE;
    ELSIF position('*** Flop' IN v_line) > 0 THEN
      v_phase := 'Flop';    CONTINUE;
    ELSIF position('*** Tournant' IN v_line) > 0
       OR position('*** Turn'     IN v_line) > 0
    THEN
      v_phase := 'Turn';    CONTINUE;
    ELSIF position('*** Rivi'  IN v_line) > 0
       OR position('*** River' IN v_line) > 0
    THEN
      v_phase := 'River';   CONTINUE;
    ELSIF position('*** Sommaire' IN v_line) > 0
       OR position('*** Summary'  IN v_line) > 0
    THEN
      v_phase := 'Summary'; CONTINUE;
    ELSIF starts_with(v_line, '***') THEN
      CONTINUE;
    END IF;

    IF v_phase IS NULL OR v_phase = 'Summary' THEN CONTINUE; END IF;

    -- ---- Identifier le joueur ----
    v_found_name := NULL;
    FOREACH v_name IN ARRAY v_names LOOP
      IF starts_with(v_line, v_name || ' ') THEN
        v_found_name := v_name;
        EXIT;
      END IF;
    END LOOP;
    IF v_found_name IS NULL THEN CONTINUE; END IF;

    -- ---- Détecter le move et extraire le montant ----
    --
    -- ORDRE V5 :
    --   1. FOLD
    --   2. RAISE-ALLIN (NEW) : "raises X to Y, and is all-in"
    --      → DB stocke RAISE (confirmé par diagnostic 0A)
    --      → émettre RAISE (pas ALL-IN) pour que le matching positionnel fonctionne
    --   3. ALL-IN pur : "fait tapis 500" / "is all-in" sans "raises"
    --      → 0B = 0 lignes → déjà rempli, conservé pour robustesse
    --   4. RAISE normal (sans all-in)
    --   5. CALL → BET → CHECK → POST → place(BET)
    --
    v_move   := NULL;
    v_amount := 0.0;

    -- FOLD
    IF position('se couche' IN v_line) > 0
    OR position(' folds'    IN v_line) > 0
    THEN
      v_move := 'FOLD';

    -- FIX #6 (V5) : RAISE-ALLIN composite
    -- Ligne contient à la fois "raises/relance" ET "is all-in/fait tapis".
    -- Diagnostic 0A confirme : DB stocke ces lignes comme move='RAISE'.
    -- SQL V4 émettait ALL-IN → mismatch → amount restait 0.
    -- V5 : on émet RAISE et on extrait le montant total (2ème nombre si X<Y).
    --
    -- Exemples couverts :
    --   "raises 345 to 345, and is all-in" → v_amt1=345, v_amt2=345 → 345
    --   "raises 368 to 418, and is all-in" → v_amt1=368, v_amt2=418 → 418
    --   "relance 100 à 200, et fait tapis" → v_amt1=100, v_amt2=200 → 200
    ELSIF (position('relance' IN v_line) > 0 OR position(' raises' IN v_line) > 0)
      AND (position('fait tapis' IN v_line) > 0 OR position(' is all-in' IN v_line) > 0)
    THEN
      v_move := 'RAISE';
      -- Regex deux-nombres : capture X et Y dans "raises X to Y"
      v_rgx := regexp_match(v_line,
        E'(?:raises?|relance)[^0-9\\r\\n]*([0-9]+(?:\\.[0-9]+)?)[^0-9\\r\\n]*([0-9]+(?:\\.[0-9]+)?)');
      IF v_rgx IS NOT NULL THEN
        DECLARE
          v_amt1 FLOAT := COALESCE(NULLIF(v_rgx[1], '')::FLOAT, 0.0);
          v_amt2 FLOAT := COALESCE(NULLIF(v_rgx[2], '')::FLOAT, 0.0);
        BEGIN
          -- Prend le plus grand des deux (= total bet)
          v_amount := CASE WHEN v_amt2 > v_amt1 THEN v_amt2 ELSE v_amt1 END;
        END;
      ELSE
        -- Fallback : un seul nombre (ex: "raises 345, and is all-in")
        v_rgx := regexp_match(v_line,
          E'(?:raises?|relance)[^0-9\\r\\n]*([0-9]+(?:\\.[0-9]+)?)');
        IF v_rgx IS NOT NULL THEN
          v_amount := COALESCE(NULLIF(v_rgx[1], '')::FLOAT, 0.0);
        END IF;
      END IF;

    -- ALL-IN pur (sans "raises/relance") — comportement V4 conservé
    -- Diagnostic 0B = 0 lignes → ces cas sont déjà remplis,
    -- branchement conservé pour robustesse sur nouvelles mains.
    ELSIF position('fait tapis' IN v_line) > 0
       OR position(' is all-in' IN v_line) > 0
    THEN
      v_move := 'ALL-IN';
      v_rgx := regexp_match(v_line,
        E'(?:all-?in|tapis)[^0-9\\r\\n]*([0-9]+(?:\\.[0-9]+)?)');
      IF v_rgx IS NOT NULL THEN
        v_amount := COALESCE(NULLIF(v_rgx[1], '')::FLOAT, 0.0);
      END IF;

    -- RAISE normal (sans all-in)
    -- [^0-9\r\n]* remplace le caractère 'à' non-ASCII (fix V4 #3 conservé)
    ELSIF position('relance' IN v_line) > 0
       OR position(' raises' IN v_line) > 0
    THEN
      v_move := 'RAISE';
      v_rgx := regexp_match(v_line,
        E'(?:raises?|relance)[^0-9\\r\\n]*([0-9]+(?:\\.[0-9]+)?)[^0-9\\r\\n]*([0-9]+(?:\\.[0-9]+)?)');
      IF v_rgx IS NOT NULL THEN
        DECLARE
          v_amt1 FLOAT := COALESCE(NULLIF(v_rgx[1], '')::FLOAT, 0.0);
          v_amt2 FLOAT := COALESCE(NULLIF(v_rgx[2], '')::FLOAT, 0.0);
        BEGIN
          v_amount := CASE WHEN v_amt2 > v_amt1 THEN v_amt2 ELSE v_amt1 END;
        END;
      ELSE
        v_rgx := regexp_match(v_line,
          E'(?:raises?|relance)[^0-9\\r\\n]*([0-9]+(?:\\.[0-9]+)?)');
        IF v_rgx IS NOT NULL THEN
          v_amount := COALESCE(NULLIF(v_rgx[1], '')::FLOAT, 0.0);
        END IF;
      END IF;

    -- CALL (suit / Suit / calls)
    ELSIF position(' suit'  IN v_line) > 0
       OR position(' Suit'  IN v_line) > 0
       OR position(' calls' IN v_line) > 0
    THEN
      v_move := 'CALL';
      v_rgx := regexp_match(v_line,
        E'(?:calls?|[Ss]uit)[^0-9\\r\\n]*([0-9]+(?:\\.[0-9]+)?)');
      IF v_rgx IS NOT NULL THEN
        v_amount := COALESCE(NULLIF(v_rgx[1], '')::FLOAT, 0.0);
      END IF;

    -- BET (bets / mise)
    -- FIX #7 (V5) : ' mise' sans espace trailing (cohérence avec ' bets')
    --   V4 : position(' mise ' ...) → rate "mise 100" en fin de ligne
    --   V5 : position(' mise'  ...) → espace seulement AVANT le mot
    ELSIF position(' bets'  IN v_line) > 0
       OR position(' mise'  IN v_line) > 0
    THEN
      v_move := 'BET';
      v_rgx := regexp_match(v_line,
        E'(?:bets?|mise)[^0-9\\r\\n]*([0-9]+(?:\\.[0-9]+)?)');
      IF v_rgx IS NOT NULL THEN
        v_amount := COALESCE(NULLIF(v_rgx[1], '')::FLOAT, 0.0);
      END IF;

    -- CHECK
    ELSIF position('parole'  IN v_line) > 0
       OR position(' checks' IN v_line) > 0
    THEN
      v_move := 'CHECK';

    -- POST EN (posts)
    ELSIF position(' posts ' IN v_line) > 0 THEN
      v_move := 'POST';
      v_rgx := regexp_match(v_line,
        E'posts?\\s+(?:[^0-9\\r\\n]*?)([0-9]+(?:\\.[0-9]+)?)');
      IF v_rgx IS NOT NULL THEN
        v_amount := COALESCE(NULLIF(v_rgx[1], '')::FLOAT, 0.0);
      END IF;

    -- 'place' FR → BET (cohérence avec parser.py)
    ELSIF position(' place ' IN v_line) > 0 THEN
      v_move := 'BET';
      v_rgx := regexp_match(v_line,
        E'place\\s+(?:[^0-9\\r\\n]*?)([0-9]+(?:\\.[0-9]+)?)');
      IF v_rgx IS NOT NULL THEN
        v_amount := COALESCE(NULLIF(v_rgx[1], '')::FLOAT, 0.0);
      END IF;

    END IF;

    IF v_move IS NOT NULL THEN
      v_parsed := v_parsed || jsonb_build_object(
        'p', v_found_name,
        's', v_phase,
        'm', v_move,
        'a', COALESCE(v_amount, 0.0)
      );
    END IF;
  END LOOP;

  IF array_length(v_parsed, 1) IS NULL THEN RETURN 0; END IF;

  -- 5. Correspondance positionnelle : DB action Nième ↔ parsée Nième
  v_counters := '{}';

  FOR v_action IN
    SELECT id, player_name, street, move
    FROM   actions
    WHERE  hand_id = p_hand_id
    ORDER BY id
  LOOP
    v_key  := v_action.player_name || chr(1) || v_action.street || chr(1) || v_action.move;
    v_seen := COALESCE((v_counters->>v_key)::INTEGER, 0) + 1;
    v_counters := jsonb_set(v_counters, ARRAY[v_key], to_jsonb(v_seen));

    v_occ       := 0;
    v_match_amt := NULL;

    FOR i IN 1..array_length(v_parsed, 1) LOOP
      v_entry := v_parsed[i];
      IF (v_entry->>'p') = v_action.player_name
         AND (v_entry->>'s') = v_action.street
         AND (v_entry->>'m') = v_action.move
      THEN
        v_occ := v_occ + 1;
        IF v_occ = v_seen THEN
          v_match_amt := (v_entry->>'a')::FLOAT;
          EXIT;
        END IF;
      END IF;
    END LOOP;

    IF v_match_amt IS NOT NULL AND v_match_amt > 0 THEN
      v_ids     := v_ids     || v_action.id;
      v_amounts := v_amounts || v_match_amt;
      v_updated := v_updated + 1;
    END IF;
  END LOOP;

  -- Batch UPDATE : 1 seul UPDATE par main
  IF array_length(v_ids, 1) > 0 THEN
    UPDATE actions a
    SET    amount = u.amount
    FROM   UNNEST(v_ids, v_amounts) AS u(id, amount)
    WHERE  a.id = u.id;
  END IF;

  RETURN v_updated;
END;
$$ LANGUAGE plpgsql;


-- =====================================================
-- PARTIE 3 : Test sur 5 mains backfillables
--            updated_count doit être > 0 sur au moins
--            certaines mains pour valider le fix.
-- =====================================================

SELECT
  h.id                                    AS hand_id,
  backfill_amounts_for_hand_v5(h.id)      AS updated_count,
  COUNT(a.id)                             AS total_actions,
  COUNT(a.id) FILTER (WHERE a.amount > 0) AS actions_with_amount_after
FROM hands h
JOIN actions a ON a.hand_id = h.id
WHERE LEFT(h.raw_history, 1) = '{'
  AND (   position('"hh": "'    IN h.raw_history) > 0
       OR position('''hh'': ''' IN h.raw_history) > 0
       OR position('''hh'': "'  IN h.raw_history) > 0
       OR position('"hh": '''   IN h.raw_history) > 0)
  AND EXISTS (
    SELECT 1 FROM actions a2
    WHERE a2.hand_id = h.id
      AND a2.move IN ('RAISE')
      AND (a2.amount IS NULL OR a2.amount = 0)
  )
GROUP BY h.id
LIMIT 5;


-- =====================================================
-- PARTIE 4 : Vérification finale
-- =====================================================

-- 4A : Taux de remplissage global par move
SELECT
  a.move,
  COUNT(*)                             AS total,
  COUNT(*) FILTER (WHERE a.amount > 0) AS rempli,
  ROUND(100.0 * COUNT(*) FILTER (WHERE a.amount > 0) / NULLIF(COUNT(*),0), 1) AS pct
FROM actions a
GROUP BY a.move
ORDER BY total DESC;

-- 4B : Taux pour les mains backfillables uniquement
--      (indicateur réel de la qualité du parseur SQL)
SELECT
  a.move,
  COUNT(*)                             AS total,
  COUNT(*) FILTER (WHERE a.amount > 0) AS rempli,
  ROUND(100.0 * COUNT(*) FILTER (WHERE a.amount > 0) / NULLIF(COUNT(*),0), 1) AS pct_backfillable
FROM actions a
JOIN hands h ON h.id = a.hand_id
WHERE LEFT(h.raw_history, 1) = '{'
  AND (   position('"hh": "'    IN h.raw_history) > 0
       OR position('''hh'': ''' IN h.raw_history) > 0
       OR position('''hh'': "'  IN h.raw_history) > 0
       OR position('"hh": '''   IN h.raw_history) > 0)
GROUP BY a.move
ORDER BY total DESC;


-- =====================================================
-- NETTOYAGE (optionnel — après vérification)
-- =====================================================

-- DROP FUNCTION IF EXISTS backfill_amounts_for_hand_v5(TEXT);
-- DROP FUNCTION IF EXISTS backfill_amounts_for_hand_v4(TEXT);
-- DROP FUNCTION IF EXISTS extract_hh_from_raw(TEXT);

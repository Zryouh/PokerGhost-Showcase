-- =====================================================
-- MIGRATION V6 : Backfill de la colonne amount (table actions)
-- Date : 2026-02-22
-- Version : 6 — Fix BET-ALLIN composite
--
-- ┌──────────────────────────────────────────────────────────────────┐
-- │             ANALYSE DIAGNOSTIC V6                                │
-- ├──────────────────────────────────────────────────────────────────┤
-- │ BET (amount=0) → patterns trouvés :                             │
-- │   "zizou201 bets 153, and is all-in"   ← BET-ALLIN composite   │
-- │   "Abdeltriz bets 65"  (Flop)          ← BET normal (mystère)  │
-- │   "Abdeltriz bets 89"  (Turn)          ← BET normal (mystère)  │
-- │                                                                  │
-- │ BUG 1 (confirmé, fixé ici) :                                    │
-- │   "bets X, and is all-in" → DB = BET (parser.py voit 'bets'    │
-- │   en premier) | SQL V5 = ALL-IN (3e branche) → mismatch.       │
-- │   Même cause que RAISE-ALLIN en V5.                             │
-- │                                                                  │
-- │ BUG 2 (mystère, à investiguer séparément) :                     │
-- │   "Abdeltriz bets 65/89" dans la main 1373946753 — HH correct,  │
-- │   V5 aurait dû patcher. Lancer la requête diagnostic 0C pour    │
-- │   voir les actions DB réelles et comparer avec le HH.           │
-- └──────────────────────────────────────────────────────────────────┘
--
-- CORRECTION V6 :
--   #8 → BET-ALLIN composite : nouveau branchement avant ALL-IN pur
--        Si "bets/mise/place" ET "all-in/tapis" → émettre BET
--        Extrait le montant avant le mot-clé all-in
--        Exemple : "bets 153, and is all-in" → amount=153
--
-- INSTRUCTIONS :
--   1. Lancer diagnostic 0C pour comprendre Bug 2 (optionnel).
--   2. Exécuter PARTIE 1 (extract_hh_from_raw — inchangé).
--   3. Exécuter PARTIE 2 (CREATE FUNCTION backfill_amounts_for_hand_v6).
--   4. Exécuter PARTIE 3 (test sur 5 mains avec BET amount=0).
--   5. Modifier run_backfill_v4.py : remplacer v5 → v6.
--   6. Lancer run_backfill_v4.py.
--   7. Exécuter PARTIE 4 (vérification finale).
-- =====================================================


-- =====================================================
-- DIAGNOSTIC 0C : Actions DB pour la main mystère
--                 À comparer avec le HH de 1373946753
-- =====================================================

SELECT id, player_name, street, move, amount
FROM actions
WHERE hand_id = '1373946753'
ORDER BY id;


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

  RETURN NULL;
END;
$$ LANGUAGE plpgsql IMMUTABLE;


-- =====================================================
-- PARTIE 2 : Fonction principale V6
--            backfill_amounts_for_hand_v6
-- =====================================================

CREATE OR REPLACE FUNCTION backfill_amounts_for_hand_v6(p_hand_id TEXT)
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
  SELECT raw_history INTO v_raw FROM hands WHERE id = p_hand_id;
  IF v_raw IS NULL THEN RETURN 0; END IF;

  v_hh := extract_hh_from_raw(v_raw);
  IF v_hh IS NULL OR length(v_hh) < 10 THEN RETURN 0; END IF;

  v_hh    := replace(v_hh, E'\\n', E'\n');
  v_lines := string_to_array(v_hh, E'\n');
  IF array_length(v_lines, 1) IS NULL OR array_length(v_lines, 1) <= 1 THEN RETURN 0; END IF;

  SELECT ARRAY_AGG(name ORDER BY length(name) DESC, name)
  INTO v_names FROM players WHERE hand_id = p_hand_id;
  IF v_names IS NULL THEN RETURN 0; END IF;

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
    -- ORDRE V6 :
    --   1. FOLD
    --   2. RAISE-ALLIN : "raises/relance" ET "all-in/tapis" → RAISE  [V5]
    --   3. BET-ALLIN   : "bets/mise/place" ET "all-in/tapis" → BET   [V6 NEW]
    --   4. ALL-IN pur  : uniquement "all-in/tapis" (ni raises ni bets) [V5]
    --   5. RAISE normal
    --   6. CALL → BET → CHECK → POST → place(BET)
    --
    v_move   := NULL;
    v_amount := 0.0;

    -- FOLD
    IF position('se couche' IN v_line) > 0
    OR position(' folds'    IN v_line) > 0
    THEN
      v_move := 'FOLD';

    -- RAISE-ALLIN composite [V5]
    -- "raises X to Y, and is all-in" → DB=RAISE, émet RAISE
    ELSIF (position('relance' IN v_line) > 0 OR position(' raises' IN v_line) > 0)
      AND (position('fait tapis' IN v_line) > 0 OR position(' is all-in' IN v_line) > 0)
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

    -- FIX #8 (V6) : BET-ALLIN composite [NEW]
    -- "bets X, and is all-in" → DB=BET (parser.py voit 'bets' en premier)
    -- SQL V5 émettait ALL-IN (3e branche) → mismatch → BET restait 0
    -- V6 : émet BET pour matcher le DB, extrait X avant le mot-clé all-in
    --
    -- Exemples couverts :
    --   "bets 153, and is all-in"          → amount=153
    --   "mise 200, et fait tapis"           → amount=200
    --   "place 500, and is all-in"          → amount=500
    ELSIF (position(' bets'   IN v_line) > 0
        OR position(' mise'   IN v_line) > 0
        OR position(' place ' IN v_line) > 0)
      AND (position('fait tapis' IN v_line) > 0 OR position(' is all-in' IN v_line) > 0)
    THEN
      v_move := 'BET';
      v_rgx := regexp_match(v_line,
        E'(?:bets?|mise|place)[^0-9\\r\\n]*([0-9]+(?:\\.[0-9]+)?)');
      IF v_rgx IS NOT NULL THEN
        v_amount := COALESCE(NULLIF(v_rgx[1], '')::FLOAT, 0.0);
      END IF;

    -- ALL-IN pur (sans "raises/relance" ni "bets/mise") [V5 simplifié]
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

    -- CALL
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

    -- BET normal (sans all-in)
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

    -- POST
    ELSIF position(' posts ' IN v_line) > 0 THEN
      v_move := 'POST';
      v_rgx := regexp_match(v_line,
        E'posts?\\s+(?:[^0-9\\r\\n]*?)([0-9]+(?:\\.[0-9]+)?)');
      IF v_rgx IS NOT NULL THEN
        v_amount := COALESCE(NULLIF(v_rgx[1], '')::FLOAT, 0.0);
      END IF;

    -- 'place' FR → BET (sans all-in — le cas avec all-in est traité en BET-ALLIN)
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

  -- Correspondance positionnelle : DB action Nième ↔ parsée Nième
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
-- PARTIE 3 : Test ciblé sur mains BET amount=0
-- =====================================================

SELECT
  h.id                                    AS hand_id,
  backfill_amounts_for_hand_v6(h.id)      AS updated_count,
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
      AND a2.move = 'BET'
      AND (a2.amount IS NULL OR a2.amount = 0)
  )
GROUP BY h.id
LIMIT 5;


-- =====================================================
-- PARTIE 4 : Vérification finale
-- =====================================================

SELECT
  a.move,
  COUNT(*)                             AS total,
  COUNT(*) FILTER (WHERE a.amount > 0) AS rempli,
  ROUND(100.0 * COUNT(*) FILTER (WHERE a.amount > 0) / NULLIF(COUNT(*),0), 1) AS pct
FROM actions a
GROUP BY a.move
ORDER BY total DESC;


-- =====================================================
-- NETTOYAGE (optionnel)
-- =====================================================

-- DROP FUNCTION IF EXISTS backfill_amounts_for_hand_v6(TEXT);
-- DROP FUNCTION IF EXISTS backfill_amounts_for_hand_v5(TEXT);
-- DROP FUNCTION IF EXISTS backfill_amounts_for_hand_v4(TEXT);
-- DROP FUNCTION IF EXISTS extract_hh_from_raw(TEXT);

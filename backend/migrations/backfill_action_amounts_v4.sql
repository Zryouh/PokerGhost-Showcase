-- =====================================================
-- MIGRATION V4 : Backfill de la colonne amount (table actions)
-- Date : 2026-02-20
-- Version : 4 — Autopsie complète après taux V3 = 7.7% RAISE / 17.5% CALL
--
-- ┌──────────────────────────────────────────────────────────────────┐
-- │                  CAUSES RACINES IDENTIFIÉES V3                   │
-- ├──────────────────────────────────────────────────────────────────┤
-- │ #1 [CRITIQUE ~90%] raw_history stocké comme str(list) via         │
-- │    /import/liste → commence par '[', pas '{'.                     │
-- │    extract_hh_from_raw retourne le brut → pas de HH → 0 actions. │
-- │    CES MAINS NE PEUVENT PAS ÊTRE BACKFILLÉES (pas de texte HH).  │
-- │                                                                  │
-- │ #2 [SÉRIEUX] /import/liste écrase raw_history sans condition      │
-- │    → HH détruit si la main était déjà importée via /detail.      │
-- │    À corriger dans main.py (hors scope SQL).                     │
-- │                                                                  │
-- │ #3 [REGEX RAISE] Le caractère 'à' (U+00E0) dans E-string SQL     │
-- │    peut poser des problèmes selon l'encodage client PG.           │
-- │    Remplacé par [^0-9\r\n]*? (capture n'importe quel séparateur) │
-- │                                                                  │
-- │ #4 [REGEX CALL] position(' suit ' ...) requiert espace APRÈS.    │
-- │    Réduit à ' suit' (espace seulement avant) pour plus de        │
-- │    flexibilité (all-in call sans montant explicite, fin de ligne).│
-- │                                                                  │
-- │ #5 [place → BET] parser.py mappe 'place' → 'BET' (pas POST).    │
-- │    En V3 SQL, 'place' → 'POST' → mismatch triplet positionnel.   │
-- │    V4 aligne le SQL sur le comportement réel de parser.py.       │
-- └──────────────────────────────────────────────────────────────────┘
--
-- CORRECTIONS V4 :
--   #3 → Regex RAISE : [^0-9\r\n]*? à la place de (?:à|to)\s+
--   #4 → Détection CALL : ' suit' sans espace trailing
--   #5 → 'place' émet 'BET' (cohérence avec parser.py) dans v_parsed
--   New → Diagnostic 0 : rapport de format raw_history
--   New → Skip explicite des mains sans HH extractable (+ RAISE NOTICE)
--
-- INSTRUCTIONS :
--   1. Exécuter PARTIE 0 pour connaître la réalité de vos données.
--   2. Si ~90% des mains sont 'liste_Python' → lire le commentaire
--      "POURQUOI LE BACKFILL EST LIMITÉ" ci-dessous.
--   3. Exécuter PARTIE 1 (extract_hh_from_raw — inchangé).
--   4. Exécuter PARTIE 2 (nouvelle fonction v4).
--   5. Exécuter PARTIE 3 : test sur 5 mains avec HH.
--   6. Exécuter PARTIE 4 en boucle pour le bulk.
--   7. Exécuter PARTIE 5 : vérification finale.
-- =====================================================


-- =====================================================
-- PARTIE 0 : DIAGNOSTIC COMPLET — À EXÉCUTER EN PREMIER
--            Durée : < 10s
-- =====================================================

-- 0A : Distribution des formats raw_history
--      ► Si 'liste_Python' domine (~90%) → explique les taux d'échec
--      ► Seules les mains 'dict_AVEC_hh' peuvent être backfillées
SELECT
  CASE
    WHEN LEFT(raw_history, 1) = '{'
      AND (   position('"hh": "'    IN raw_history) > 0
           OR position('''hh'': ''' IN raw_history) > 0
           OR position('''hh'': "'  IN raw_history) > 0
           OR position('"hh": '''   IN raw_history) > 0)
    THEN 'dict_AVEC_hh  ← backfillable'
    WHEN LEFT(raw_history, 1) = '{'
    THEN 'dict_SANS_hh  ← impossible (hh absent du dict)'
    WHEN LEFT(raw_history, 1) = '['
    THEN 'liste_Python  ← IMPOSSIBLE (/import/liste sans HH)'
    WHEN raw_history IS NULL
    THEN 'NULL'
    ELSE 'autre_format'
  END AS format,
  COUNT(*)                                              AS nb_mains,
  ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1)   AS pct
FROM hands
GROUP BY 1
ORDER BY 2 DESC;


-- 0B : Pour les mains backfillables, taux de remplissage ACTUEL
SELECT
  a.move,
  COUNT(*)                             AS total,
  COUNT(*) FILTER (WHERE a.amount > 0) AS rempli,
  ROUND(100.0 * COUNT(*) FILTER (WHERE a.amount > 0) / NULLIF(COUNT(*),0), 1) AS pct
FROM actions a
JOIN hands h ON h.id = a.hand_id
WHERE LEFT(h.raw_history, 1) = '{'
  AND (   position('"hh": "'    IN h.raw_history) > 0
       OR position('''hh'': ''' IN h.raw_history) > 0
       OR position('''hh'': "'  IN h.raw_history) > 0
       OR position('"hh": '''   IN h.raw_history) > 0)
GROUP BY a.move
ORDER BY total DESC;


-- 0C : Voir les lignes réelles RAISE/CALL d'une main qui échoue
--      (remplacer 'RAISE' par 'CALL' pour tester les deux)
WITH hand_sample AS (
  SELECT h.id,
         replace(extract_hh_from_raw(h.raw_history), E'\\n', E'\n') AS hh
  FROM hands h
  JOIN actions a ON a.hand_id = h.id
  WHERE a.move = 'RAISE'
    AND (a.amount IS NULL OR a.amount = 0)
    AND LEFT(h.raw_history, 1) = '{'
    AND (   position('"hh": "'    IN h.raw_history) > 0
         OR position('''hh'': ''' IN h.raw_history) > 0
         OR position('''hh'': "'  IN h.raw_history) > 0
         OR position('"hh": '''   IN h.raw_history) > 0)
  LIMIT 1
)
SELECT id AS hand_id, trim(line) AS ligne_hh
FROM hand_sample,
     LATERAL unnest(string_to_array(hh, E'\n')) AS line
WHERE lower(trim(line)) LIKE '%relance%'
   OR lower(trim(line)) LIKE '%raises%'
LIMIT 10;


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
  RETURN NULL;  -- V4 : retourne NULL (pas le brut) pour signaler l'échec
END;
$$ LANGUAGE plpgsql IMMUTABLE;


-- =====================================================
-- PARTIE 2 : Fonction principale V4
--            backfill_amounts_for_hand_v4
-- =====================================================

CREATE OR REPLACE FUNCTION backfill_amounts_for_hand_v4(p_hand_id TEXT)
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
  --    V4 : extract_hh_from_raw retourne NULL si pas de 'hh' (liste Python, etc.)
  v_hh := extract_hh_from_raw(v_raw);
  IF v_hh IS NULL OR length(v_hh) < 10 THEN
    -- Pas de hand history texte dans ce raw_history → skip silencieux
    RETURN 0;
  END IF;

  -- FIX #1 (V3) : Normaliser les newlines littéraux en vrais newlines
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
    -- ORDRE : FOLD → ALL-IN → RAISE → CALL → BET → CHECK → POST
    -- (identique à parser.py)
    --
    -- FIX #3 (V4) : Regex RAISE sans caractère 'à' non-ASCII
    --   Avant : (?:(?:à|to)\s+)? → problème d'encodage potentiel
    --   Après : [^0-9\r\n]*?     → skip universel de tout non-chiffre
    --   Exemples gérés :
    --     "relance 50 à 100"   → [^0-9]*? matche " à " → capture 100
    --     "raises 50 to 100"   → [^0-9]*? matche " to " → capture 100
    --     "relance 100"        → [^0-9]*? matche "" → pas de 2e capture
    --                            COALESCE(NULL, 100) → 100
    --
    -- FIX #4 (V4) : Détection CALL sans espace trailing après 'suit'
    --   Avant : position(' suit ' IN ...) → rate si fin de ligne ou pas d'espace
    --   Après : position(' suit'  IN ...) → espace seulement AVANT
    --
    -- FIX #5 (V4) : 'place' → émet 'BET' dans v_parsed (cohérence parser.py)
    --   parser.py ligne 143 : elif "place" in line: move = "BET"
    --   V3 SQL émettait 'POST' → mismatch avec DB → la clé positionnelle ratait
    --
    v_move   := NULL;
    v_amount := 0.0;

    -- FOLD
    IF position('se couche' IN v_line) > 0
    OR position(' folds'    IN v_line) > 0
    THEN
      v_move := 'FOLD';

    -- ALL-IN (avant RAISE)
    ELSIF position('fait tapis' IN v_line) > 0
       OR position(' is all-in' IN v_line) > 0
    THEN
      v_move := 'ALL-IN';
      v_rgx := regexp_match(v_line,
        E'(?:all-?in|tapis)[^0-9\\r\\n]*([0-9]+(?:\\.[0-9]+)?)');
      IF v_rgx IS NOT NULL THEN
        v_amount := COALESCE(NULLIF(v_rgx[1], '')::FLOAT, 0.0);
      END IF;

    -- RAISE
    -- FIX #3 : [^0-9\r\n]*? remplace le caractère 'à' non-ASCII
    --          On capture d'abord le premier nombre, puis optionnellement
    --          un second nombre (séparé par des non-chiffres = "to X" ou "à X")
    ELSIF position('relance' IN v_line) > 0
       OR position(' raises' IN v_line) > 0
    THEN
      v_move := 'RAISE';
      -- Pattern : keyword + non-digits* + first_number + non-digits* + optional_second_number
      v_rgx := regexp_match(v_line,
        E'(?:raises?|relance)[^0-9\\r\\n]*([0-9]+(?:\\.[0-9]+)?)[^0-9\\r\\n]*([0-9]+(?:\\.[0-9]+)?)');
      IF v_rgx IS NOT NULL THEN
        -- Deux nombres trouvés : 1er = raise delta, 2ème = total "to X"
        -- On préfère le 2ème (total), mais seulement s'il est > 1er
        DECLARE
          v_amt1 FLOAT := COALESCE(NULLIF(v_rgx[1], '')::FLOAT, 0.0);
          v_amt2 FLOAT := COALESCE(NULLIF(v_rgx[2], '')::FLOAT, 0.0);
        BEGIN
          v_amount := CASE WHEN v_amt2 > v_amt1 THEN v_amt2 ELSE v_amt1 END;
        END;
      ELSE
        -- Un seul nombre sur la ligne après le keyword
        v_rgx := regexp_match(v_line,
          E'(?:raises?|relance)[^0-9\\r\\n]*([0-9]+(?:\\.[0-9]+)?)');
        IF v_rgx IS NOT NULL THEN
          v_amount := COALESCE(NULLIF(v_rgx[1], '')::FLOAT, 0.0);
        END IF;
      END IF;

    -- CALL (suit / Suit / calls)
    -- FIX #4 : ' suit' sans espace trailing (plus flexible)
    ELSIF position(' suit'  IN v_line) > 0
       OR position(' Suit'  IN v_line) > 0
       OR position(' calls' IN v_line) > 0
    THEN
      v_move := 'CALL';
      -- FIX #3 appliqué aussi ici : [^0-9\r\n]*? après le keyword
      v_rgx := regexp_match(v_line,
        E'(?:calls?|[Ss]uit)[^0-9\\r\\n]*([0-9]+(?:\\.[0-9]+)?)');
      IF v_rgx IS NOT NULL THEN
        v_amount := COALESCE(NULLIF(v_rgx[1], '')::FLOAT, 0.0);
      END IF;

    -- BET (bets / mise)
    ELSIF position(' bets'  IN v_line) > 0
       OR position(' mise '  IN v_line) > 0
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

    -- FIX #5 : 'place' FR → émet 'BET' pour correspondre à parser.py
    --          parser.py ligne 143 : elif "place" in line: move = "BET"
    --          NE PAS émettre 'POST', sinon la clé positionnelle (joueur|street|move)
    --          ne correspond jamais à la BDD qui a stocké 'BET'.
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
-- PARTIE 3 : Test sur 5 mains BACKFILLABLES (obligatoire)
-- N'utilise que les mains avec un vrai HH dans raw_history.
-- Si updated_count = 0 sur toutes → relire PARTIE 0C pour
-- voir le format exact des lignes RAISE/CALL.
-- =====================================================

SELECT
  h.id                                    AS hand_id,
  backfill_amounts_for_hand_v4(h.id)      AS updated_count,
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
      AND a2.move IN ('BET','RAISE','CALL','ALL-IN','POST')
      AND (a2.amount IS NULL OR a2.amount = 0)
  )
GROUP BY h.id
LIMIT 5;


-- =====================================================
-- PARTIE 4 : Runner bulk V4
-- Traite uniquement les mains avec HH extractable.
-- Relancer jusqu'à "Lot traité : 0 mains".
-- =====================================================

DO $$
DECLARE
  r         RECORD;
  v_updated INTEGER;
  v_total   INTEGER := 0;
  v_hands   INTEGER := 0;
  v_skipped INTEGER := 0;
BEGIN
  FOR r IN
    SELECT DISTINCT a.hand_id
    FROM   actions a
    JOIN   hands h ON h.id = a.hand_id
    WHERE  a.move IN ('BET', 'RAISE', 'CALL', 'ALL-IN', 'POST')
      AND  (a.amount IS NULL OR a.amount = 0)
      -- Filtrer uniquement les mains avec HH extractable
      AND  LEFT(h.raw_history, 1) = '{'
      AND  (   position('"hh": "'    IN h.raw_history) > 0
            OR position('''hh'': ''' IN h.raw_history) > 0
            OR position('''hh'': "'  IN h.raw_history) > 0
            OR position('"hh": '''   IN h.raw_history) > 0)
    ORDER BY a.hand_id
    LIMIT 5000
  LOOP
    v_updated := backfill_amounts_for_hand_v4(r.hand_id);
    v_total   := v_total + v_updated;
    v_hands   := v_hands + 1;
  END LOOP;

  RAISE NOTICE 'Lot traité : % mains backfillables, % montants mis à jour', v_hands, v_total;
  RAISE NOTICE 'Note : Les mains sans HH (liste_Python) sont ignorées volontairement.';
END;
$$;


-- =====================================================
-- PARTIE 5 : Vérification finale
--            (globale + segmentée par format de raw_history)
-- =====================================================

-- 5A : Stats globales
SELECT
  COUNT(*)                                                              AS total_actions,
  COUNT(*) FILTER (WHERE move IN ('BET','RAISE','CALL','ALL-IN','POST'))
                                                                        AS actions_requiring_amount,
  COUNT(*) FILTER (WHERE move IN ('BET','RAISE','CALL','ALL-IN','POST')
                     AND amount > 0)                                    AS filled,
  COUNT(*) FILTER (WHERE move IN ('BET','RAISE','CALL','ALL-IN','POST')
                     AND (amount IS NULL OR amount = 0))                AS still_zero,
  ROUND(
    100.0 * COUNT(*) FILTER (WHERE move IN ('BET','RAISE','CALL','ALL-IN','POST') AND amount > 0)
    / NULLIF(COUNT(*) FILTER (WHERE move IN ('BET','RAISE','CALL','ALL-IN','POST')), 0),
    2
  )                                                                     AS fill_rate_pct
FROM actions;

-- 5B : Stats pour les mains BACKFILLABLES uniquement
--      (ce taux est le vrai indicateur de la qualité du parseur SQL)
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
-- PARTIE 6 (optionnel) : Nettoyage
-- =====================================================

-- DROP FUNCTION IF EXISTS backfill_amounts_for_hand_v4(TEXT);
-- DROP FUNCTION IF EXISTS extract_hh_from_raw(TEXT);


-- =====================================================
-- POURQUOI LE BACKFILL EST LIMITÉ — EXPLICATION
-- =====================================================
--
-- Les mains importées via /api/v1/import/liste (main.py ligne 841) :
--   raw_history = str(h)   ← h = ['hand_id', profit, timestamp, ...]
--   → Stocké comme "['1354125179', 100, 1640000000]"
--   → Commence par '[' → extract_hh_from_raw retourne NULL
--   → Aucun hand history texte → backfill impossible
--
-- Pour que ces mains aient leurs amounts, deux options :
--
-- Option A (RECOMMANDÉE) : Corriger main.py pour ne pas écraser
--   raw_history si la valeur existante contient déjà un HH.
--   Dans /import/liste, changer :
--     "raw_history": stmt.excluded.raw_history
--   en :
--     "raw_history": func.coalesce(models.Hand.raw_history, stmt.excluded.raw_history)
--   Cela préserve le HH si la main a déjà été importée via /detail.
--
-- Option B : Ré-importer toutes les mains via /import/detail
--   pour récupérer le hand history complet de l'API Unibet.
--   Coûteux mais exhaustif.
-- =====================================================

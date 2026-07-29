-- =====================================================
-- MIGRATION V3 : Backfill de la colonne amount (table actions)
-- Date : 2026-02-20
-- Version : 3 — réécriture après taux de succès V2 = 2.56%
--
-- ┌─────────────────────────────────────────────────────────┐
-- │                 BUGS IDENTIFIÉS EN V2                   │
-- ├─────────────────────────────────────────────────────────┤
-- │ #1 [CRITIQUE ~95%] Newlines stockées en '\n' LITTÉRAL   │
-- │    Python str({'hh': text}) convertit les vrais \n en   │
-- │    séquences littérales backslash+n.                    │
-- │    string_to_array(v_hh, E'\n') split sur VRAI newline  │
-- │    → tout le HH = 1 ligne → 0 phase détectée → 0 action │
-- │                                                         │
-- │ #2 [SÉRIEUX]  Regex SQL : mauvais interprétation des \\ │
-- │    Avec standard_conforming_strings=on (Supabase/PG15), │
-- │    '[\\d]+' envoie [\\d]+ au moteur regex =             │
-- │    "classe contenant \ ou d" → ne matche JAMAIS 20/100  │
-- │    → v_amount reste 0 → UPDATE bloqué par > 0           │
-- │                                                         │
-- │ #3 [MINEUR]   Regex RAISE FR : "relance à 100" échoue   │
-- │               Regex POST FR  : "la petite blinde" manque │
-- │                                                         │
-- │ #4 [PERF]     1 UPDATE par action → trop lent sur 1M    │
-- └─────────────────────────────────────────────────────────┘
--
-- CORRECTIONS V3 :
--   #1 → replace(v_hh, E'\\n', E'\n') avant split
--         (normalise littéral \n → vrai newline)
--   #2 → Préfixe E'' sur tous les patterns regexp_match
--         (E'[\\d]+' → string [\d]+ → regex digit ✓)
--   #3 → RAISE : (?:(?:à|to)\s+)? avant premier montant
--         POST  : capturer le dernier nombre de la ligne
--   #4 → Batch UPDATE via UNNEST(v_ids, v_amounts)
--
-- INSTRUCTIONS :
--   Exécuter PARTIE 0 en premier (diagnostic de 30 secondes).
--   Ensuite PARTIE 1, puis 2, puis 3 (test 5 mains),
--   puis PARTIE 4 en boucle jusqu'à "Lot traité : 0 mains",
--   puis PARTIE 5 (vérification finale).
-- =====================================================


-- =====================================================
-- PARTIE 0 : DIAGNOSTIC — Confirmer les causes racines
--            Durée : < 5s, à exécuter AVANT tout le reste
-- =====================================================

-- 0A : Format des newlines dans raw_history
--      Résultat attendu : quasi 100% 'literal_backslash_n'
SELECT
  CASE
    WHEN position(E'\n'  IN extract_hh_from_raw(raw_history)) > 0 THEN 'real_newline'
    WHEN position(E'\\n' IN extract_hh_from_raw(raw_history)) > 0 THEN 'literal_backslash_n'
    ELSE 'no_newlines_found'
  END AS newline_format,
  COUNT(*) AS nb_mains
FROM hands
WHERE raw_history IS NOT NULL
GROUP BY 1
ORDER BY 2 DESC;

-- 0B : Vérifier l'extraction du HH (les marqueurs 'hh' sont-ils trouvés ?)
--      Si extracted_len = total_raw_len → extraction échoue (retourne tout le raw)
SELECT
  AVG(length(extract_hh_from_raw(raw_history)))::INT AS avg_extracted_len,
  AVG(length(raw_history))::INT                      AS avg_raw_len,
  MIN(length(extract_hh_from_raw(raw_history)))      AS min_extracted_len
FROM hands
WHERE raw_history IS NOT NULL
LIMIT 1;

-- 0C : Taux de remplissage actuel par type de move
SELECT
  move,
  COUNT(*)                              AS total,
  COUNT(*) FILTER (WHERE amount > 0)   AS rempli,
  COUNT(*) FILTER (WHERE amount = 0 OR amount IS NULL) AS vide,
  ROUND(100.0 * COUNT(*) FILTER (WHERE amount > 0) / NULLIF(COUNT(*),0), 1) AS pct
FROM actions
GROUP BY move
ORDER BY total DESC;


-- =====================================================
-- PARTIE 1 : Conserver la fonction utilitaire extract_hh_from_raw
--            (identique à V2 – aucun changement requis ici)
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

  RETURN raw;
END;
$$ LANGUAGE plpgsql IMMUTABLE;


-- =====================================================
-- PARTIE 2 : Fonction principale V3
--            backfill_amounts_for_hand_v3
-- =====================================================

CREATE OR REPLACE FUNCTION backfill_amounts_for_hand_v3(p_hand_id TEXT)
RETURNS INTEGER AS $$
DECLARE
  v_raw        TEXT;
  v_hh         TEXT;
  v_lines      TEXT[];
  v_line       TEXT;
  v_phase      TEXT := NULL;

  -- Noms des joueurs triés par longueur décroissante
  v_names      TEXT[];
  v_name       TEXT;
  v_found_name TEXT;

  -- Détection du move
  v_move       TEXT;
  v_amount     FLOAT;
  v_rgx        TEXT[];

  -- Tableau des actions parsées (ordre d'apparition dans le texte)
  v_parsed     JSONB[];
  v_entry      JSONB;

  -- Correspondance avec les actions BDD
  v_action     RECORD;
  v_counters   JSONB := '{}';
  v_key        TEXT;
  v_seen       INTEGER;
  v_occ        INTEGER;
  v_match_amt  FLOAT;
  v_updated    INTEGER := 0;
  i            INTEGER;

  -- Pour le batch UPDATE (FIX #4)
  v_ids        INT[];
  v_amounts    FLOAT[];
BEGIN
  -- 1. Récupérer raw_history
  SELECT raw_history INTO v_raw FROM hands WHERE id = p_hand_id;
  IF v_raw IS NULL THEN RETURN 0; END IF;

  -- 2. Extraire le texte de la main
  v_hh := extract_hh_from_raw(v_raw);
  IF v_hh IS NULL OR length(v_hh) < 10 THEN RETURN 0; END IF;

  -- -----------------------------------------------
  -- FIX #1 : Normaliser le format des newlines
  --
  -- Python str({'hh': text}) stocke les sauts de ligne
  -- comme séquences littérales '\n' (backslash + n, 2 chars).
  -- On les convertit en vrais newlines avant de splitter.
  -- Si le texte a déjà de vrais newlines, replace() est no-op.
  -- -----------------------------------------------
  v_hh   := replace(v_hh, E'\\n', E'\n');
  v_lines := string_to_array(v_hh, E'\n');

  IF array_length(v_lines, 1) IS NULL OR array_length(v_lines, 1) <= 1 THEN
    RETURN 0;  -- Impossible de splitter → on abandonne cette main
  END IF;

  -- 3. Récupérer les noms de joueurs (triés par longueur décroissante
  --    pour éviter les collisions de préfixe entre noms)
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
    -- Nettoyer les espaces et \r résiduels
    v_line := trim(both E' \t\r' FROM v_line);
    IF v_line = '' THEN CONTINUE; END IF;

    -- ---- Détection de la rue (bilingue FR/EN, calquée sur parser.py) ----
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
    ELSIF position('*** Rivi'  IN v_line) > 0   -- couvre "Rivière"
       OR position('*** River' IN v_line) > 0
    THEN
      v_phase := 'River';   CONTINUE;
    ELSIF position('*** Sommaire' IN v_line) > 0
       OR position('*** Summary'  IN v_line) > 0
    THEN
      v_phase := 'Summary'; CONTINUE;
    ELSIF starts_with(v_line, '***') THEN
      CONTINUE;  -- Tout autre marqueur *** est ignoré
    END IF;

    -- Ignorer les lignes hors phase ou dans le résumé
    IF v_phase IS NULL OR v_phase = 'Summary' THEN CONTINUE; END IF;

    -- ---- Identifier le joueur (commence par "Nom ") ----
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
    -- FIX #2 : Tous les patterns regexp_match utilisent le préfixe E''
    --          E'[\\d]+' → string contient [\d]+ → regex digit class ✓
    --          Sans E, avec standard_conforming_strings=on :
    --          '[\\d]+' → regex reçoit [\\d]+ → classe (\, d) → JAMAIS de chiffres
    --
    -- ORDRE : FOLD → ALL-IN → RAISE → CALL → BET → CHECK → POST
    -- (identique à parser.py pour garantir la cohérence)
    v_move   := NULL;
    v_amount := 0.0;

    -- FOLD
    IF position('se couche' IN v_line) > 0
    OR position(' folds'    IN v_line) > 0
    THEN
      v_move := 'FOLD';

    -- ALL-IN
    ELSIF position('fait tapis' IN v_line) > 0
       OR position(' is all-in' IN v_line) > 0
    THEN
      v_move := 'ALL-IN';
      -- FIX #2 : préfixe E''
      v_rgx := regexp_match(v_line,
        E'(?:all-?in|tapis)(?:\\s+(?:with|avec))?\\s+([0-9]+(?:\\.[0-9]+)?)');
      IF v_rgx IS NOT NULL THEN
        v_amount := COALESCE(NULLIF(v_rgx[1], '')::FLOAT, 0.0);
      END IF;

    -- RAISE
    -- FIX #2 : préfixe E''
    -- FIX #3 : (?:(?:à|to)\s+)? gère "relance à 100"
    ELSIF position('relance' IN v_line) > 0
       OR position(' raises' IN v_line) > 0
    THEN
      v_move := 'RAISE';
      v_rgx := regexp_match(v_line,
        E'(?:raises?|relance)\\s+(?:(?:à|to)\\s+)?([0-9]+(?:\\.[0-9]+)?)(?:\\s+(?:to|à)\\s+([0-9]+(?:\\.[0-9]+)?))?');
      IF v_rgx IS NOT NULL THEN
        -- Préférer le montant "to X" (taille totale), sinon le montant delta
        v_amount := COALESCE(
          NULLIF(v_rgx[2], '')::FLOAT,
          NULLIF(v_rgx[1], '')::FLOAT,
          0.0
        );
      END IF;

    -- CALL  (suit / Suit / calls)
    ELSIF position(' suit '  IN v_line) > 0
       OR position(' Suit '  IN v_line) > 0
       OR position(' calls'  IN v_line) > 0
    THEN
      v_move := 'CALL';
      -- FIX #2 : préfixe E''
      v_rgx := regexp_match(v_line,
        E'(?:calls?|[Ss]uit)\\s+([0-9]+(?:\\.[0-9]+)?)');
      IF v_rgx IS NOT NULL THEN
        v_amount := COALESCE(NULLIF(v_rgx[1], '')::FLOAT, 0.0);
      END IF;

    -- BET  (bets / mise)
    ELSIF position(' bets' IN v_line) > 0
       OR position(' mise ' IN v_line) > 0
    THEN
      v_move := 'BET';
      -- FIX #2 : préfixe E''
      v_rgx := regexp_match(v_line,
        E'(?:bets?|mise)\\s+([0-9]+(?:\\.[0-9]+)?)');
      IF v_rgx IS NOT NULL THEN
        v_amount := COALESCE(NULLIF(v_rgx[1], '')::FLOAT, 0.0);
      END IF;

    -- CHECK
    ELSIF position('parole'  IN v_line) > 0
       OR position(' checks' IN v_line) > 0
    THEN
      v_move := 'CHECK';

    -- POST (blindes / antes)
    -- FIX #3 : Capturer le PREMIER nombre après le mot-clé POST,
    --          en sautant les mots non-numériques (blind type en FR/EN).
    --
    --  ✓ "posts small blind 10"           → skip "small blind "  → 10
    --  ✓ "posts big blind 20"             → skip "big blind "    → 20
    --  ✓ "posts 10"                        → skip ""              → 10
    --  ✓ "place la petite blinde 10"       → skip "la petite blinde " → 10
    --  ✓ "posts small blind 10 in hand #1354125586" → 10 (pas l'ID de main)
    --
    -- ⚠️  NE PAS utiliser "dernier nombre de la ligne" :
    --     certaines lignes se terminent par l'ID de la main,
    --     ce qui stockerait 1354125586 comme montant de blinde.
    ELSIF position(' posts ' IN v_line) > 0
       OR position(' place ' IN v_line) > 0
    THEN
      v_move := 'POST';
      -- [^0-9\r\n]*? = non-greedy skip des mots non-numériques (type de blinde)
      v_rgx := regexp_match(v_line,
        E'(?:posts?|place)\\s+(?:[^0-9\\r\\n]*?)([0-9]+(?:\\.[0-9]+)?)');
      IF v_rgx IS NOT NULL THEN
        v_amount := COALESCE(NULLIF(v_rgx[1], '')::FLOAT, 0.0);
      END IF;

    END IF;

    -- Ajouter à la liste des actions parsées
    IF v_move IS NOT NULL THEN
      v_parsed := v_parsed || jsonb_build_object(
        'p', v_found_name,
        's', v_phase,
        'm', v_move,
        'a', COALESCE(v_amount, 0.0)
      );
    END IF;
  END LOOP;  -- fin du FOREACH sur les lignes

  -- Aucune action parsée → rien à faire
  IF array_length(v_parsed, 1) IS NULL THEN RETURN 0; END IF;

  -- -----------------------------------------------
  -- 5. Correspondance positionnelle : DB action Nième ↔ parsée Nième
  --    Pour chaque triplet (joueur, street, move), on compte les occurrences
  --    dans l'ordre d'id pour trouver la bonne entrée dans v_parsed.
  -- -----------------------------------------------
  v_counters := '{}';

  FOR v_action IN
    SELECT id, player_name, street, move
    FROM   actions
    WHERE  hand_id = p_hand_id
    ORDER BY id
  LOOP
    -- Clé unique pour le triplet (chr(1) = séparateur sûr, absent des noms et des valeurs contrôlées)
    -- chr(0) interdit dans TEXT PostgreSQL (null byte) → on utilise chr(1) à la place
    v_key  := v_action.player_name || chr(1) || v_action.street || chr(1) || v_action.move;
    v_seen := COALESCE((v_counters->>v_key)::INTEGER, 0) + 1;
    v_counters := jsonb_set(v_counters, ARRAY[v_key], to_jsonb(v_seen));

    -- Trouver la v_seen-ième occurrence de ce triplet dans v_parsed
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

    -- -----------------------------------------------
    -- FIX #4 : Accumuler dans des tableaux pour batch UPDATE
    --          Au lieu d'un UPDATE par action, on fera
    --          UN SEUL UPDATE par main via UNNEST.
    -- -----------------------------------------------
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
-- PARTIE 3 : Test sur 5 mains — OBLIGATOIRE avant le bulk
-- Contrôler que updated_count > 0 et que les montants sont cohérents.
-- Si updated_count = 0 sur toutes les mains → STOP, relire le diagnostic PARTIE 0.
-- =====================================================

SELECT
  h.id                                    AS hand_id,
  backfill_amounts_for_hand_v3(h.id)      AS updated_count,
  COUNT(a.id)                             AS total_actions,
  COUNT(a.id) FILTER (WHERE a.amount > 0) AS actions_with_amount_after
FROM hands h
JOIN actions a ON a.hand_id = h.id
WHERE EXISTS (
  SELECT 1 FROM actions a2
  WHERE a2.hand_id = h.id
    AND a2.move IN ('BET','RAISE','CALL','ALL-IN','POST')
    AND (a2.amount IS NULL OR a2.amount = 0)
)
GROUP BY h.id
LIMIT 5;


-- =====================================================
-- PARTIE 4 : Runner bulk V3
-- Traite 5 000 mains par exécution.
-- Relancer autant de fois que nécessaire jusqu'au message :
--   "Lot traité : 0 mains, 0 montants mis à jour"
-- =====================================================

DO $$
DECLARE
  r         RECORD;
  v_updated INTEGER;
  v_total   INTEGER := 0;
  v_hands   INTEGER := 0;
BEGIN
  FOR r IN
    -- Sélectionner les mains qui ont encore des actions non remplies
    SELECT DISTINCT a.hand_id
    FROM   actions a
    WHERE  a.move IN ('BET', 'RAISE', 'CALL', 'ALL-IN', 'POST')
      AND  (a.amount IS NULL OR a.amount = 0)
    ORDER BY a.hand_id
    LIMIT 5000
  LOOP
    v_updated := backfill_amounts_for_hand_v3(r.hand_id);
    v_total   := v_total + v_updated;
    v_hands   := v_hands + 1;
  END LOOP;

  RAISE NOTICE 'Lot traité : % mains, % montants mis à jour', v_hands, v_total;
END;
$$;


-- =====================================================
-- PARTIE 5 : Vérification finale
-- =====================================================

SELECT
  COUNT(*)                                                          AS total_actions,
  COUNT(*) FILTER (WHERE move IN ('BET','RAISE','CALL','ALL-IN','POST'))
                                                                    AS actions_requiring_amount,
  COUNT(*) FILTER (WHERE move IN ('BET','RAISE','CALL','ALL-IN','POST')
                     AND amount > 0)                                AS filled,
  COUNT(*) FILTER (WHERE move IN ('BET','RAISE','CALL','ALL-IN','POST')
                     AND (amount IS NULL OR amount = 0))            AS still_zero,
  ROUND(
    100.0 * COUNT(*) FILTER (WHERE move IN ('BET','RAISE','CALL','ALL-IN','POST') AND amount > 0)
    / NULLIF(COUNT(*) FILTER (WHERE move IN ('BET','RAISE','CALL','ALL-IN','POST')), 0),
    2
  )                                                                 AS fill_rate_pct
FROM actions;


-- =====================================================
-- PARTIE 6 (optionnel) : Nettoyage des fonctions helper
-- À exécuter APRÈS avoir confirmé que tout est correct.
-- =====================================================

-- DROP FUNCTION IF EXISTS backfill_amounts_for_hand_v3(TEXT);
-- DROP FUNCTION IF EXISTS extract_hh_from_raw(TEXT);

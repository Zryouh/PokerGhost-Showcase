-- =====================================================
-- MIGRATION : Backfill de la colonne amount (table actions)
-- Date : 2026-02-20
-- Problème : amount = 0 pour 100% des actions → Open Shove toujours à 0
-- Solution : Re-parser raw_history ligne par ligne en PL/pgSQL
--            Correspondance positionnelle : Nième occurrence de (joueur, street, move)
--            dans le texte = Nième action correspondante en BDD (triée par id)
--
-- INSTRUCTIONS D'EXÉCUTION :
--   Supabase Dashboard → SQL Editor → New Query
--   Exécuter chaque PARTIE séparément dans l'ordre indiqué.
--   Si Supabase timeout sur la PARTIE 4, relancer la même PARTIE 4 autant
--   de fois que nécessaire : le filtre avance automatiquement.
-- =====================================================


-- =====================================================
-- PARTIE 1 : Fonction utilitaire extract_hh_from_raw
-- Extrait le texte brut de la main depuis le champ raw_history
-- (stocké soit en plain-text, soit en dict Python stringifié)
-- Durée : < 1s
-- =====================================================

CREATE OR REPLACE FUNCTION extract_hh_from_raw(raw TEXT)
RETURNS TEXT AS $$
DECLARE
  markers TEXT[] := ARRAY['"hh": "', '''hh'': ''', '''hh'': "', '"hh": '''];
  m       TEXT;
  pos     INT;
BEGIN
  IF raw IS NULL THEN RETURN NULL; END IF;

  -- Si c'est un dict Python stringifié (commence par '{'), extraire le champ hh
  IF LEFT(raw, 1) = '{' THEN
    FOREACH m IN ARRAY markers LOOP
      pos := position(m IN raw);
      IF pos > 0 THEN
        -- On prend tout depuis la fin du marqueur (pas de troncature)
        RETURN substring(raw FROM pos + length(m));
      END IF;
    END LOOP;
  END IF;

  -- Pas un dict ou marqueur introuvable → retourner tel quel
  RETURN raw;
END;
$$ LANGUAGE plpgsql IMMUTABLE;


-- =====================================================
-- PARTIE 2 : Fonction principale backfill_amounts_for_hand
-- Algorithme :
--   1. Extraire le texte hh de raw_history
--   2. Lire les noms de joueurs depuis la table players
--   3. Parser le texte ligne par ligne → tableau ordonné de {joueur, street, move, amount}
--   4. Pour chaque action en BDD (triée par id), trouver la Nième occurrence
--      du même triplet (joueur, street, move) dans le tableau parsé et UPDATE amount.
-- Retourne : nombre de lignes mises à jour
-- Durée : ~1-5ms par main
-- =====================================================

CREATE OR REPLACE FUNCTION backfill_amounts_for_hand(p_hand_id TEXT)
RETURNS INTEGER AS $$
DECLARE
  v_raw        TEXT;
  v_hh         TEXT;
  v_lines      TEXT[];
  v_line       TEXT;
  v_phase      TEXT := NULL;

  -- Noms des joueurs triés par longueur décroissante (évite les collisions de préfixe)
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
  v_counters   JSONB := '{}';   -- compteur d'occurrences par (joueur|street|move)
  v_key        TEXT;
  v_seen       INTEGER;
  v_occ        INTEGER;
  v_match_amt  FLOAT;
  v_updated    INTEGER := 0;
  i            INTEGER;
BEGIN
  -- 1. Récupérer raw_history
  SELECT raw_history INTO v_raw FROM hands WHERE id = p_hand_id;
  IF v_raw IS NULL THEN RETURN 0; END IF;

  -- 2. Extraire le texte de la main
  v_hh := extract_hh_from_raw(v_raw);
  IF v_hh IS NULL OR length(v_hh) < 10 THEN RETURN 0; END IF;

  -- 3. Récupérer les noms de joueurs (triés par longueur décroissante)
  SELECT ARRAY_AGG(name ORDER BY length(name) DESC, name)
  INTO v_names
  FROM players
  WHERE hand_id = p_hand_id;

  IF v_names IS NULL THEN RETURN 0; END IF;

  -- 4. Parser le texte ligne par ligne
  v_parsed := ARRAY[]::JSONB[];
  v_lines  := string_to_array(v_hh, E'\n');

  FOREACH v_line IN ARRAY v_lines LOOP
    v_line := trim(v_line);
    IF v_line = '' THEN CONTINUE; END IF;

    -- ---- Détection de la rue ----
    -- Correspondance bilingue FR/EN, calquée sur parser.py
    IF (position('*** Pr' IN v_line) > 0 OR position('*** PRE' IN v_line) > 0)
       AND lower(v_line) LIKE '%flop%'
    THEN
      v_phase := 'Preflop'; CONTINUE;
    ELSIF position('*** Flop ***' IN v_line) > 0 THEN
      v_phase := 'Flop';    CONTINUE;
    ELSIF position('*** Tournant ***' IN v_line) > 0
       OR position('*** Turn ***'     IN v_line) > 0
    THEN
      v_phase := 'Turn';    CONTINUE;
    ELSIF position('*** Rivi' IN v_line) > 0   -- couvre "Rivière"
       OR position('*** River ***' IN v_line) > 0
    THEN
      v_phase := 'River';   CONTINUE;
    ELSIF position('*** Sommaire ***' IN v_line) > 0
       OR position('*** Summary ***'  IN v_line) > 0
    THEN
      v_phase := 'Summary'; CONTINUE;
    ELSIF starts_with(v_line, '***') THEN
      CONTINUE;
    END IF;

    -- Ignorer les lignes hors phase ou dans le résumé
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
    v_move   := NULL;
    v_amount := 0.0;

    -- FOLD
    IF position('se couche' IN v_line) > 0
    OR position(' folds'    IN v_line) > 0
    THEN
      v_move := 'FOLD';

    -- ALL-IN (avant RAISE pour éviter la confusion "fait tapis en relançant")
    ELSIF position('fait tapis'  IN v_line) > 0
       OR position(' is all-in'  IN v_line) > 0
    THEN
      v_move := 'ALL-IN';
      v_rgx := regexp_match(v_line,
        '(?:all-?in|tapis)(?:\s+(?:with|avec))?\s+([\d]+(?:\.[\d]+)?)');
      IF v_rgx IS NOT NULL THEN
        v_amount := NULLIF(v_rgx[1], '')::FLOAT;
      END IF;

    -- RAISE
    ELSIF position('relance' IN v_line) > 0
       OR position(' raises' IN v_line) > 0
    THEN
      v_move := 'RAISE';
      v_rgx := regexp_match(v_line,
        '(?:raises?|relance)\s+([\d]+(?:\.[\d]+)?)(?:\s+(?:to|à)\s+([\d]+(?:\.[\d]+)?))?');
      IF v_rgx IS NOT NULL THEN
        -- Préférer le montant "to X" (taille totale), sinon le montant delta
        v_amount := COALESCE(
          NULLIF(v_rgx[2], '')::FLOAT,
          NULLIF(v_rgx[1], '')::FLOAT
        );
      END IF;

    -- CALL  (suit / Suit / calls)
    ELSIF position(' suit '  IN v_line) > 0
       OR position(' Suit '  IN v_line) > 0
       OR position(' calls'  IN v_line) > 0
    THEN
      v_move := 'CALL';
      v_rgx := regexp_match(v_line,
        '(?:calls?|[Ss]uit)\s+([\d]+(?:\.[\d]+)?)');
      IF v_rgx IS NOT NULL THEN
        v_amount := NULLIF(v_rgx[1], '')::FLOAT;
      END IF;

    -- BET  (bets / mise)
    ELSIF position(' bets'  IN v_line) > 0
       OR position(' mise '  IN v_line) > 0
    THEN
      v_move := 'BET';
      v_rgx := regexp_match(v_line,
        '(?:bets?|mise)\s+([\d]+(?:\.[\d]+)?)');
      IF v_rgx IS NOT NULL THEN
        v_amount := NULLIF(v_rgx[1], '')::FLOAT;
      END IF;

    -- CHECK
    ELSIF position('parole'  IN v_line) > 0
       OR position(' checks' IN v_line) > 0
    THEN
      v_move := 'CHECK';

    -- POST (blindes)
    ELSIF position(' posts ' IN v_line) > 0
       OR position(' place ' IN v_line) > 0
    THEN
      v_move := 'POST';
      v_rgx := regexp_match(v_line,
        '(?:posts?|place)\s+(?:small blind|big blind|ante|small|big)?\s*([\d]+(?:\.[\d]+)?)');
      IF v_rgx IS NOT NULL THEN
        v_amount := NULLIF(v_rgx[1], '')::FLOAT;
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

  -- 5. Correspondance positionnelle : DB action Nième ↔ parsée Nième
  --    Pour chaque triplet (joueur, street, move), on compte les occurrences
  --    dans l'ordre d'id pour trouver la bonne entrée dans v_parsed.
  v_counters := '{}';

  FOR v_action IN
    SELECT id, player_name, street, move
    FROM   actions
    WHERE  hand_id = p_hand_id
    ORDER BY id
  LOOP
    -- Clé unique pour le triplet (chr(0) = séparateur sûr, absent des noms)
    v_key  := v_action.player_name || chr(0) || v_action.street || chr(0) || v_action.move;
    v_seen := COALESCE((v_counters->>v_key)::INTEGER, 0) + 1;
    v_counters := jsonb_set(v_counters, ARRAY[v_key], to_jsonb(v_seen));

    -- Trouver la v_seen-ième occurrence de ce triplet dans v_parsed
    v_occ      := 0;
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

    -- Mettre à jour seulement si le montant extrait est > 0
    IF v_match_amt IS NOT NULL AND v_match_amt > 0 THEN
      UPDATE actions SET amount = v_match_amt WHERE id = v_action.id;
      v_updated := v_updated + 1;
    END IF;
  END LOOP;

  RETURN v_updated;
END;
$$ LANGUAGE plpgsql;


-- =====================================================
-- PARTIE 3 : Diagnostic — vérifier sur 5 mains avant le bulk
-- Contrôler que updated_count > 0 et que les montants sont cohérents
-- =====================================================

SELECT
  h.id                                    AS hand_id,
  backfill_amounts_for_hand(h.id)         AS updated_count,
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
-- PARTIE 4 : Runner bulk — à relancer si Supabase timeout
-- Traite 5 000 mains par exécution.
-- Relancer autant de fois que nécessaire jusqu'au message :
--   "Lot traité : 0 mains"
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
    LIMIT 5000   -- batch : 5000 mains par exécution
  LOOP
    v_updated := backfill_amounts_for_hand(r.hand_id);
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
  COUNT(*)                                              AS total_actions,
  COUNT(*) FILTER (WHERE move IN ('BET','RAISE','CALL','ALL-IN','POST'))
                                                        AS actions_requiring_amount,
  COUNT(*) FILTER (WHERE move IN ('BET','RAISE','CALL','ALL-IN','POST')
                     AND amount > 0)                    AS filled,
  COUNT(*) FILTER (WHERE move IN ('BET','RAISE','CALL','ALL-IN','POST')
                     AND (amount IS NULL OR amount = 0)) AS still_zero,
  ROUND(
    100.0 * COUNT(*) FILTER (WHERE move IN ('BET','RAISE','CALL','ALL-IN','POST') AND amount > 0)
    / NULLIF(COUNT(*) FILTER (WHERE move IN ('BET','RAISE','CALL','ALL-IN','POST')), 0),
    2
  )                                                     AS fill_rate_pct
FROM actions;


-- =====================================================
-- PARTIE 6 (optionnel) : Nettoyage des fonctions helper
-- À exécuter APRÈS avoir confirmé que tout est correct.
-- =====================================================

-- DROP FUNCTION IF EXISTS backfill_amounts_for_hand(TEXT);
-- DROP FUNCTION IF EXISTS extract_hh_from_raw(TEXT);

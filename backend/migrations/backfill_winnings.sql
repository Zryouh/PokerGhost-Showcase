-- =====================================================
-- MIGRATION : Backfill players.winnings (Bug NEUTRAL)
-- Date : 2026-02-25
-- Version : 1
--
-- DIAGNOSTIC CONFIRMÉ :
--   84.7% des mains (188 440) ont is_hero=TRUE mais winnings=0.
--   Cause racine : bug dans parser.py — le bloc "Détection Joueurs"
--   intercepte les lignes Summary (Siège N: ...) via continue avant
--   que le bloc D2 (extraction winnings) ne soit atteint.
--
--   WINNER line : "Siège 1: HeroName (Bouton) montre [...] et gagne (4620)"
--     → REGEX_PLAYER matche (4620) → continue → D2 jamais exécuté → winnings=0
--
--   LOSER line  : "Siège 2: Villain (SB) s'est couché avant le Flop"
--     → REGEX_PLAYER ne matche pas (pas de float) → D2 atteint mais
--       aucun pattern gagn/won ne s'applique → winnings=0
--
-- STRATÉGIE SQL (hybride) :
--   1. Extraire la section Summary du raw_history (extract_hh_from_raw existe déjà)
--   2. Trouver la ligne Summary du héros
--   3. Si "gagne (X)" / "won (X)" / "collected X" → net = X − total_investi
--   4. Si "net result: ±X" → utiliser directement (déjà net)
--   5. Sinon (fold / perdu) → net = −total_investi (depuis actions backfillées)
--
-- PRÉ-REQUIS :
--   - La fonction extract_hh_from_raw() doit exister (créée par backfill_action_amounts_v6.sql)
--   - La table actions doit être backfillée (amounts > 0) via V6
--
-- INSTRUCTIONS D'EXÉCUTION :
--   Supabase Dashboard → SQL Editor → exécuter chaque PARTIE dans l'ordre
-- =====================================================


-- =====================================================
-- PARTIE 0 : État actuel — vérification des winnings
-- (< 1s, lecture seule, aucun risque)
-- =====================================================

SELECT
  COUNT(*) FILTER (WHERE is_hero = TRUE AND winnings = 0)   AS hero_neutral,
  COUNT(*) FILTER (WHERE is_hero = TRUE AND winnings > 0)   AS hero_winner,
  COUNT(*) FILTER (WHERE is_hero = TRUE AND winnings < 0)   AS hero_loser,
  COUNT(*) FILTER (WHERE is_hero = TRUE)                    AS hero_total,
  ROUND(100.0 * COUNT(*) FILTER (WHERE is_hero = TRUE AND winnings = 0)
              / NULLIF(COUNT(*) FILTER (WHERE is_hero = TRUE), 0), 1) AS pct_neutral
FROM players;


-- =====================================================
-- PARTIE 0B : Audit visuel — texte Summary réel
--             Exécuter AVANT de créer la fonction.
--             Vérifier que les patterns correspondent.
-- =====================================================

-- Montre les lignes Summary des 10 premières mains NEUTRAL
-- → Confirme le format exact : "gagne (X)", "won (X)", etc.
WITH neutral_hands AS (
  SELECT p.hand_id, p.name AS hero_name
  FROM players p
  WHERE p.is_hero = TRUE
    AND p.winnings = 0
  LIMIT 10
)
SELECT
  nh.hand_id,
  nh.hero_name,
  -- Extraire uniquement la section Summary (500 premiers caractères)
  substring(
    replace(extract_hh_from_raw(h.raw_history), E'\\n', E'\n')
    FROM GREATEST(
      position('*** Sommaire' IN replace(extract_hh_from_raw(h.raw_history), E'\\n', E'\n')),
      position('*** Summary'  IN replace(extract_hh_from_raw(h.raw_history), E'\\n', E'\n')),
      1
    )
    FOR 600
  ) AS summary_text
FROM neutral_hands nh
JOIN hands h ON h.id = nh.hand_id
WHERE h.raw_history IS NOT NULL
  AND LEFT(h.raw_history, 1) = '{'
LIMIT 10;


-- =====================================================
-- PARTIE 1 : Créer la fonction recalc_winnings_v1
-- (< 1s)
--
-- Logique :
--   A. Calcule total_investi du héros depuis actions
--      (actions backfillées par V6 → fiables)
--   B. Scanne la section Summary ligne par ligne
--   C. Détecte la ligne Summary du héros (position() → pas de regex)
--   D. Par ordre de priorité :
--      - P0 : "net result: ±X"           → retourner X (déjà net)
--      - P1 : "(net ±X)"                 → retourner X (déjà net)
--      - P2 : "gagne/won/collected X"    → retourner X − investi (brut→net)
--      - P3 : "lost/perd X" (rare)       → retourner −|X|
--      - Fallback : héros a perdu        → retourner −investi
-- =====================================================

CREATE OR REPLACE FUNCTION recalc_winnings_v1(p_hand_id TEXT)
RETURNS FLOAT AS $$
DECLARE
  v_raw       TEXT;
  v_hh        TEXT;
  v_hero      TEXT;
  v_lines     TEXT[];
  v_line      TEXT;
  v_in_sum    BOOLEAN := FALSE;
  v_rgx       TEXT[];
  v_invested  FLOAT   := 0.0;
  v_gross     FLOAT;
BEGIN

  -- ── Étape 1 : Identifier le héros ──────────────────────────────────────────
  SELECT name INTO v_hero
  FROM   players
  WHERE  hand_id = p_hand_id
    AND  is_hero  = TRUE
  LIMIT 1;
  IF v_hero IS NULL THEN RETURN NULL; END IF;

  -- ── Étape 2 : Total investi par le héros (actions backfillées V6) ───────────
  SELECT COALESCE(SUM(amount), 0.0) INTO v_invested
  FROM   actions
  WHERE  hand_id     = p_hand_id
    AND  player_name = v_hero
    AND  move        IN ('POST', 'CALL', 'BET', 'RAISE', 'ALL-IN');

  -- ── Étape 3 : Extraire le texte HH depuis raw_history ──────────────────────
  SELECT raw_history INTO v_raw FROM hands WHERE id = p_hand_id;
  IF v_raw IS NULL THEN RETURN -v_invested; END IF;

  v_hh := extract_hh_from_raw(v_raw);
  IF v_hh IS NULL OR length(v_hh) < 10 THEN RETURN -v_invested; END IF;

  -- Reconvertir les \n littéraux en vrais sauts de ligne
  v_hh   := replace(v_hh, E'\\n', E'\n');
  v_lines := string_to_array(v_hh, E'\n');

  -- ── Étape 4 : Scanner la section Summary ───────────────────────────────────
  FOREACH v_line IN ARRAY v_lines LOOP

    v_line := trim(both E' \t\r' FROM v_line);
    IF v_line = '' THEN CONTINUE; END IF;

    -- Détecter l'entrée en section Summary/Sommaire
    IF position('*** Sommaire' IN v_line) > 0
    OR position('*** Summary'  IN v_line) > 0
    THEN
      v_in_sum := TRUE;
      CONTINUE;
    END IF;

    IF NOT v_in_sum            THEN CONTINUE; END IF;
    IF starts_with(v_line, '***') THEN CONTINUE; END IF;

    -- La ligne doit mentionner le héros (recherche littérale, pas regex)
    IF position(v_hero IN v_line) = 0 THEN CONTINUE; END IF;

    -- ── P0 : "net result: ±X"  (format Unibet explicite, déjà net) ──────────
    v_rgx := regexp_match(v_line, 'net result:\s*([+-]?[0-9]+(?:\.[0-9]+)?)');
    IF v_rgx IS NOT NULL THEN
      RETURN v_rgx[1]::FLOAT;
    END IF;

    -- ── P1 : "(net ±X)"  (format alternatif, déjà net) ─────────────────────
    v_rgx := regexp_match(v_line, '\(net\s+([+-]?[0-9]+(?:\.[0-9]+)?)\)');
    IF v_rgx IS NOT NULL THEN
      RETURN v_rgx[1]::FLOAT;
    END IF;

    -- ── P2 : Montant brut gagné → net = brut − investi ───────────────────────
    --   Patterns couverts (FR + EN) :
    --     "gagne (4620)"          "gagné (4620)"
    --     "won (4620)"            "wins (4620)"
    --     "collected 4620"
    --     "remporte (4620)"       "remporté (4620)"
    v_rgx := regexp_match(
      v_line,
      '(?:gagn[e\u00e9]|won|wins?|collected|remport[e\u00e9])\s*\(?([0-9]+(?:\.[0-9]+)?)\)?',
      'i'
    );
    IF v_rgx IS NOT NULL THEN
      v_gross := v_rgx[1]::FLOAT;
      RETURN v_gross - v_invested;   -- Brut → Net
    END IF;

    -- ── P3 : "lost (X)" / "perd X"  (rare, montant explicite négatif) ───────
    v_rgx := regexp_match(
      v_line,
      '(?:lost|perd)\s*\(?([0-9]+(?:\.[0-9]+)?)\)?',
      'i'
    );
    IF v_rgx IS NOT NULL THEN
      RETURN -abs(v_rgx[1]::FLOAT);
    END IF;

    -- ── Fallback : ligne du héros trouvée mais pas de montant ────────────────
    --   → héros a foldé ou perdu au showdown → perd uniquement son investissement
    RETURN -v_invested;

  END LOOP;

  -- Aucune section Summary trouvée → fallback pur actions
  RETURN -v_invested;

END;
$$ LANGUAGE plpgsql;


-- =====================================================
-- PARTIE 2 : Test sur 5 mains NEUTRAL (dry-run)
--            Vérifier que les valeurs calculées sont
--            cohérentes AVANT le bulk UPDATE.
--
-- Attendu :
--   - recalc_winnings : valeur non-nulle (+ ou -)
--   - Pour les gagnants : valeur positive (ex: +2310)
--   - Pour les perdants : valeur négative (ex: -500)
-- =====================================================

SELECT
  p.hand_id,
  p.name                     AS hero,
  p.winnings                 AS winnings_actuel,
  recalc_winnings_v1(p.hand_id) AS winnings_recalc,
  (
    SELECT COALESCE(SUM(amount), 0)
    FROM actions a
    WHERE a.hand_id = p.hand_id
      AND a.player_name = p.name
      AND a.move IN ('POST', 'CALL', 'BET', 'RAISE', 'ALL-IN')
  )                          AS total_investi
FROM players p
WHERE p.is_hero   = TRUE
  AND p.winnings  = 0
LIMIT 5;


-- =====================================================
-- PARTIE 3 : Bulk UPDATE — ciblé sur les FAUX NEUTRES uniquement
--
-- DIAGNOSTIC CONFIRMÉ (2026-02-25) :
--   108 630 faux neutres (héros a investi, winnings=0) → à corriger
--    73 407 vrais neutres (BTN fold, zéro investi)     → à NE PAS TOUCHER
--
-- Stratégie :
--   Le sous-SELECT filtre via actions (SUM amount > 0) pour
--   identifier uniquement les héros qui ont mis des chips.
--   Les vrais BTN folds (investment=0) sont exclus automatiquement.
--
-- Si Supabase SQL Editor timeout (>30s) :
--   → Relancer la même requête autant de fois que nécessaire.
--   → Le filtre `winnings = 0` avance automatiquement.
--   → Pas de doublons, pas de boucle manuelle.
-- =====================================================

UPDATE players p
SET    winnings = recalc_winnings_v1(p.hand_id)
FROM (
  SELECT   p2.hand_id
  FROM     players p2
  LEFT JOIN actions a
         ON a.hand_id     = p2.hand_id
        AND a.player_name = p2.name
        AND a.move IN ('POST', 'CALL', 'BET', 'RAISE', 'ALL-IN')
  WHERE    p2.is_hero  = TRUE
    AND    p2.winnings = 0
  GROUP BY p2.hand_id
  HAVING   COALESCE(SUM(a.amount), 0) > 0   -- Faux neutres seulement
  LIMIT    5000
) sub
WHERE  p.hand_id  = sub.hand_id
  AND  p.is_hero  = TRUE
  AND  p.winnings = 0;


-- =====================================================
-- PARTIE 4 : Vérification après UPDATE
-- =====================================================

SELECT
  COUNT(*) FILTER (WHERE is_hero = TRUE AND winnings = 0)   AS restant_neutral,
  COUNT(*) FILTER (WHERE is_hero = TRUE AND winnings > 0)   AS gagnants,
  COUNT(*) FILTER (WHERE is_hero = TRUE AND winnings < 0)   AS perdants,
  COUNT(*) FILTER (WHERE is_hero = TRUE)                    AS total_hero,
  ROUND((AVG(winnings) FILTER (WHERE is_hero = TRUE))::NUMERIC, 2) AS avg_winnings
FROM players;

-- Distribution de couverture par pattern
-- (Pour valider quelle branche SQL a le plus servi)
WITH sample AS (
  SELECT
    p.hand_id,
    p.name AS hero,
    recalc_winnings_v1(p.hand_id) AS w
  FROM players p
  WHERE p.is_hero = TRUE
  LIMIT 1000
)
SELECT
  CASE
    WHEN w > 0  THEN 'GAGNANT (winnings > 0)'
    WHEN w < 0  THEN 'PERDANT (winnings < 0)'
    WHEN w = 0  THEN 'NUL (split pot ou fold sans mise)'
    ELSE             'NULL (raw_history manquant)'
  END                    AS categorie,
  COUNT(*)               AS nb_mains,
  ROUND(AVG(ABS(w))::NUMERIC, 0) AS abs_moyen
FROM sample
GROUP BY 1
ORDER BY nb_mains DESC;


-- =====================================================
-- PARTIE 5 : Nettoyage (optionnel)
--            À exécuter APRÈS avoir confirmé que tout
--            est correct et que le dashboard est propre.
-- =====================================================

-- DROP FUNCTION IF EXISTS recalc_winnings_v1(TEXT);


-- =====================================================
-- ANNEXE : Requête debug si le résultat est inattendu
--          sur une main spécifique (remplacer l'ID)
-- =====================================================

/*
-- Inspecter une main précise :
SELECT
  p.name, p.is_hero, p.winnings,
  recalc_winnings_v1(p.hand_id) AS recalc,
  (SELECT COALESCE(SUM(amount), 0) FROM actions a
   WHERE a.hand_id = p.hand_id AND a.player_name = p.name
     AND a.move IN ('POST','CALL','BET','RAISE','ALL-IN')) AS investi
FROM players p
WHERE p.hand_id = 'REPLACE_HAND_ID_HERE';

-- Voir le texte Summary de cette main :
SELECT
  substring(
    replace(extract_hh_from_raw(raw_history), E'\\n', E'\n')
    FROM position('*** Sommaire' IN replace(extract_hh_from_raw(raw_history), E'\\n', E'\n'))
    FOR 800
  ) AS summary_raw
FROM hands
WHERE id = 'REPLACE_HAND_ID_HERE';
*/

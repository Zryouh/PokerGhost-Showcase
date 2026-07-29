-- =====================================================
-- DATA RECOVERY FINAL — Récupération des raw_history sains
-- Date : 2026-02-20
--
-- Objectif : Injecter les raw_history sains (Base B, dump 08/02)
-- dans les lignes corrompues de production (raw_history commence par '[').
--
-- ┌──────────────────────────────────────────────────────────────────┐
-- │                     PROCÉDURE COMPLÈTE                           │
-- ├──────────────────────────────────────────────────────────────────┤
-- │ 1. Exécuter PARTIE 0 (diagnostic)                                │
-- │ 2. Exécuter PARTIE 1 (CREATE TABLE staging)                      │
-- │ 3. Exécuter le \COPY via psql (PARTIE 2 — commentée)             │
-- │ 4. Relancer PARTIE 3 en boucle jusqu'à "0 rows affected"         │
-- │ 5. Exécuter PARTIE 4 (vérification)                              │
-- │ 6. Si PARTIE 4B retourne des IDs → les documenter (non récup.)   │
-- │ 7. Exécuter PARTIE 5 (DROP TABLE — après validation)             │
-- └──────────────────────────────────────────────────────────────────┘
--
-- POURQUOI UNE TABLE PERMANENTE (pas TEMP) :
--   PgBouncer Transaction Mode peut router des connexions successives
--   vers des backends PostgreSQL différents. Une table TEMP est locale
--   à la session → disparaît entre deux appels SQL Editor / psql.
--   Une table permanente hands_recovery persiste entre les connexions.
--
-- POURQUOI DES BATCH UPDATE (pas un DO block) :
--   Supabase impose un timeout de ~60s par statement.
--   Un DO block ne peut pas COMMIT en cours de route → timeout garanti
--   sur 200K+ lignes. Le plain UPDATE (LIMIT 5000) dure ~5s par lot
--   et est idempotent : une ligne guérie (raw_history[0] ≠ '[') est
--   automatiquement exclue des passes suivantes.
-- =====================================================


-- =====================================================
-- PARTIE 0 : DIAGNOSTIC PRÉ-OPÉRATOIRE (lecture seule)
--            Exécuter AVANT toute modification.
--            Durée : < 15s
-- =====================================================

-- 0A : Nombre de lignes corrompues (objectif final = 0)
SELECT COUNT(*) AS lignes_corrompues
FROM hands
WHERE LEFT(raw_history, 1) = '[';

-- 0B : Snapshot du total global (doit rester invariant après récupération)
SELECT COUNT(*) AS total_hands
FROM hands;

-- 0C : Distribution complète des formats raw_history (état avant récupération)
SELECT
  CASE
    WHEN raw_history IS NULL
    THEN 'NULL'
    WHEN LEFT(raw_history, 1) = '['
    THEN 'liste_Python  ← CORROMPU (cible du recovery)'
    WHEN LEFT(raw_history, 1) = '{'
      AND (   position('"hh": "'    IN raw_history) > 0
           OR position('''hh'': ''' IN raw_history) > 0
           OR position('''hh'': "'  IN raw_history) > 0
           OR position('"hh": '''   IN raw_history) > 0)
    THEN 'dict_AVEC_hh  ← sain + backfillable'
    WHEN LEFT(raw_history, 1) = '{'
    THEN 'dict_SANS_hh  ← sain mais hh absent'
    ELSE 'autre_format'
  END                                                         AS format,
  COUNT(*)                                                    AS nb_mains,
  ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1)         AS pct
FROM hands
GROUP BY 1
ORDER BY nb_mains DESC;


-- =====================================================
-- PARTIE 1 : Créer la table de staging permanente
--            Idempotent grâce à IF NOT EXISTS.
--            Durée : < 1s
-- =====================================================

CREATE TABLE IF NOT EXISTS hands_recovery (
    id          TEXT PRIMARY KEY,
    raw_history TEXT NOT NULL
);

-- Vérifier que la table est vide avant import (sécurité)
SELECT COUNT(*) AS lignes_en_staging FROM hands_recovery;


-- =====================================================
-- PARTIE 2 : Importer le CSV dans hands_recovery
--
-- ⚠ À EXÉCUTER VIA PSQL, PAS DANS SUPABASE SQL EDITOR
--   (le SQL Editor ne supporte pas \COPY)
--
-- Prérequis :
--   - recovery.csv généré par extract_from_dump.py
--   - psql installé localement
--   - Chaîne de connexion disponible dans .env (DATABASE_URL)
--
-- Connexion :
--   Port 5432 (direct PostgreSQL) recommandé pour éviter les timeouts.
--   Port 6543 (PgBouncer) fonctionne aussi pour \COPY.
--
-- Commande psql complète :
--   psql "postgresql://USER:PASSWORD@HOST:5432/postgres" \
--     -c "\COPY hands_recovery (id, raw_history) FROM 'recovery.csv' WITH (FORMAT CSV, HEADER, ENCODING 'UTF8');"
--
-- Puis vérifier le nombre de lignes importées :
-- =====================================================

-- Décommenter pour vérifier après le \COPY :
-- SELECT COUNT(*) AS lignes_importees FROM hands_recovery;


-- =====================================================
-- PARTIE 3 : Batch UPDATE — Récupération par lots de 5000
--
-- À RELANCER en boucle jusqu'à "0 rows affected".
-- Chaque passe dure ~5s. ~200K lignes → ~40 passes.
--
-- Idempotent : une ligne guérie (LEFT(raw_history,1) ≠ '[')
-- est automatiquement exclue des passes suivantes.
--
-- Tuning du LIMIT :
--   - Durée < 10s  → augmenter à LIMIT 10000
--   - Durée > 30s  → réduire à LIMIT 2000
-- =====================================================

UPDATE hands
SET raw_history = r.raw_history
FROM hands_recovery r
WHERE hands.id = r.id
  AND LEFT(hands.raw_history, 1) = '['
  AND hands.id IN (
      SELECT h.id
      FROM   hands h
      WHERE  LEFT(h.raw_history, 1) = '['
      LIMIT  5000
  );

-- Relancer cette requête jusqu'à "0 rows affected".


-- =====================================================
-- PARTIE 4 : VÉRIFICATION POST-RÉCUPÉRATION
--            Exécuter quand PARTIE 3 retourne 0 rows.
--            Durée : < 15s
-- =====================================================

-- 4A : Lignes encore corrompues (objectif = 0)
--      Si > 0 → soit PARTIE 3 non terminée, soit des lignes non présentes dans le CSV
SELECT COUNT(*) AS encore_corrompues
FROM hands
WHERE LEFT(raw_history, 1) = '[';

-- 4B : Lignes corrompues SANS récupération disponible (non récupérables)
--      Ces IDs existent en production mais PAS dans la sauvegarde du 08/02.
--      → À documenter. Impossible à récupérer sans source alternative.
SELECT h.id AS id_non_recuperable
FROM   hands h
LEFT JOIN hands_recovery r ON r.id = h.id
WHERE  LEFT(h.raw_history, 1) = '['
  AND  r.id IS NULL;

-- 4C : Total invariant (doit être identique à PARTIE 0B)
SELECT COUNT(*) AS total_hands_apres
FROM hands;

-- 4D : Distribution finale des formats (comparer avec PARTIE 0C)
SELECT
  CASE
    WHEN raw_history IS NULL
    THEN 'NULL'
    WHEN LEFT(raw_history, 1) = '['
    THEN 'liste_Python  ← encore corrompu'
    WHEN LEFT(raw_history, 1) = '{'
      AND (   position('"hh": "'    IN raw_history) > 0
           OR position('''hh'': ''' IN raw_history) > 0
           OR position('''hh'': "'  IN raw_history) > 0
           OR position('"hh": '''   IN raw_history) > 0)
    THEN 'dict_AVEC_hh  ← sain + backfillable'
    WHEN LEFT(raw_history, 1) = '{'
    THEN 'dict_SANS_hh  ← sain mais hh absent'
    ELSE 'autre_format'
  END                                                         AS format,
  COUNT(*)                                                    AS nb_mains,
  ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1)         AS pct
FROM hands
GROUP BY 1
ORDER BY nb_mains DESC;

-- 4E : Spot-check — Vérifier 5 IDs récupérés
--      Remplacer les IDs par des IDs réels qui étaient corrompus avant la récupération.
--      Le champ raw_history doit maintenant commencer par '{' et contenir '"hh":'.
-- SELECT id, LEFT(raw_history, 80) AS apercu_raw_history
-- FROM hands
-- WHERE id IN (
--   'ID_1_ETAIT_CORROMPU',
--   'ID_2_ETAIT_CORROMPU',
--   'ID_3_ETAIT_CORROMPU',
--   'ID_4_ETAIT_CORROMPU',
--   'ID_5_ETAIT_CORROMPU'
-- );


-- =====================================================
-- PARTIE 5 : NETTOYAGE
--
-- ⚠ EXÉCUTER SEULEMENT APRÈS VALIDATION COMPLÈTE
--   (PARTIE 4A = 0, PARTIE 4C invariant, spot-check OK)
-- =====================================================

-- DROP TABLE hands_recovery;


-- =====================================================
-- SUITE RECOMMANDÉE APRÈS RÉCUPÉRATION
-- =====================================================
--
-- Une fois les raw_history récupérés, relancer le backfill
-- des montants (actions.amount) via backfill_action_amounts_v4.sql.
--
-- Le diagnostic PARTIE 0 de ce script devrait alors montrer
-- que la catégorie 'dict_AVEC_hh' représente ~90% des mains
-- (au lieu de ~10% avant récupération), ce qui permettra
-- au backfill V4 d'être quasi-exhaustif.
-- =====================================================

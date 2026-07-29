-- ============================================================================
-- MIGRATION : Assigner owner_id aux mains existantes (owner_id = NULL)
-- ============================================================================
--
-- OBJECTIF : Corriger les mains importées avant l'implémentation de owner_id
--
-- ÉTAPE 1 : Trouver le user_id de l'utilisateur actif
-- ÉTAPE 2 : Assigner owner_id à toutes les mains avec owner_id = NULL
--
-- ⚠️ ATTENTION : Exécuter ce script UNIQUEMENT si vous êtes le seul utilisateur
--                ou après avoir identifié le bon user_id à assigner
-- ============================================================================

-- ÉTAPE 1 : Lister les utilisateurs pour identifier le bon user_id
SELECT id, email, player_id, created_at
FROM users
ORDER BY created_at;

-- ÉTAPE 2A : Compter les mains sans owner_id (avant migration)
SELECT COUNT(*) AS hands_without_owner
FROM hands
WHERE owner_id IS NULL;

-- ÉTAPE 2B : Assigner owner_id pour un utilisateur spécifique via son player_id
-- Remplacer 'VOTRE_PLAYER_ID' par le player_id Unibet de l'utilisateur
UPDATE hands
SET owner_id = (
    SELECT id
    FROM users
    WHERE player_id = 'VOTRE_PLAYER_ID'
    LIMIT 1
)
WHERE owner_id IS NULL;

-- ALTERNATIVE : Si un seul utilisateur existe, assigner à cet utilisateur
-- (Décommenter la ligne suivante si applicable)
-- UPDATE hands SET owner_id = (SELECT id FROM users LIMIT 1) WHERE owner_id IS NULL;

-- ÉTAPE 3 : Vérifier le résultat (après migration)
SELECT COUNT(*) AS hands_without_owner
FROM hands
WHERE owner_id IS NULL;

-- ÉTAPE 4 : Vérifier la distribution des mains par utilisateur
SELECT u.email, u.player_id, COUNT(h.id) AS total_hands
FROM users u
LEFT JOIN hands h ON h.owner_id = u.id
GROUP BY u.id, u.email, u.player_id
ORDER BY total_hands DESC;

-- ============================================================================
-- NOTES :
-- - Cette migration est IDEMPOTENTE : elle peut être exécutée plusieurs fois
-- - Les mains déjà assignées (owner_id != NULL) ne seront pas modifiées
-- - Après migration, l'endpoint /missing-days retournera les vrais jours manquants
-- ============================================================================

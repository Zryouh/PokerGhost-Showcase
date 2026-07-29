-- ============================================================================
-- FIX : Nettoyer player_id admin et ajouter contrainte UNIQUE
-- ============================================================================

-- ÉTAPE 1 : Retirer le player_id de l'admin (il ne joue pas, il administre)
UPDATE users
SET player_id = NULL
WHERE is_admin = true;

-- ÉTAPE 2 : Ajouter contrainte UNIQUE sur player_id (ignore les NULL)
-- Empêche 2 utilisateurs d'avoir le même player_id
CREATE UNIQUE INDEX IF NOT EXISTS idx_users_player_id_unique
ON users(player_id)
WHERE player_id IS NOT NULL;

-- ÉTAPE 3 : Vérifier le résultat
SELECT id, email, player_id, is_admin
FROM users
ORDER BY is_admin DESC, email;

-- ============================================================================
-- Résultat attendu :
-- - Admin : player_id = NULL, is_admin = true
-- - Salah : player_id = '42ccff81123e9402', is_admin = false
-- ============================================================================

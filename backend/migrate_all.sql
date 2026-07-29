-- ============================================================================
-- MIGRATION COMPLÈTE : Admin cleanup + Owner_id assignment
-- ============================================================================
-- Ce script fait TOUT en une seule fois :
-- 1. Retire player_id de l'admin
-- 2. Ajoute contrainte UNIQUE sur player_id
-- 3. Migre toutes les mains avec owner_id=NULL vers le bon utilisateur
-- ============================================================================

-- ============================================================================
-- ÉTAPE 1 : Nettoyer le player_id de l'admin
-- ============================================================================

DO $$
DECLARE
    admin_count INTEGER;
BEGIN
    -- Compter les admins avec player_id
    SELECT COUNT(*) INTO admin_count
    FROM users
    WHERE is_admin = true AND player_id IS NOT NULL;

    IF admin_count > 0 THEN
        RAISE NOTICE 'Nettoyage de % admin(s) avec player_id...', admin_count;

        UPDATE users
        SET player_id = NULL
        WHERE is_admin = true;

        RAISE NOTICE '✅ Admin(s) nettoyé(s)';
    ELSE
        RAISE NOTICE '✅ Aucun admin avec player_id (déjà propre)';
    END IF;
END $$;

-- ============================================================================
-- ÉTAPE 2 : Ajouter contrainte UNIQUE sur player_id
-- ============================================================================

DO $$
BEGIN
    -- Vérifier si l'index existe déjà
    IF NOT EXISTS (
        SELECT 1 FROM pg_indexes
        WHERE indexname = 'idx_users_player_id_unique'
    ) THEN
        RAISE NOTICE 'Création de la contrainte UNIQUE sur player_id...';

        CREATE UNIQUE INDEX idx_users_player_id_unique
        ON users(player_id)
        WHERE player_id IS NOT NULL;

        RAISE NOTICE '✅ Contrainte UNIQUE créée';
    ELSE
        RAISE NOTICE '✅ Contrainte UNIQUE existe déjà';
    END IF;
END $$;

-- ============================================================================
-- ÉTAPE 3 : Migrer les mains avec owner_id=NULL
-- ============================================================================

DO $$
DECLARE
    hands_to_migrate INTEGER;
    user_count INTEGER;
    target_user_id VARCHAR(36);
    target_email VARCHAR;
    migrated_count INTEGER;
BEGIN
    -- Compter les mains sans owner_id
    SELECT COUNT(*) INTO hands_to_migrate
    FROM hands
    WHERE owner_id IS NULL;

    RAISE NOTICE 'Mains à migrer : %', hands_to_migrate;

    IF hands_to_migrate = 0 THEN
        RAISE NOTICE '✅ Aucune main à migrer (toutes ont déjà un owner_id)';
        RETURN;
    END IF;

    -- Compter les utilisateurs non-admin avec player_id
    SELECT COUNT(*) INTO user_count
    FROM users
    WHERE player_id IS NOT NULL AND is_admin = false;

    RAISE NOTICE 'Utilisateurs non-admin avec player_id : %', user_count;

    IF user_count = 0 THEN
        RAISE EXCEPTION '❌ ERREUR: Aucun utilisateur avec player_id trouvé. Impossible de migrer.';
    END IF;

    IF user_count = 1 THEN
        -- Un seul utilisateur → migration automatique
        SELECT id, email INTO target_user_id, target_email
        FROM users
        WHERE player_id IS NOT NULL AND is_admin = false
        LIMIT 1;

        RAISE NOTICE 'Migration vers : % (user_id=%)', target_email, target_user_id;

        UPDATE hands
        SET owner_id = target_user_id
        WHERE owner_id IS NULL;

        GET DIAGNOSTICS migrated_count = ROW_COUNT;

        RAISE NOTICE '✅ Migration réussie : % mains assignées à %', migrated_count, target_email;
    ELSE
        -- Plusieurs utilisateurs → afficher la liste et erreur
        RAISE NOTICE '❌ Plusieurs utilisateurs trouvés :';
        FOR target_email, target_user_id IN
            SELECT email, id
            FROM users
            WHERE player_id IS NOT NULL AND is_admin = false
        LOOP
            RAISE NOTICE '  - % (user_id=%)', target_email, target_user_id;
        END LOOP;

        RAISE EXCEPTION 'Migration manuelle requise (plusieurs utilisateurs)';
    END IF;
END $$;

-- ============================================================================
-- ÉTAPE 4 : Vérification finale
-- ============================================================================

DO $$
DECLARE
    hands_without_owner INTEGER;
    total_hands INTEGER;
BEGIN
    SELECT COUNT(*) INTO hands_without_owner FROM hands WHERE owner_id IS NULL;
    SELECT COUNT(*) INTO total_hands FROM hands;

    RAISE NOTICE '========================================';
    RAISE NOTICE 'RÉSULTATS DE LA MIGRATION :';
    RAISE NOTICE '========================================';
    RAISE NOTICE 'Total mains en DB : %', total_hands;
    RAISE NOTICE 'Mains sans owner_id : %', hands_without_owner;
    RAISE NOTICE 'Mains avec owner_id : %', total_hands - hands_without_owner;
    RAISE NOTICE '========================================';

    IF hands_without_owner = 0 THEN
        RAISE NOTICE '✅ MIGRATION COMPLÈTE : Toutes les mains ont un owner_id';
    ELSE
        RAISE WARNING '⚠️ Il reste % mains sans owner_id', hands_without_owner;
    END IF;
END $$;

-- ============================================================================
-- AFFICHER LA DISTRIBUTION DES MAINS PAR UTILISATEUR
-- ============================================================================

SELECT
    u.email,
    u.player_id,
    u.is_admin,
    COUNT(h.id) AS total_hands
FROM users u
LEFT JOIN hands h ON h.owner_id = u.id
GROUP BY u.id, u.email, u.player_id, u.is_admin
ORDER BY u.is_admin DESC, total_hands DESC;

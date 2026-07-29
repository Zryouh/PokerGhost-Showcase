# 🧪 GUIDE D'UTILISATION DES TESTS PHASE 1

## Script de test : `test_phase1_optimizations.py`

Ce script teste automatiquement les optimisations de la Phase 1 avec authentification complète.

---

## 🚀 UTILISATION RAPIDE

### 1. Démarrer le serveur local

```bash
cd poker_ghost_backend
python main.py
```

Le serveur démarre sur `http://localhost:8000` par défaut.

### 2. Lancer les tests

**Dans un autre terminal** :

```bash
cd poker_ghost_backend
python test_phase1_optimizations.py
```

---

## ⚙️ CONFIGURATION

### Variables d'environnement (optionnelles)

```bash
# URL du serveur à tester (défaut: http://localhost:8000)
export TEST_BASE_URL="http://localhost:8000"

# Secret API pour admin bypass (défaut: dev-secret-change-me)
export GHOST_API_SECRET="dev-secret-change-me"
```

### Configuration par défaut

Le script utilise automatiquement :
- **Email test** : `test_phase1@pokerghost.local`
- **Fingerprint** : `TEST_RUNNER_PHASE1_PC`
- **URL** : `http://localhost:8000`

**⚠️ Important** : L'email test est LOCAL uniquement. En production, utilisez un user test dédié.

---

## 🔐 AUTHENTIFICATION

Le script gère automatiquement l'authentification en 2 modes :

### Mode 1 : Création utilisateur test (recommandé)

1. Appel `/api/v1/auth/signup` avec email test
2. Récupération `license_key` automatique
3. Appel `/api/v1/auth/login` pour obtenir JWT token
4. Utilisation du token dans tous les tests

**Headers utilisés** :
```
Authorization: Bearer <jwt_token>
X-Fingerprint: TEST_RUNNER_PHASE1_PC
Content-Type: application/json
```

### Mode 2 : Admin bypass (fallback)

Si l'utilisateur test existe déjà, le script utilise `X-Ghost-Key` :

**Headers utilisés** :
```
X-Ghost-Key: dev-secret-change-me
Content-Type: application/json
```

---

## 📊 TESTS EXÉCUTÉS

### Test 1 : Database Connection (NullPool)
- 10 requêtes rapides sur `/health`
- Vérifie absence d'erreur "prepared statement"
- **Succès** : 10/10 requêtes OK

### Test 2 : UPSERT Atomique
- Import même hand_id 2 fois
- Vérifie 0 race condition
- **Succès** : 200 OK sur les 2 imports, pas d'erreur duplicate

### Test 3 : Batch Operations
- Import 10 mains via `/import/details-batch`
- Mesure performance
- **Succès** : Latency < 5s (excellent) ou < 10s (acceptable)

### Test 4 : Concurrent Imports
- 5 threads importent simultanément
- Vérifie robustesse sous charge
- **Succès** : 5/5 imports OK, 0 erreur

---

## ✅ RÉSULTATS ATTENDUS

### Sortie console (succès)

```
╔════════════════════════════════════════════════════════════╗
║        POKER GHOST - TEST PHASE 1 OPTIMIZATIONS           ║
╚════════════════════════════════════════════════════════════╝

Configuration:
  Base URL: http://localhost:8000
  Test email: test_phase1@pokerghost.local
  Fingerprint: TEST_RUNNER_PHASE1_PC

OK Server accessible: http://localhost:8000

============================================================
SETUP: Authentication
============================================================
  Email test: test_phase1@pokerghost.local
  Fingerprint: TEST_RUNNER_PHASE1_PC
  OK User créé - License: PG-TEST-...
  OK Login OK - User ID: abc123...
  OK Token: eyJ0eXAiOiJKV1QiLCJ...

============================================================
TEST 1: Database Connection (NullPool)
============================================================
  Request 1: 200 - 0.023s
  Request 2: 200 - 0.015s
  ...
  OK - NullPool OK - Pas d'erreur prepared statement

============================================================
TEST 2: UPSERT Atomique /import/list
============================================================
  Import 1: 200 - 0.156s
  Response: {'status': 'success', 'new': 1, ...}
  Import 2 (duplicate): 200 - 0.089s
  Response: {'status': 'success', 'new': 0, ...}
  OK - UPSERT OK - Pas d'erreur race condition
  Performance: 0.156s (import 1), 0.089s (upsert)

============================================================
TEST 3: Batch Operations /import/details-batch
============================================================
  Batch import (10 hands): 200 - 2.341s
  Response: {'status': 'success', 'processed': 10, ...}
  OK - Batch OK - 4.3 hands/sec
  Performance EXCELLENT (< 5s target)

============================================================
TEST 4: Concurrent Imports (Race Condition)
============================================================
  Concurrent imports: 5 success, 0 errors
  Total time: 0.542s
  OK - Concurrent imports OK - 0 race conditions

============================================================
RÉSUMÉ
============================================================
  OK PASS - Database Connection (NullPool)
  OK PASS - UPSERT Atomique
  OK PASS - Batch Operations
  OK PASS - Concurrent Imports

Résultat: 4/4 tests passés

PHASE 1 VALIDÉE - Prêt pour Phase 2 (Async Stats)
```

### Code de sortie

- **0** : Tous les tests passent ✅
- **1** : Au moins un test échoue ❌

---

## ❌ TROUBLESHOOTING

### Erreur : "Server not accessible"

**Cause** : Serveur non démarré ou mauvaise URL

**Solution** :
```bash
# Vérifier que le serveur tourne
curl http://localhost:8000/health

# Ou démarrer le serveur
python main.py
```

---

### Erreur : "401 Unauthorized" sur tous les tests

**Cause** : Problème d'authentification

**Solutions** :
1. Vérifier que `GHOST_API_SECRET` correspond à `.env`
2. Supprimer user test et relancer :
   ```sql
   -- Dans Supabase ou SQLite
   DELETE FROM users WHERE email = 'test_phase1@pokerghost.local';
   ```
3. Vérifier logs serveur pour erreurs JWT

---

### Test "UPSERT Atomique" échoue

**Symptôme** : Erreur "duplicate key" ou "UniqueViolation"

**Cause** : Migration Phase 1 pas exécutée

**Solution** :
```bash
# Vérifier que database.py utilise NullPool
python -c "from database import engine; print(engine.pool.__class__.__name__)"
# Doit afficher: NullPool

# Vérifier que code main.py utilise INSERT...ON CONFLICT
grep -n "on_conflict_do_update" main.py
# Doit trouver des résultats
```

---

### Test "Batch Operations" trop lent (> 10s)

**Cause** : Optimisations pas appliquées

**Solution** :
```bash
# Vérifier migration SQL exécutée
psql $DATABASE_URL -c "SELECT indexname FROM pg_indexes WHERE indexname IN ('idx_hands_owner_date', 'idx_villains_total_hands');"
# Doit retourner 0 rows (index supprimés)

# Vérifier code utilise bulk_insert_mappings
grep -n "bulk_insert_mappings" main.py
# Doit trouver des résultats
```

---

## 🔧 TESTS EN PRODUCTION

**⚠️ NE PAS exécuter les tests directement sur production !**

Pour tester en production :

1. Créer user test dédié manuellement
2. Modifier `TEST_BASE_URL` :
   ```bash
   export TEST_BASE_URL="https://votre-app.railway.app"
   python test_phase1_optimizations.py
   ```
3. **Utiliser un email différent** : `test_prod@pokerghost.local`
4. Nettoyer les données test après :
   ```sql
   DELETE FROM hands WHERE id LIKE 'TEST_%' OR id LIKE 'BATCH_TEST_%' OR id LIKE 'CONCURRENT_%';
   DELETE FROM users WHERE email LIKE 'test_%@pokerghost.local';
   ```

---

## 📝 LOGS

Pour debugging, activer logs détaillés dans le script :

```python
# Ajouter en haut du fichier
import logging
logging.basicConfig(level=logging.DEBUG)
```

---

## ✨ AMÉLIORATIONS FUTURES

- [ ] Ajouter tests de load (50+ users simultanés)
- [ ] Mesurer métriques DB (connexions, IOPS)
- [ ] Générer rapport HTML
- [ ] Intégration CI/CD (GitHub Actions)

---

**Questions ?** Voir `PHASE1_TEST_GUIDE.md` pour plus de détails.

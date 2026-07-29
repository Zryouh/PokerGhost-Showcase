# 🚀 PHASE 1 - GUIDE DE TEST ET DÉPLOIEMENT

## Vue d'ensemble

La Phase 1 implémente 4 optimisations critiques pour supporter 30 utilisateurs simultanés :

1. ✅ **NullPool** - Compatibilité PgBouncer Transaction Mode
2. ✅ **UPSERT Atomique** - Élimination race conditions
3. ✅ **Batch DELETE** - Réduction 90% queries
4. ✅ **Cleanup Index** - Réduction 20% write I/O

---

## 📋 CHECKLIST PRE-DÉPLOIEMENT

### 1. Vérifier modifications code

```bash
# Fichiers modifiés :
git status

# Attendu :
#   modified:   database.py           (NullPool)
#   modified:   main.py               (UPSERT + Batch)
#   new file:   migrations/phase1_optimize_indexes.sql
#   new file:   test_phase1_optimizations.py
#   new file:   verify_phase1_db.py
```

### 2. Vérifier database.py

```python
# Ligne 4 : Import NullPool
from sqlalchemy.pool import NullPool

# Ligne 23 : Configuration
engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    poolclass=NullPool,  # ✅ CRITICAL
    connect_args={
        "options": "-c statement_timeout=30000 -c idle_in_transaction_session_timeout=60000"
    }
)
```

### 3. Exécuter migration SQL

**Option A : Supabase SQL Editor**
1. Ouvrir https://supabase.com/dashboard
2. SQL Editor → New Query
3. Copier contenu de `migrations/phase1_optimize_indexes.sql`
4. Exécuter

**Option B : psql**
```bash
psql $DATABASE_URL -f migrations/phase1_optimize_indexes.sql
```

**Vérification** :
```sql
-- Vérifier que ces index ont été supprimés :
SELECT indexname FROM pg_indexes WHERE schemaname = 'public'
AND indexname IN ('idx_hands_owner_date', 'idx_villains_total_hands', 'idx_hands_game_type');
-- Résultat attendu : 0 rows
```

---

## 🧪 TESTS LOCAUX

### Étape 1 : Vérifier optimisations DB

```bash
cd poker_ghost_backend
python verify_phase1_db.py
```

**Résultat attendu** :
```
✅ Index redondants supprimés
✅ NullPool configuré
✅ Paramètres connexion
✅ Statistiques tables

🎉 DATABASE PHASE 1 OPTIMISÉE
```

### Étape 2 : Tests applicatifs

```bash
# 1. Démarrer serveur local
python main.py

# 2. Dans un autre terminal :
python test_phase1_optimizations.py
```

**Modifier le script de test** :
```python
# Ligne 9-10 : Adapter à votre config
BASE_URL = "http://localhost:8000"
API_KEY = "votre_cle_api"  # Trouvez dans Supabase ou créez un user test
```

**Résultat attendu** :
```
✅ PASS - Database Connection (NullPool)
✅ PASS - UPSERT Atomique
✅ PASS - Batch Operations
✅ PASS - Concurrent Imports

🎉 PHASE 1 VALIDÉE - Prêt pour Phase 2
```

### Étape 3 : Test manuel via extension

1. Ouvrir Unibet Poker
2. Jouer 5-10 mains
3. Extension Poker Ghost → Sync
4. Vérifier dans logs Railway :

```
[LISTE] UPSERT OK : X nouvelles mains sur Y total
[BATCH] Commit OK : X mains, 0 erreurs
```

**Pas d'erreur** :
- ❌ "prepared statement X does not exist"
- ❌ "UniqueViolation" ou "duplicate key"
- ❌ "QueuePool limit reached"

---

## 🚀 DÉPLOIEMENT PRODUCTION

### 1. Commit et push

```bash
git add .
git commit -m "Phase 1: PgBouncer NullPool + UPSERT atomique + Batch DELETE

- Fix: NullPool pour PgBouncer Transaction Mode (database.py)
- Feat: UPSERT atomique /import/list (main.py:538-580)
- Feat: Batch DELETE + Bulk INSERT /import/details-batch (main.py:887-999)
- Chore: Suppression index redondants (migrations/phase1_optimize_indexes.sql)
- Test: Scripts de validation Phase 1

Impact attendu:
- Throughput: 10 → 30 users simultanés (3×)
- Latency /import/list: 500ms → 200ms
- Latency /import/details-batch: 10s → 4s
- Race conditions: 5% → 0%
"

git push origin main
```

### 2. Railway auto-déploie

Vérifier dans Railway Dashboard :
- Build success ✅
- Deploy success ✅
- Logs : "Application startup complete"

### 3. Monitoring post-déploiement (24h)

**Métriques Railway** :
```
CPU : < 50% stable
Memory : < 300 MB stable
Response time : P95 < 5s
Error rate : < 0.5%
```

**Logs à surveiller** :
```bash
# Succès :
✅ [LISTE] UPSERT OK : X nouvelles mains
✅ [BATCH] Commit OK : X mains, 0 erreurs

# Erreurs critiques :
❌ prepared statement X does not exist
❌ QueuePool limit reached
❌ UniqueViolation
❌ IntegrityError
```

**Supabase Dashboard** :
```
Database connections : < 5 stable
Disk IOPS : -20% vs baseline
Active queries : < 10
```

---

## 📊 MÉTRIQUES DE SUCCÈS

### Avant Phase 1 (Baseline)

| Métrique | Valeur | Source |
|----------|--------|--------|
| Throughput | 10 users | Load test |
| Latency /import/list | ~500ms | Railway logs |
| Latency /import/details-batch | ~10s | Railway logs |
| Race condition errors | ~5% | Error rate |
| DB connections peak | 8-10 | Supabase |
| Write IOPS | Baseline 100% | Supabase |

### Après Phase 1 (Target)

| Métrique | Target | Réel | Status |
|----------|--------|------|--------|
| Throughput | 30 users | ___ | ⏳ |
| Latency /import/list | < 300ms | ___ | ⏳ |
| Latency /import/details-batch | < 5s | ___ | ⏳ |
| Race condition errors | 0% | ___ | ⏳ |
| DB connections peak | < 5 | ___ | ⏳ |
| Write IOPS | -20% | ___ | ⏳ |

---

## 🔧 TROUBLESHOOTING

### Problème 1 : "prepared statement X does not exist"

**Cause** : NullPool pas configuré correctement

**Solution** :
```python
# Vérifier database.py ligne 23
poolclass=NullPool  # MUST be present
```

### Problème 2 : "QueuePool limit reached"

**Cause** : Ancien code encore actif (pas de NullPool)

**Solution** :
```bash
# Redémarrer serveur Railway
railway restart

# Vérifier logs :
grep "NullPool" logs
```

### Problème 3 : Race conditions persistent

**Cause** : Migration SQL pas exécutée

**Solution** :
```bash
# Vérifier index via psql
psql $DATABASE_URL -c "SELECT indexname FROM pg_indexes WHERE schemaname='public';"

# Re-exécuter migration si besoin
```

### Problème 4 : Performance pas améliorée

**Cause** : ANALYZE pas exécuté

**Solution** :
```sql
ANALYZE hands;
ANALYZE players;
ANALYZE actions;
ANALYZE villains;
```

---

## 🎯 PROCHAINES ÉTAPES

### Si Phase 1 OK (tous tests passent)

→ **PHASE 2 : Async Stats** (3-5 jours)
- Stats queue table
- Background worker
- 100 users simultanés

### Si Phase 1 partiellement OK

→ **Debug et ajustements**
- Identifier métrique échouée
- Corriger
- Re-tester

### Si Phase 1 échoue

→ **Rollback**
```bash
git revert HEAD
git push origin main
```

---

## 📞 SUPPORT

**Logs à fournir en cas de problème** :
```bash
# Railway logs (dernières 100 lignes)
railway logs --tail 100

# Database stats
python verify_phase1_db.py

# Test results
python test_phase1_optimizations.py
```

**Informations utiles** :
- Railway URL : _________________
- Supabase project : _________________
- Database URL (masqué) : postgresql://...@pooler.supabase.com:6543/postgres
- Version Python : 3.11
- Version SQLAlchemy : 2.0.45

---

## ✅ VALIDATION FINALE

Phase 1 est considérée **RÉUSSIE** si :

- [ ] Migration SQL exécutée sans erreur
- [ ] `verify_phase1_db.py` : 4/4 checks OK
- [ ] `test_phase1_optimizations.py` : 4/4 tests PASS
- [ ] Railway déployé sans erreur
- [ ] 0 erreur "prepared statement" en 24h
- [ ] 0 erreur "UniqueViolation" en 24h
- [ ] Latency < targets (300ms /list, 5s /batch)

**Une fois validée** → Créer tag Git :
```bash
git tag -a v1.0-phase1 -m "Phase 1: Scale 30 users - NullPool + UPSERT + Batch"
git push origin v1.0-phase1
```

🎉 **Prêt pour Phase 2 !**

# 🚀 GUIDE DE DÉPLOIEMENT - Migration is_parsed

## ⚠️ Problème rencontré : Timeout Supabase

L'UPDATE massif initial causait un timeout :
```
Error: SQL query ran into an upstream timeout
```

**Cause** : L'UPDATE + JOIN sur 210k mains × 3 joueurs (600k+ lignes) dépasse le timeout Supabase.

**Solution** : Migration en 2 phases (schéma + données par batch)

---

## 📋 MÉTHODE RECOMMANDÉE (3 étapes)

### ✅ ÉTAPE 1 : Exécuter le schéma SQL (Rapide, < 5 secondes)

1. Ouvrir **Supabase SQL Editor**
2. Coller le contenu de `migrations/add_is_parsed_column_v2_batch.sql` **PARTIE 1 SEULEMENT**

```sql
-- PARTIE 1 : SCHÉMA SEULEMENT
ALTER TABLE hands ADD COLUMN IF NOT EXISTS is_parsed BOOLEAN NOT NULL DEFAULT FALSE;
CREATE INDEX IF NOT EXISTS idx_hands_is_parsed ON hands(is_parsed);
CREATE INDEX IF NOT EXISTS idx_hands_owner_date_parsed ON hands(owner_id, date_played, is_parsed);
```

3. Cliquer sur **Run**
4. ✅ **Succès attendu** : 3 commandes exécutées en < 5s

---

### ✅ ÉTAPE 2 : Migrer les données (Choisir une méthode)

#### **OPTION A : Via route admin (RECOMMANDÉ)**

La route traite 10k mains par batch pour éviter les timeouts.

```bash
# Remplacer YOUR_ADMIN_TOKEN par un vrai token admin
curl -X POST "https://your-api.supabase.co/api/v1/admin/migrate-is-parsed" \
  -H "Authorization: Bearer YOUR_ADMIN_TOKEN" \
  -H "Content-Type: application/json"
```

**Temps estimé** : 2-5 minutes pour 210k mains

**Logs attendus** :
```
[MIGRATION] Batch #1 : 10000 mains mises à jour
[MIGRATION] Batch #2 : 10000 mains mises à jour
...
[MIGRATION] Migration terminée : 210000 mains parsées
```

#### **OPTION B : Via script Python local**

Si la route admin timeout aussi (rare), utiliser le script local :

```bash
# Dans le dossier poker_ghost_backend/
python migrate_is_parsed_batch.py
```

Le script :
- Se connecte directement à Supabase
- Traite 10k mains par batch
- Affiche la progression en temps réel
- Gère automatiquement les pauses entre batch

**Temps estimé** : 3-7 minutes pour 210k mains

#### **OPTION C : Laisser faire progressivement (Automatique)**

Si vous ne voulez pas migrer immédiatement :
- Les **nouvelles mains** seront automatiquement marquées `is_parsed=TRUE` lors de l'import
- Les **anciennes mains** resteront `is_parsed=FALSE` jusqu'à migration manuelle
- `/missing-days` fonctionnera quand même, mais les anciennes mains seront considérées comme "manquantes"

---

### ✅ ÉTAPE 3 : Vérifier le succès

#### 1. Vérifier les données

Dans **Supabase SQL Editor** :

```sql
-- Doit afficher : parsed_hands > 200000, empty_hands ≈ 0-5000
SELECT
  COUNT(*) FILTER (WHERE is_parsed = TRUE) as parsed_hands,
  COUNT(*) FILTER (WHERE is_parsed = FALSE) as empty_hands,
  COUNT(*) as total_hands
FROM hands;
```

#### 2. Tester la route `/missing-days`

```bash
curl -X GET "https://your-api.com/api/v1/history/missing-days" \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -w "\n⏱️ Temps: %{time_total}s\n"
```

**Résultat attendu** :
```json
{
  "missing_days": ["2026-01-15", "2026-01-20"],
  "total_missing": 2
}
⏱️ Temps: 0.087s
```

✅ **Succès si** : Temps < 200ms (au lieu de 60-180s)

#### 3. Vérifier les logs backend

```bash
# Chercher dans les logs :
[MISSING-DAYS] 60 jours valides (avec mains parsées)
[MISSING-DAYS] RESULT : 30 jours manquants
```

✅ **Succès si** : Aucun log de timeout ou erreur SQL

---

## 🔧 En cas de problème

### Problème 1 : "Column is_parsed does not exist"

**Cause** : L'ÉTAPE 1 (schéma SQL) n'a pas été exécutée

**Solution** :
```sql
ALTER TABLE hands ADD COLUMN IF NOT EXISTS is_parsed BOOLEAN NOT NULL DEFAULT FALSE;
```

### Problème 2 : Route admin timeout

**Cause** : Trop de mains à traiter d'un coup (rare avec batch)

**Solution** : Utiliser le script Python local (OPTION B)

### Problème 3 : `/missing-days` renvoie 90 jours manquants

**Cause** : Aucune main n'a `is_parsed=TRUE`

**Solution** :
1. Vérifier que la migration (ÉTAPE 2) a bien été exécutée
2. Vérifier les données avec le SELECT ci-dessus
3. Relancer la migration si nécessaire

### Problème 4 : Script Python "Database connection failed"

**Cause** : Mauvaise configuration `DATABASE_URL` dans `.env`

**Solution** :
1. Vérifier que `.env` contient la bonne URL Supabase
2. Format attendu : `postgresql://user:pass@host:5432/dbname`

---

## 🧹 Maintenance post-migration

### Nettoyer les mains vides (optionnel)

Les mains avec `is_parsed=FALSE` peuvent être supprimées :

```bash
curl -X POST "https://your-api.com/api/v1/maintenance/clean-empty-hands" \
  -H "Authorization: Bearer YOUR_TOKEN"
```

**Quand l'exécuter** :
- Après la migration initiale (pour nettoyer les coquilles)
- Une fois par mois (via CRON)
- Avant un export de base (pour réduire la taille)

---

## 📊 Résumé des gains

| Métrique | Avant | Après |
|----------|-------|-------|
| **Requêtes SQL par appel** | 120-180 | 1 |
| **Temps de réponse /missing-days** | 60-180s | < 100ms |
| **JOIN sur players (600k lignes)** | Oui | Non |
| **Timeout Supabase** | Oui | Non |

---

## ✅ Checklist de déploiement

- [ ] Exécuter ÉTAPE 1 : Schéma SQL (< 5s)
- [ ] Exécuter ÉTAPE 2 : Migration des données (2-5 min)
- [ ] Vérifier les données : `SELECT COUNT(*) FROM hands WHERE is_parsed = TRUE`
- [ ] Redémarrer le backend
- [ ] Tester `/missing-days` : < 200ms
- [ ] Vérifier les logs : aucun timeout
- [ ] (Optionnel) Nettoyer les mains vides

---

**Date** : 2026-02-13
**Version** : V3 - Migration par batch
**Impact** : ✅ CRITIQUE - Élimine les timeouts

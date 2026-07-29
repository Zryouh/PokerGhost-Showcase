# 🚨 SAUVETAGE SUPABASE - Guide de déploiement

## 🔴 Situation critique

**Symptôme** : Alerte Supabase d'épuisement des ressources
**Cause** : Route `/missing-days` fait des JOINs coûteux sur `players` (600k+ lignes)
**Impact** : Temps de réponse 60-180s, saturation CPU/RAM
**Solution** : Colonne `is_empty` pour éliminer complètement les JOINs

---

## 🎯 Objectif de performance

| Métrique | Avant | Après |
|----------|-------|-------|
| **Requêtes SQL** | 120-180 (avec JOINs) | **1** (sans JOIN) |
| **Temps de réponse** | 60-180s | **< 50ms** |
| **Charge Supabase** | ⚠️ CRITIQUE | ✅ MINIMALE |

---

## 🚀 DÉPLOIEMENT EN 3 ÉTAPES

### ✅ ÉTAPE 1 : Schéma SQL (< 5 secondes)

1. Ouvrir **Supabase SQL Editor**
2. Exécuter :

```sql
-- Ajouter la colonne is_empty
ALTER TABLE hands ADD COLUMN IF NOT EXISTS is_empty BOOLEAN NOT NULL DEFAULT FALSE;

-- Créer les index
CREATE INDEX IF NOT EXISTS idx_hands_is_empty ON hands(is_empty);
CREATE INDEX IF NOT EXISTS idx_hands_owner_date_empty ON hands(owner_id, date_played, is_empty);

-- Optimiser
ANALYZE hands;
```

3. ✅ **Vérifier** : Aucune erreur, exécution < 5s

---

### ✅ ÉTAPE 2 : Migration des données (via API)

La migration marque `is_empty=TRUE` pour toutes les mains sans joueurs.

**Option A : Via route admin** (RECOMMANDÉ)

```bash
curl -X POST "https://your-api.supabase.co/api/v1/admin/migrate-is-empty" \
  -H "Authorization: Bearer YOUR_ADMIN_TOKEN"
```

**Temps estimé** : 2-5 minutes pour 210k mains

**Logs attendus** :
```
[MIGRATION] Batch #1 : 10000 mains vides marquées
[MIGRATION] Batch #2 : 5000 mains vides marquées
[MIGRATION] Migration terminée : 15000 mains vides marquées
```

**Option B : Skip la migration**

Si vous préférez, vous pouvez sauter cette étape. Les **nouvelles mains** seront automatiquement marquées `is_empty=TRUE/FALSE` lors de l'import. Les anciennes mains auront `is_empty=FALSE` par défaut (considérées comme complètes).

---

### ✅ ÉTAPE 3 : Vérification

#### 1. Vérifier les données (Supabase SQL Editor)

```sql
-- Doit afficher : complete_hands ≈ 200k, empty_hands ≈ 5-15k
SELECT
  COUNT(*) FILTER (WHERE is_empty = FALSE) as complete_hands,
  COUNT(*) FILTER (WHERE is_empty = TRUE) as empty_hands,
  COUNT(*) as total_hands,
  ROUND(COUNT(*) FILTER (WHERE is_empty = TRUE)::numeric / COUNT(*)::numeric * 100, 2) as empty_percentage
FROM hands;
```

#### 2. Tester la performance

```bash
# Doit répondre en < 200ms
curl -X GET "https://your-api.com/api/v1/history/missing-days" \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -w "\n⏱️ Temps: %{time_total}s\n"
```

**Résultat attendu** :
```json
{
  "missing_days": ["2026-01-15"],
  "total_missing": 1
}
⏱️ Temps: 0.043s
```

✅ **Succès si** : Temps < 200ms

#### 3. Diagnostic des mains vides

```bash
# Voir les statistiques des mains vides
curl -X GET "https://your-api.com/api/v1/maintenance/empty-hands-stats" \
  -H "Authorization: Bearer YOUR_TOKEN"
```

---

## 📊 Changements techniques

### 1. Nouveau flag `is_empty` (models.py)

```python
is_empty = Column(Boolean, default=False, nullable=False, index=True)
# TRUE = Main vide (0 joueurs) | FALSE = Main complète
```

### 2. Routes d'import mises à jour

Lors de l'import, si le parsing échoue ou retourne 0 joueurs :
```python
hand.is_empty = True  # Marquer comme vide
```

### 3. Route `/missing-days` ultra-optimisée

```python
# AVANT : JOIN coûteux sur players
hands_with_players = db.query(models.Player.hand_id)\
    .filter(models.Player.hand_id.in_(hand_ids))\
    .distinct().all()

# APRÈS : Filtre simple sur is_empty
valid_days = db.query(day_col)\
    .filter(models.Hand.is_empty == False)\
    .distinct()
```

### 4. Plus de DELETE

Les mains vides sont **conservées** pour diagnostic, pas supprimées.

---

## 🔧 Maintenance

### Voir les statistiques des mains vides

```bash
GET /api/v1/maintenance/empty-hands-stats
```

Retourne :
```json
{
  "total_hands": 210000,
  "complete_hands": 195000,
  "empty_hands": 15000,
  "empty_percentage": 7.14,
  "message": "15000 main(s) vide(s) détectée(s) (conservées pour diagnostic)"
}
```

### Supprimer les mains vides (optionnel)

Si vous voulez nettoyer les mains vides après diagnostic :

```sql
-- À exécuter dans Supabase SQL Editor
DELETE FROM hands WHERE is_empty = TRUE;
ANALYZE hands;
```

⚠️ **Attention** : Cette opération est irréversible.

---

## ⚠️ Rollback (en cas de problème)

Si la migration cause des problèmes :

```sql
-- Supprimer les index
DROP INDEX IF EXISTS idx_hands_is_empty;
DROP INDEX IF EXISTS idx_hands_owner_date_empty;

-- Supprimer la colonne
ALTER TABLE hands DROP COLUMN IF EXISTS is_empty;

-- Optimiser
ANALYZE hands;
```

Puis revenir au commit précédent dans le code.

---

## 📝 FAQ

### Q1 : Que faire si la migration timeout ?

**R** : La migration par batch (10k à la fois) ne devrait jamais timeout. Si c'est le cas, vérifier les logs Supabase pour identifier un problème réseau.

### Q2 : Pourquoi garder les mains vides ?

**R** : Pour diagnostic. Si on détecte beaucoup de mains vides, ça indique un problème de parsing qu'il faut corriger dans l'extension.

### Q3 : Les anciennes mains seront-elles marquées ?

**R** : Oui, si vous exécutez la route `/admin/migrate-is-empty`. Sinon, elles resteront à `is_empty=FALSE` par défaut (considérées comme complètes).

### Q4 : Impact sur l'import en cours ?

**R** : Aucun. Les **nouvelles mains** sont automatiquement marquées `is_empty=TRUE` ou `FALSE` selon le résultat du parsing.

---

## ✅ Checklist de déploiement

- [ ] Exécuter ÉTAPE 1 : Schéma SQL (< 5s)
- [ ] Exécuter ÉTAPE 2 : Migration des données (2-5 min)
- [ ] Vérifier les données : `SELECT COUNT(*) FROM hands WHERE is_empty = TRUE`
- [ ] Redémarrer le backend
- [ ] Tester `/missing-days` : < 200ms
- [ ] Vérifier les logs : aucun timeout
- [ ] Monitorer Supabase : charge CPU/RAM normale

---

**Date** : 2026-02-13
**Version** : SAUVETAGE SUPABASE
**Impact** : ✅ CRITIQUE - Résout l'épuisement des ressources

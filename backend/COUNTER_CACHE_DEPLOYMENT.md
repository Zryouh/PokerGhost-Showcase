# 🚀 Déploiement du Counter-Cache - Élimination des Timeouts

## Contexte
La route `/api/v1/history/hands` crashait avec des `Statement Timeout` sur le `COUNT(*)` pour les utilisateurs avec 200k+ mains.

**Solution** : Counter-cache `total_hands_count` sur la table `users`.

---

## 📋 Checklist de Déploiement

### 1️⃣ Migration SQL (Supabase)

Exécuter dans l'éditeur SQL de Supabase :

```sql
-- Ajouter la colonne counter-cache
ALTER TABLE users
ADD COLUMN total_hands_count INTEGER DEFAULT 0;

-- Initialiser les compteurs existants
UPDATE users u
SET total_hands_count = (
    SELECT COUNT(*)
    FROM hands h
    WHERE h.owner_id = u.id
);

-- Mettre à jour les statistiques de l'optimiseur
ANALYZE users;
ANALYZE hands;

-- Vérifier les résultats
SELECT email, total_hands_count
FROM users
WHERE total_hands_count > 0
ORDER BY total_hands_count DESC
LIMIT 10;
```

---

### 2️⃣ Déploiement du Code

1. **Push le code** vers production (Railway/Render/etc.)
2. **Vérifier les logs** au premier import de mains

Rechercher dans les logs :
```
[LISTE] Commit OK : X nouvelles mains
```

---

### 3️⃣ Script de Maintenance (Optionnel)

Si besoin de ré-initialiser les compteurs manuellement :

```bash
cd poker_ghost_backend
python scripts/init_counters.py
```

---

## ✅ Tests de Validation

### Test 1 : Vérifier la vitesse de réponse

Avant (LENT - Timeout probable) :
```bash
curl -H "Authorization: Bearer YOUR_TOKEN" \
     "https://your-api.com/api/v1/history/hands?limit=50"
# Timeout après 5-10s
```

Après (RAPIDE - < 100ms) :
```bash
curl -H "Authorization: Bearer YOUR_TOKEN" \
     "https://your-api.com/api/v1/history/hands?limit=50"
# Réponse instantanée
```

### Test 2 : Vérifier l'incrémentation

1. Noter le compteur actuel :
```sql
SELECT email, total_hands_count FROM users WHERE email = 'test@example.com';
```

2. Importer 10 nouvelles mains via l'extension

3. Re-vérifier :
```sql
SELECT email, total_hands_count FROM users WHERE email = 'test@example.com';
-- Devrait afficher +10
```

---

## 🔧 Maintenance Continue

### Si le compteur se désynchronise

```sql
-- Recalculer pour un utilisateur spécifique
UPDATE users
SET total_hands_count = (
    SELECT COUNT(*) FROM hands WHERE owner_id = users.id
)
WHERE email = 'user@example.com';
```

### Audit global

```sql
-- Comparer les compteurs avec les counts réels
SELECT
    u.email,
    u.total_hands_count AS cached_count,
    COUNT(h.id) AS real_count,
    (u.total_hands_count - COUNT(h.id)) AS drift
FROM users u
LEFT JOIN hands h ON h.owner_id = u.id
GROUP BY u.id, u.email, u.total_hands_count
HAVING u.total_hands_count != COUNT(h.id)
ORDER BY ABS(u.total_hands_count - COUNT(h.id)) DESC;
```

---

## 📊 Impact Attendu

| Métrique | Avant | Après |
|----------|-------|-------|
| Temps de réponse `/history/hands` | 5-10s (timeout) | < 100ms |
| Requêtes SQL par appel | 2 (1 COUNT + 1 SELECT) | 1 (SELECT seulement) |
| Charge DB | Scan complet de `hands` | Index lookup sur `users.id` |

---

## 🐛 Troubleshooting

### Erreur : "column total_hands_count does not exist"
➡️ Relancer la migration SQL (étape 1)

### Compteur à 0 pour tous les utilisateurs
➡️ Exécuter le script `scripts/init_counters.py`

### Compteur incorrect après import
➡️ Vérifier les logs : le `owner_id` doit être correctement résolu
➡️ Vérifier que `count_new` correspond au nombre réel de mains insérées

---

## 🎯 Prochaines Optimisations (Optionnel)

Si besoin de performances encore meilleures :

1. **Ajouter un index composite** :
```sql
CREATE INDEX idx_hands_owner_date_id
ON hands(owner_id, date_played DESC, id);
```

2. **Cache Redis** pour les stats fréquemment accédées

3. **Pagination côté client** avec infinite scroll

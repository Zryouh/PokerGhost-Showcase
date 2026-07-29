# Déploiement : Système de Détection des Jours Vides

## Résumé des Modifications

✅ **Table `verified_empty_days`** créée (models.py)
✅ **Endpoint `POST /api/v1/history/mark-empty-day`** ajouté
✅ **Endpoint `GET /api/v1/history/missing-days`** optimisé avec auto-nettoyage
✅ **Scripts de test** créés pour validation

---

## Déploiement en Production

### Étape 1 : Migration de la Base de Données

```bash
cd poker_ghost_backend
python -c "from database import engine; import models; models.Base.metadata.create_all(bind=engine)"
```

**Résultat attendu :**
```
OK: Table verified_empty_days creee
```

### Étape 2 : Vérifier que le Serveur Démarre

```bash
python -c "from main import app; print('OK: Serveur demarre sans erreur')"
```

**Résultat attendu :**
```
[INFO] [CORS] Origines autorisees: [...]
OK: Serveur demarre sans erreur
```

### Étape 3 : Diagnostic de la Base (Optionnel)

```bash
python test_empty_days.py
```

**Résultat attendu :**
```
Total mains en base : 206647
Mains SANS joueurs : 7053 (3.4%)

Analyse des 7 derniers jours :
2026-02-11 : 1183 mains | 15 avec joueurs | 1168 vides | [OK]
2026-02-10 : 507 mains | 0 avec joueurs | 507 vides | [VIDE]
...
```

### Étape 4 : Nettoyage Manuel (Optionnel)

Si vous voulez nettoyer IMMÉDIATEMENT toutes les mains vides (sans attendre le prochain scan) :

```bash
python clean_empty_hands.py
```

**⚠️ ATTENTION : Opération irréversible !**

Le script vous demandera confirmation avant de supprimer les mains vides.

### Étape 5 : Redémarrer le Serveur

Si vous utilisez `uvicorn` :
```bash
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

Si vous utilisez un service systemd (production) :
```bash
sudo systemctl restart poker-ghost-backend
```

---

## Tests de Validation

### Test 1 : Endpoint `/missing-days`

**Requête :**
```bash
curl -H "Authorization: Bearer YOUR_JWT" \
     http://localhost:8000/api/v1/history/missing-days
```

**Résultat attendu :**
```json
{
  "missing_days": ["2026-02-10", "2026-02-12", "2026-02-13"],
  "total_missing": 3,
  "cleaned_hands": 2028
}
```

**Vérifier les logs :**
```
[MISSING-DAYS] 90 jours analysés
[AUTO-CLEAN] 2026-02-10 : 507/507 mains vides supprimées
[AUTO-CLEAN] TOTAL : 2028 mains vides supprimées
```

### Test 2 : Endpoint `/mark-empty-day`

**Requête :**
```bash
curl -X POST \
     -H "Authorization: Bearer YOUR_JWT" \
     "http://localhost:8000/api/v1/history/mark-empty-day?day=2025-01-15"
```

**Résultat attendu :**
```json
{
  "status": "ok",
  "day": "2025-01-15",
  "marked_at": "2026-02-13T00:20:45.123Z"
}
```

### Test 3 : Vérifier le Nettoyage

Après un appel à `/missing-days`, vérifier que les mains vides ont été supprimées :

```bash
python test_empty_days.py
```

Le nombre de mains vides devrait avoir diminué.

---

## Comportement Attendu

### Scénario 1 : Jour 100% Vide (ex: 2026-02-10)

1. L'extension appelle `/missing-days`
2. Le backend détecte 507 mains sans joueurs
3. **AUTO-NETTOYAGE** : Les 507 mains sont supprimées
4. Le jour `2026-02-10` est retourné comme "manquant"
5. L'extension re-télécharge ce jour

### Scénario 2 : Jour Partiellement Vide (ex: 2026-02-11)

1. L'extension appelle `/missing-days`
2. Le backend détecte 1168 mains vides + 15 mains valides
3. **AUTO-NETTOYAGE** : Seules les 1168 mains vides sont supprimées
4. Le jour est **conservé** (car il a 15 mains valides)
5. Le jour n'est **PAS** retourné comme "manquant"

### Scénario 3 : Jour Vide sur Unibet (ex: 2025-01-15)

1. L'extension scanne le jour → API Unibet retourne 0 mains
2. L'extension appelle `POST /mark-empty-day?day=2025-01-15`
3. Le backend enregistre ce jour dans `verified_empty_days`
4. **Prochaine fois** : Le jour ne sera plus scanné (exclu de `missing_days`)

---

## Problèmes Connus & Solutions

### Problème 1 : "Emoji encoding error" sur Windows

**Symptôme :**
```
UnicodeEncodeError: 'charmap' codec can't encode character '\U0001f4ca'
```

**Solution :** Les scripts de test n'utilisent plus d'emojis.

### Problème 2 : Commit timeout sur grande base

**Symptôme :** Le nettoyage prend > 30 secondes sur une base de 200k+ mains.

**Solution :** La suppression est optimisée avec `delete(synchronize_session=False)` et un seul commit.

### Problème 3 : Race condition sur imports parallèles

**Symptôme :** Des mains vides réapparaissent après nettoyage.

**Solution :** Le nettoyage est **automatique** à chaque appel de `/missing-days`, donc elles seront supprimées au prochain scan.

---

## Rollback (si besoin)

Si vous devez revenir en arrière :

1. **Restaurer la base de données** (backup)
2. **Supprimer la table** :
   ```sql
   DROP TABLE verified_empty_days;
   ```
3. **Revenir au commit précédent** :
   ```bash
   git revert HEAD
   ```

---

## Support

- Logs à surveiller : `[MISSING-DAYS]`, `[AUTO-CLEAN]`
- Fichiers modifiés : `models.py`, `main.py`
- Scripts de test : `test_empty_days.py`, `test_endpoint_missing_days.py`
- Nettoyage manuel : `clean_empty_hands.py`

---

**Déploiement validé le 2026-02-13**

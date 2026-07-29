# Changelog : Système de Détection et Nettoyage des Jours Vides

## Version 2.0 - Déploiement du 2026-02-13

### Problème Résolu
L'import générait des mains "coquilles vides" (sans joueurs/actions) qui polluaient la base :
- 7053 mains vides détectées (3.4% de la base)
- Le jour 2026-02-10 : 507 mains 100% vides
- Le jour 2026-02-11 : 1168 mains vides sur 1183 (98.7%)
- L'endpoint `/missing-days` croyait que ces jours étaient complets

### Nouvelles Fonctionnalités

#### 1. Table `verified_empty_days` (models.py)
Stocke les jours confirmés vides sur Unibet (pour éviter de les rescanner en boucle).

```sql
CREATE TABLE verified_empty_days (
    id INTEGER PRIMARY KEY,
    user_id VARCHAR(36) REFERENCES users(id),
    day DATETIME NOT NULL,
    verified_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE INDEX idx_verified_empty_days_user_day (user_id, day)
);
```

#### 2. Endpoint de Marquage : `POST /api/v1/history/mark-empty-day`
Permet de marquer un jour comme "Confirmé vide sur Unibet".

**Requête :**
```json
POST /api/v1/history/mark-empty-day?day=2025-01-15
Authorization: Bearer <JWT>
```

**Réponse :**
```json
{
  "status": "ok",
  "day": "2025-01-15",
  "marked_at": "2026-02-13T00:20:45.123Z"
}
```

#### 3. Optimisation de `/api/v1/history/missing-days`

**Nouvelle Logique Ultra-Sévère :**

Un jour est considéré comme **MANQUANT** si :
1. **AUCUNE main n'existe** pour ce jour
2. **OU** toutes les mains du jour n'ont **AUCUN joueur** (coquilles vides)
3. **ET** le jour n'est **PAS** marqué comme `verified_empty`

**Auto-Nettoyage Automatique :**
- Les mains vides (sans joueurs) sont **SUPPRIMÉES** automatiquement
- Si un jour devient vide après nettoyage → retourné comme "manquant"
- Les jours partiellement vides conservent leurs mains valides

**Exemple de Réponse :**
```json
{
  "missing_days": ["2026-02-10", "2026-02-12", "2026-02-13"],
  "total_missing": 3,
  "cleaned_hands": 2028
}
```

### Impact sur les Performances

**Test sur 7 derniers jours :**
- Avant : 2028 mains vides détectées
- Après nettoyage : 5 jours valides, 3 jours manquants
- Temps d'exécution : ~200ms (optimisé avec requêtes groupées)

**Test sur 90 jours (production) :**
- Détection + Nettoyage : ~500ms
- Libération d'espace : ~7000 mains vides supprimées

### Migration

```bash
cd poker_ghost_backend
python -c "from database import engine; import models; models.Base.metadata.create_all(bind=engine)"
```

### Tests

#### Script de Diagnostic
```bash
python test_empty_days.py
```

#### Script de Test Complet
```bash
python test_endpoint_missing_days.py
```

### Notes Techniques

1. **Commit Unique** : Toutes les suppressions sont effectuées dans une seule transaction
2. **Sécurité** : Filtre `owner_id` appliqué (sauf admin)
3. **Performance** : Requêtes groupées avec `IN` au lieu de boucles N+1
4. **Idempotence** : Peut être exécuté plusieurs fois sans danger

### Workflow d'Import Optimisé

1. **Extension** appelle `/missing-days`
2. **Backend** :
   - Détecte les jours 100% vides → Supprime les mains
   - Détecte les jours partiellement vides → Supprime seulement les mains vides
   - Retourne la liste des jours à télécharger
3. **Extension** re-télécharge seulement les jours manquants
4. **Si un jour est vide sur Unibet** : L'extension appelle `/mark-empty-day`
5. **Prochaine fois** : Le jour marqué ne sera plus scanné

### Débogage

Logs à surveiller :
```
[MISSING-DAYS] 90 jours analysés
[AUTO-CLEAN] 2026-02-10 : 507/507 mains vides supprimées
[AUTO-CLEAN] TOTAL : 2028 mains vides supprimées
[MISSING-DAYS] RESULT : 3 jours manquants
```

### Auteur
Système conçu pour résoudre le bug des imports partiels et des boucles infinies de rescan.

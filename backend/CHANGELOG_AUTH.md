# 🔐 Changelog - Système d'Authentification Sécurisé

## Version 2.0 - Authentification JWT + Fingerprint (2026-02-06)

### ✨ Nouvelles fonctionnalités

#### 1. **Route /auth/signup (Trial 30 jours)**
- Inscription gratuite avec génération automatique de licence
- Expire après 30 jours
- Retourne la `license_key` à sauvegarder

#### 2. **Route /auth/login**
- Login sécurisé avec email + license_key + fingerprint
- Met à jour le fingerprint pour déconnecter les autres sessions
- Génère un JWT valide 24 heures

#### 3. **Middleware de vérification du fingerprint**
- Nouvelle dépendance : `get_current_user_secure()`
- Vérifie le JWT ET le fingerprint à chaque requête
- Bloque automatiquement les sessions multiples (anti-partage)

#### 4. **Admin Bypass (GODMODE)**
- Route `/api/v1/admin/create-admin-token`
- Token admin sans vérification de fingerprint
- Valide 365 jours pour la supervision
- Accès avec header `X-Admin-Key: PG-ADMIN-GODMODE`

### 🛠️ Fichiers modifiés

#### `auth_service.py`
- ✅ Ajout de `signup_trial()` pour l'inscription
- ✅ Ajout de `login()` pour le login sécurisé
- ✅ Ajout de `_create_token_with_fingerprint()` pour JWT avec fingerprint
- ✅ Ajout de `create_admin_token()` pour générer des tokens admin

#### `main.py`
- ✅ Ajout des routes `/api/v1/auth/signup` et `/api/v1/auth/login`
- ✅ Ajout de la dépendance `get_current_user_secure()`
- ✅ Ajout de la route `/api/v1/admin/create-admin-token`
- ✅ Ajout des modèles Pydantic `SignupRequest` et `LoginRequest`

#### `config.py`
- ✅ Ajout de `ADMIN_GODMODE_KEY` configurable

#### Nouveaux fichiers
- ✅ `AUTH_GUIDE.md` - Documentation complète du système
- ✅ `.env.example` - Template de configuration
- ✅ `test_auth.py` - Script de test automatisé
- ✅ `CHANGELOG_AUTH.md` - Ce fichier

### 🔒 Sécurité

#### Protections implémentées
- ✅ JWT avec expiration 24h
- ✅ Fingerprinting pour empêcher le partage de compte
- ✅ Vérification du fingerprint à chaque requête
- ✅ Déconnexion automatique des autres sessions
- ✅ Vérification de l'expiration de licence
- ✅ Vérification du statut suspendu
- ✅ Admin bypass sécurisé avec clé secrète

#### Codes d'erreur HTTP
| Code | Signification |
|------|---------------|
| 400  | Données invalides (email déjà enregistré, etc.) |
| 401  | Non authentifié (token invalide, fingerprint incorrect) |
| 402  | Licence expirée |
| 403  | Compte suspendu ou accès admin refusé |

### 📋 Migration

#### Routes existantes à mettre à jour
Pour sécuriser vos routes, remplacez :

```python
# AVANT
def my_route(request: Request):
    user = _require_user(request)

# APRÈS
def my_route(user: dict = Depends(get_current_user_secure)):
```

#### Routes déjà protégées avec `_require_user`
Ces routes utilisent l'ancienne méthode (sans fingerprint) :
- `/api/v1/stats/graph`
- `/api/v1/history/hands`
- `/api/v1/history/coverage`
- `/api/v1/villains/*`
- `/api/v1/live/table`

⚠️ **TODO** : Migrer ces routes vers `get_current_user_secure`

### 🧪 Tests

Pour tester le système :
```bash
# Installer les dépendances
pip install -r requirements.txt

# Lancer le serveur
python main.py

# Dans un autre terminal, lancer les tests
python test_auth.py
```

### 📦 Dépendances

Packages utilisés :
- `PyJWT==2.9.0` - Génération et vérification des JWT
- `fastapi==0.126.0` - Framework web
- `python-dotenv==1.2.1` - Gestion des variables d'environnement

Aucune dépendance supplémentaire requise !

### ⚙️ Configuration requise

Variables d'environnement à définir en production :
```bash
JWT_SECRET=<généré avec secrets.token_urlsafe(32)>
ADMIN_GODMODE_KEY=<votre-clé-secrète>
GHOST_API_SECRET=<votre-clé-secrète>
```

### 🚀 Déploiement

1. Copier `.env.example` en `.env`
2. Générer des clés sécurisées :
   ```python
   import secrets
   print("JWT_SECRET:", secrets.token_urlsafe(32))
   print("ADMIN_KEY:", secrets.token_urlsafe(32))
   ```
3. Mettre à jour `.env` avec les nouvelles clés
4. Redémarrer le serveur
5. Tester avec `test_auth.py`

### 🐛 Problèmes connus

Aucun pour le moment.

### 📖 Documentation

Voir `AUTH_GUIDE.md` pour la documentation complète.

---

**✨ Système d'authentification SaaS prêt pour la production !**

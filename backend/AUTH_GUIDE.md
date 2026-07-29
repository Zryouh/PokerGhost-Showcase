# 🔐 Guide d'Authentification - Poker Ghost SaaS

## Vue d'ensemble

Le système d'authentification utilise :
- **JWT (JSON Web Tokens)** pour l'authentification
- **Fingerprinting** pour empêcher le partage de comptes
- **Token avec expiration 24h** renouvelable
- **Admin bypass** pour la supervision

---

## 🚀 Flow d'authentification

### 1. **Inscription Trial (30 jours gratuits)**

**Endpoint:** `POST /api/v1/auth/signup`

**Body:**
```json
{
  "email": "user@example.com"
}
```

**Réponse:**
```json
{
  "status": "ok",
  "license_key": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
  "email": "user@example.com",
  "expiration_date": "2026-03-08T12:00:00"
}
```

⚠️ **Important:** Le client doit sauvegarder la `license_key` localement.

---

### 2. **Login**

**Endpoint:** `POST /api/v1/auth/login`

**Body:**
```json
{
  "email": "user@example.com",
  "license_key": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
  "fingerprint": "unique-device-id-12345"
}
```

**Réponse:**
```json
{
  "status": "ok",
  "token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "user": {
    "id": "user-uuid",
    "email": "user@example.com",
    "player_id": null,
    "status": "ACTIVE",
    "expiration_date": "2026-03-08T12:00:00",
    "is_admin": false
  }
}
```

Le **fingerprint** est mis à jour dans la base de données. Cela **déconnecte automatiquement** les autres sessions.

---

## 🔒 Protection des routes

### Méthode 1 : Utiliser `get_current_user_secure` (recommandé)

```python
from fastapi import Depends

@app.get("/api/v1/protected-route")
def protected_route(user: dict = Depends(get_current_user_secure)):
    # user contient : user_id, email, player_id, is_admin, fingerprint
    return {"message": f"Hello {user['email']}"}
```

### Méthode 2 : Utiliser `_require_user` (legacy, moins sécurisé)

```python
@app.get("/api/v1/legacy-route")
def legacy_route(request: Request):
    user = _require_user(request)  # Ne vérifie PAS le fingerprint
    return {"message": f"Hello {user['email']}"}
```

---

## 📡 Headers requis

Pour les routes protégées, le client doit envoyer :

```http
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
X-Fingerprint: unique-device-id-12345
```

---

## 🛡️ Anti-partage de compte

### Comment ça marche ?

1. **À chaque login**, le `fingerprint` est mis à jour dans la base de données
2. **À chaque requête**, le serveur vérifie que le `fingerprint` du token correspond à celui stocké en DB
3. **Si quelqu'un d'autre se connecte** avec le même compte, le fingerprint change
4. **L'ancienne session reçoit une erreur 401** : "Session expirée ou ouverte sur un autre appareil"

### Codes d'erreur

| Code HTTP | Message | Signification |
|-----------|---------|---------------|
| `401` | Token manquant ou invalide | JWT absent ou expiré |
| `401` | Fingerprint manquant | Header `X-Fingerprint` absent |
| `401` | Session expirée ou ouverte sur un autre appareil | Quelqu'un d'autre s'est connecté |
| `401` | Fingerprint invalide - reconnectez-vous | Le fingerprint du client ne correspond plus |
| `402` | Licence expirée | L'abonnement est terminé |
| `403` | Compte suspendu | Le compte a été suspendu par un admin |

---

## 👑 Mode Admin (Bypass)

### Générer un token admin

**Endpoint:** `POST /api/v1/admin/create-admin-token`

**Headers:**
```http
X-Admin-Key: PG-ADMIN-GODMODE
```

**Réponse:**
```json
{
  "status": "ok",
  "token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "expires": "365 days"
}
```

Ce token contient le flag `skip_fingerprint: true`, ce qui permet de :
- ✅ Accéder à toutes les routes sans vérification de fingerprint
- ✅ Superviser sans déconnecter les utilisateurs
- ✅ Utiliser le token pendant 1 an

---

## ⚙️ Configuration

### Variables d'environnement (`.env`)

```bash
# JWT
JWT_SECRET=votre-secret-super-secure-256-bits
JWT_ALGORITHM=HS256

# Admin
GHOST_API_SECRET=dev-secret-change-me
ADMIN_GODMODE_KEY=PG-ADMIN-GODMODE

# Database
DATABASE_URL=postgresql://user:pass@host:5432/poker_ghost
```

⚠️ **En production**, changez toutes les clés par défaut !

### Générer une clé JWT sécurisée

```python
import secrets
print(secrets.token_urlsafe(32))
```

---

## 🧪 Tests

### Test signup
```bash
curl -X POST http://localhost:8000/api/v1/auth/signup \
  -H "Content-Type: application/json" \
  -d '{"email": "test@example.com"}'
```

### Test login
```bash
curl -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{
    "email": "test@example.com",
    "license_key": "YOUR_LICENSE_KEY",
    "fingerprint": "device-123"
  }'
```

### Test route protégée
```bash
curl -X GET http://localhost:8000/api/v1/stats/graph \
  -H "Authorization: Bearer YOUR_JWT_TOKEN" \
  -H "X-Fingerprint: device-123"
```

### Test admin token
```bash
curl -X POST http://localhost:8000/api/v1/admin/create-admin-token \
  -H "X-Admin-Key: PG-ADMIN-GODMODE"
```

---

## 🔄 Migration des routes existantes

Pour sécuriser vos routes existantes, remplacez :

```python
# AVANT (non sécurisé)
@app.get("/api/v1/my-route")
def my_route(request: Request):
    user = _require_user(request)
    ...

# APRÈS (sécurisé avec fingerprint)
@app.get("/api/v1/my-route")
def my_route(user: dict = Depends(get_current_user_secure)):
    ...
```

---

## 📋 Checklist de déploiement

- [ ] Générer une vraie clé JWT (`JWT_SECRET`)
- [ ] Changer `ADMIN_GODMODE_KEY` en production
- [ ] Configurer `GHOST_API_SECRET`
- [ ] Tester signup + login
- [ ] Tester l'anti-partage (2 connexions simultanées)
- [ ] Vérifier que le token expire après 24h
- [ ] Tester le bypass admin

---

## 🛠️ Debugging

### Vérifier le contenu d'un JWT

```python
import jwt
token = "YOUR_JWT_TOKEN"
payload = jwt.decode(token, options={"verify_signature": False})
print(payload)
```

### Logs importants

```python
[AUTH] Trial cree pour user@example.com
[AUTH] Admin bypass fingerprint check for admin@pokerghost.com
[AUTH] Token expire
[AUTH] Token invalide: ...
```

---

## 🚨 Sécurité

### ✅ Ce qui est protégé
- Partage de compte bloqué (fingerprint)
- Token à durée limitée (24h)
- Expiration de licence vérifiée à chaque requête
- Comptes suspendus bloqués

### ⚠️ Recommandations
- Utilisez HTTPS en production
- Changez toutes les clés par défaut
- Ne partagez JAMAIS `ADMIN_GODMODE_KEY`
- Loggez tous les accès admin
- Surveillez les tentatives de connexion échouées

---

**✨ Système d'authentification prêt pour la production !**

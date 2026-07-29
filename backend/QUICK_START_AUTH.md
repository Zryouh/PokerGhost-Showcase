# 🚀 Quick Start - Authentification Poker Ghost

## Démarrage rapide (5 minutes)

### 1. **Configuration**

```bash
# Copier le template de configuration
cp .env.example .env

# Générer des clés sécurisées
python -c "import secrets; print('JWT_SECRET=' + secrets.token_urlsafe(32))"
```

Mettre à jour `.env` avec la clé générée.

### 2. **Lancer le serveur**

```bash
# Installer les dépendances (si pas déjà fait)
pip install -r requirements.txt

# Lancer le serveur
python main.py
```

Le serveur démarre sur `http://localhost:8000`

### 3. **Tester l'authentification**

#### Option A : Utiliser le script de test automatique

```bash
# Dans un nouveau terminal
python test_auth.py
```

#### Option B : Tests manuels avec curl

```bash
# 1. Signup (inscription trial)
curl -X POST http://localhost:8000/api/v1/auth/signup \
  -H "Content-Type: application/json" \
  -d '{"email": "test@example.com"}'

# Réponse : {"status": "ok", "license_key": "...", ...}
# Copier la license_key

# 2. Login
curl -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{
    "email": "test@example.com",
    "license_key": "VOTRE_LICENSE_KEY",
    "fingerprint": "my-device-123"
  }'

# Réponse : {"status": "ok", "token": "eyJ...", ...}
# Copier le token

# 3. Accéder à une route protégée
curl -X GET http://localhost:8000/api/v1/stats/graph \
  -H "Authorization: Bearer VOTRE_TOKEN" \
  -H "X-Fingerprint: my-device-123"
```

### 4. **Test anti-partage**

```bash
# Connectez-vous depuis un deuxième "appareil"
curl -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{
    "email": "test@example.com",
    "license_key": "VOTRE_LICENSE_KEY",
    "fingerprint": "another-device-456"
  }'

# Essayez maintenant d'utiliser le premier token
# Vous devriez recevoir une erreur 401
curl -X GET http://localhost:8000/api/v1/stats/graph \
  -H "Authorization: Bearer ANCIEN_TOKEN" \
  -H "X-Fingerprint: my-device-123"

# Réponse : {"detail": "Session expirée ou ouverte sur un autre appareil"}
```

### 5. **Générer un token admin**

```bash
curl -X POST http://localhost:8000/api/v1/admin/create-admin-token \
  -H "X-Admin-Key: PG-ADMIN-GODMODE"

# Réponse : {"status": "ok", "token": "...", "expires": "365 days"}
```

Ce token admin peut accéder à toutes les routes **sans** header `X-Fingerprint`.

---

## 📝 Intégration dans votre extension Chrome

### Frontend (Extension)

```javascript
// 1. Générer un fingerprint unique
const fingerprint = await generateFingerprint(); // Ex: hash de user-agent + canvas

// 2. Login
const response = await fetch('http://localhost:8000/api/v1/auth/login', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({
    email: email,
    license_key: licenseKey,
    fingerprint: fingerprint
  })
});

const { token, user } = await response.json();

// 3. Sauvegarder le token
chrome.storage.local.set({ token, fingerprint });

// 4. Utiliser le token pour toutes les requêtes
const apiCall = await fetch('http://localhost:8000/api/v1/stats/graph', {
  headers: {
    'Authorization': `Bearer ${token}`,
    'X-Fingerprint': fingerprint
  }
});
```

### Gestion des erreurs

```javascript
if (response.status === 401) {
  // Token expiré ou session ouverte ailleurs
  // Rediriger vers la page de login
  showLoginModal();
}

if (response.status === 402) {
  // Licence expirée
  showUpgradeModal();
}

if (response.status === 403) {
  // Compte suspendu
  showSuspendedMessage();
}
```

---

## 🔧 Migration des routes existantes

Pour migrer vos routes vers le nouveau système :

```python
# AVANT (ancienne méthode)
@app.get("/api/v1/my-route")
def my_route(request: Request, db: Session = Depends(get_db)):
    user = _require_user(request)
    user_id = user.get("user_id")
    # ...

# APRÈS (nouvelle méthode sécurisée)
@app.get("/api/v1/my-route")
def my_route(user: dict = Depends(get_current_user_secure), db: Session = Depends(get_db)):
    user_id = user.get("user_id")
    # ...
```

---

## ✅ Checklist finale

- [ ] `.env` configuré avec des clés sécurisées
- [ ] Serveur démarre sans erreur
- [ ] Test signup fonctionne
- [ ] Test login fonctionne
- [ ] Route protégée accessible avec token
- [ ] Anti-partage fonctionne (2 connexions)
- [ ] Token admin génère correctement
- [ ] Token admin peut accéder sans fingerprint

---

## 📚 Documentation complète

- `AUTH_GUIDE.md` - Guide complet d'authentification
- `CHANGELOG_AUTH.md` - Liste des changements
- `.env.example` - Template de configuration

---

**✨ Votre système d'authentification SaaS est prêt !**

"""
Script de test pour l'authentification Poker Ghost
"""
import requests
import json

BASE_URL = "http://localhost:8000"

def test_signup():
    """Test de l'inscription trial"""
    print("\n=== TEST SIGNUP ===")
    response = requests.post(
        f"{BASE_URL}/api/v1/auth/signup",
        json={"email": "test@pokerghost.com"}
    )
    print(f"Status: {response.status_code}")
    data = response.json()
    print(f"Response: {json.dumps(data, indent=2)}")
    return data.get("license_key")

def test_login(email, license_key, fingerprint):
    """Test du login"""
    print("\n=== TEST LOGIN ===")
    response = requests.post(
        f"{BASE_URL}/api/v1/auth/login",
        json={
            "email": email,
            "license_key": license_key,
            "fingerprint": fingerprint
        }
    )
    print(f"Status: {response.status_code}")
    data = response.json()
    print(f"Response: {json.dumps(data, indent=2)}")
    return data.get("token")

def test_protected_route(token, fingerprint):
    """Test d'une route protégée"""
    print("\n=== TEST PROTECTED ROUTE ===")
    response = requests.get(
        f"{BASE_URL}/api/v1/stats/graph",
        headers={
            "Authorization": f"Bearer {token}",
            "X-Fingerprint": fingerprint
        }
    )
    print(f"Status: {response.status_code}")
    print(f"Response: {json.dumps(response.json(), indent=2)}")

def test_anti_share(email, license_key):
    """Test anti-partage : 2 connexions simultanées"""
    print("\n=== TEST ANTI-SHARE ===")
    
    # Connexion 1
    print("\n[Device 1] Login...")
    token1 = test_login(email, license_key, "device-1")
    
    # Connexion 2 (doit déconnecter Device 1)
    print("\n[Device 2] Login...")
    token2 = test_login(email, license_key, "device-2")
    
    # Device 1 doit maintenant être rejeté
    print("\n[Device 1] Tentative d'accès (doit échouer)...")
    response = requests.get(
        f"{BASE_URL}/api/v1/stats/graph",
        headers={
            "Authorization": f"Bearer {token1}",
            "X-Fingerprint": "device-1"
        }
    )
    print(f"Status: {response.status_code}")
    print(f"Message: {response.json().get('detail')}")
    print("✅ Anti-share fonctionne" if response.status_code == 401 else "❌ ERREUR")
    
    # Device 2 doit fonctionner
    print("\n[Device 2] Tentative d'accès (doit fonctionner)...")
    response = requests.get(
        f"{BASE_URL}/api/v1/stats/graph",
        headers={
            "Authorization": f"Bearer {token2}",
            "X-Fingerprint": "device-2"
        }
    )
    print(f"Status: {response.status_code}")
    print("✅ Device 2 fonctionne" if response.status_code == 200 else "❌ ERREUR")

def test_admin_token():
    """Test du token admin (bypass fingerprint)"""
    print("\n=== TEST ADMIN TOKEN ===")
    
    # Générer un token admin
    print("\n[Admin] Génération du token...")
    response = requests.post(
        f"{BASE_URL}/api/v1/admin/create-admin-token",
        headers={"X-Admin-Key": "PG-ADMIN-GODMODE"}
    )
    print(f"Status: {response.status_code}")
    data = response.json()
    print(f"Response: {json.dumps(data, indent=2)}")
    
    token = data.get("token")
    if not token:
        print("❌ Impossible de générer le token admin")
        return
    
    # Tester l'accès sans fingerprint
    print("\n[Admin] Accès sans fingerprint...")
    response = requests.get(
        f"{BASE_URL}/api/v1/stats/graph",
        headers={
            "Authorization": f"Bearer {token}"
            # Pas de X-Fingerprint
        }
    )
    print(f"Status: {response.status_code}")
    print("✅ Admin bypass fonctionne" if response.status_code == 200 else "❌ ERREUR")

if __name__ == "__main__":
    print("🔐 Tests d'authentification Poker Ghost")
    print("=" * 50)
    
    try:
        # 1. Signup
        license_key = test_signup()
        if not license_key:
            print("❌ Signup échoué")
            exit(1)
        
        # 2. Login
        email = "test@pokerghost.com"
        fingerprint = "test-device-123"
        token = test_login(email, license_key, fingerprint)
        if not token:
            print("❌ Login échoué")
            exit(1)
        
        # 3. Route protégée
        test_protected_route(token, fingerprint)
        
        # 4. Anti-partage
        test_anti_share(email, license_key)
        
        # 5. Admin token
        test_admin_token()
        
        print("\n" + "=" * 50)
        print("✅ Tous les tests sont terminés !")
        
    except Exception as e:
        print(f"\n❌ ERREUR : {e}")
        import traceback
        traceback.print_exc()

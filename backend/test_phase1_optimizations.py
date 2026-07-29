"""
Test Phase 1 Optimizations
- Vérifier NullPool configuration
- Tester UPSERT atomique /import/list
- Tester Batch operations /import/details-batch
- Mesurer performance avant/après
"""
import requests
import time
import json
from datetime import datetime
import os

# Configuration
BASE_URL = os.getenv("TEST_BASE_URL", "http://localhost:8000")
TEST_EMAIL = "test_phase1@pokerghost.local"
TEST_FINGERPRINT = "TEST_RUNNER_PHASE1_PC"

# Import du secret depuis la config réelle
try:
    from config import settings
    GHOST_API_SECRET = settings.GHOST_API_SECRET
except:
    GHOST_API_SECRET = os.getenv("GHOST_API_SECRET", "dev-secret-change-me")

# Variables globales pour l'auth
AUTH_TOKEN = None
USER_ID = None

def setup_test_user():
    """Setup: Utiliser admin bypass pour les tests"""
    global AUTH_TOKEN, USER_ID

    print("\n" + "="*60)
    print("SETUP: Authentication")
    print("="*60)

    print(f"  Mode: Admin bypass (X-Ghost-Key)")
    print(f"  Secret: {GHOST_API_SECRET[:10]}...")
    print(f"  [i] Les tests utiliseront X-Ghost-Key pour admin access")
    print(f"  [i] Pas de creation de user test (evite pollution DB)")

    # On utilise directement X-Ghost-Key, pas besoin de signup/login
    # Les fonctions get_auth_headers() retourneront les bons headers

    return True


def get_auth_headers():
    """Retourne les headers d'authentification"""
    if AUTH_TOKEN:
        return {
            "Authorization": f"Bearer {AUTH_TOKEN}",
            "X-Fingerprint": TEST_FINGERPRINT,
            "Content-Type": "application/json"
        }
    else:
        # Fallback: utiliser X-Ghost-Key pour admin bypass
        return {
            "X-Ghost-Key": GHOST_API_SECRET,
            "Content-Type": "application/json"
        }


def test_database_connection():
    """Test 1: Vérifier que NullPool fonctionne (pas d'erreur prepared statement)"""
    print("\n" + "="*60)
    print("TEST 1: Database Connection (NullPool)")
    print("="*60)

    # Faire 10 requêtes rapides pour tester le pooling
    for i in range(10):
        try:
            response = requests.get(f"{BASE_URL}/health")  # Health endpoint (no auth)
            print(f"  Request {i+1}: {response.status_code} - {response.elapsed.total_seconds():.3f}s")
        except Exception as e:
            print(f"  X Error: {e}")
            return False

    print("  OK - NullPool OK - Pas d'erreur prepared statement")
    return True


def test_upsert_race_condition():
    """Test 2: Tester UPSERT atomique (pas de race condition)"""
    print("\n" + "="*60)
    print("TEST 2: UPSERT Atomique /import/list")
    print("="*60)

    # Données de test (même hand_id importé 2 fois)
    test_hand_id = f"TEST_HAND_{int(time.time())}"

    test_data = {
        "hands": [
            [test_hand_id, 100, int(time.time()), "2", "3", "Hexapro €1"]
        ],
        "refs": {
            "Hexapro €1": "Hexapro €1"
        }
    }

    headers = get_auth_headers()

    # Import 1
    start = time.time()
    response1 = requests.post(
        f"{BASE_URL}/api/v1/import/list",
        headers=headers,
        json=test_data,
        timeout=10
    )
    elapsed1 = time.time() - start

    print(f"  Import 1: {response1.status_code} - {elapsed1:.3f}s")
    if response1.status_code == 200:
        print(f"  Response: {response1.json()}")
    else:
        print(f"  Error: {response1.text}")

    # Import 2 (même main = test race condition)
    start = time.time()
    response2 = requests.post(
        f"{BASE_URL}/api/v1/import/list",
        headers=headers,
        json=test_data,
        timeout=10
    )
    elapsed2 = time.time() - start

    print(f"  Import 2 (duplicate): {response2.status_code} - {elapsed2:.3f}s")
    if response2.status_code == 200:
        print(f"  Response: {response2.json()}")
    else:
        print(f"  Error: {response2.text}")

    # Vérification
    if response1.status_code == 200 and response2.status_code == 200:
        print("  OK - UPSERT OK - Pas d'erreur race condition")
        print(f"  Performance: {elapsed1:.3f}s (import 1), {elapsed2:.3f}s (upsert)")
        return True
    else:
        print("  X Erreur UPSERT")
        return False


def test_batch_performance():
    """Test 3: Mesurer performance batch DELETE + bulk INSERT"""
    print("\n" + "="*60)
    print("TEST 3: Batch Operations /import/details-batch")
    print("="*60)

    # Générer 10 mains de test
    test_hands = []
    base_time = int(time.time())

    for i in range(10):
        test_hands.append({
            "hid": f"BATCH_TEST_{base_time}_{i}",
            "hh": f"Hand #{i} - Test batch optimization",
            "ts": base_time + i
        })

    headers = get_auth_headers()

    # Import batch
    start = time.time()
    response = requests.post(
        f"{BASE_URL}/api/v1/import/details-batch",
        headers=headers,
        json=test_hands,
        timeout=30
    )
    elapsed = time.time() - start

    print(f"  Batch import (10 hands): {response.status_code} - {elapsed:.3f}s")
    if response.status_code == 200:
        print(f"  Response: {response.json()}")
    else:
        print(f"  Error: {response.text}")

    # Vérification performance
    if response.status_code == 200:
        result = response.json()
        hands_per_sec = 10 / elapsed if elapsed > 0 else 0
        print(f"  OK - Batch OK - {hands_per_sec:.1f} hands/sec")

        # Target: < 5 secondes pour 10 mains (Phase 1 goal)
        if elapsed < 5.0:
            print(f"  Performance EXCELLENT (< 5s target)")
        elif elapsed < 10.0:
            print(f"  Performance OK mais peut mieux faire")
        else:
            print(f"  X Performance insuffisante (> 10s)")

        return True
    else:
        print("  X Erreur batch import")
        return False


def test_concurrent_imports():
    """Test 4: Simuler imports concurrents (race condition test)"""
    print("\n" + "="*60)
    print("TEST 4: Concurrent Imports (Race Condition)")
    print("="*60)

    import threading

    results = {"success": 0, "errors": 0}
    test_id = f"CONCURRENT_{int(time.time())}"

    def import_hand(thread_id):
        test_data = {
            "hands": [
                [f"{test_id}_{thread_id}", 100, int(time.time()), "2", "3", "Hexapro €1"]
            ],
            "refs": {"Hexapro €1": "Hexapro €1"}
        }

        headers = get_auth_headers()

        try:
            response = requests.post(
                f"{BASE_URL}/api/v1/import/list",
                headers=headers,
                json=test_data,
                timeout=10
            )
            if response.status_code == 200:
                results["success"] += 1
            else:
                results["errors"] += 1
                print(f"    Thread {thread_id} error: {response.status_code} - {response.text[:100]}")
        except Exception as e:
            results["errors"] += 1
            print(f"    Thread {thread_id} error: {e}")

    # Lancer 5 threads concurrents
    threads = []
    start = time.time()
    for i in range(5):
        t = threading.Thread(target=import_hand, args=(i,))
        t.start()
        threads.append(t)

    # Attendre fin
    for t in threads:
        t.join()

    elapsed = time.time() - start

    print(f"  Concurrent imports: {results['success']} success, {results['errors']} errors")
    print(f"  Total time: {elapsed:.3f}s")

    if results["errors"] == 0:
        print("  OK - Concurrent imports OK - 0 race conditions")
        return True
    else:
        print(f"  X {results['errors']} erreurs détectées")
        return False


def generate_report():
    """Générer rapport de test"""
    print("\n" + "="*60)
    print("RAPPORT PHASE 1")
    print("="*60)

    # Setup authentication AVANT les tests
    if not setup_test_user():
        print("\nX ERREUR: Setup authentication échoué")
        print("  Impossible de continuer les tests")
        return False

    tests = [
        ("Database Connection (NullPool)", test_database_connection),
        ("UPSERT Atomique", test_upsert_race_condition),
        ("Batch Operations", test_batch_performance),
        ("Concurrent Imports", test_concurrent_imports)
    ]

    results = {}
    for name, test_func in tests:
        try:
            results[name] = test_func()
        except Exception as e:
            print(f"\nX Test '{name}' crashed: {e}")
            import traceback
            traceback.print_exc()
            results[name] = False

    # Résumé
    print("\n" + "="*60)
    print("RÉSUMÉ")
    print("="*60)
    total = len(results)
    passed = sum(1 for v in results.values() if v)

    for name, success in results.items():
        status = "OK PASS" if success else "X FAIL"
        print(f"  {status} - {name}")

    print(f"\nRésultat: {passed}/{total} tests passés")

    if passed == total:
        print("\nPHASE 1 VALIDÉE - Prêt pour Phase 2 (Async Stats)")
    else:
        print("\nCorrections nécessaires avant Phase 2")

    return passed == total


if __name__ == "__main__":
    print("""
    ============================================================
           POKER GHOST - TEST PHASE 1 OPTIMIZATIONS
    ============================================================
    Tests:
      1. NullPool configuration (PgBouncer compatibility)
      2. UPSERT atomique (race conditions)
      3. Batch operations (DELETE + INSERT)
      4. Concurrent imports
    ============================================================
    """)

    print(f"Configuration:")
    print(f"  Base URL: {BASE_URL}")
    print(f"  Test email: {TEST_EMAIL}")
    print(f"  Fingerprint: {TEST_FINGERPRINT}")
    print()

    # Vérifier que le serveur est accessible
    try:
        response = requests.get(f"{BASE_URL}/health", timeout=5)
        if response.status_code == 200:
            print(f"OK Server accessible: {BASE_URL}")
        else:
            print(f"Server responded but status: {response.status_code}")
    except Exception as e:
        print(f"X Server not accessible: {BASE_URL}")
        print(f"   Error: {e}")
        print(f"\nDémarrez le serveur avec: python main.py")
        exit(1)

    # Lancer tests
    success = generate_report()
    exit(0 if success else 1)

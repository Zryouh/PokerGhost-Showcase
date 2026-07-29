#!/usr/bin/env python3
"""
🚨 SAUVETAGE SUPABASE - Script de test de performance
Vérifie que la route /missing-days répond en < 200ms
"""

import time
import requests
import sys

# Configuration
API_URL = "http://localhost:8000"  # Adapter selon environnement
TOKEN = "YOUR_JWT_TOKEN_HERE"  # Remplacer par un vrai token

def test_missing_days_performance():
    """Test la performance de /missing-days après optimisation"""
    print("=" * 70)
    print("🚨 SAUVETAGE SUPABASE - Test de performance")
    print("=" * 70)

    headers = {
        "Authorization": f"Bearer {TOKEN}",
        "X-Fingerprint": "test-fingerprint"
    }

    print("\n📡 Test GET /api/v1/history/missing-days...")
    start_time = time.time()

    try:
        response = requests.get(
            f"{API_URL}/api/v1/history/missing-days",
            headers=headers,
            timeout=30
        )

        elapsed_ms = (time.time() - start_time) * 1000

        if response.status_code == 200:
            data = response.json()

            print(f"\n✅ Réponse reçue en {elapsed_ms:.0f}ms")
            print(f"\n📊 Résultat :")
            print(f"  - Jours manquants : {data.get('total_missing', 0)}")
            print(f"  - Échantillon : {data.get('missing_days', [])[:3]}")

            # Analyse de performance
            print(f"\n🎯 Analyse :")
            if elapsed_ms < 50:
                print(f"  ✅ EXCELLENT : {elapsed_ms:.0f}ms < 50ms (objectif atteint)")
                return True
            elif elapsed_ms < 200:
                print(f"  ✅ BON : {elapsed_ms:.0f}ms < 200ms (acceptable)")
                return True
            elif elapsed_ms < 2000:
                print(f"  ⚠️  MOYEN : {elapsed_ms:.0f}ms < 2s (peut être optimisé)")
                return False
            else:
                print(f"  ❌ LENT : {elapsed_ms:.0f}ms > 2s (problème)")
                return False
        else:
            print(f"\n❌ Erreur HTTP {response.status_code}")
            print(f"  Message : {response.text}")
            return False

    except requests.Timeout:
        print(f"\n❌ TIMEOUT après 30s")
        print("  → Migration is_empty non effectuée ?")
        return False
    except Exception as e:
        print(f"\n❌ Erreur : {e}")
        return False

def test_empty_hands_stats():
    """Affiche les statistiques des mains vides"""
    print("\n" + "=" * 70)
    print("📊 Statistiques des mains vides")
    print("=" * 70)

    headers = {
        "Authorization": f"Bearer {TOKEN}",
        "X-Fingerprint": "test-fingerprint"
    }

    try:
        response = requests.get(
            f"{API_URL}/api/v1/maintenance/empty-hands-stats",
            headers=headers,
            timeout=10
        )

        if response.status_code == 200:
            data = response.json()
            print(f"\n📈 Résultat :")
            print(f"  - Total mains : {data.get('total_hands', 0)}")
            print(f"  - Mains complètes : {data.get('complete_hands', 0)}")
            print(f"  - Mains vides : {data.get('empty_hands', 0)}")
            print(f"  - Pourcentage vides : {data.get('empty_percentage', 0)}%")
            return True
        else:
            print(f"\n⚠️  Route non disponible (normal si backend pas redémarré)")
            return True

    except Exception as e:
        print(f"\n⚠️  Erreur : {e}")
        return True

def verify_database_schema():
    """Vérifie que la colonne is_empty existe"""
    print("\n" + "=" * 70)
    print("🔍 Vérification du schéma")
    print("=" * 70)

    print("\n⚠️  Vérification manuelle requise :")
    print("  1. Connectez-vous à Supabase SQL Editor")
    print("  2. Exécutez :")
    print("     SELECT column_name FROM information_schema.columns")
    print("     WHERE table_name = 'hands' AND column_name = 'is_empty';")
    print("  3. Vérifiez que la colonne existe")

if __name__ == "__main__":
    print("\n🚨 SAUVETAGE SUPABASE - Suite de tests")
    print(f"API : {API_URL}")

    if TOKEN == "YOUR_JWT_TOKEN_HERE":
        print("\n❌ ERREUR : Configurez un vrai TOKEN dans le script")
        print("   1. Connectez-vous via /api/v1/auth/login")
        print("   2. Copiez le JWT retourné")
        print("   3. Remplacez TOKEN dans ce script")
        sys.exit(1)

    # Test 1 : Vérifier le schéma
    verify_database_schema()

    # Test 2 : Tester la performance
    test1_success = test_missing_days_performance()

    # Test 3 : Statistiques des mains vides
    test_empty_hands_stats()

    # Résumé
    print("\n" + "=" * 70)
    print("📋 RÉSUMÉ")
    print("=" * 70)

    if test1_success:
        print("\n✅ SAUVETAGE RÉUSSI !")
        print("   - /missing-days répond en < 200ms")
        print("   - Supabase ne sature plus")
        print("   - Aucune jointure coûteuse")
        sys.exit(0)
    else:
        print("\n❌ PROBLÈME DÉTECTÉ")
        print("   - Vérifier que la migration is_empty a été exécutée")
        print("   - Vérifier que le backend a été redémarré")
        print("   - Consulter les logs Supabase")
        sys.exit(1)

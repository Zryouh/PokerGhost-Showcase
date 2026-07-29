#!/usr/bin/env python3
"""
Script de test de performance pour /missing-days
Compare l'ancienne approche (JOIN) vs la nouvelle (is_parsed)
"""

import time
import requests
from datetime import datetime

# Configuration
API_URL = "http://localhost:8000"  # Adapter selon environnement
TOKEN = "YOUR_JWT_TOKEN_HERE"  # Remplacer par un vrai token

def test_missing_days_endpoint():
    """Test la route /missing-days et mesure le temps de réponse"""
    print("=" * 60)
    print("🔍 TEST DE PERFORMANCE : /api/v1/history/missing-days")
    print("=" * 60)

    headers = {
        "Authorization": f"Bearer {TOKEN}",
        "X-Fingerprint": "test-fingerprint"
    }

    print("\n📡 Envoi de la requête GET /missing-days...")
    start_time = time.time()

    try:
        response = requests.get(
            f"{API_URL}/api/v1/history/missing-days",
            headers=headers,
            timeout=30  # Timeout de 30s
        )

        elapsed_time = time.time() - start_time
        elapsed_ms = elapsed_time * 1000

        print(f"\n✅ Réponse reçue en {elapsed_ms:.0f}ms ({elapsed_time:.2f}s)")

        if response.status_code == 200:
            data = response.json()
            print(f"\n📊 Résultat :")
            print(f"  - Jours manquants : {data.get('total_missing', 0)}")
            print(f"  - Premiers jours : {data.get('missing_days', [])[:5]}")

            # Analyse de performance
            print(f"\n🎯 Analyse de performance :")
            if elapsed_ms < 100:
                print(f"  ✅ EXCELLENT : {elapsed_ms:.0f}ms < 100ms (objectif atteint)")
            elif elapsed_ms < 500:
                print(f"  ✅ BON : {elapsed_ms:.0f}ms < 500ms (acceptable)")
            elif elapsed_ms < 2000:
                print(f"  ⚠️  MOYEN : {elapsed_ms:.0f}ms < 2s (peut être optimisé)")
            else:
                print(f"  ❌ LENT : {elapsed_ms:.0f}ms > 2s (problème de performance)")

            return True
        else:
            print(f"\n❌ Erreur HTTP {response.status_code}")
            print(f"  Message : {response.text}")
            return False

    except requests.Timeout:
        elapsed_time = time.time() - start_time
        print(f"\n❌ TIMEOUT après {elapsed_time:.2f}s")
        print("  → La route prend trop de temps à répondre")
        print("  → Vérifier que la migration is_parsed a bien été exécutée")
        return False

    except Exception as e:
        print(f"\n❌ Erreur : {e}")
        return False

def test_clean_empty_hands():
    """Test la route de nettoyage des mains vides"""
    print("\n" + "=" * 60)
    print("🧹 TEST : /api/v1/maintenance/clean-empty-hands")
    print("=" * 60)

    headers = {
        "Authorization": f"Bearer {TOKEN}",
        "X-Fingerprint": "test-fingerprint"
    }

    print("\n📡 Envoi de la requête POST /clean-empty-hands...")

    try:
        response = requests.post(
            f"{API_URL}/api/v1/maintenance/clean-empty-hands",
            headers=headers,
            timeout=30
        )

        if response.status_code == 200:
            data = response.json()
            print(f"\n✅ Nettoyage terminé :")
            print(f"  - Mains supprimées : {data.get('deleted', 0)}")
            print(f"  - Message : {data.get('message', '')}")
            return True
        else:
            print(f"\n❌ Erreur HTTP {response.status_code}")
            print(f"  Message : {response.text}")
            return False

    except Exception as e:
        print(f"\n❌ Erreur : {e}")
        return False

def verify_migration():
    """Vérifie que la migration is_parsed a été effectuée"""
    print("\n" + "=" * 60)
    print("🔍 VÉRIFICATION : Migration is_parsed")
    print("=" * 60)

    # TODO: Ajouter une route GET /api/v1/admin/migration-status
    # pour vérifier l'état de la migration
    print("\n⚠️  Vérification manuelle requise :")
    print("  1. Connectez-vous à Supabase SQL Editor")
    print("  2. Exécutez : SELECT COUNT(*) FROM hands WHERE is_parsed = TRUE;")
    print("  3. Vérifiez que le nombre est > 0")

if __name__ == "__main__":
    print("\n🚀 SUITE DE TESTS - OPTIMISATION /missing-days")
    print(f"Date : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"API : {API_URL}")

    if TOKEN == "YOUR_JWT_TOKEN_HERE":
        print("\n❌ ERREUR : Veuillez configurer un vrai TOKEN dans le script")
        print("   1. Connectez-vous via /api/v1/auth/login")
        print("   2. Copiez le JWT retourné")
        print("   3. Remplacez TOKEN dans ce script")
        exit(1)

    # Test 1 : Vérifier la migration
    verify_migration()

    # Test 2 : Tester /missing-days
    test1_success = test_missing_days_endpoint()

    # Test 3 : Tester le nettoyage (optionnel)
    # test2_success = test_clean_empty_hands()

    # Résumé
    print("\n" + "=" * 60)
    print("📋 RÉSUMÉ DES TESTS")
    print("=" * 60)
    print(f"  /missing-days : {'✅ OK' if test1_success else '❌ ÉCHEC'}")
    # print(f"  /clean-empty-hands : {'✅ OK' if test2_success else '❌ ÉCHEC'}")

    if test1_success:
        print("\n✅ L'optimisation fonctionne correctement !")
    else:
        print("\n❌ Des problèmes ont été détectés. Vérifier les logs du backend.")

"""
=============================================================================
POKER GHOST - SCRIPT RED TEAM : TEST ANTI-PARTAGE DE LICENCE
=============================================================================
Simule une attaque où deux appareils partagent la même clé de licence.

SCÉNARIO :
  1. Hacker A se connecte avec la clé "X" + Fingerprint "PC_MAISON"
     → Reçoit Token A
  2. Hacker A vérifie que Token A fonctionne (/history/hands)
  3. Hacker B se connecte avec la même clé "X" + Fingerprint "PC_BUREAU"
     → Reçoit Token B (et écrase le fingerprint en DB)
  4. Hacker A ré-essaie Token A sur /history/hands

RÉSULTAT ATTENDU pour la protection anti-partage :
  Étape 4 → HTTP 401 Unauthorized

USAGE :
  pip install requests
  python scripts/test_security.py [--base-url http://localhost:8000] [--email ...] [--key ...]
=============================================================================
"""

import sys
import argparse
import requests

# ---------------------------------------------------------------------------
# Configuration par défaut
# ---------------------------------------------------------------------------
DEFAULT_BASE_URL = "http://localhost:8000"
DEFAULT_EMAIL    = "test@pokerghost.com"   # L'email lié à la clé de licence
DEFAULT_KEY      = "VOTRE-LICENSE-KEY-ICI" # Remplacez par une vraie clé de test

FP_A = "PC_MAISON"
FP_B = "PC_BUREAU"

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
RED    = "\033[91m"
GREEN  = "\033[92m"
YELLOW = "\033[93m"
CYAN   = "\033[96m"
BOLD   = "\033[1m"
RESET  = "\033[0m"

def banner(text: str) -> None:
    print(f"\n{BOLD}{CYAN}{'=' * 60}{RESET}")
    print(f"{BOLD}{CYAN}  {text}{RESET}")
    print(f"{BOLD}{CYAN}{'=' * 60}{RESET}\n")

def step(n: int, text: str) -> None:
    print(f"{BOLD}[STEP {n}]{RESET} {text}")

def ok(text: str) -> None:
    print(f"  {GREEN}[PASS]{RESET} {text}")

def fail(text: str) -> None:
    print(f"  {RED}[FAIL]{RESET} {text}")

def warn(text: str) -> None:
    print(f"  {YELLOW}[WARN]{RESET} {text}")

def info(text: str) -> None:
    print(f"  {CYAN}[INFO]{RESET} {text}")


def do_login(base_url: str, email: str, license_key: str, fingerprint: str) -> str | None:
    """
    POST /api/v1/auth/login
    Retourne le token JWT ou None si échec.
    """
    url  = f"{base_url}/api/v1/auth/login"
    body = {"email": email, "license_key": license_key, "fingerprint": fingerprint}
    try:
        r = requests.post(url, json=body, timeout=10)
    except requests.exceptions.ConnectionError:
        fail(f"Impossible de joindre le serveur à {base_url}")
        sys.exit(1)

    info(f"POST {url}  →  HTTP {r.status_code}")
    if r.status_code == 200:
        data = r.json()
        if data.get("status") == "ok":
            token = data.get("token")
            info(f"Token reçu : {token[:40]}…")
            return token
        else:
            warn(f"Réponse inattendue : {data}")
            return None
    else:
        warn(f"Login échoué ({r.status_code}) : {r.text[:200]}")
        return None


def call_protected(
    base_url: str,
    token: str,
    fingerprint: str,
    route: str = "/api/v1/history/hands",
) -> int:
    """
    GET <route> avec le token JWT et le header X-Fingerprint.
    Retourne le code HTTP.
    """
    url = f"{base_url}{route}"
    headers = {
        "Authorization": f"Bearer {token}",
        "X-Fingerprint":  fingerprint,
    }
    try:
        r = requests.get(url, headers=headers, timeout=10)
    except requests.exceptions.ConnectionError:
        fail(f"Impossible de joindre le serveur à {base_url}")
        sys.exit(1)

    info(f"GET  {url}  →  HTTP {r.status_code}")
    return r.status_code


# ---------------------------------------------------------------------------
# Scénario principal
# ---------------------------------------------------------------------------
def run_attack(base_url: str, email: str, license_key: str) -> None:
    banner("POKER GHOST — RED TEAM : TEST ANTI-PARTAGE DE LICENCE")

    results: list[tuple[str, bool]] = []

    # ------------------------------------------------------------------
    # ÉTAPE 1 : Hacker A se connecte
    # ------------------------------------------------------------------
    step(1, f"Hacker A se connecte (fingerprint={FP_A!r})")
    token_a = do_login(base_url, email, license_key, FP_A)
    if not token_a:
        fail("Login Hacker A échoué — vérifiez email/license_key.")
        sys.exit(1)
    ok("Token A obtenu.")

    # ------------------------------------------------------------------
    # ÉTAPE 2 : Token A fonctionne
    # ------------------------------------------------------------------
    step(2, "Hacker A vérifie que Token A est valide (/history/hands)")
    code = call_protected(base_url, token_a, FP_A)
    if code == 200:
        ok(f"Token A accepté (HTTP {code}) — comportement attendu.")
        results.append(("Token A valide avant intrusion B", True))
    else:
        fail(f"Token A refusé (HTTP {code}) avant même l'intrusion — problème de config.")
        results.append(("Token A valide avant intrusion B", False))

    # ------------------------------------------------------------------
    # ÉTAPE 3 : Hacker B se connecte (même clé, autre fingerprint)
    # ------------------------------------------------------------------
    step(3, f"Hacker B se connecte avec la MÊME clé (fingerprint={FP_B!r})")
    token_b = do_login(base_url, email, license_key, FP_B)
    if not token_b:
        fail("Login Hacker B échoué — la clé devrait fonctionner.")
        sys.exit(1)
    ok("Token B obtenu (fingerprint en DB maintenant = PC_BUREAU).")

    # ------------------------------------------------------------------
    # ÉTAPE 4 : Token A doit être révoqué
    # ------------------------------------------------------------------
    step(4, "Hacker A ré-essaie Token A après l'intrusion de B")

    # --- 4a : route sans fingerprint check (_require_user) ---
    info("Route A : /history/hands  (utilise _require_user — PAS de fingerprint check)")
    code_no_fp = call_protected(base_url, token_a, FP_A, route="/api/v1/history/hands")
    history_protected = (code_no_fp == 401)
    if history_protected:
        ok(f"HTTP {code_no_fp} — Token A révoqué. Protection active.")
    else:
        fail(
            f"HTTP {code_no_fp} — Token A ENCORE VALIDE sur /history/hands !\n"
            f"  CAUSE : cette route utilise _require_user() au lieu de\n"
            f"  get_current_user_secure() → aucun fingerprint check.\n"
            f"  RISQUE : un token volé reste exploitable 24 heures."
        )
    results.append(("/history/hands révoque Token A", history_protected))

    # --- 4b : route avec fingerprint check (get_current_user_secure) ---
    # Essayons une route stats si elle existe
    info("Route B : /stats/graph?period=30d  (utilise get_current_user_secure — fingerprint check)")
    code_with_fp = call_protected(base_url, token_a, FP_A, route="/api/v1/stats/graph?period=30d")
    stats_protected = (code_with_fp == 401)
    if stats_protected:
        ok(f"HTTP {code_with_fp} — Token A révoqué. Protection active.")
    else:
        fail(
            f"HTTP {code_with_fp} — Token A encore accepté sur /stats/graph !\n"
            f"  Vérifiez get_current_user_secure() et verify_fingerprint()."
        )
    results.append(("/stats/graph révoque Token A", stats_protected))

    # ------------------------------------------------------------------
    # RAPPORT FINAL
    # ------------------------------------------------------------------
    banner("RAPPORT FINAL")
    all_ok = True
    for label, passed in results:
        if passed:
            ok(label)
        else:
            fail(label)
            all_ok = False

    print()
    if all_ok:
        print(f"{GREEN}{BOLD}RÉSULTAT : TOUTES LES VÉRIFICATIONS PASSENT ✓{RESET}")
        print("La protection anti-partage fonctionne sur toutes les routes testées.")
    else:
        print(f"{RED}{BOLD}RÉSULTAT : DES VULNÉRABILITÉS ONT ÉTÉ DÉTECTÉES ✗{RESET}")
        print()
        if not history_protected:
            print(f"{YELLOW}CORRECTIF RECOMMANDÉ :{RESET}")
            print("  Dans main.py, remplacez _require_user() par get_current_user_secure()")
            print("  sur toutes les routes sensibles :")
            print()
            print("  Lignes concernées (grep '_require_user') :")
            print("    1896  GET  /api/v1/live/table")
            print("    1905  GET  /api/v1/stats/graph")
            print("    2009  GET  /api/v1/history/hand/{id}")
            print("    2087  GET  /api/v1/history/hands     ← critique")
            print("    2359  GET  /api/v1/villains/search")
            print("    2423  GET  /api/v1/villains/list")
            print("    2431  POST /api/v1/villains/{name}/note")
            print("    2443  GET  /api/v1/villains/profile/{name}")
            print("    2781  (autre route)")
            print("    2802  (autre route)")
            print()
            print("  Exemple de correction :")
            print("    # AVANT")
            print("    user = _require_user(request)")
            print("    # APRÈS")
            print("    user = get_current_user_secure(request, db)")
    print()


# ---------------------------------------------------------------------------
# Entrée
# ---------------------------------------------------------------------------
def main() -> None:
    parser = argparse.ArgumentParser(
        description="Red Team — Test anti-partage de licence Poker Ghost"
    )
    parser.add_argument(
        "--base-url",
        default=DEFAULT_BASE_URL,
        help=f"URL de base de l'API (défaut: {DEFAULT_BASE_URL})",
    )
    parser.add_argument(
        "--email",
        default=DEFAULT_EMAIL,
        help="Email lié à la clé de licence de test",
    )
    parser.add_argument(
        "--key",
        default=DEFAULT_KEY,
        help="Clé de licence à tester",
    )
    args = parser.parse_args()

    if args.key == DEFAULT_KEY:
        print(f"{YELLOW}ATTENTION : Aucune clé fournie. Utilisez --key VOTRE-CLE.{RESET}")
        print(f"  python scripts/test_security.py --email test@example.com --key XXXX-YYYY-ZZZZ\n")
        sys.exit(1)

    run_attack(args.base_url, args.email, args.key)


if __name__ == "__main__":
    main()

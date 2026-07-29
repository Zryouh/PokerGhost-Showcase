"""
Middleware de securite pour Poker Ghost API
- Authentification par cle API (X-Ghost-Key) OU JWT (Authorization: Bearer)
- Rate limiting par IP
- Protection des routes sensibles
"""
import hmac
import time
import logging
from collections import defaultdict
from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from config import settings

logger = logging.getLogger("poker_ghost")

# Routes publiques (pas besoin d'authentification)
PUBLIC_ROUTES = [
    "/docs",
    "/redoc",
    "/openapi.json",
    "/health",
    "/api/v1/auth/activate",
    "/api/v1/auth/signup",
    "/api/v1/auth/login",
]

# --- RATE LIMITING ---
# Limites par type de route (requetes / fenetre en secondes)
RATE_LIMITS = {
    "/api/v1/import/":  {"max": 1500, "window": 60},  # Import : 1500/min (batch de 5 details en parallele)
    "/api/v1/live/":    {"max": 60,  "window": 60},   # Live HUD : 60/min (polling 2s)
    "/api/v1/stats/":   {"max": 30,  "window": 60},   # Stats : 30/min
    "/api/v1/villains/": {"max": 60, "window": 60},   # Villain search : 60/min
    "/api/v1/history/": {"max": 120, "window": 60},   # History : 120/min (auto-refresh dashboard)
    "/api/v1/system/":  {"max": 5,   "window": 60},   # System : 5/min
    "/api/v1/radar/":   {"max": 120, "window": 60},   # Radar : 120/min (1 snapshot/min + dashboard)
}
DEFAULT_LIMIT = {"max": 60, "window": 60}


class RateLimiter:
    """Rate limiter in-memory par IP + route prefix."""

    def __init__(self):
        # {(ip, route_prefix): [timestamp1, timestamp2, ...]}
        self._requests = defaultdict(list)
        self._last_cleanup = time.time()

    def _get_route_prefix(self, path: str) -> str:
        for prefix in RATE_LIMITS:
            if path.startswith(prefix):
                return prefix
        return "default"

    def _cleanup(self):
        """Nettoie les entrees expirees toutes les 60s."""
        now = time.time()
        if now - self._last_cleanup < 60:
            return
        self._last_cleanup = now
        expired_keys = []
        for key, timestamps in self._requests.items():
            self._requests[key] = [t for t in timestamps if now - t < 120]
            if not self._requests[key]:
                expired_keys.append(key)
        for key in expired_keys:
            del self._requests[key]

    def check(self, ip: str, path: str) -> tuple[bool, dict]:
        """
        Retourne (allowed, headers).
        headers contient les infos rate-limit pour la reponse.
        """
        self._cleanup()

        prefix = self._get_route_prefix(path)
        limit = RATE_LIMITS.get(prefix, DEFAULT_LIMIT)
        max_req = limit["max"]
        window = limit["window"]

        key = (ip, prefix)
        now = time.time()

        # Filtrer les requetes dans la fenetre
        self._requests[key] = [t for t in self._requests[key] if now - t < window]
        count = len(self._requests[key])

        headers = {
            "X-RateLimit-Limit": str(max_req),
            "X-RateLimit-Remaining": str(max(0, max_req - count - 1)),
            "X-RateLimit-Reset": str(int(now + window)),
        }

        if count >= max_req:
            logger.warning(f"[RATE] Limite atteinte : {ip} sur {prefix} ({count}/{max_req})")
            return False, headers

        self._requests[key].append(now)
        return True, headers


# Instance globale
_rate_limiter = RateLimiter()


class RateLimitMiddleware(BaseHTTPMiddleware):

    async def dispatch(self, request: Request, call_next):
        if request.method == "OPTIONS":
            logger.info(f"[OPTIONS] Path: {request.url.path}, Origin: {request.headers.get('origin', 'NO_ORIGIN')}, Headers: {dict(request.headers)}")
            return await call_next(request)

        path = request.url.path
        if not path.startswith("/api/"):
            return await call_next(request)

        # Les requêtes admin (X-Ghost-Key valide) sont exemptées du rate limiting
        api_key = request.headers.get("X-Ghost-Key", "")
        if api_key and hmac.compare_digest(api_key.encode(), settings.GHOST_API_SECRET.encode()):
            return await call_next(request)

        ip = request.client.host if request.client else "unknown"
        allowed, headers = _rate_limiter.check(ip, path)

        if not allowed:
            return JSONResponse(
                status_code=429,
                content={"error": "Too Many Requests"},
                headers=headers
            )

        response = await call_next(request)
        for k, v in headers.items():
            response.headers[k] = v
        return response


class AuthMiddleware(BaseHTTPMiddleware):

    async def dispatch(self, request: Request, call_next):
        path = request.url.path

        # CORS Preflight - toujours autoriser
        if request.method == "OPTIONS":
            return await call_next(request)

        # Routes publiques - pas d'auth requise
        if any(path.startswith(route) for route in PUBLIC_ROUTES):
            return await call_next(request)

        # Routes API - verification : X-Ghost-Key OU JWT Bearer
        if path.startswith("/api/"):
            # Methode 1 : X-Ghost-Key (admin / frontend legacy)
            api_key = request.headers.get("X-Ghost-Key", "")
            if api_key and hmac.compare_digest(api_key.encode(), settings.GHOST_API_SECRET.encode()):
                return await call_next(request)

            # Methode 2 : JWT Bearer (extension / users SaaS)
            auth_header = request.headers.get("Authorization", "")
            if auth_header.startswith("Bearer "):
                import jwt
                token = auth_header[7:]
                try:
                    payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
                    # Verifier que le user n'est pas suspendu
                    if payload.get("status") == "SUSPENDED":
                        return JSONResponse(status_code=403, content={"error": "Compte suspendu"})
                    return await call_next(request)
                except jwt.ExpiredSignatureError:
                    return JSONResponse(status_code=401, content={"error": "Token expire"})
                except jwt.InvalidTokenError:
                    pass  # Tombe dans le 401 en dessous

            logger.warning(f"[AUTH] Requete sans auth valide : {path}")
            return JSONResponse(status_code=401, content={"error": "Unauthorized"})

        return await call_next(request)


def get_cors_origins() -> list:
    """Retourne les origines CORS autorisees."""
    origins = [
        "http://localhost:3000",
        "http://localhost:5173",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:5173",
        "https://poker-ghost.pages.dev",
    ]

    if settings.is_production:
        origins.extend(settings.cors_origins)

    # Dédupliquer
    origins = list(dict.fromkeys(origins))

    logger.info(f"[CORS] Origines autorisees: {origins}")
    logger.info(f"[CORS] Mode: {'PRODUCTION' if settings.is_production else 'DEVELOPMENT'}")
    return origins

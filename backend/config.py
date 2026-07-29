"""
Configuration centralisée pour Poker Ghost Backend
Charge les variables depuis .env et fournit des valeurs par défaut
"""
import os
from pathlib import Path
from functools import lru_cache

# Charger .env si python-dotenv est installé
try:
    from dotenv import load_dotenv
    env_path = Path(__file__).parent / ".env"
    load_dotenv(env_path)
except ImportError:
    pass  # python-dotenv non installé, utilise les variables d'environnement système


class Settings:
    """Configuration de l'application"""

    # --- MODE ---
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "development")

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT == "production"

    # --- BASE DE DONNÉES ---
    DATABASE_URL_SQLITE: str = os.getenv(
        "DATABASE_URL_SQLITE",
        "sqlite:///./poker_ghost.db"
    )
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL",
        ""
    )

    @property
    def database_url(self) -> str:
        """Retourne l'URL de la DB selon l'environnement"""
        if self.is_production and self.DATABASE_URL:
            return self.DATABASE_URL
        return self.DATABASE_URL_SQLITE

    # --- SUPABASE ---
    SUPABASE_URL: str = os.getenv("SUPABASE_URL", "")
    SUPABASE_ANON_KEY: str = os.getenv("SUPABASE_ANON_KEY", "")
    SUPABASE_SERVICE_KEY: str = os.getenv("SUPABASE_SERVICE_KEY", "")

    # --- SÉCURITÉ ---
    GHOST_API_SECRET: str = os.getenv("GHOST_API_SECRET", "dev-secret-change-me")
    ADMIN_GODMODE_KEY: str = os.getenv("ADMIN_GODMODE_KEY", "PG-ADMIN-GODMODE")
    JWT_SECRET: str = os.getenv("JWT_SECRET", "pg-jwt-dev-secret-change-me")
    JWT_ALGORITHM: str = "HS256"

    # --- CORS ---
    @property
    def cors_origins(self) -> list[str]:
        origins_env = os.getenv("CORS_ORIGINS", "http://localhost:5173,https://poker-ghost.pages.dev")
        origins_list = [origin.strip() for origin in origins_env.split(",")]

        # DEBUG: Mode permissif temporaire si CORS_DEBUG=true
        if os.getenv("CORS_DEBUG", "false").lower() == "true":
            return ["*"]

        return origins_list

    # --- SERVEUR ---
    API_HOST: str = os.getenv("API_HOST", "0.0.0.0")
    API_PORT: int = int(os.getenv("API_PORT", "8000"))


@lru_cache()
def get_settings() -> Settings:
    """Singleton pour la configuration (cached)"""
    return Settings()


# Export pour import facile
settings = get_settings()

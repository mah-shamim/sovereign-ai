from dataclasses import dataclass
import os

@dataclass(frozen=True)
class Settings:
    app_name: str = os.getenv("APP_NAME", "Sovereign AI")
    environment: str = os.getenv("ENVIRONMENT", "development")
    api_prefix: str = os.getenv("API_PREFIX", "/api/v1")
    database_url: str = os.getenv("DATABASE_URL", "postgresql://sovereign:change-me@db:5432/sovereign")
    jwt_secret: str = os.getenv("JWT_SECRET", "dev-only-change-this-secret")
    ollama_url: str = os.getenv("OLLAMA_URL", "http://ollama:11434")
    ollama_model: str = os.getenv("OLLAMA_MODEL", "qwen2.5:3b")
    cors_origins: tuple = tuple(x.strip() for x in os.getenv("CORS_ORIGINS", "http://localhost:3000").split(","))
    bootstrap_admin_email: str = os.getenv("BOOTSTRAP_ADMIN_EMAIL", "admin@example.local")
    bootstrap_admin_password: str = os.getenv("BOOTSTRAP_ADMIN_PASSWORD", "ChangeThis-Immediately-123!")
settings = Settings()
if settings.environment == "production" and (settings.jwt_secret.startswith("dev-") or len(settings.jwt_secret) < 32):
    raise RuntimeError("Set a strong JWT_SECRET (32+ chars) for production.")

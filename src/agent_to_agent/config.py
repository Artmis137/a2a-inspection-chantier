"""Configuration du service, lue depuis l'environnement (voir `.env.example`)."""

import os
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Settings:
    host: str = "127.0.0.1"
    port: int = 8000
    # URL publique de l'agent, celle annoncée dans l'Agent Card.
    # À définir derrière un reverse proxy (ex. https://agents.mon-entreprise.fr/inspection).
    public_url: str | None = None
    log_level: str = "info"

    @property
    def base_url(self) -> str:
        return (self.public_url or f"http://{self.host}:{self.port}").rstrip("/")

    @classmethod
    def from_env(cls) -> "Settings":
        # Seules les variables définies et non vides surchargent les valeurs par défaut.
        env = {
            "host": os.getenv("HOST"),
            "port": int(p) if (p := os.getenv("PORT")) else None,
            "public_url": os.getenv("PUBLIC_URL"),
            "log_level": (lvl.lower() if (lvl := os.getenv("LOG_LEVEL")) else None),
        }
        return cls(**{k: v for k, v in env.items() if v})

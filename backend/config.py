"""Configuración leída de variables de entorno (o de backend/.env)."""
import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv


class ErrorConfiguracion(RuntimeError):
    pass


@dataclass(frozen=True)
class Config:
    database_url: str = field(repr=False)
    jwt_secret: str = field(repr=False)
    clave_cifrado: str = field(repr=False)
    tareas_token: str = field(repr=False)
    api_url: str = "http://localhost:6543"
    frontend_url: str = "http://localhost:5500/templates"
    cors_origenes: tuple[str, ...] = ()
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_usuario: str = ""
    smtp_password: str = field(default="", repr=False)
    google_client_id: str = ""
    google_client_secret: str = field(default="", repr=False)
    tareas_en_proceso: bool = True

    @property
    def smtp_configurado(self) -> bool:
        return bool(self.smtp_host and self.smtp_usuario and self.smtp_password)

    @property
    def google_oauth_configurado(self) -> bool:
        return bool(self.google_client_id and self.google_client_secret)


def normalizar_url_bd(url: str) -> str:
    """Supabase entrega postgres:// o postgresql://; SQLAlchemy necesita el driver."""
    for prefijo in ("postgresql://", "postgres://"):
        if url.startswith(prefijo):
            return "postgresql+psycopg://" + url[len(prefijo):]
    return url


def cargar_config() -> Config:
    load_dotenv(Path(__file__).with_name(".env"))
    e = os.environ
    faltan = [k for k in ("DATABASE_URL", "JWT_SECRET", "CLAVE_CIFRADO", "TAREAS_TOKEN") if not e.get(k)]
    if faltan:
        raise ErrorConfiguracion(
            f"Faltan variables en backend/.env: {', '.join(faltan)}. Ver backend/README.md"
        )
    if len(e["JWT_SECRET"]) < 32:
        raise ErrorConfiguracion("JWT_SECRET debe tener al menos 32 caracteres")
    return Config(
        database_url=normalizar_url_bd(e["DATABASE_URL"]),
        jwt_secret=e["JWT_SECRET"],
        clave_cifrado=e["CLAVE_CIFRADO"],
        tareas_token=e["TAREAS_TOKEN"],
        api_url=e.get("API_URL", Config.api_url).rstrip("/"),
        frontend_url=e.get("FRONTEND_URL", Config.frontend_url).rstrip("/"),
        cors_origenes=tuple(o.strip().rstrip("/") for o in e.get("CORS_ORIGENES", "").split(",") if o.strip()),
        smtp_host=e.get("SMTP_HOST", ""),
        smtp_port=int(e.get("SMTP_PORT") or 587),
        smtp_usuario=e.get("SMTP_USUARIO", ""),
        # Google muestra la contraseña de aplicación con espacios
        smtp_password=e.get("SMTP_PASSWORD", "").replace(" ", ""),
        google_client_id=e.get("GOOGLE_CLIENT_ID", "").strip(),
        google_client_secret=e.get("GOOGLE_CLIENT_SECRET", "").strip(),
        tareas_en_proceso=e.get("TAREAS_EN_PROCESO", "true").lower() == "true",
    )

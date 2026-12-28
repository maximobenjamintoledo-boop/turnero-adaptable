"""OAuth 2.0 de Google + envío de correos mediante Gmail API por complejo.

Permite que el dueño de cada complejo conecte su propio Gmail con un solo clic
("Conectar mi Gmail" -> "Permitir" en Google), sin activar verificación en
2 pasos ni generar contraseñas de aplicación de 16 letras.

El refresh_token se almacena cifrado (Fernet) en la tabla `credenciales_gmail`.
"""
import base64
import logging
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from urllib.parse import urlencode
from uuid import UUID

import jwt
import requests

from ..config import Config
from ..models import CredencialesGmail
from .errores import ErrorNegocio
from .seguridad import cifrar, descifrar

log = logging.getLogger(__name__)

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"
GOOGLE_REVOKE_URL = "https://oauth2.googleapis.com/revoke"
GMAIL_SEND_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"

# Solo pedimos permiso de envío (no leer la bandeja) y el correo de la cuenta.
SCOPES = "https://www.googleapis.com/auth/gmail.send email"
STATE_TTL = timedelta(minutes=10)


def redirect_uri(cfg: Config) -> str:
    return f"{cfg.api_url}/api/auth/google/callback"


def _firmar_state(cfg: Config, complejo_id: UUID) -> str:
    ahora = datetime.now(timezone.utc)
    return jwt.encode(
        {"cid": str(complejo_id), "uso": "gmail_oauth", "iat": ahora, "exp": ahora + STATE_TTL},
        cfg.jwt_secret, algorithm="HS256",
    )


def _verificar_state(cfg: Config, state: str) -> UUID:
    try:
        datos = jwt.decode(state, cfg.jwt_secret, algorithms=["HS256"],
                           options={"require": ["cid", "uso", "exp"]})
        if datos["uso"] != "gmail_oauth":
            raise ValueError("uso inválido")
        return UUID(datos["cid"])
    except (jwt.InvalidTokenError, ValueError) as e:
        raise ErrorNegocio("state_invalido", "El enlace de conexión venció. Intentá de nuevo.", 400) from e


def url_autorizacion(cfg: Config, complejo_id: UUID) -> str:
    if not cfg.google_oauth_configurado:
        raise ErrorNegocio(
            "oauth_no_configurado",
            "Faltan GOOGLE_CLIENT_ID y GOOGLE_CLIENT_SECRET en backend/.env",
            503,
        )
    params = {
        "client_id": cfg.google_client_id,
        "redirect_uri": redirect_uri(cfg),
        "response_type": "code",
        "scope": SCOPES,
        "access_type": "offline",
        "prompt": "consent",
        "include_granted_scopes": "true",
        "state": _firmar_state(cfg, complejo_id),
    }
    return f"{GOOGLE_AUTH_URL}?{urlencode(params)}"


def procesar_callback(db, cfg: Config, code: str, state: str) -> CredencialesGmail:
    """Intercambia el code de Google por refresh_token y lo guarda cifrado."""
    if not cfg.google_oauth_configurado:
        raise ErrorNegocio("oauth_no_configurado", "Google OAuth no está configurado en el servidor", 503)
    complejo_id = _verificar_state(cfg, state)

    resp = requests.post(
        GOOGLE_TOKEN_URL,
        data={
            "code": code,
            "client_id": cfg.google_client_id,
            "client_secret": cfg.google_client_secret,
            "redirect_uri": redirect_uri(cfg),
            "grant_type": "authorization_code",
        },
        timeout=15,
    )
    if resp.status_code != 200:
        log.warning("Google token exchange falló (%s): %s", resp.status_code, resp.text[:300])
        raise ErrorNegocio("oauth_error", "Google rechazó el código de autorización", 502)
    tokens = resp.json()
    access_token = tokens.get("access_token")
    refresh_token = tokens.get("refresh_token")

    existente = db.get(CredencialesGmail, complejo_id)
    if not refresh_token:
        if existente is None:
            raise ErrorNegocio(
                "sin_refresh_token",
                "Google no entregó permiso permanente. Volvé a intentarlo aceptando el acceso.",
                400,
            )
        refresh_cifrado = existente.refresh_token_cifrado
    else:
        refresh_cifrado = cifrar(cfg.clave_cifrado, refresh_token)

    perfil_resp = requests.get(
        GOOGLE_USERINFO_URL,
        headers={"Authorization": f"Bearer {access_token}"},
        timeout=15,
    )
    if perfil_resp.status_code != 200:
        raise ErrorNegocio("oauth_error", "No se pudo obtener la dirección de Gmail conectada", 502)
    email = (perfil_resp.json().get("email") or "").strip().lower()
    if not email:
        raise ErrorNegocio("oauth_error", "Google no devolvió un correo electrónico válido", 502)

    creds = CredencialesGmail(
        complejo_id=complejo_id,
        email=email,
        refresh_token_cifrado=refresh_cifrado,
    )
    return db.merge(creds)


def desconectar(db, cfg: Config, complejo_id: UUID) -> bool:
    """Revoca el token en Google (best-effort) y elimina las credenciales locales."""
    creds = db.get(CredencialesGmail, complejo_id)
    if creds is None:
        return False
    try:
        token = descifrar(cfg.clave_cifrado, creds.refresh_token_cifrado)
        requests.post(GOOGLE_REVOKE_URL, data={"token": token}, timeout=10)
    except Exception:
        log.warning("No se pudo revocar token de Gmail en Google para %s", complejo_id)
    db.delete(creds)
    return True


def _obtener_access_token(cfg: Config, refresh_token: str) -> str:
    resp = requests.post(
        GOOGLE_TOKEN_URL,
        data={
            "client_id": cfg.google_client_id,
            "client_secret": cfg.google_client_secret,
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        },
        timeout=15,
    )
    if resp.status_code != 200:
        raise RuntimeError(f"No se pudo renovar access_token de Gmail ({resp.status_code})")
    token = resp.json().get("access_token")
    if not token:
        raise RuntimeError("Respuesta de Google sin access_token")
    return token


def enviar_por_gmail_api(cfg: Config, creds: CredencialesGmail, correo: EmailMessage) -> None:
    """Envía un EmailMessage usando la Gmail API en nombre del complejo."""
    refresh_token = descifrar(cfg.clave_cifrado, creds.refresh_token_cifrado)
    access_token = _obtener_access_token(cfg, refresh_token)
    raw = base64.urlsafe_b64encode(correo.as_bytes()).decode("ascii")
    resp = requests.post(
        GMAIL_SEND_URL,
        headers={"Authorization": f"Bearer {access_token}"},
        json={"raw": raw},
        timeout=15,
    )
    if resp.status_code not in (200, 201):
        raise RuntimeError(f"Gmail API rechazó el envío ({resp.status_code}): {resp.text[:200]}")

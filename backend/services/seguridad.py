"""Hash de contraseñas, JWT, tokens de cliente, cifrado y política de Pyramid."""
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from uuid import UUID

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from cryptography.fernet import Fernet
from pyramid.request import RequestLocalCache
from pyramid.security import Allowed, Denied

from ..models import UsuarioAdmin

DURACION_SESION = timedelta(hours=8)
_hasher = PasswordHasher()
# Se verifica contra este hash cuando el usuario no existe, para que el tiempo
# de respuesta no revele qué correos están registrados.
_HASH_SENUELO = _hasher.hash(secrets.token_hex(16))


def hashear_password(password: str) -> str:
    return _hasher.hash(password)


def verificar_password(password: str, hash_: str | None) -> bool:
    try:
        _hasher.verify(hash_ or _HASH_SENUELO, password)
    except (VerificationError, InvalidHashError):
        return False
    return hash_ is not None


def nuevo_token() -> tuple[str, str]:
    """(token para el cliente, hash que se guarda)."""
    token = secrets.token_urlsafe(32)
    return token, hash_token(token)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def token_valido(token: str | None, hash_: str | None) -> bool:
    return bool(token and hash_) and hmac.compare_digest(hash_token(token), hash_)


def cifrar(clave: str, valor: str) -> str:
    return Fernet(clave).encrypt(valor.encode()).decode()


def descifrar(clave: str, valor: str) -> str:
    return Fernet(clave).decrypt(valor.encode()).decode()


def emitir_jwt(secreto: str, usuario: UsuarioAdmin) -> str:
    ahora = datetime.now(timezone.utc)
    return jwt.encode(
        {"sub": str(usuario.id), "cid": str(usuario.complejo_id), "iat": ahora, "exp": ahora + DURACION_SESION},
        secreto, algorithm="HS256",
    )


class PoliticaJWT:
    """La identidad es el UsuarioAdmin; su complejo_id define TODO lo que puede ver.

    Permisos: 'gestionar' (dueño o empleado) y 'dueno' (solo dueño).
    """

    def __init__(self, secreto: str):
        self.secreto = secreto
        self._cache = RequestLocalCache(self._cargar)

    def _cargar(self, request):
        esquema, _, token = request.headers.get("Authorization", "").partition(" ")
        if esquema.lower() != "bearer" or not token:
            return None
        try:
            datos = jwt.decode(token, self.secreto, algorithms=["HS256"],
                               options={"require": ["exp", "sub", "cid"]})
            usuario = request.db.get(UsuarioAdmin, UUID(datos["sub"]))
        except (jwt.InvalidTokenError, ValueError):
            return None
        if usuario is None or not usuario.activo or str(usuario.complejo_id) != datos["cid"]:
            return None
        return usuario

    def identity(self, request):
        return self._cache.get_or_create(request)

    def authenticated_userid(self, request):
        usuario = self.identity(request)
        return usuario and str(usuario.id)

    def permits(self, request, context, permission):
        usuario = self.identity(request)
        if usuario is None:
            return Denied("sin sesión")
        if permission == "gestionar" or (permission == "dueno" and usuario.rol == "dueno"):
            return Allowed("ok")
        return Denied("rol insuficiente")

    def remember(self, request, userid, **kw):
        return []

    def forget(self, request, **kw):
        return []

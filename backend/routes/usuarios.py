"""Login y usuarios del panel."""
from pyramid.httpexceptions import HTTPUnauthorized
from sqlalchemy import select

from ..esquemas import Login, NuevoUsuario
from ..models import Complejo, UsuarioAdmin
from ..services.errores import ErrorNegocio
from ..services.seguridad import emitir_jwt, hashear_password, verificar_password
from . import complejo_admin, leer, privada, publica
from .serializadores import campos


def _usuario(u: UsuarioAdmin) -> dict:
    return campos(u, "id", "email", "nombre", "rol", "activo")


@publica("login", "POST")
def login(request):
    d = leer(request, Login)
    u = request.db.scalar(select(UsuarioAdmin).join(Complejo, Complejo.id == UsuarioAdmin.complejo_id).where(
        Complejo.slug == d.slug, Complejo.activo, UsuarioAdmin.email == d.email, UsuarioAdmin.activo))
    if not verificar_password(d.password.get_secret_value(), u.password_hash if u else None):
        raise HTTPUnauthorized()
    return {"token": emitir_jwt(request.cfg.jwt_secret, u), "usuario": _usuario(u)}


@privada("yo")
def yo(request):
    return _usuario(request.identity) | {"complejo": complejo_admin(request).slug}


@privada("admin_usuarios", permiso="dueno")
def listar(request):
    return [_usuario(u) for u in request.db.scalars(
        select(UsuarioAdmin).where(UsuarioAdmin.complejo_id == request.identity.complejo_id)
        .order_by(UsuarioAdmin.nombre))]


@privada("admin_usuarios", "POST", permiso="dueno")
def crear(request):
    d = leer(request, NuevoUsuario)
    cid = request.identity.complejo_id
    if request.db.scalar(select(UsuarioAdmin.id).where(UsuarioAdmin.complejo_id == cid, UsuarioAdmin.email == d.email)):
        raise ErrorNegocio("duplicado", "Ya hay un usuario con ese correo")
    u = UsuarioAdmin(complejo_id=cid, email=d.email, nombre=d.nombre, rol=d.rol,
                     password_hash=hashear_password(d.password.get_secret_value()))
    request.db.add(u)
    request.db.flush()
    request.response.status = 201
    return _usuario(u)

"""Toda respuesta de error es JSON: {"error": codigo, "mensaje": texto}."""
import logging

from pyramid.httpexceptions import HTTPException
from pyramid.view import exception_view_config, forbidden_view_config, notfound_view_config
from sqlalchemy.exc import DBAPIError

from ..services.errores import ErrorNegocio

log = logging.getLogger(__name__)
SUPERPOSICION, DEADLOCK, DUPLICADO = "23P01", "40P01", "23505"


def _json(request, status: int, codigo: str, mensaje: str) -> dict:
    request.response.status = status
    return {"error": codigo, "mensaje": mensaje}


@exception_view_config(ErrorNegocio, renderer="json")
def negocio(exc, request):
    datos = _json(request, exc.status, exc.codigo, exc.mensaje)
    if campos := getattr(exc, "campos", None):
        datos["campos"] = campos
    return datos


@exception_view_config(DBAPIError, renderer="json")
def base_de_datos(exc, request):
    codigo = getattr(exc.orig, "sqlstate", None)
    if codigo in (SUPERPOSICION, DEADLOCK):
        return _json(request, 409, "horario_ocupado", "Ese horario ya no está disponible")
    if codigo == DUPLICADO:
        return _json(request, 409, "duplicado", "Ya existe un registro igual")
    log.error("Error de base de datos", exc_info=exc)
    return _json(request, 503, "base_no_disponible", "No pudimos completar la operación. Probá de nuevo")


@forbidden_view_config(renderer="json")
def prohibido(request):
    if request.identity is None:
        return _json(request, 401, "sin_sesion", "Iniciá sesión")
    return _json(request, 403, "sin_permiso", "Tu usuario no puede hacer esto")


@notfound_view_config(renderer="json")
def no_existe(request):
    return _json(request, 404, "no_encontrado", "La ruta no existe")


@exception_view_config(HTTPException, renderer="json")
def http(exc, request):
    if exc.status_code == 401:
        return _json(request, 401, "no_autorizado", "Credenciales inválidas")
    return _json(request, exc.status_code, "error_http", exc.title)


@exception_view_config(Exception, renderer="json")
def inesperado(exc, request):
    log.error("Error no controlado en %s %s", request.method, request.path, exc_info=exc)
    return _json(request, 500, "error_interno", "Ocurrió un error inesperado")

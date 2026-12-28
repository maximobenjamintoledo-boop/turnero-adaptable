"""Panel: conexión de Gmail propio del complejo mediante Google OAuth 2.0."""
from urllib.parse import quote

from pyramid.httpexceptions import HTTPFound

from ..models import CredencialesGmail
from ..services import gmail_oauth_service as gmail
from ..services.errores import ErrorNegocio
from . import privada, publica


@privada("admin_gmail_estado", "GET", permiso="dueno")
def estado_gmail(request):
    creds = request.db.get(CredencialesGmail, request.identity.complejo_id)
    return {
        "configurado_sistema": request.cfg.google_oauth_configurado,
        "conectado": creds is not None,
        "email": creds.email if creds else None,
        "redirect_uri": gmail.redirect_uri(request.cfg),
    }


@privada("admin_gmail_conectar", "GET", permiso="dueno")
def conectar_gmail(request):
    return {"url": gmail.url_autorizacion(request.cfg, request.identity.complejo_id)}


@privada("admin_gmail_desconectar", "DELETE", permiso="dueno")
def desconectar_gmail(request):
    return {"ok": True, "desconectado": gmail.desconectar(request.db, request.cfg, request.identity.complejo_id)}


@publica("google_oauth_callback", "GET")
def callback_google(request):
    destino = f"{request.cfg.frontend_url}/admin.html"
    if error := request.params.get("error"):
        return HTTPFound(location=f"{destino}?gmail=error&motivo={quote(error)}")
    code = request.params.get("code", "")
    state = request.params.get("state", "")
    if not code or not state:
        return HTTPFound(location=f"{destino}?gmail=error&motivo=parametros_faltantes")
    try:
        creds = gmail.procesar_callback(request.db, request.cfg, code, state)
    except ErrorNegocio as e:
        return HTTPFound(location=f"{destino}?gmail=error&motivo={quote(e.codigo)}")
    return HTTPFound(location=f"{destino}?gmail=conectado&email={quote(creds.email)}")

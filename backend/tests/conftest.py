"""Necesita un PostgreSQL de PRUEBA en TEST_DATABASE_URL (nunca la base real)."""
import hashlib
import hmac
import os
import uuid
from datetime import date, time, timedelta
from pathlib import Path
from types import SimpleNamespace

import psycopg
import pytest
from cryptography.fernet import Fernet
from sqlalchemy import text
from webtest import TestApp

from backend.app import crear_app
from backend.config import Config, normalizar_url_bd
from backend.models import Cancha, Complejo, CredencialesPago, TarifaDinamica, UsuarioAdmin
from backend.services import email_service, mercadopago_service
from backend.services.seguridad import cifrar, hashear_password

URL = os.environ.get("TEST_DATABASE_URL")
CLAVE = Fernet.generate_key().decode()
PASSWORD = "clave-de-prueba"
HASH = hashear_password(PASSWORD)
SECRETO_MP = "secreto-webhook-de-prueba"
ESQUEMA = Path(__file__).parents[1] / "database/migraciones/001_esquema_inicial.sql"


@pytest.fixture(scope="session")
def wsgi():
    if not URL:
        pytest.skip("Definí TEST_DATABASE_URL")
    if "supabase" in URL:
        pytest.exit("TEST_DATABASE_URL apunta a Supabase: los tests escriben datos")
    with psycopg.connect(URL, autocommit=True) as c:
        if c.execute("select to_regclass('public.reservas')").fetchone()[0] is None:
            c.execute(ESQUEMA.read_text(encoding="utf-8"))
    return crear_app(Config(
        database_url=normalizar_url_bd(URL), jwt_secret="j" * 40, clave_cifrado=CLAVE, tareas_token="tarea",
        api_url="https://api.test", frontend_url="https://web.test", cors_origenes=("https://web.test",),
        smtp_host="smtp.test", smtp_usuario="turnos@gmail.com", smtp_password="x", tareas_en_proceso=False))


@pytest.fixture
def app(wsgi):
    return TestApp(wsgi)


@pytest.fixture
def sesiones(wsgi):
    return wsgi.registry.fabrica_sesiones


@pytest.fixture
def sql(sesiones):
    def ejecutar(consulta, **p):
        with sesiones.begin() as db:
            r = db.execute(text(consulta), p)
            return r.all() if r.returns_rows else None
    return ejecutar


@pytest.fixture(autouse=True)
def correos(monkeypatch):
    enviados = []
    monkeypatch.setattr(email_service, "enviar_smtp", lambda cfg, correo: enviados.append(correo))
    return enviados


class MPFalso:
    def __init__(self):
        self.pagos, self.preferencias = {}, []

    def pago(self, reserva, monto=None, estado="approved", id_=None, moneda="ARS"):
        id_ = id_ or str(uuid.uuid4().int)[:12]
        self.pagos[id_] = {"id": int(id_), "status": estado, "currency_id": moneda,
                           "transaction_amount": reserva["sena_monto"] if monto is None else monto,
                           "external_reference": reserva["id"]}
        return id_


@pytest.fixture(autouse=True)
def mp(monkeypatch):
    falso = MPFalso()

    def pedir(self, metodo, ruta, **kw):
        if metodo == "POST":
            falso.preferencias.append(kw["json"])
            return {"id": "pref-1", "init_point": "https://mp.test/pagar"}
        if ruta.endswith("/search"):
            ref = kw["params"]["external_reference"]
            return {"results": [p for p in falso.pagos.values() if p["external_reference"] == ref]}
        return falso.pagos.get(ruta.rsplit("/", 1)[1])

    monkeypatch.setattr(mercadopago_service.ClienteMP, "_pedir", pedir)
    return falso


def crear_complejo(sesiones, app):
    slug = "c-" + uuid.uuid4().hex[:10]
    with sesiones.begin() as db:
        c = Complejo(slug=slug, nombre="Complejo " + slug)
        db.add(c)
        db.flush()
        cancha = Cancha(complejo_id=c.id, nombre="Cancha 1", tipo="F5", precio_base=28000)
        db.add_all([
            cancha, Cancha(complejo_id=c.id, nombre="Cancha 2", tipo="F7", precio_base=38000),
            UsuarioAdmin(complejo_id=c.id, email="dueno@gmail.com", nombre="Dueño", rol="dueno", password_hash=HASH),
            UsuarioAdmin(complejo_id=c.id, email="empleado@gmail.com", nombre="Empleado", password_hash=HASH),
            CredencialesPago(complejo_id=c.id, mp_access_token_cifrado=cifrar(CLAVE, "TOKEN"),
                             mp_webhook_secret_cifrado=cifrar(CLAVE, SECRETO_MP)),
            TarifaDinamica(complejo_id=c.id, nombre="Noche", tipo_ajuste="porcentaje", valor=20,
                           hora_desde=time(19), hora_hasta=time(0)),
            TarifaDinamica(complejo_id=c.id, nombre="Finde", tipo_ajuste="porcentaje", valor=15, dias_semana=[0, 6]),
        ])
        db.flush()
        ns = SimpleNamespace(id=str(c.id), slug=slug, cancha=str(cancha.id), url=f"/api/c/{slug}")

    def auth(email="dueno@gmail.com"):
        r = app.post_json("/api/auth/login", {"slug": slug, "email": email, "password": PASSWORD})
        return {"Authorization": "Bearer " + r.json["token"]}

    ns.auth = auth
    return ns


@pytest.fixture
def complejo(sesiones, app):
    return crear_complejo(sesiones, app)


@pytest.fixture
def otro(sesiones, app):
    return crear_complejo(sesiones, app)


def proximo(dia_python: int, minimo: int = 3) -> date:
    """Próxima fecha con ese weekday() a al menos `minimo` días."""
    f = date.today() + timedelta(days=minimo)
    return f + timedelta(days=(dia_python - f.weekday()) % 7)


def cuerpo(c, n=1, **k):
    return {"cancha_id": c.cancha, "fecha": proximo(1).isoformat(), "hora_inicio": "18:00", "nombre": f"Cliente {n}",
            "telefono": f"11 5542-{n:04d}", "email": f"cliente{n}@gmail.com", "documento": f"{30000000 + n}",
            "metodo_pago": "pasarela", **k}


def reservar(app, c, n=1, **k):
    r = app.post_json(c.url + "/reservas", cuerpo(c, n, **k)).json
    return r, {"X-Reserva-Token": r["token"]}


def notificar(app, c, pago_id, secreto=SECRETO_MP, **k):
    firma = hmac.new(secreto.encode(), f"id:{pago_id};request-id:req-1;ts:1704908010;".encode(),
                     hashlib.sha256).hexdigest()
    return app.post_json(f"/api/webhooks/mercadopago/{c.id}?data.id={pago_id}&type=payment",
                         {"type": "payment", "data": {"id": pago_id}},
                         headers={"x-signature": f"ts=1704908010,v1={firma}", "x-request-id": "req-1"}, **k)

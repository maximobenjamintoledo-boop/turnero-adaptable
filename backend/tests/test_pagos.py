import smtplib
import threading
import time

from webtest import TestApp

from backend.services import email_service

from .conftest import notificar, reservar


def ver(app, c, r, h):
    return app.get(f"{c.url}/reservas/{r['id']}", headers=h).json


def esperar(condicion, segundos=5):
    limite = time.monotonic() + segundos
    while not condicion() and time.monotonic() < limite:
        time.sleep(0.02)
    assert condicion()


def test_preferencia_cobra_solo_el_50(app, complejo, mp):
    r, h = reservar(app, complejo)
    url = f"{complejo.url}/reservas/{r['id']}/pago"
    assert app.post(url, headers=h).json["init_point"] == "https://mp.test/pagar"
    app.post(url, headers=h)
    [p] = mp.preferencias  # el segundo pedido reutiliza el link
    assert p["items"][0]["unit_price"] == 14000
    assert p["external_reference"] == r["id"]
    assert p["notification_url"].startswith(f"https://api.test/api/webhooks/mercadopago/{complejo.id}")
    assert p["expires"] and p["expiration_date_to"].endswith("-03:00")


def test_webhook_confirma_y_envia_correo(app, complejo, mp, correos, sql):
    r, h = reservar(app, complejo)
    notificar(app, complejo, mp.pago(r))
    v = ver(app, complejo, r, h)
    assert (v["estado"], v["monto_abonado"], v["saldo_restante"], v["expira_en"]) == ("confirmado", 14000, 14000, None)
    esperar(lambda: len(correos) == 1)
    esperar(lambda: sql("select email_estado from reservas where id = :i", i=r["id"])[0][0] == "enviado")
    texto = correos[0].get_body(("plain",)).get_content()
    assert correos[0]["To"] == "cliente1@gmail.com"
    for dato in ("Cancha 1 (F5)", "18:00 a 19:00", "Precio total: $28.000", "$14.000 (50% de seña)",
                 "Saldo a pagar en el complejo: $14.000", r["codigo"]):
        assert dato in texto


def test_webhook_repetido_en_paralelo_es_idempotente(wsgi, app, complejo, mp, sql):
    r, h = reservar(app, complejo)
    pago, estados = mp.pago(r), []
    hilos = [threading.Thread(target=lambda: estados.append(notificar(TestApp(wsgi), complejo, pago, status="*").status_code))
             for _ in range(6)]
    [x.start() for x in hilos]
    [x.join() for x in hilos]
    assert estados == [200] * 6
    assert sql("select count(*), min(estado) from pagos where reserva_id = :i", i=r["id"]) == [(1, "acreditado")]
    assert ver(app, complejo, r, h)["monto_abonado"] == 14000


def test_firma_invalida(app, complejo, mp):
    r, h = reservar(app, complejo)
    notificar(app, complejo, mp.pago(r), secreto="otro-secreto", status=401)
    app.post_json(f"/api/webhooks/mercadopago/{complejo.id}?data.id=1&type=payment", {}, status=401)
    assert ver(app, complejo, r, h)["estado"] == "pendiente_pago"


def test_firma_coincide_con_el_sdk_oficial(app, complejo):
    from backend.services.mercadopago_service import firma_valida
    # Calculada con mercadopago.webhook.validator (SDK 3.7.0)
    v1 = "cfd85fe4c579b5c550ec1b87cdcc3b8cc7b434e146bf38ef94d66b8478a32462"
    assert firma_valida(f"ts=1704908010,v1={v1}", "req-abc", "123456789", "clave")
    assert not firma_valida(f"ts=1704908011,v1={v1}", "req-abc", "123456789", "clave")


def test_monto_distinto_no_confirma(app, complejo, mp):
    for n, k in enumerate(({"monto": 100}, {"moneda": "USD"}), 1):
        r, h = reservar(app, complejo, n, hora_inicio=f"{14 + n}:00")
        notificar(app, complejo, mp.pago(r, **k))
        assert ver(app, complejo, r, h)["estado"] == "pendiente_pago"
    assert len(app.get("/api/admin/pagos?estado=a_reembolsar", headers=complejo.auth()).json) == 2


def test_pago_tardio_confirma_si_sigue_libre(app, complejo, mp, sql):
    r, h = reservar(app, complejo)
    sql("update reservas set estado = 'expirado', expira_en = now() - interval '1 minute' where id = :i", i=r["id"])
    notificar(app, complejo, mp.pago(r))
    assert ver(app, complejo, r, h)["estado"] == "confirmado"


def test_pago_tardio_con_horario_tomado_va_a_reembolso(app, complejo, mp, sql):
    r, h = reservar(app, complejo)
    sql("update reservas set expira_en = now() - interval '1 minute' where id = :i", i=r["id"])
    otra, h2 = reservar(app, complejo, 2)
    notificar(app, complejo, mp.pago(r))
    assert ver(app, complejo, r, h)["estado"] == "expirado"
    notificar(app, complejo, mp.pago(otra))
    assert ver(app, complejo, otra, h2)["estado"] == "confirmado"
    [p] = app.get("/api/admin/pagos?estado=a_reembolsar", headers=complejo.auth()).json
    assert p["reserva_id"] == r["id"]


def test_pago_doble_rechazado_y_devuelto(app, complejo, mp):
    r, h = reservar(app, complejo)
    notificar(app, complejo, mp.pago(r, estado="rejected"))
    assert ver(app, complejo, r, h)["estado"] == "pendiente_pago"
    bueno = mp.pago(r)
    notificar(app, complejo, bueno)
    notificar(app, complejo, mp.pago(r))
    estados = sorted(p["estado"] for p in app.get("/api/admin/pagos", headers=complejo.auth()).json)
    assert estados == ["a_reembolsar", "acreditado", "rechazado"]
    mp.pago(r, id_=bueno, estado="refunded")
    notificar(app, complejo, bueno)
    assert ver(app, complejo, r, h)["monto_abonado"] == 0


def test_verificar_sin_webhook(app, complejo, mp):
    r, h = reservar(app, complejo)
    url = f"{complejo.url}/reservas/{r['id']}/pago"
    app.post(url, headers=h)
    assert app.post(url + "/verificar", headers=h).json["estado"] == "pendiente_pago"
    mp.pago(r)
    assert app.post(url + "/verificar", headers=h).json["estado"] == "confirmado"


def test_pago_de_otro_complejo_no_confirma(app, complejo, otro, mp):
    r, h = reservar(app, complejo)
    notificar(app, otro, mp.pago(r))
    assert ver(app, complejo, r, h)["estado"] == "pendiente_pago"


def test_simulador_del_panel_responde_200(app, complejo):
    notificar(app, complejo, "123456", status=200)


def test_correo_fallido_se_reintenta(app, complejo, mp, sql, sesiones, wsgi, monkeypatch):
    def falla(*_):
        raise smtplib.SMTPServerDisconnected("caído")
    monkeypatch.setattr(email_service, "enviar_smtp", falla)
    r, h = reservar(app, complejo)
    notificar(app, complejo, mp.pago(r))

    def fila():
        return tuple(sql("select email_estado, email_intentos from reservas where id = :i", i=r["id"])[0])
    esperar(lambda: fila() == ("pendiente", 1))
    monkeypatch.setattr(email_service, "enviar_smtp", lambda *_: None)
    sql("update reservas set email_proximo_intento = now() where id = :i", i=r["id"])
    email_service.enviar_pendientes(sesiones, wsgi.registry.cfg)
    assert fila()[0] == "enviado"

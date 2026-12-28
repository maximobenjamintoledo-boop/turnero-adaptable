import threading
from datetime import date, timedelta

import psycopg
import pytest
from webtest import TestApp

from .conftest import URL, cuerpo, proximo, reservar


def estado_en_grilla(app, c, fecha, hora="18:00"):
    grilla = app.get(f"{c.url}/disponibilidad?fecha={fecha}").json
    cancha = next(x for x in grilla["canchas"] if x["id"] == c.cancha)
    return next(t for t in cancha["turnos"] if t["hora_inicio"] == hora)


def test_reserva_queda_pendiente_20_minutos_con_sena_del_50(app, complejo, sql):
    r, h = reservar(app, complejo)
    assert (r["estado"], r["precio_total"], r["sena_monto"]) == ("pendiente_pago", 28000, 14000)
    [(minutos,)] = sql("select extract(epoch from expira_en - creado_en) / 60 from reservas where id = :i", i=r["id"])
    assert minutos == 20
    assert estado_en_grilla(app, complejo, r["fecha"])["estado"] == "en_espera"


def test_diez_clientes_a_la_vez_solo_uno_reserva(wsgi, complejo):
    barrera, estados = threading.Barrier(10), []

    def intentar(n):
        barrera.wait()
        estados.append(TestApp(wsgi).post_json(complejo.url + "/reservas", cuerpo(complejo, n), status="*").status_code)

    hilos = [threading.Thread(target=intentar, args=(n,)) for n in range(10)]
    [h.start() for h in hilos]
    [h.join() for h in hilos]
    assert sorted(estados) == [201] + [409] * 9


def test_la_base_rechaza_superposicion_aunque_falle_el_codigo(app, complejo):
    r, _ = reservar(app, complejo)
    with psycopg.connect(URL) as c, pytest.raises(psycopg.errors.ExclusionViolation):
        c.execute("""insert into reservas (complejo_id, cancha_id, origen, cliente_nombre, fecha, hora_inicio, hora_fin,
                     precio_total, sena_monto, metodo_pago, estado)
                     values (%s, %s, 'manual', 'x', %s, '18:30', '19:30', 0, 0, 'efectivo', 'confirmado')""",
                  (complejo.id, complejo.cancha, r["fecha"]))


def test_vencida_se_libera_y_otro_puede_reservar(app, complejo, sql):
    r, h = reservar(app, complejo)
    sql("update reservas set expira_en = now() - interval '1 second' where id = :i", i=r["id"])
    assert estado_en_grilla(app, complejo, r["fecha"])["estado"] == "disponible"
    reservar(app, complejo, 2)  # sin esperar a la limpieza
    assert app.get(f"{complejo.url}/reservas/{r['id']}", headers=h).json["estado"] == "expirado"


def test_endpoint_de_limpieza(app, complejo, sql):
    r, h = reservar(app, complejo)
    sql("update reservas set expira_en = now() - interval '1 second' where id = :i", i=r["id"])
    app.post("/api/tareas/limpieza", status=401)
    assert app.post("/api/tareas/limpieza", headers={"X-Tarea-Token": "tarea"}).json["expiradas"] >= 1
    assert app.get(f"{complejo.url}/reservas/{r['id']}", headers=h).json["estado"] == "expirado"
    assert "se liberó" in app.get(f"{complejo.url}/reservas/{r['id']}/mensajes", headers=h).json[-1]["texto"]


def test_una_persona_no_puede_acaparar(app, complejo):
    reservar(app, complejo, 1, hora_inicio="15:00")
    reservar(app, complejo, 1, hora_inicio="16:00")
    app.post_json(complejo.url + "/reservas", cuerpo(complejo, 1, hora_inicio="17:00"), status=429)


@pytest.mark.parametrize("cambio", [
    {"fecha": (date.today() - timedelta(days=1)).isoformat()}, {"fecha": (date.today() + timedelta(days=40)).isoformat()},
    {"hora_inicio": "18:30"}, {"hora_inicio": "23:00"}, {"email": "no-es-correo"}, {"documento": "1"},
    {"nombre": "Juan\r\nBcc: x@y.com"}, {"metodo_pago": "cripto"}])
def test_datos_invalidos(app, complejo, cambio):
    app.post_json(complejo.url + "/reservas", cuerpo(complejo, **cambio), status=422)


def test_precios_suman_recargos(app, complejo):
    sabado, martes = proximo(5), proximo(1)
    assert estado_en_grilla(app, complejo, martes, "18:00")["precio_total"] == 28000
    assert estado_en_grilla(app, complejo, martes, "19:00")["precio_total"] == 33600
    assert estado_en_grilla(app, complejo, sabado, "18:00")["precio_total"] == 32200
    assert estado_en_grilla(app, complejo, sabado, "20:00")["precio_total"] == 37800  # 28000 * 1,35


def test_turno_que_termina_a_medianoche(app, complejo):
    app.patch_json("/api/admin/complejo", {"hora_cierre": "00:00"}, headers=complejo.auth())
    r, _ = reservar(app, complejo, hora_inicio="23:00")
    assert r["hora_fin"] == "00:00"
    assert estado_en_grilla(app, complejo, r["fecha"], "23:00")["estado"] == "en_espera"
    app.post_json(complejo.url + "/reservas", cuerpo(complejo, 2, hora_inicio="23:00"), status=409)


def test_efectivo_chat_y_aprobacion(app, complejo, correos):
    r, h = reservar(app, complejo, metodo_pago="efectivo")
    url, dueno = f"{complejo.url}/reservas/{r['id']}", complejo.auth()
    app.post_json(url + "/mensajes", {"texto": "¿Pago al llegar?"}, headers=h, status=201)
    app.post_json(url + "/mensajes", {"texto": "¿O lo pasamos a las 20?", "tipo": "reprogramacion"}, headers=h)
    [chat] = app.get("/api/admin/chats", headers=dueno).json
    assert (chat["sin_leer"], chat["ultimo_mensaje"]["texto"]) == (2, "¿O lo pasamos a las 20?")
    assert chat["pedido"] == "reprogramacion"
    admin = f"/api/admin/reservas/{r['id']}"
    app.post_json(admin + "/mensajes", {"texto": "Dale"}, headers=dueno, status=201)
    app.get(admin + "/mensajes", headers=dueno)
    assert app.get("/api/admin/chats", headers=dueno).json[0]["sin_leer"] == 0
    a = app.post_json(admin + "/aprobar", {"condicion": "paga_al_llegar"}, headers=dueno).json
    assert (a["estado"], a["monto_abonado"], a["saldo_restante"]) == ("confirmado", 0, 28000)
    assert app.get(url + "/mensajes", headers=h).json[-1]["remitente"] == "sistema"


def test_aprobar_vencida_solo_si_sigue_libre(app, complejo, sql):
    r, _ = reservar(app, complejo, metodo_pago="efectivo")
    sql("update reservas set expira_en = now() - interval '1 second' where id = :i", i=r["id"])
    reservar(app, complejo, 2)
    app.post_json(f"/api/admin/reservas/{r['id']}/aprobar", {"condicion": "sena_recibida"},
                  headers=complejo.auth(), status=409)


def test_reprogramar(app, complejo):
    dueno = complejo.auth()
    r, _ = reservar(app, complejo, metodo_pago="efectivo")
    reservar(app, complejo, 2, hora_inicio="20:00")
    url = f"/api/admin/reservas/{r['id']}"
    app.post_json(url + "/aprobar", {"condicion": "sena_recibida"}, headers=dueno)
    app.post_json(url + "/reprogramar", {"fecha": r["fecha"], "hora_inicio": "20:00"}, headers=dueno, status=409)
    n = app.post_json(url + "/reprogramar", {"fecha": r["fecha"], "hora_inicio": "21:00"}, headers=dueno).json
    assert (n["hora_inicio"], n["precio_total"], n["monto_abonado"], n["saldo_restante"]) == ("21:00", 33600, 14000, 19600)
    assert estado_en_grilla(app, complejo, r["fecha"], "18:00")["estado"] == "disponible"


def test_dia_bloqueado_y_bloqueo_de_horario(app, complejo):
    dueno = complejo.auth()
    r, _ = reservar(app, complejo)
    d = app.post_json("/api/admin/dias-bloqueados", {"fecha": r["fecha"], "motivo": "Obra"}, headers=dueno).json
    assert [x["id"] for x in d["reservas_afectadas"]] == [r["id"]]
    app.post_json(complejo.url + "/reservas", cuerpo(complejo, 2, hora_inicio="20:00"), status=409)
    app.delete(f"/api/admin/dias-bloqueados/{d['id']}", headers=dueno)
    app.post_json("/api/admin/reservas", {"cancha_id": complejo.cancha, "fecha": r["fecha"], "hora_inicio": "20:00",
                                          "bloqueo": True, "nombre": "Arreglo de red"}, headers=dueno, status=201)
    assert estado_en_grilla(app, complejo, r["fecha"], "20:00")["estado"] == "bloqueado"

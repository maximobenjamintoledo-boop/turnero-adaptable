from datetime import date, timedelta

import pytest

from backend.routes import RUTAS

from .conftest import cuerpo, proximo, reservar


def fijo(c, **k):
    return {"cancha_id": c.cancha, "dia_semana": 3, "hora_inicio": "19:00", "equipo": "Los Miércoles",
            "nombre": "Diego", "telefono": "11 6610-3391", **k}


def test_todo_el_panel_exige_sesion(app):
    for nombre, ruta in RUTAS.items():
        if nombre.startswith("admin_") or nombre == "yo":
            ruta = ruta.replace("{id}", "0b0e7a36-6d0c-4c39-9d5e-3c4c5a0c6a11")
            codigos = {app.request(ruta, method=m, status="*").status_code for m in ("GET", "POST", "PUT", "PATCH", "DELETE")}
            assert codigos <= {401, 404} and 401 in codigos, nombre


def test_login(app, complejo, otro):
    app.post_json("/api/auth/login", {"slug": complejo.slug, "email": "dueno@gmail.com", "password": "mala"}, status=401)
    app.post_json("/api/auth/login", {"slug": complejo.slug, "email": "nadie@gmail.com", "password": "mala"}, status=401)
    assert app.get("/api/auth/yo", headers=complejo.auth()).json["complejo"] == complejo.slug


def test_empleado_no_toca_credenciales_ni_marca(app, complejo):
    h = complejo.auth("empleado@gmail.com")
    app.get("/api/admin/canchas", headers=h)
    app.patch_json("/api/admin/complejo", {"nombre": "X"}, headers=h, status=403)
    app.put_json("/api/admin/complejo/credenciales-pago", {}, headers=h, status=403)
    app.get("/api/admin/usuarios", headers=h, status=403)


def test_usuario_desactivado_pierde_acceso(app, complejo, sql):
    h = complejo.auth()
    sql("update usuarios_admin set activo = false where complejo_id = :c", c=complejo.id)
    app.get("/api/auth/yo", headers=h, status=401)


def test_aislamiento_entre_complejos(app, complejo, otro):
    r, h = reservar(app, complejo, metodo_pago="efectivo")
    intruso = otro.auth()
    url = f"/api/admin/reservas/{r['id']}"
    assert app.get("/api/admin/reservas?hasta=" + (date.today() + timedelta(days=30)).isoformat(), headers=intruso).json == []
    app.post_json(url + "/aprobar", {"condicion": "sena_recibida"}, headers=intruso, status=404)
    app.post_json(url + "/cancelar", {}, headers=intruso, status=404)
    app.get(url + "/mensajes", headers=intruso, status=404)
    app.patch_json(f"/api/admin/canchas/{complejo.cancha}", {"precio_base": 1}, headers=intruso, status=404)
    app.post_json("/api/admin/turnos-fijos", fijo(complejo), headers=intruso, status=404)
    app.post_json("/api/admin/tarifas", {"nombre": "x", "cancha_id": complejo.cancha, "tipo_ajuste": "monto", "valor": 1},
                  headers=intruso, status=404)
    app.post_json(otro.url + "/reservas", cuerpo(otro, cancha_id=complejo.cancha), status=404)
    app.get(f"{otro.url}/reservas/{r['id']}", headers=h, status=404)


def test_cliente_necesita_su_token(app, complejo):
    r, _ = reservar(app, complejo)
    _, ajeno = reservar(app, complejo, 2, hora_inicio="20:00")
    app.get(f"{complejo.url}/reservas/{r['id']}", status=404)
    app.get(f"{complejo.url}/reservas/{r['id']}/mensajes", headers=ajeno, status=404)


def test_configuracion_y_secretos(app, complejo, sql):
    h = complejo.auth()
    c = app.patch_json("/api/admin/complejo", {"color_primario": "#06b6d4", "tema": "dark",
                                               "logo_url": "https://x.com/logo.png"}, headers=h).json
    assert c["marca"] == {"logo_url": "https://x.com/logo.png", "color_primario": "#06b6d4",
                          "color_secundario": "#0f2922", "tema": "dark"}
    for malo in ({"color_primario": "red;}"}, {"logo_url": "javascript:alert(1)"}, {"hora_cierre": "10:00"},
                 {"nombre": None}, {"slug": "otro"}):
        app.patch_json("/api/admin/complejo", malo, headers=h, status=422)
    app.put_json("/api/admin/complejo/credenciales-pago",
                 {"access_token": "APP_USR-secreto-1234567890", "webhook_secret": "w" * 32}, headers=h)
    [(guardado,)] = sql("select mp_access_token_cifrado from credenciales_pago where complejo_id = :c", c=complejo.id)
    assert "secreto" not in guardado
    assert "APP_USR" not in app.get("/api/admin/complejo", headers=h).text + app.get(complejo.url).text


def test_turno_fijo_ocupa_semanas_y_no_se_duplica(app, complejo):
    h = complejo.auth()
    ocupada = proximo(2)
    reservar(app, complejo, fecha=ocupada.isoformat(), hora_inicio="19:00")
    f = app.post_json("/api/admin/turnos-fijos", fijo(complejo), headers=h, status=201).json
    assert f["fechas_en_conflicto"] == [ocupada.isoformat()]
    app.post_json("/api/admin/turnos-fijos", fijo(complejo), headers=h, status=409)
    siguiente = (ocupada + timedelta(days=7)).isoformat()
    app.post_json(complejo.url + "/reservas", cuerpo(complejo, 2, fecha=siguiente, hora_inicio="19:00"), status=409)


def test_aviso_de_48_horas(app, complejo, sql):
    h = complejo.auth()
    f = app.post_json("/api/admin/turnos-fijos", fijo(complejo), headers=h, status=201).json
    token, url = {"X-Reserva-Token": f["token"]}, f"{complejo.url}/turnos-fijos/{f['id']}/ausencias"
    lejos, cerca = proximo(2, 10).isoformat(), proximo(2, 3).isoformat()
    app.post_json(url, {"fecha": lejos}, status=404)
    assert app.post_json(url, {"fecha": lejos}, headers=token).json["fuera_de_termino"] is False
    # Se sube el plazo para que la próxima fecha quede fuera de término
    app.patch_json("/api/admin/complejo", {"horas_aviso_fijos": 336}, headers=h)
    assert app.post_json(url, {"fecha": cerca}, headers=token).json["fuera_de_termino"] is True
    # La limpieza no revive las fechas canceladas, y el horario queda libre
    app.post("/api/tareas/limpieza", headers={"X-Tarea-Token": "tarea"})
    assert sql("select count(*) from reservas where turno_fijo_id = :f and estado = 'cancelado'", f=f["id"]) == [(2,)]
    reservar(app, complejo, 5, fecha=lejos, hora_inicio="19:00")


def test_baja_de_turno_fijo_libera_todo(app, complejo, sql):
    h = complejo.auth()
    f = app.post_json("/api/admin/turnos-fijos", fijo(complejo), headers=h, status=201).json
    assert app.delete(f"/api/admin/turnos-fijos/{f['id']}", headers=h).json["canceladas"] >= 7
    assert sql("select count(*) from reservas where turno_fijo_id = :f and estado = 'confirmado'", f=f["id"]) == [(0,)]


def test_cancelar_con_reembolso(app, complejo, mp):
    from .conftest import notificar
    r, _ = reservar(app, complejo)
    notificar(app, complejo, mp.pago(r))
    h = complejo.auth()
    app.post_json(f"/api/admin/reservas/{r['id']}/cancelar", {"reembolsar": True}, headers=h)
    [p] = app.get("/api/admin/pagos?estado=a_reembolsar", headers=h).json
    assert p["reserva_id"] == r["id"]


@pytest.mark.parametrize("origen,permitido", [("https://web.test", True), ("https://malo.test", False)])
def test_cors(app, origen, permitido):
    r = app.options("/api/admin/canchas", headers={"Origin": origen, "Access-Control-Request-Method": "GET"})
    assert (r.headers.get("Access-Control-Allow-Origin") == origen) is permitido


def test_rls_activo_en_todas_las_tablas(sql, wsgi):
    assert sql("select relname from pg_class c join pg_namespace n on n.oid = relnamespace "
               "where nspname = 'public' and relkind = 'r' and not relrowsecurity") == []

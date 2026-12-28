"""Forma JSON de cada recurso. Lista blanca: nada sale si no está acá."""
from ..models import Cancha, Complejo, MensajeChat, Pago, Reserva, TarifaDinamica, TurnoFijo


def campos(obj, *nombres: str) -> dict:
    return {n: getattr(obj, n) for n in nombres}


def complejo(c: Complejo) -> dict:
    return campos(c, "slug", "nombre", "descripcion", "direccion", "telefono", "servicios", "hora_apertura",
                  "hora_cierre", "duracion_turno_min", "dias_anticipacion_max", "acepta_efectivo",
                  "horas_aviso_fijos", "zona_horaria") | {
        "marca": campos(c, "logo_url", "color_primario", "color_secundario", "tema")}


def cancha(c: Cancha) -> dict:
    return campos(c, "id", "nombre", "tipo", "superficie", "techada", "precio_base", "activa")


def tarifa(t: TarifaDinamica) -> dict:
    return campos(t, "id", "nombre", "cancha_id", "tipo_cancha", "dias_semana", "fecha", "hora_desde",
                  "hora_hasta", "tipo_ajuste", "valor", "prioridad")


def reserva_cliente(r: Reserva) -> dict:
    return campos(r, "id", "codigo", "cancha_id", "fecha", "hora_inicio", "hora_fin", "precio_total", "sena_monto",
                  "monto_abonado", "saldo_restante", "metodo_pago", "estado", "expira_en")


def reserva_admin(r: Reserva) -> dict:
    return reserva_cliente(r) | campos(
        r, "origen", "turno_fijo_id", "cliente_nombre", "cliente_telefono", "cliente_email", "cliente_documento",
        "cancelacion_fuera_de_termino", "email_estado", "creado_en")


def mensaje(m: MensajeChat) -> dict:
    return campos(m, "id", "remitente", "tipo", "texto", "leido", "creado_en")


def pago(p: Pago) -> dict:
    return campos(p, "id", "reserva_id", "mp_payment_id", "monto", "estado", "estado_mp", "detalle", "creado_en")


def turno_fijo(f: TurnoFijo) -> dict:
    return campos(f, "id", "cancha_id", "equipo", "cliente_nombre", "cliente_telefono", "cliente_email",
                  "dia_semana", "hora_inicio", "hora_fin", "precio_por_turno", "fecha_desde", "activo")

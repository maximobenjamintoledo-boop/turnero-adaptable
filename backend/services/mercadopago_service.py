"""Mercado Pago Checkout Pro: preferencia por el 50%, firma y pagos.

Cada complejo cobra en SU cuenta: usa su propio access token y su propia clave
secreta de webhook.
"""
import hashlib
import hmac
import logging
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode
from uuid import UUID
from zoneinfo import ZoneInfo

import requests
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import Config
from ..models import Cancha, Complejo, CredencialesPago, Pago, Reserva
from .errores import ErrorNegocio
from .reserva_service import (ahora_utc, bloquear_reserva, expirar_vencidas, horario_libre, marcar_confirmada,
                              mensaje_sistema, periodo)
from .seguridad import descifrar

log = logging.getLogger(__name__)
API = "https://api.mercadopago.com"
TIMEOUT = 10  # Mercado Pago espera la respuesta del webhook hasta 22 s


class ClienteMP:
    def __init__(self, access_token: str):
        self._headers = {"Authorization": f"Bearer {access_token}"}

    def _pedir(self, metodo: str, ruta: str, **kw) -> dict | None:
        try:
            r = requests.request(metodo, API + ruta, headers=self._headers, timeout=TIMEOUT, **kw)
        except requests.RequestException as e:
            log.warning("Mercado Pago no responde: %s", type(e).__name__)
            raise ErrorNegocio("pasarela_no_disponible", "Mercado Pago no responde. Probá de nuevo", 502) from e
        if r.status_code == 404:
            return None
        if not r.ok:
            log.error("Mercado Pago %s %s -> %s %s", metodo, ruta, r.status_code, r.text[:500])
            raise ErrorNegocio("pasarela_error", "Mercado Pago rechazó la operación", 502)
        return r.json()

    def crear_preferencia(self, datos: dict) -> dict:
        preferencia = self._pedir("POST", "/checkout/preferences", json=datos)
        if preferencia is None:
            raise ErrorNegocio("pasarela_error", "Mercado Pago rechazó la operación", 502)
        return preferencia

    def obtener_pago(self, pago_id: str) -> dict | None:
        return self._pedir("GET", f"/v1/payments/{pago_id}")

    def buscar_pagos(self, referencia: str) -> list[dict]:
        datos = self._pedir("GET", "/v1/payments/search", params={"external_reference": referencia})
        return (datos or {}).get("results", [])


def credenciales(db: Session, cfg: Config, complejo_id: UUID) -> tuple[ClienteMP, str]:
    fila = db.get(CredencialesPago, complejo_id)
    if fila is None:
        raise ErrorNegocio("sin_mercado_pago", "El complejo no configuró Mercado Pago")
    return (ClienteMP(descifrar(cfg.clave_cifrado, fila.mp_access_token_cifrado)),
            descifrar(cfg.clave_cifrado, fila.mp_webhook_secret_cifrado))


def firma_valida(x_signature: str | None, x_request_id: str | None, data_id: str | None, secreto: str) -> bool:
    """HMAC-SHA256 de "id:<data.id>;request-id:<x-request-id>;ts:<ts>;"

    Mismo algoritmo que WebhookSignatureValidator del SDK oficial.
    """
    partes = dict(p.strip().split("=", 1) for p in (x_signature or "").split(",") if "=" in p)
    ts, recibida = partes.get("ts", ""), partes.get("v1", "")
    if not ts.isdigit() or not recibida:
        return False
    manifiesto = (f"id:{data_id};" if data_id else "") + (
        f"request-id:{x_request_id};" if x_request_id else "") + f"ts:{ts};"
    esperada = hmac.new(secreto.encode(), manifiesto.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(esperada.encode(), recibida.encode())


def crear_preferencia(db: Session, cfg: Config, complejo: Complejo, reserva_id: UUID) -> Reserva:
    """Crea (o devuelve) el link de pago por el 50% del total."""
    reserva = bloquear_reserva(db, complejo.id, reserva_id)
    if reserva.metodo_pago != "pasarela":
        raise ErrorNegocio("metodo_invalido", "Esta reserva se paga en efectivo")
    if reserva.estado != "pendiente_pago" or reserva.expira_en <= ahora_utc():
        raise ErrorNegocio("reserva_vencida", "La reserva ya no está esperando pago")
    if reserva.mp_init_point:
        return reserva

    cliente, _ = credenciales(db, cfg, complejo.id)
    cancha = db.get(Cancha, reserva.cancha_id)
    vence = reserva.expira_en.astimezone(ZoneInfo(complejo.zona_horaria))
    datos = {
        "items": [{
            "id": str(reserva.id),
            "title": f"Seña 50% · {complejo.nombre} · {cancha.nombre} · "
                     f"{reserva.fecha:%d/%m/%Y} {reserva.hora_inicio:%H:%M} hs",
            "quantity": 1,
            "currency_id": "ARS",
            "unit_price": float(reserva.sena_monto),
        }],
        "external_reference": str(reserva.id),
        # El link muere junto con el bloqueo de 20 minutos
        "expires": True,
        "expiration_date_to": vence.isoformat(timespec="milliseconds"),
        # Aprobado o rechazado en el momento, sin "en proceso"
        "binary_mode": True,
        # Rapipago/Pago Fácil/cajero se acreditan mucho después de los 20 minutos
        "payment_methods": {"excluded_payment_types": [{"id": "ticket"}, {"id": "atm"}]},
    }
    # Mercado Pago descarta URLs que no sean https
    if cfg.api_url.startswith("https://"):
        datos["notification_url"] = f"{cfg.api_url}/api/webhooks/mercadopago/{complejo.id}?source_news=webhooks"
    if cfg.frontend_url.startswith("https://"):
        def vuelta(resultado: str) -> str:
            return f"{cfg.frontend_url}/complejo.html?" + urlencode(
                {"slug": complejo.slug, "reserva": reserva.id, "pago": resultado})
        datos["back_urls"] = {"success": vuelta("aprobado"), "pending": vuelta("pendiente"),
                              "failure": vuelta("rechazado")}
        datos["auto_return"] = "approved"

    preferencia = cliente.crear_preferencia(datos)
    reserva.mp_preferencia_id = preferencia["id"]
    reserva.mp_init_point = preferencia["init_point"]
    return reserva


def procesar_pago(db: Session, complejo: Complejo, datos: dict) -> Reserva | None:
    """Aplica a la reserva un pago leído de la API de Mercado Pago. Idempotente.

    `datos` siempre viene de la API con el token del complejo, nunca del cuerpo
    del webhook. Un pago aprobado que no puede confirmar la reserva (importe
    distinto, horario ya tomado, reserva cancelada o ya pagada) queda como
    'a_reembolsar' para que lo resuelva el dueño.
    """
    try:
        referencia = UUID(str(datos.get("external_reference")))
        monto = Decimal(str(datos["transaction_amount"]))
    except (ValueError, KeyError, InvalidOperation):
        return None
    if db.scalar(select(Reserva.id).where(Reserva.id == referencia, Reserva.complejo_id == complejo.id)) is None:
        log.warning("Pago %s sin reserva en el complejo %s", datos.get("id"), complejo.slug)
        return None
    reserva = bloquear_reserva(db, complejo.id, referencia)
    pago_id, estado_mp = str(datos["id"]), str(datos.get("status"))
    pago = db.scalar(select(Pago).where(Pago.complejo_id == complejo.id, Pago.mp_payment_id == pago_id))
    if pago is None:
        pago = Pago(complejo_id=complejo.id, reserva_id=reserva.id, mp_payment_id=pago_id, monto=monto,
                    estado="pendiente", estado_mp=estado_mp)
        db.add(pago)
    pago.estado_mp = estado_mp

    if estado_mp == "approved":
        if pago.estado in ("acreditado", "a_reembolsar", "reembolsado"):
            return reserva  # notificación repetida
        problema = None
        if monto != reserva.sena_monto or datos.get("currency_id") != "ARS":
            problema = f"El importe pagado ({monto}) no coincide con la seña ({reserva.sena_monto})"
        elif reserva.estado == "expirado":
            expirar_vencidas(db, reserva.cancha_id)
            if not horario_libre(db, reserva.cancha_id,
                                 periodo(reserva.fecha, reserva.hora_inicio, reserva.hora_fin), reserva.id):
                problema = "El pago llegó fuera de término y el horario ya lo tomó otra persona"
        elif reserva.estado != "pendiente_pago":
            problema = f"Se recibió un pago con la reserva en estado {reserva.estado}"
        if problema:
            pago.estado, pago.detalle = "a_reembolsar", problema
            mensaje_sistema(db, reserva, f"{problema}. El complejo tiene que gestionar el reembolso.")
            log.warning("Pago %s a reembolsar: %s", pago_id, problema)
        else:
            pago.estado = "acreditado"
            marcar_confirmada(reserva, monto)
            mensaje_sistema(db, reserva, f"Seña del 50% (${monto:.2f}) acreditada por Mercado Pago. ¡Turno confirmado!")
    elif estado_mp in ("refunded", "charged_back"):
        if pago.estado == "acreditado":
            reserva.monto_abonado = max(reserva.monto_abonado - pago.monto, Decimal(0))
        if pago.estado != "reembolsado":
            mensaje_sistema(db, reserva, f"Mercado Pago devolvió el pago de ${pago.monto:.2f}.")
        pago.estado = "reembolsado"
    elif estado_mp in ("rejected", "cancelled"):
        pago.estado = "rechazado"
    return reserva

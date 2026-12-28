"""Correo de confirmación por SMTP, con reintentos.

La reserva confirmada queda con email_estado='pendiente' en la MISMA transacción
que la confirma. Se intenta enviar apenas termina el commit y, si falla, lo
reintenta la tarea periódica con espera creciente: nunca se pierde un correo ni
se avisa de una confirmación que no llegó a guardarse.
"""
import logging
import smtplib
import ssl
from datetime import timedelta
from email.message import EmailMessage
from email.utils import formataddr
from html import escape
from uuid import UUID

import requests
from sqlalchemy import func, select

from ..config import Config
from ..models import Cancha, Complejo, CredencialesGmail, Reserva
from . import gmail_oauth_service
from .reserva_service import ahora_utc

log = logging.getLogger(__name__)
MAX_INTENTOS = 8
DIAS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")


def pesos(monto) -> str:
    entero, decimales = f"{monto:,.2f}".split(".")
    return "$" + entero.replace(",", ".") + ("" if decimales == "00" else "," + decimales)


def armar_correo(cfg: Config, complejo: Complejo, cancha: Cancha, r: Reserva,
                 remitente_email: str | None = None) -> EmailMessage:
    abonado = pesos(r.monto_abonado) + (" (50% de seña)" if r.monto_abonado == r.sena_monto > 0 else "")
    filas = [
        ("Reserva", r.codigo),
        ("Complejo", complejo.nombre),
        ("Dirección", complejo.direccion),
        ("Teléfono", complejo.telefono),
        ("Cancha", f"{cancha.nombre} ({cancha.tipo})"),
        ("Fecha", f"{DIAS[r.fecha.weekday()]} {r.fecha:%d/%m/%Y}"),
        ("Horario", f"{r.hora_inicio:%H:%M} a {r.hora_fin:%H:%M} hs"),
        ("A nombre de", r.cliente_nombre),
        ("Precio total", pesos(r.precio_total)),
        ("Abonado", abonado),
        ("Saldo a pagar en el complejo", pesos(r.saldo_restante)),
    ]
    filas = [(k, v) for k, v in filas if v]
    correo = EmailMessage()
    correo["Subject"] = f"Turno confirmado: {complejo.nombre}, {r.fecha:%d/%m} {r.hora_inicio:%H:%M} hs"
    correo["From"] = formataddr((complejo.nombre, remitente_email or cfg.smtp_usuario))
    correo["To"] = r.cliente_email
    if complejo.email_contacto:
        correo["Reply-To"] = complejo.email_contacto
    correo.set_content("¡Tu turno está confirmado!\n\n" + "\n".join(f"{k}: {v}" for k, v in filas))
    celdas = "".join(
        f'<tr><td style="padding:8px 16px 8px 0;color:#64748b">{escape(k)}</td>'
        f'<td style="padding:8px 0;font-weight:600">{escape(v)}</td></tr>' for k, v in filas)
    correo.add_alternative(
        '<div style="font-family:Arial,sans-serif;max-width:520px;margin:auto;color:#0f172a">'
        f'<h1 style="font-size:20px;border-bottom:4px solid {escape(complejo.color_primario)};'
        f'padding-bottom:12px">¡Tu turno está confirmado!</h1>'
        f'<table style="font-size:15px;border-collapse:collapse">{celdas}</table></div>', subtype="html")
    return correo


def enviar_smtp(cfg: Config, correo: EmailMessage) -> None:
    contexto = ssl.create_default_context()
    if cfg.smtp_port == 465:
        servidor = smtplib.SMTP_SSL(cfg.smtp_host, cfg.smtp_port, timeout=15, context=contexto)
    else:
        servidor = smtplib.SMTP(cfg.smtp_host, cfg.smtp_port, timeout=15)
    with servidor:
        if cfg.smtp_port != 465:
            servidor.starttls(context=contexto)
        servidor.login(cfg.smtp_usuario, cfg.smtp_password)
        servidor.send_message(correo)


def enviar_pendientes(fabrica_sesiones, cfg: Config, reserva_id: UUID | None = None, limite: int = 20) -> int:
    """Envía correos pendientes, uno por transacción. Seguro con varios procesos.

    Si el complejo conectó su propio Gmail por OAuth 2.0, envía desde ese Gmail
    vía Gmail API. Si no, usa el respaldo SMTP global del .env.
    """
    if not cfg.smtp_configurado and not cfg.google_oauth_configurado:
        return 0
    enviados = 0
    for _ in range(1 if reserva_id else limite):
        with fabrica_sesiones.begin() as db:
            consulta = select(Reserva).where(
                Reserva.email_estado == "pendiente", Reserva.estado == "confirmado",
                Reserva.email_proximo_intento <= func.now(), Reserva.fecha >= func.current_date() - 1)
            if reserva_id:
                consulta = consulta.where(Reserva.id == reserva_id)
            r = db.scalar(consulta.order_by(Reserva.email_proximo_intento).limit(1)
                          .with_for_update(skip_locked=True))
            if r is None:
                break
            complejo = db.get(Complejo, r.complejo_id)
            cancha = db.get(Cancha, r.cancha_id)
            creds_gmail = db.get(CredencialesGmail, r.complejo_id) if cfg.google_oauth_configurado else None
            if creds_gmail is None and not cfg.smtp_configurado:
                # Sin Gmail conectado ni SMTP de respaldo: queda pendiente para más adelante.
                r.email_proximo_intento = ahora_utc() + timedelta(minutes=30)
                continue
            try:
                if creds_gmail is not None:
                    correo = armar_correo(cfg, complejo, cancha, r, remitente_email=creds_gmail.email)
                    gmail_oauth_service.enviar_por_gmail_api(cfg, creds_gmail, correo)
                else:
                    enviar_smtp(cfg, armar_correo(cfg, complejo, cancha, r))
            except (OSError, smtplib.SMTPException, requests.RequestException, RuntimeError, ValueError) as e:
                r.email_intentos += 1
                r.email_proximo_intento = ahora_utc() + timedelta(minutes=2 ** r.email_intentos)
                if r.email_intentos >= MAX_INTENTOS:
                    r.email_estado = "fallido"
                log.warning("Correo de %s: intento %s falló (%s)", r.codigo, r.email_intentos, type(e).__name__)
            else:
                r.email_estado = "enviado"
                enviados += 1
    return enviados

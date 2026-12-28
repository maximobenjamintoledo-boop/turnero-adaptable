"""Mantenimiento periódico: expirar bloqueos, generar turnos fijos, reintentar correos."""
import logging
import threading
import time

from .email_service import enviar_pendientes
from .reserva_service import expirar_vencidas
from .turno_fijo_service import generar_todos

log = logging.getLogger(__name__)
CADA_SEGUNDOS = 60
FIJOS_CADA_SEGUNDOS = 3600


def ejecutar_limpieza(fabrica_sesiones, cfg, con_fijos: bool = True) -> dict:
    with fabrica_sesiones.begin() as db:
        expiradas = expirar_vencidas(db)
    if con_fijos:
        with fabrica_sesiones.begin() as db:
            generar_todos(db)
    return {"expiradas": expiradas, "correos_enviados": enviar_pendientes(fabrica_sesiones, cfg)}


def iniciar_en_segundo_plano(fabrica_sesiones, cfg) -> None:
    def bucle():
        ultimo_fijos = None
        while True:
            try:
                toca = ultimo_fijos is None or time.monotonic() - ultimo_fijos >= FIJOS_CADA_SEGUNDOS
                ejecutar_limpieza(fabrica_sesiones, cfg, con_fijos=toca)
                if toca:
                    ultimo_fijos = time.monotonic()
            except Exception:  # el hilo tiene que sobrevivir a una caída de la base
                log.exception("Falló la tarea de limpieza")
            time.sleep(CADA_SEGUNDOS)

    threading.Thread(target=bucle, name="limpieza", daemon=True).start()

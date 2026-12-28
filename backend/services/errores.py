class ErrorNegocio(Exception):
    """Regla de negocio incumplida: se devuelve al cliente como JSON."""

    def __init__(self, codigo: str, mensaje: str, status: int = 409):
        super().__init__(mensaje)
        self.codigo, self.mensaje, self.status = codigo, mensaje, status


def no_encontrado(que: str) -> ErrorNegocio:
    return ErrorNegocio("no_encontrado", f"{que}: no existe", 404)


def horario_ocupado() -> ErrorNegocio:
    return ErrorNegocio("horario_ocupado", "Ese horario ya no está disponible")

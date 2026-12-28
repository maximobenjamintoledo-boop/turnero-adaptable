"""Motor de SQLAlchemy y sesión por request (una transacción por request)."""
import zope.sqlalchemy
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker


def crear_motor(url: str):
    return create_engine(
        url,
        pool_size=5,
        max_overflow=5,
        pool_pre_ping=True,
        # El pooler de Supabase en modo transacción (puerto 6543) no admite
        # prepared statements; sin esto falla de forma intermitente.
        connect_args={"prepare_threshold": None, "connect_timeout": 10},
    )


def includeme(config):
    fabrica = sessionmaker(crear_motor(config.registry.cfg.database_url), expire_on_commit=False)
    config.registry.fabrica_sesiones = fabrica

    def db(request):
        sesion = fabrica()
        # pyramid_tm hace commit si la vista termina bien y rollback ante
        # excepciones. "changed": también confirma los UPDATE en SQL directo.
        zope.sqlalchemy.register(sesion, initial_state="changed", transaction_manager=request.tm)
        request.add_finished_callback(lambda _: sesion.close())
        return sesion

    config.add_request_method(db, "db", reify=True)

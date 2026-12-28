"""Da de alta un complejo con su dueño.

python -m backend.scripts.crear_complejo --slug la-canchita-fc --nombre "La Canchita FC" \
    --email dueno@gmail.com --demo
"""
import argparse
import getpass
import sys
from datetime import time

from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import cargar_config
from ..database.connection import crear_motor
from ..esquemas import NuevoUsuario
from ..models import Cancha, Complejo, TarifaDinamica, UsuarioAdmin
from ..services.seguridad import hashear_password


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--slug", required=True, help="minúsculas, números y guiones")
    p.add_argument("--nombre", required=True)
    p.add_argument("--email", required=True, help="correo del dueño para entrar al panel")
    p.add_argument("--demo", action="store_true", help="agrega canchas y recargos de ejemplo")
    a = p.parse_args()
    clave = getpass.getpass("Contraseña del dueño (mínimo 10 caracteres): ")
    try:
        dueno = NuevoUsuario(email=a.email, nombre=a.nombre, password=clave, rol="dueno")
    except ValidationError as e:
        sys.exit("\n".join(f"{x['loc'][0]}: {x['msg']}" for x in e.errors()))

    with Session(crear_motor(cargar_config().database_url)) as db:
        c = Complejo(slug=a.slug, nombre=a.nombre)
        db.add(c)
        try:
            db.flush()
        except IntegrityError:
            sys.exit(f"El slug '{a.slug}' ya existe o tiene un formato inválido")
        db.add(UsuarioAdmin(complejo_id=c.id, email=dueno.email, nombre=dueno.nombre, rol="dueno",
                            password_hash=hashear_password(clave)))
        if a.demo:
            for nombre, tipo, precio in (("Cancha 1", "F5", 28000), ("Cancha 2", "F5", 28000),
                                         ("Cancha 3", "F7", 38000), ("Cancha 4", "F11", 68000)):
                db.add(Cancha(complejo_id=c.id, nombre=nombre, tipo=tipo, precio_base=precio))
            db.add(TarifaDinamica(complejo_id=c.id, nombre="Nocturno", tipo_ajuste="porcentaje", valor=20,
                                  hora_desde=time(19), hora_hasta=time(0)))
            db.add(TarifaDinamica(complejo_id=c.id, nombre="Fin de semana", tipo_ajuste="porcentaje", valor=15,
                                  dias_semana=[0, 6]))
        db.commit()
        print(f"Complejo creado. Entrá con slug={c.slug} y {dueno.email}")


if __name__ == "__main__":
    main()

"""Imprime las claves secretas para pegar en backend/.env."""
import secrets

from cryptography.fernet import Fernet

if __name__ == "__main__":
    print(f"JWT_SECRET={secrets.token_urlsafe(48)}")
    print(f"CLAVE_CIFRADO={Fernet.generate_key().decode()}")
    print(f"TAREAS_TOKEN={secrets.token_urlsafe(32)}")

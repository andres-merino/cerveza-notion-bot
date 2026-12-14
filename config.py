import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).with_name(".env"))


def setting(name, default=None):
    value = os.getenv(name)
    if value is None and Path(__file__).with_name("keys.py").is_file():
        import keys
        value = getattr(keys, name, None)
    if value is None:
        value = default
    if value is None or not str(value).strip():
        raise ValueError(f"Falta configurar {name}.")
    return str(value).strip()

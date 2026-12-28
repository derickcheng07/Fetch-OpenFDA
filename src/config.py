import os
from pathlib import Path
from typing import Dict, Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data" / "raw"
ENV_FILE = PROJECT_ROOT / ".env"
OPENFDA_BASE_URL = "https://api.fda.gov/drug/event.json"


def load_env_file(env_path: Optional[Path] = None) -> None:
    target = env_path or ENV_FILE
    if not target.is_file():
        return
    for raw_line in target.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        cleaned_key = key.strip()
        cleaned_value = value.strip()
        if len(cleaned_value) >= 2 and cleaned_value[0] == cleaned_value[-1] and cleaned_value[0] in {"'", '"'}:
            cleaned_value = cleaned_value[1:-1]
        if cleaned_key:
            os.environ.setdefault(cleaned_key, cleaned_value)


def get_openfda_api_key(env_path: Optional[Path] = None) -> Optional[str]:
    load_env_file(env_path)
    api_key = os.environ.get("OPENFDA_API_KEY", "").strip()
    return api_key or None


def get_pg_config(env_path: Optional[Path] = None) -> Dict[str, str]:
    load_env_file(env_path)
    password = os.environ.get("PG_PASSWORD", "").strip()
    if not password:
        raise ValueError("PG_PASSWORD is missing or empty. Set it in .env or your environment.")
    return {
        "host": os.environ.get("PG_HOST", "localhost").strip() or "localhost",
        "port": os.environ.get("PG_PORT", "5432").strip() or "5432",
        "database": os.environ.get("PG_DB", "fda_monitor").strip() or "fda_monitor",
        "username": os.environ.get("PG_USER", "postgres").strip() or "postgres",
        "password": password,
    }

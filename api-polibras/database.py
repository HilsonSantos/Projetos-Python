from __future__ import annotations
import os
from functools import lru_cache
from dotenv import load_dotenv
from sqlalchemy import Engine, URL, create_engine

load_dotenv()


def _required(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"A variável de ambiente {name} não foi definida.")
    return value


def _oracle_url() -> URL:
    return URL.create(
        "oracle+oracledb",
        username=_required("ORACLE_USER"),
        password=_required("ORACLE_PASSWORD"),
        host=_required("ORACLE_HOST"),
        port=int(os.getenv("ORACLE_PORT", "1521")),
        query={"service_name": _required("ORACLE_SERVICE_NAME")},
    )


def _initialize_oracle_client() -> None:
    """Initialize Oracle Thick mode when requested in the environment."""
    mode = os.getenv("ORACLE_MODE", "thick").strip().lower()
    if mode == "thin":
        return
    if mode != "thick":
        raise RuntimeError("ORACLE_MODE deve ser 'thin' ou 'thick'.")

    import oracledb

    client_dir = os.getenv("ORACLE_CLIENT_LIB_DIR")
    if client_dir:
        oracledb.init_oracle_client(lib_dir=client_dir)
    else:
        oracledb.init_oracle_client()


@lru_cache(maxsize=1)
def get_oracle_engine() -> Engine:
    """Return the shared Oracle engine, creating it on first use."""
    _initialize_oracle_client()
    return create_engine(_oracle_url(), pool_pre_ping=True, hide_parameters=True)


def dispose_engines() -> None:
    """Close pooled connections and clear the cached engines."""
    if get_oracle_engine.cache_info().currsize:
        get_oracle_engine().dispose()
        get_oracle_engine.cache_clear()

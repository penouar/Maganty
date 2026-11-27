"""Database migrations (Alembic), run automatically at startup.

A database created before migrations existed (tables present, no alembic_version) is first
stamped as the baseline, so its data is kept, then upgraded to the latest schema."""
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import AsyncEngine

BASELINE = "0001_baseline"
_DIR = Path(__file__).parent / "migrations"


def alembic_config(connection=None) -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", str(_DIR))
    cfg.attributes["configure_logger"] = False
    if connection is not None:
        cfg.attributes["connection"] = connection
    return cfg


def _upgrade(connection) -> None:
    tables = set(inspect(connection).get_table_names())
    cfg = alembic_config(connection)
    if "alembic_version" not in tables and "users" in tables:
        command.stamp(cfg, BASELINE)  # legacy database (created with create_all): keep its data
    command.upgrade(cfg, "head")


async def migrate(engine: AsyncEngine) -> None:
    async with engine.begin() as conn:
        await conn.run_sync(_upgrade)

from alembic import context
from sqlalchemy import MetaData, create_engine, pool
from sqlalchemy.exc import SQLAlchemyError

from app.config import load_settings

metadata = MetaData()
url = load_settings().database_url


def run_migrations() -> None:
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    context.configure(url=url, target_metadata=metadata, literal_binds=True)
    run_migrations()
else:
    # psycopg supports synchronous connections for the one-shot Alembic job.
    try:
        engine = create_engine(url, poolclass=pool.NullPool, hide_parameters=True)
        with engine.connect() as connection:
            context.configure(connection=connection, target_metadata=metadata)
            run_migrations()
    except (OSError, ValueError, SQLAlchemyError):
        raise RuntimeError("Не удалось применить миграции PostgreSQL.") from None

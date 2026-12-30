from alembic import context

from app.core.config import DatabaseSettings
from app.core.database import Base, build_engine
from app.modules.organizations.models import Organization  # register metadata
from app.modules.identities import models  # register inventory metadata


def migrate(**options):
    context.configure(target_metadata=Base.metadata, **options)
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    migrate(dialect_name="postgresql", literal_binds=True)
else:
    engine = build_engine(DatabaseSettings())
    try:
        with engine.connect() as connection:
            migrate(connection=connection)
    finally:
        engine.dispose()

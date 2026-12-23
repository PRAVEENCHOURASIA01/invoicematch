from alembic import context

from invoicematch.settings import database_url
from invoicematch.store.database import connect
from invoicematch.store.tables import Base


def migrate(connection=None, **options) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata, **options)
    with context.begin_transaction():
        context.run_migrations()


url = context.config.get_main_option("sqlalchemy.url") or database_url(for_migrations=True)
if context.is_offline_mode():
    migrate(url=url, literal_binds=True)
else:
    engine = connect(url)
    with engine.connect() as connection:
        migrate(connection)
    engine.dispose()

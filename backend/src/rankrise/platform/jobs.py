from collections.abc import Mapping

from procrastinate import App, Blueprint, PsycopgConnector
from sqlalchemy.engine import make_url


def libpq_conninfo(database_url: str) -> str:
    """DATABASE_URL without SQLAlchemy's `+psycopg` driver suffix, as psycopg expects it."""
    url = make_url(database_url).set(drivername="postgresql")
    return url.render_as_string(hide_password=False)


def create_job_app(database_url: str, blueprints: Mapping[str, Blueprint]) -> App:
    """Procrastinate app on the main Postgres. Task names are `<namespace>:<task>`."""
    app = App(connector=PsycopgConnector(conninfo=libpq_conninfo(database_url)))
    for namespace, blueprint in blueprints.items():
        app.add_tasks_from(blueprint, namespace=namespace)
    return app

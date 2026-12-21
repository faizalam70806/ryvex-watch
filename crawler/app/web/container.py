"""Member-only ASGI factory for the loopback-mapped local Compose pilot."""

import os

from .server import create_app


def pilot():
    if os.environ.get("RYVEX_ORIGIN"):
        raise RuntimeError("Use the beta factory with an HTTPS origin")
    if not os.environ.get("RYVEX_DATABASE_URL", "").startswith("postgresql+psycopg://"):
        raise RuntimeError("The pilot container needs the migrated PostgreSQL database")
    return create_app(port=8182, members=True)


def beta():
    """Run behind a dedicated TLS edge which preserves the configured Host."""
    from app.db.session import Store

    from .oidc import Provider, Settings

    provider = Provider(Settings.environment())
    store = Store(restricted=True, external=True)
    return create_app(store, members=True, provider=provider)

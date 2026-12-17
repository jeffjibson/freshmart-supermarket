"""Flask application factory for FreshMart."""

from typing import Any, Optional
from flask import Flask

from .config import Config
from .db import Database
from .routes import api_bp


def create_app(test_config: Optional[dict[str, Any]] = None) -> Flask:
    """Create and configure a FreshMart Flask application instance."""
    app = Flask(__name__)
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)

    seed = app.config.get("SEED_DATA", True)
    db = Database(app.config["DATABASE_URL"])
    db.initialize(seed=seed)

    app.extensions["freshmart_db"] = db
    app.register_blueprint(api_bp)
    return app

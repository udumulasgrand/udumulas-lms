# Load runtime configuration (e.g. secrets from AWS SSM Parameter Store)
# BEFORE any submodule imports read environment variables. This runs when
# Python first imports the `app` package, which happens before app.main and
# therefore before database.py reads DATABASE_URL.
#
# In local dev (CONFIG_SOURCE unset) this is a harmless no-op.
try:
    from .config_loader import load_config
    load_config()
except Exception:
    # Never let config loading crash the import chain; the app will fall
    # back to whatever is already in the environment.
    import logging
    logging.getLogger(__name__).exception("config_loader failed; using existing env")

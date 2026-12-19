"""Flask extensions are created here without an app, and connected to the app inside create_app()
(Application Factory pattern), so no module keeps a global app object."""
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()

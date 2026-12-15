"""Entry point for production servers (PythonAnywhere, gunicorn, ...)."""
from notes_app import create_app

app = create_app()

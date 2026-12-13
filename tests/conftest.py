"""Pytest configuration: isolate tests from .env and DATABASE_URL."""
import os

import dotenv

_ENV_KEYS_TO_CLEAR = (
    "DATABASE_URL",
    "ADMIN_PASSWORD",
    "TEACHER_PASSWORD",
    "DEFAULT_STUDENT_PASSWORD",
    "SECRET_KEY",
)

for _key in _ENV_KEYS_TO_CLEAR:
    os.environ.pop(_key, None)

# Prevent app.py / scripts from reading .env during test collection or execution.
dotenv.load_dotenv = lambda *args, **kwargs: False

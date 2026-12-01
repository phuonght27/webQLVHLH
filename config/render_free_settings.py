"""Render Free settings with PostgreSQL and private S3 storage."""

from botocore.config import Config
from django.core.exceptions import ImproperlyConfigured

from .render_settings import *  # noqa: F403


def required_env(name):
    value = os.environ.get(name)
    if not value:
        raise ImproperlyConfigured(f"Set {name} for the Render Free deployment.")
    return value


DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": "postgres",
        "USER": required_env("POSTGRES_USER"),
        "PASSWORD": required_env("POSTGRES_PASSWORD"),
        "HOST": required_env("POSTGRES_HOST"),
        "PORT": "5432",
        "CONN_MAX_AGE": 0,
        "OPTIONS": {"sslmode": "require", "connect_timeout": 10},
    }
}

storage_options = {
    "endpoint_url": required_env("S3_ENDPOINT_URL"),
    "region_name": required_env("S3_REGION"),
    "bucket_name": required_env("S3_BUCKET_NAME"),
    "access_key": required_env("S3_ACCESS_KEY_ID"),
    "secret_key": required_env("S3_SECRET_ACCESS_KEY"),
    "client_config": Config(
        signature_version="s3v4",
        s3={"addressing_style": "path"},
        request_checksum_calculation="when_required",
        response_checksum_validation="when_required",
    ),
    "file_overwrite": False,
    "querystring_expire": 300,
}

STORAGES = {
    **STORAGES,
    "default": {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": {**storage_options, "location": "uploads"},
    },
    "submission_evidence": {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": {**storage_options, "location": "submission-evidence"},
    },
}

if "EMAIL_BACKEND" not in os.environ:
    EMAIL_BACKEND = "django.core.mail.backends.dummy.EmailBackend"

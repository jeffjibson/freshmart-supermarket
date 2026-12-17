"""Configuration settings for FreshMart REST API."""

import os


class Config:
    """Application configuration loaded from environment variables."""

    APP_NAME = "FreshMart Supermarket Management System"
    APP_ENV = os.environ.get("APP_ENV", "development")
    APP_VERSION = os.environ.get("APP_VERSION", "1.0.0")
    DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///freshmart_local.db")
    VAT_RATE = float(os.environ.get("VAT_RATE", "0.18"))
    LOYALTY_RATE_RWF = int(os.environ.get("LOYALTY_RATE_RWF", "1000"))
    HOST = os.environ.get("BACKEND_HOST", "127.0.0.1")
    PORT = int(os.environ.get("BACKEND_PORT", "5000"))

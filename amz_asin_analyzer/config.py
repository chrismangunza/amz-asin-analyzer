"""Configuration loader."""
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()


def get_keepa_key() -> str:
    key = os.getenv("KEEPA_API_KEY", "")
    if not key:
        raise ValueError("KEEPA_API_KEY not set. Add it to .env")
    return key


def get_sp_api_creds() -> dict:
    creds = {
        "refresh_token": os.getenv("SP_API_REFRESH_TOKEN", ""),
        "client_id": os.getenv("SP_API_CLIENT_ID", ""),
        "client_secret": os.getenv("SP_API_CLIENT_SECRET", ""),
        "seller_id": os.getenv("SP_API_SELLER_ID", ""),
        "marketplace_id": os.getenv("SP_API_MARKETPLACE_ID", "ATVPDKIKX0DER"),
    }
    if not creds["refresh_token"]:
        raise ValueError("SP_API_REFRESH_TOKEN not set. Add it to .env")
    return creds

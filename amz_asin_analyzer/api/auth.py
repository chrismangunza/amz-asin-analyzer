"""LWA OAuth token refresh with caching."""
import time
import requests

LWA_TOKEN_URL = "https://api.amazon.com/auth/o2/token"
_cache = {"token": None, "expires_at": 0}


def get_access_token(client_id: str, client_secret: str, refresh_token: str) -> str:
    now = time.time()
    if _cache["token"] and now < _cache["expires_at"]:
        return _cache["token"]

    resp = requests.post(LWA_TOKEN_URL, data={
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
        "client_id": client_id,
        "client_secret": client_secret,
    }, timeout=15)
    resp.raise_for_status()
    data = resp.json()
    _cache["token"] = data["access_token"]
    _cache["expires_at"] = now + (data.get("expires_in", 3600) - 300)
    return _cache["token"]

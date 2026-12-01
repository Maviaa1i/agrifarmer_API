import time
import httpx

from app.satellite.config import (
    CLIENT_ID,
    CLIENT_SECRET,
    TOKEN_URL
)

_cached_token = None
_token_expiry = 0


async def get_access_token():

    global _cached_token, _token_expiry

    if not CLIENT_ID or not CLIENT_SECRET:
        raise ValueError(
            "Copernicus Client ID or Secret missing in .env"
        )

    if _cached_token and time.time() < _token_expiry:
        return _cached_token

    async with httpx.AsyncClient(timeout=30) as client:

        response = await client.post(
            TOKEN_URL,
            data={
                "grant_type": "client_credentials",
                "client_id": CLIENT_ID,
                "client_secret": CLIENT_SECRET
            },
            headers={
                "Content-Type": "application/x-www-form-urlencoded"
            }
        )

        response.raise_for_status()

        data = response.json()

        _cached_token = data["access_token"]

        expires_in = int(data.get("expires_in", 3600))

        _token_expiry = time.time() + max(
            expires_in - 60,
            60
        )

        return _cached_token
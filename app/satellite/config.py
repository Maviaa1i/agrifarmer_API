import os
from dotenv import load_dotenv

load_dotenv()

CLIENT_ID = os.getenv("COPERNICUS_CLIENT_ID")
CLIENT_SECRET = os.getenv("COPERNICUS_CLIENT_SECRET")

TOKEN_URL = (
    "https://identity.dataspace.copernicus.eu/"
    "auth/realms/CDSE/protocol/openid-connect/token"
)

SENTINEL_HUB_URL = "https://sh.dataspace.copernicus.eu"

STATISTICS_URL = f"{SENTINEL_HUB_URL}/statistics/v1"
PROCESS_URL = f"{SENTINEL_HUB_URL}/process/v1"
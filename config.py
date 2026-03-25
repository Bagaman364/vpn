import os
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN", "")

# Comma-separated list of admin Telegram IDs, e.g. "123456789,987654321"
_admin_ids = os.getenv("ADMIN_IDS", "")
ADMIN_IDS: list[int] = [int(x.strip()) for x in _admin_ids.split(",") if x.strip()]

DATABASE_PATH = os.getenv("DATABASE_PATH", "vpn.db")

# Web server for serving subscription URLs
WEB_HOST = os.getenv("WEB_HOST", "0.0.0.0")
WEB_PORT = int(os.getenv("WEB_PORT", "8080"))

# Public base URL of this server, e.g. https://yourapp.railway.app
# Used to build the subscription link sent to users
BASE_URL = os.getenv("BASE_URL", f"http://localhost:{os.getenv('WEB_PORT', '8080')}")

# Secret token in the subscription URL path — keep it long and random
SUB_SECRET = os.getenv("SUB_SECRET", "change_me_to_a_long_random_string")

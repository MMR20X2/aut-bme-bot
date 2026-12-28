"""
Interactive setup helper to initialize a local .env file from environment variables
or user prompts. Contains NO hardcoded secrets.
Retrieves a Neon pooled connection string via the Neon API if DATABASE_URL is not set
and NEON_API_KEY is provided.
"""
import getpass
import json
import os
import sys
import urllib.parse
import urllib.request

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

BASE_NEON_URL = "https://console.neon.tech/api/v2"


def get_neon_pooled_url(api_key: str) -> str:
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Accept": "application/json",
    }

    req = urllib.request.Request(f"{BASE_NEON_URL}/projects", headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        projects = json.loads(resp.read().decode("utf-8")).get("projects", [])
        if not projects:
            raise RuntimeError("No projects found in Neon account.")
        project_id = projects[0]["id"]

    req = urllib.request.Request(f"{BASE_NEON_URL}/projects/{project_id}/endpoints", headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        endpoints = json.loads(resp.read().decode("utf-8")).get("endpoints", [])
        if not endpoints:
            raise RuntimeError("No endpoints found in Neon project.")
        endpoint_id = endpoints[0]["id"]

    req = urllib.request.Request(f"{BASE_NEON_URL}/projects/{project_id}/branches", headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        branches = json.loads(resp.read().decode("utf-8")).get("branches", [])
        branch_id = branches[0]["id"] if branches else None

    req = urllib.request.Request(
        f"{BASE_NEON_URL}/projects/{project_id}/branches/{branch_id}/roles",
        headers=headers,
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        roles = json.loads(resp.read().decode("utf-8")).get("roles", [])
        role_name = roles[0]["name"] if roles else "neondb_owner"

    req = urllib.request.Request(
        f"{BASE_NEON_URL}/projects/{project_id}/branches/{branch_id}/databases",
        headers=headers,
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        dbs = json.loads(resp.read().decode("utf-8")).get("databases", [])
        db_name = dbs[0]["name"] if dbs else "neondb"

    params = urllib.parse.urlencode({
        "database_name": db_name,
        "role_name": role_name,
        "endpoint_id": endpoint_id,
        "pooled": "true",
    })
    req = urllib.request.Request(
        f"{BASE_NEON_URL}/projects/{project_id}/connection_uri?{params}",
        headers=headers,
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))["uri"]


def main():
    neon_api_key = os.getenv("NEON_API_KEY", "").strip()
    bot_token = os.getenv("BOT_TOKEN", "").strip() or getpass.getpass("Enter BOT_TOKEN: ").strip()
    database_url = os.getenv("DATABASE_URL", "").strip()
    admin_ids = os.getenv("ADMIN_IDS", "").strip() or input("Enter ADMIN_IDS (comma-separated): ").strip()
    locker_admin_ids = os.getenv("LOCKER_ADMIN_IDS", "").strip()
    payment_card_number = os.getenv("PAYMENT_CARD_NUMBER", "0000-0000-0000-0000").strip()
    payment_card_owner = os.getenv("PAYMENT_CARD_OWNER", "نام صاحب حساب").strip()
    storage_channel_id = os.getenv("STORAGE_CHANNEL_ID", "0").strip()
    webhook_secret = os.getenv("WEBHOOK_SECRET", "change_me_to_a_strong_random_secret").strip()
    webhook_host = os.getenv("WEBHOOK_HOST", "https://your-service.onrender.com").strip()

    if not database_url and neon_api_key:
        print("Querying Neon API to retrieve database connection string...")
        database_url = get_neon_pooled_url(neon_api_key)
        print("Successfully retrieved pooled URL from Neon API.")
    elif not database_url:
        database_url = getpass.getpass("Enter DATABASE_URL: ").strip()

    if os.path.exists(".env"):
        overwrite = input(".env already exists. Overwrite? [y/N]: ").strip().lower()
        if overwrite != "y":
            print("Aborted without modifying .env.")
            return

    env_content = f"""# ==========================================
# Biomedical Engineering Student Council Bot
# ==========================================

BOT_TOKEN="{bot_token}"
DATABASE_URL="{database_url}"
NEON_API_KEY="{neon_api_key}"
ADMIN_IDS="{admin_ids}"
LOCKER_ADMIN_IDS="{locker_admin_ids}"
PAYMENT_CARD_NUMBER="{payment_card_number}"
PAYMENT_CARD_OWNER="{payment_card_owner}"
STORAGE_CHANNEL_ID={storage_channel_id}
WEBHOOK_SECRET="{webhook_secret}"
WEBHOOK_HOST="{webhook_host}"
WEBHOOK_PATH="/api/webhook"
ENVIRONMENT="production"
"""

    with open(".env", "w", encoding="utf-8") as f:
        f.write(env_content)
    print("Created .env file successfully.")


if __name__ == "__main__":
    main()

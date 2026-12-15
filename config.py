import os

from dotenv import load_dotenv

load_dotenv()


def _required(name):
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"{name} environment variable not set!")
    return value


DISCORD_TOKEN = _required("DISCORD_TOKEN")
AIAPI = _required("AIAPI")
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")

# Keep secrets only in this module, not in the process environment.
for _name in ("DISCORD_TOKEN", "AIAPI", "GITHUB_TOKEN"):
    os.environ.pop(_name, None)

_SECRETS = [s for s in (DISCORD_TOKEN, AIAPI, GITHUB_TOKEN) if s]


def redact(text):
    """Strip our own secrets from anything sent, stored or given to the AI."""
    for secret in _SECRETS:
        text = text.replace(secret, "[redacted]")
    return text

MEMORY_REPO = os.getenv("MEMORY_REPO") or "Bloxxness/bot-memory"
MODEL = os.getenv("OPENAI_MODEL") or "gpt-6.3-astra"
REASONING_EFFORT = os.getenv("REASONING_EFFORT") or "low"
OWNER_ID = int(os.getenv("OWNER_ID") or 1045850558499655770)
HOME_GUILD_ID = int(os.getenv("HOME_GUILD_ID") or 783403638273081354)
MOD_LOG_CHANNEL_ID = int(os.getenv("MOD_LOG_CHANNEL_ID") or 0)
ROLE_GIVER_IDS = {OWNER_ID, 1236750566408061060}

VERIFIED_ROLE_ID = 1033818118943932508
UNVERIFIED_ROLE_ID = 1033817993039323227
FANS_ROLE_ID = 893364656696094760  # the Pebble role

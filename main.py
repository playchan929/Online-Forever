import asyncio
import json
import os
import sys
import time

import requests
import websockets

# Load a local .env file if python-dotenv is installed (handy for local runs).
# On Railway, variables come from the service's "Variables" tab instead.
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


def env_bool(name, default=False):
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


TOKEN = os.getenv("DISCORD_TOKEN", "").strip()
STATUS = os.getenv("STATUS", "online").strip().lower()  # online / dnd / idle / invisible
CUSTOM_STATUS = os.getenv("CUSTOM_STATUS", "")         # empty = no custom status text
USE_EMOJI = env_bool("USE_EMOJI", False)
EMOJI_NAME = os.getenv("EMOJI_NAME", "🔥")             # Unicode emoji or custom emoji name
EMOJI_ID = os.getenv("EMOJI_ID") or None               # only for custom emojis
EMOJI_ANIMATED = env_bool("EMOJI_ANIMATED", False)
RECONNECT_DELAY = int(os.getenv("RECONNECT_DELAY", "5"))

if not TOKEN:
    print("DISCORD_TOKEN environment variable is not set.")
    sys.exit(1)

if STATUS not in ("online", "dnd", "idle", "invisible"):
    print(f"Invalid STATUS '{STATUS}', falling back to 'online'.")
    STATUS = "online"

headers = {"Authorization": TOKEN}

r = requests.get("https://discord.com/api/v10/users/@me", headers=headers, timeout=15)
if r.status_code != 200:
    print(f"Invalid token! (HTTP {r.status_code})")
    sys.exit(1)

user = r.json()
print(f"Logged in as {user['username']} ({user['id']})!", flush=True)

activities = []
if CUSTOM_STATUS or USE_EMOJI:
    activity = {
        "name": "Custom Status",
        "type": 4,
        "state": CUSTOM_STATUS,
        "id": "custom",
    }
    if USE_EMOJI:
        activity["emoji"] = {
            "name": EMOJI_NAME,
            "id": EMOJI_ID,
            "animated": EMOJI_ANIMATED,
        }
    activities.append(activity)


async def discord_gateway():
    uri = "wss://gateway.discord.gg/?v=10&encoding=json"

    async with websockets.connect(uri) as ws:
        hello = json.loads(await ws.recv())
        heartbeat_interval = hello["d"]["heartbeat_interval"]

        async def heartbeat():
            while True:
                await asyncio.sleep(heartbeat_interval / 1000)
                await ws.send(json.dumps({"op": 1, "d": None}))

        hb_task = asyncio.create_task(heartbeat())

        identify = {
            "op": 2,
            "d": {
                "token": TOKEN,
                "properties": {
                    "$os": "windows",
                    "$browser": "chrome",
                    "$device": "pc",
                },
                "presence": {
                    "status": STATUS,
                    "afk": False,
                    "activities": activities,
                },
            },
        }
        await ws.send(json.dumps(identify))

        try:
            while True:
                data = json.loads(await ws.recv())
                op = data.get("op")
                if op == 1:  # server asked for an immediate heartbeat
                    await ws.send(json.dumps({"op": 1, "d": None}))
                elif op in (7, 9):  # reconnect / invalid session
                    print("Gateway asked to reconnect.", flush=True)
                    return
        except Exception as e:
            print("Connection lost, reconnecting...", e, flush=True)
        finally:
            hb_task.cancel()


while True:
    try:
        asyncio.run(discord_gateway())
    except Exception as e:
        print("Gateway error:", e, flush=True)
    time.sleep(RECONNECT_DELAY)

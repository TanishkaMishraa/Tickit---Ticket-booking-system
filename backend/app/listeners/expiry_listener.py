"""
Listens for Redis key-expiry events and reacts:

  - `hold:{show_id}:{seat_id}` expired -> release the seat back to 'available'
    (unless a waitlist offer is about to claim it — release_hold handles that
    naturally since it just resets status; a fresh offer would re-hold it).
  - `offer:{waitlist_entry_id}` expired -> advance the waitlist queue to the
    next customer for that seat's category.

Requires Redis config: `notify-keyspace-events Ex` (E = keyevent events,
x = expired events). This listener sets that config itself at startup via
CONFIG SET rather than relying on a `redis-server --notify-keyspace-events`
startup flag, since managed/hosted Redis providers (Render Key Value,
Upstash, Redis Cloud, etc.) don't let you control the server's startup
command — CONFIG SET works the same way whether Redis is a local Docker
container or a managed instance elsewhere. Run this as a standalone process:

    python -m app.listeners.expiry_listener

In production this would run as a supervised background worker (systemd
service / separate container) alongside the API process.
"""
import asyncio

from app.redis_client import redis_client
from app.database import AsyncSessionLocal
from app.services.seat_hold_service import release_hold
from app.services.waitlist_service import expire_offer_and_advance


async def handle_expired_key(key: str) -> None:
    if key.startswith("hold:"):
        _, show_id, seat_id = key.split(":")
        async with AsyncSessionLocal() as db:
            await release_hold(db, show_id, seat_id)
            print(f"[expiry] released hold show={show_id} seat={seat_id}")

    elif key.startswith("offer:"):
        _, waitlist_entry_id = key.split(":")
        async with AsyncSessionLocal() as db:
            await expire_offer_and_advance(db, waitlist_entry_id)
            print(f"[expiry] advanced waitlist entry={waitlist_entry_id}")


async def run_listener() -> None:
    try:
        await redis_client.config_set("notify-keyspace-events", "Ex")
        print("[expiry-listener] notify-keyspace-events enabled via CONFIG SET")
    except Exception as e:
        # Some managed Redis providers restrict CONFIG SET entirely. If so,
        # notify-keyspace-events must be enabled another way (provider
        # dashboard, or a startup flag if you control the server) or this
        # listener won't receive expiry events at all.
        print(f"[expiry-listener] WARNING: could not set notify-keyspace-events via CONFIG SET ({e}). "
              f"If your Redis provider blocks CONFIG SET, enable 'notify-keyspace-events Ex' another way.")

    pubsub = redis_client.pubsub()
    await pubsub.psubscribe("__keyevent@0__:expired")
    print("[expiry-listener] subscribed to expired keyspace events")

    async for message in pubsub.listen():
        if message["type"] != "pmessage":
            continue
        expired_key = message["data"]
        try:
            await handle_expired_key(expired_key)
        except Exception as e:
            # Never let one bad event kill the listener loop.
            print(f"[expiry-listener] error handling key={expired_key}: {e}")


if __name__ == "__main__":
    asyncio.run(run_listener())
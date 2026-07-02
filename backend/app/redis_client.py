import redis.asyncio as redis

from app.config import settings

redis_client = redis.from_url(settings.REDIS_URL, decode_responses=True)


def hold_key(show_id: str, seat_id: str) -> str:
    return f"hold:{show_id}:{seat_id}"


def offer_key(waitlist_entry_id: str) -> str:
    return f"offer:{waitlist_entry_id}"

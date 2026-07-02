from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.routers import auth, venues, events, seats, bookings, waitlist, organiser, ws

app = FastAPI(title="Tickit", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(venues.router)
app.include_router(events.router)
app.include_router(seats.router)
app.include_router(bookings.router)
app.include_router(waitlist.router)
app.include_router(organiser.router)
app.include_router(ws.router)


@app.get("/api/health")
async def health():
    return {"status": "ok"}

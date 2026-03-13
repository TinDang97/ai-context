from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse

from routers import analytics, assist, conversations, langflow_callback, webhooks

app = FastAPI()

app.include_router(webhooks.router)
app.include_router(assist.router)
app.include_router(langflow_callback.router)
app.include_router(conversations.router)
app.include_router(analytics.router)

STATIC_DIR = Path(__file__).parent / "static"


@app.get("/health")
async def health():
    return {"status": "healthy"}


@app.get("/spike/dashboard")
async def spike_dashboard():
    return FileResponse(STATIC_DIR / "spike" / "dashboard.html", media_type="text/html")

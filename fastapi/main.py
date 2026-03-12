from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse

app = FastAPI()

STATIC_DIR = Path(__file__).parent / "static"


@app.get("/health")
async def health():
    return {"status": "healthy"}


@app.get("/spike/dashboard")
async def spike_dashboard():
    return FileResponse(STATIC_DIR / "spike" / "dashboard.html", media_type="text/html")

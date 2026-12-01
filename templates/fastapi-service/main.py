"""{{proje_adi}} - FastAPI servis iskeleti.

Calistirmak icin:  uvicorn main:app --reload --port 8000
"""
from typing import Dict

from fastapi import FastAPI

app = FastAPI(title="{{proje_adi}}", version="0.1.0")


@app.get("/")
async def root() -> Dict[str, object]:
    return {"ad": "{{proje_adi}}", "durum": "calisiyor"}


@app.get("/saglik")
async def saglik() -> Dict[str, str]:
    return {"durum": "ok"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)

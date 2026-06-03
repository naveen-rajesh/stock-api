import time

from fastapi import FastAPI


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


@app.get("/health")
@app.get("/healthz")
async def health():
    return {
        "status": "ok",
        "service": "real-time-stock-api",
        "version": "2.1.0",
        "timestamp": time.time(),
    }


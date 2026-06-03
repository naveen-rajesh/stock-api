from fastapi import FastAPI


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


@app.get("/metadata")
async def metadata():
    return {
        "service": "Real Time Stock API",
        "version": "2.1.0",
        "provider": "Yahoo Finance via yfinance",
        "cache_ttl_seconds": {
            "quotes": 45,
            "history": 300,
            "fundamentals": 1800,
            "market": 60,
        },
        "limits": {"batch_symbols": 25, "history_days": 365},
        "markets": ["US", "India NSE", "global yfinance symbols"],
        "indices": ["NIFTY50", "SENSEX", "SP500", "NASDAQ", "DOWJONES", "DAX", "FTSE"],
    }


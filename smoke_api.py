"""Small manual smoke tester for a deployed stock API.

Usage:
    python smoke_api.py https://<api-id>.execute-api.ap-south-1.amazonaws.com

For RapidAPI, set these environment variables instead of hard-coding keys:
    RAPIDAPI_KEY=... RAPIDAPI_HOST=real-time-stock-api.p.rapidapi.com python smoke_api.py https://real-time-stock-api.p.rapidapi.com
"""

import os
import sys
import time

import requests


BASE_URL = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://localhost:8000"
HEADERS = {}
if os.getenv("RAPIDAPI_KEY"):
    HEADERS["X-RapidAPI-Key"] = os.environ["RAPIDAPI_KEY"]
if os.getenv("RAPIDAPI_HOST"):
    HEADERS["X-RapidAPI-Host"] = os.environ["RAPIDAPI_HOST"]

ENDPOINTS = [
    "/health",
    "/metadata",
    "/stock/AAPL",
    "/stock/quotes?symbols=AAPL,MSFT,RELIANCE",
    "/stock/AAPL/history?days=5",
    "/stock/AAPL/info",
    "/market/indices",
    "/market/indices/SP500",
    "/market/movers?market=us&limit=3",
    "/market/search?q=apple",
]


def main() -> None:
    for endpoint in ENDPOINTS:
        url = f"{BASE_URL}{endpoint}"
        started = time.perf_counter()
        response = requests.get(url, headers=HEADERS, timeout=20)
        elapsed_ms = (time.perf_counter() - started) * 1000
        print(f"{response.status_code:>3} {elapsed_ms:>7.0f}ms {endpoint}")
        if response.status_code >= 400:
            print(response.text[:500])


if __name__ == "__main__":
    main()


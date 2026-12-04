"""AWS Lambda entry point: API Gateway (HTTP API) events -> the FastAPI app.

Lambda's filesystem is read-only except /tmp, and yfinance writes a timezone
cache under the home directory, so point every cache there before it loads.
"""
import os

os.environ.setdefault("XDG_CACHE_HOME", "/tmp/.cache")
os.environ.setdefault("HOME", "/tmp")

from mangum import Mangum  # noqa: E402

from main import app  # noqa: E402

try:  # older yfinance versions keep their own cache path
    import yfinance as _yf  # noqa: E402

    if hasattr(_yf, "set_tz_cache_location"):
        _yf.set_tz_cache_location("/tmp/.cache/yfinance")
except Exception:  # never let a cache tweak stop the API from starting
    pass

handler = Mangum(app, lifespan="off")

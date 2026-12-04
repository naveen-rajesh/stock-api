from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
import hmac
import os

UNPROTECTED = {"/", "/health", "/healthz", "/docs", "/redoc", "/openapi.json", "/metadata"}


def _matches(supplied: str | None, expected: str) -> bool:
    return supplied is not None and hmac.compare_digest(supplied.encode(), expected.encode())


class APIKeyMiddleware(BaseHTTPMiddleware):
    """Who is calling, and on what plan.

    RapidAPI adds X-RapidAPI-Proxy-Secret to every request it forwards. That
    header is the only proof a request really came through RapidAPI: anyone can
    send an X-RapidAPI-Key header, so on its own it's never trusted when the
    API is locked down (RAPIDAPI_PROXY_SECRET or API_KEYS set).
    """

    async def dispatch(self, request: Request, call_next):
        if request.url.path in UNPROTECTED or request.url.path.startswith("/docs"):
            return await call_next(request)

        proxy_secret = os.getenv("RAPIDAPI_PROXY_SECRET", "")
        allowed_keys = {k.strip() for k in os.getenv("API_KEYS", "").split(",") if k.strip()}
        rapidapi_key = request.headers.get("x-rapidapi-key")
        supplied_secret = request.headers.get("x-rapidapi-proxy-secret")

        if proxy_secret and _matches(supplied_secret, proxy_secret):
            return await self._through_rapidapi(request, call_next, rapidapi_key)
        if supplied_secret is not None or (rapidapi_key and proxy_secret):
            return JSONResponse(status_code=403, content={
                "error": "invalid_proxy_secret", "message": "Invalid RapidAPI proxy secret."})
        if rapidapi_key and not allowed_keys:
            # local development: nothing configured, accept RapidAPI-shaped requests
            return await self._through_rapidapi(request, call_next, rapidapi_key)

        direct_key = request.headers.get("x-api-key") or request.query_params.get("api_key")
        if allowed_keys and direct_key not in allowed_keys:
            return JSONResponse(status_code=401, content={
                "error": "unauthorized", "message": "Use RapidAPI or provide a valid X-API-Key."})

        request.state.auth_source = "direct"
        request.state.api_key = direct_key or (request.client.host if request.client else "anonymous")
        request.state.plan = os.getenv("DEFAULT_TIER", "free").lower()
        return await call_next(request)

    @staticmethod
    async def _through_rapidapi(request: Request, call_next, rapidapi_key: str | None):
        request.state.auth_source = "rapidapi"
        request.state.api_key = rapidapi_key or "rapidapi"
        request.state.plan = request.headers.get("x-rapidapi-subscription",
                                                 os.getenv("DEFAULT_TIER", "free")).lower()
        response = await call_next(request)
        response.headers["X-API-Auth-Source"] = "rapidapi"
        return response

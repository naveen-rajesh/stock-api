from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
import os

UNPROTECTED = {"/", "/health", "/healthz", "/docs", "/redoc", "/openapi.json", "/metadata"}

class APIKeyMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if request.url.path in UNPROTECTED or request.url.path.startswith("/docs"):
            return await call_next(request)

        rapidapi_key = request.headers.get("x-rapidapi-key")
        if rapidapi_key:
            proxy_secret = os.getenv("RAPIDAPI_PROXY_SECRET")
            supplied_secret = request.headers.get("x-rapidapi-proxy-secret")
            if proxy_secret and supplied_secret != proxy_secret:
                return JSONResponse(
                    status_code=403,
                    content={"error": "invalid_proxy_secret", "message": "Invalid RapidAPI proxy secret."},
                )
            request.state.auth_source = "rapidapi"
            request.state.api_key = rapidapi_key
            request.state.plan = request.headers.get("x-rapidapi-subscription", os.getenv("DEFAULT_TIER", "free")).lower()
            response = await call_next(request)
            response.headers["X-API-Auth-Source"] = "rapidapi"
            return response

        direct_key = request.headers.get("x-api-key") or request.query_params.get("api_key")
        allowed_keys = {key.strip() for key in os.getenv("API_KEYS", "").split(",") if key.strip()}
        if allowed_keys and direct_key not in allowed_keys:
            return JSONResponse(
                status_code=401,
                content={"error": "unauthorized", "message": "Use RapidAPI or provide a valid X-API-Key."},
            )

        request.state.auth_source = "direct"
        request.state.api_key = direct_key or request.client.host if request.client else "anonymous"
        request.state.plan = os.getenv("DEFAULT_TIER", "free").lower()
        return await call_next(request)

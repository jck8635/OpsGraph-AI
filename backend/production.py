import hmac
import os
from urllib.parse import urlsplit

from fastapi.middleware.cors import CORSMiddleware
from starlette.responses import JSONResponse


def configure_production(app):
    if os.getenv("OPSGRAPH_ENV") != "production":
        return
    token = os.getenv("OPSGRAPH_DEMO_TOKEN", "")
    origin = os.getenv("OPSGRAPH_FRONTEND_ORIGIN", "")
    url = urlsplit(origin)
    if (url.scheme != "https" or not url.hostname or url.username or url.password
            or url.path or url.query or url.fragment or url.port is not None):
        raise RuntimeError("Set OPSGRAPH_FRONTEND_ORIGIN to one exact HTTPS origin.")
    if len(token) < 32 or not token.isascii() or any(char.isspace() for char in token):
        raise RuntimeError("Set OPSGRAPH_DEMO_TOKEN to a high-entropy ASCII token of at least 32 characters.")
    if os.getenv("LLM_PROVIDER") == "ollama":
        if not os.getenv("LLM_MODEL", "").strip():
            raise RuntimeError("Set LLM_MODEL to the OpsGraph gateway model.")
        gateway = urlsplit(os.getenv("OLLAMA_URL", ""))
        if (gateway.scheme != "https" or not gateway.hostname or gateway.username
                or gateway.password or gateway.path or gateway.query or gateway.fragment):
            raise RuntimeError("Production Ollama requires an HTTPS gateway origin.")
        if not all(os.getenv(key) for key in (
            "CF_ACCESS_CLIENT_ID", "CF_ACCESS_CLIENT_SECRET", "OPSGRAPH_GATEWAY_KEY",
        )):
            raise RuntimeError("Set the Access service token and OpsGraph gateway key.")
        if os.getenv("OLLAMA_TOOL_CALLING") == "1":
            raise RuntimeError("The production gateway supports report generation only; use OLLAMA_TOOL_CALLING=0.")

    @app.middleware("http")
    async def authenticate(request, call_next):
        if request.url.path not in {"/api/health", "/api/ready"}:
            supplied = request.headers.get("Authorization", "").encode("utf-8")
            if not hmac.compare_digest(supplied, b"Bearer " + token.encode("ascii")):
                return JSONResponse({"detail": "Authentication required."}, status_code=401,
                                    headers={"Cache-Control": "no-store"})
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    app.add_middleware(CORSMiddleware, allow_origins=[origin], allow_methods=["GET", "POST"],
                       allow_headers=["Authorization", "Content-Type"])

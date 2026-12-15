"""OpsGraph-only, loopback-bound bridge from an Access-protected tunnel to Ollama."""
import asyncio
import hmac
import os

import httpx
from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, ValidationError

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
slot = asyncio.Lock()
MAX_BODY = 24000


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    model: str
    messages: list[dict[str, str]] = Field(min_length=1, max_length=4)
    format: dict
    stream: bool = False
    think: bool = False
    options: dict = Field(default_factory=dict)


@app.post("/api/chat")
async def chat(request: Request):
    secret = os.getenv("OPSGRAPH_GATEWAY_KEY", "")
    supplied = request.headers.get("X-OpsGraph-Gateway-Key", "")
    if len(secret) < 32 or not hmac.compare_digest(supplied.encode(), secret.encode()):
        raise HTTPException(401, "Gateway authentication required.")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > MAX_BODY:
            raise HTTPException(413, "Request too large.")
    try:
        payload = ChatRequest.model_validate_json(body)
    except ValidationError:
        raise HTTPException(422, "Invalid chat request.") from None
    model = os.getenv("OPSGRAPH_GATEWAY_MODEL", "qwen3:1.7b")
    if payload.model != model or payload.stream or payload.think:
        raise HTTPException(400, "Only the configured non-streaming model is allowed.")
    if slot.locked():
        raise HTTPException(429, "OpsGraph model is busy.")
    async with slot:
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(70, connect=3), trust_env=False) as client:
                response = await client.post("http://127.0.0.1:11434/api/chat", json={
                    **payload.model_dump(exclude={"options"}),
                    "options": {"temperature": 0, "num_predict": 480, "num_ctx": 4096},
                })
                response.raise_for_status()
                return {"message": {"content": response.json()["message"]["content"]}}
        except httpx.TimeoutException:
            raise HTTPException(504, "Local model timed out.") from None
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            raise HTTPException(502, "Local model is unavailable.") from None

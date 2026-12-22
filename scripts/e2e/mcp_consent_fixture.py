"""Disposable browser fixture for MCP consent. Mounted by the E2E and docs overlays only."""

import base64
import hashlib
import re
import secrets
from urllib.parse import urlencode

import httpx
import uvicorn
from starlette.requests import Request
from starlette.responses import HTMLResponse, PlainTextResponse, RedirectResponse
from starlette.routing import Route
from turbo_ea_mcp import api_client, config, server

PUBLIC = config.MCP_PUBLIC_URL
if not re.fullmatch(
    r"http://tea-(docs-nginx|e2e-[a-z0-9-]+-[0-9a-f]{8}):8080/mcp", PUBLIC
):
    raise RuntimeError("The consent fixture requires a disposable Compose origin")

RETURN = f"{PUBLIC}/fixture/finish"
CALLBACK = f"{PUBLIC}/oauth/callback"
TOOL = "Demo AI tool"
app = server.create_app()


async def sso_config():
    return {
        "enabled": True,
        "client_id": "demo",
        "authorization_endpoint": f"{PUBLIC}/fixture/provider",
    }


async def exchange(code, redirect_uri):
    if code != "demo" or redirect_uri != CALLBACK:
        raise ValueError("Unexpected provider response")
    return {"access_token": "demo"}


async def session(jwt, name, scope):
    if jwt != "demo" or name != TOOL:
        raise ValueError("Unexpected session")
    return api_client.McpSessionTokens(
        access_token="demo", refresh_token="demo", expires_in=600, scope=scope
    )


async def post(path, **kwargs):
    # Exercise the actual MCP routes without network calls to any identity service.
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://fixture"
    ) as client:
        response = await client.post(path, **kwargs)
        response.raise_for_status()
        return response.json()


async def start(_request: Request):
    client = await post(
        "/oauth/register", json={"client_name": TOOL, "redirect_uris": [RETURN]}
    )
    verifier = secrets.token_urlsafe(48)
    digest = hashlib.sha256(verifier.encode()).digest()
    state = secrets.token_urlsafe()
    query = urlencode(
        {
            "client_id": client["client_id"],
            "response_type": "code",
            "redirect_uri": RETURN,
            "scope": "mcp:read",
            "state": state,
            "code_challenge": base64.urlsafe_b64encode(digest).decode().rstrip("="),
            "code_challenge_method": "S256",
        }
    )
    response = RedirectResponse(f"{PUBLIC}/oauth/authorize?{query}")
    for key, value in (
        ("state", state),
        ("verifier", verifier),
        ("client", client["client_id"]),
    ):
        response.set_cookie(
            key, value, max_age=600, httponly=True, path="/mcp/fixture/finish"
        )
    return response


async def provider(request: Request):
    params = request.query_params
    if params.get("redirect_uri") != CALLBACK or not params.get("state"):
        return PlainTextResponse("Unexpected provider request", 400)
    query = urlencode({"code": "demo", "state": params["state"]})
    return RedirectResponse(f"{CALLBACK}?{query}")


async def finish(request: Request):
    cookies = request.cookies
    params = request.query_params
    if (
        not all(cookies.get(key) for key in ("client", "verifier", "state"))
        or not params.get("code")
        or params.get("state") != cookies["state"]
    ):
        return PlainTextResponse("Unexpected return", 400)
    tokens = await post(
        "/oauth/token",
        data={
            "grant_type": "authorization_code",
            "client_id": cookies["client"],
            "code": params["code"],
            "redirect_uri": RETURN,
            "code_verifier": cookies["verifier"],
        },
    )
    if not tokens.get("access_token") or not tokens.get("refresh_token"):
        return PlainTextResponse("Missing session", 400)
    return HTMLResponse(
        '<meta name="viewport" content="width=device-width, initial-scale=1"><h1>Connected</h1>',
        headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"},
    )


if __name__ == "__main__":
    api_client.get_sso_config = sso_config
    api_client.exchange_sso_code = exchange
    api_client.create_mcp_session = session
    app.router.routes[:0] = [
        Route("/fixture/start", start),
        Route("/fixture/provider", provider),
        Route("/fixture/finish", finish),
    ]
    uvicorn.run(app, host="0.0.0.0", port=8001, access_log=False)

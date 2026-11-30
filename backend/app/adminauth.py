"""Skydd för skrivande/admin-endpoints på 8002 (nattpasset 2026-11-30, WP-B).

Hålet: agentens sandlåda (`tjanst.sb`) får prata med localhost:8002 — både
agentens API/app och, via 5176-proxyn, agentens Claude-sessioner. Svarsvägen
kontrollerade bara spoofbara headers (Origin/User-Agent), och
`/api/collection/start|stop`, `/api/pool/played`, `DELETE /api/pool/played/{id}`
m.fl. saknade helt kontroll. Ett beslutssvar startar en osandboxad
genomförandesession.

Regeln: en skrivande endpoint kräver headern `X-Spelkompisen-Token` med
hemligheten ur `backend/.env` (SPELKOMPISEN_ADMIN_TOKEN). Bara Spelkompisens
egen frontendproxy (5175/5181, vite.config.js) lägger på den, server-side —
webbläsaren ser den aldrig. `.env` nekas för läsning i tjanst.sb, agent.sb och
agentens sessioner. Dessutom: en webbläsar-Origin måste vara 5175/5181, så
att en sida på 5176 inte kan posta genom 5175-proxyn (CSRF).
Saknas token i miljön stängs vägen (fail closed).
"""
from __future__ import annotations

import hmac
import os
from typing import Optional

from fastapi import HTTPException, Request

HEADER = "x-spelkompisen-token"
ENV_KEY = "SPELKOMPISEN_ADMIN_TOKEN"


def token_ok(supplied: Optional[str], expected: Optional[str] = None) -> bool:
    expected = os.environ.get(ENV_KEY) if expected is None else expected
    if not expected or not supplied:
        return False
    return hmac.compare_digest(supplied.encode(), expected.encode())


def origin_ok(origin: Optional[str]) -> bool:
    """Ingen Origin (server-till-server, curl med token) eller 5175/5181."""
    if not origin:
        return True
    from .spelai.inkorg import tillaten_origin
    return tillaten_origin(origin)


def require_admin(request: Request) -> None:
    if not token_ok(request.headers.get(HEADER)):
        raise HTTPException(403, "skrivande anrop tas bara emot från Spelkompisens app")
    if not origin_ok(request.headers.get("origin")):
        raise HTTPException(403, "fel ursprung för ett skrivande anrop")

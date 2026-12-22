"""The only place where CheckBaby itself talks to a server on the internet, and only if a key was entered."""

from __future__ import annotations

from typing import Any

from aiohttp import ClientError, ClientTimeout
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .decisions import DECISIONS_URL, KEY_URL
from .texts import text

_KEY_TIMEOUT = ClientTimeout(total=8)
# Refusals somebody who only entered a key can do something about; see texts.py (openrouter_…).
_EXPLAINED = frozenset({401, 402, 403, 429})


class DecisionError(Exception):
    """OpenRouter gave no answer; the text says why."""


def _header(key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {key}"}


async def async_key_refused(hass: HomeAssistant, key: str) -> bool:
    """True only if OpenRouter says that the key is wrong. No answer is no verdict."""
    if any(not 0x20 < ord(sign) < 0x7F for sign in key):
        return True  # not even fit for a request
    try:
        async with async_get_clientsession(hass).get(
            KEY_URL, headers=_header(key), timeout=_KEY_TIMEOUT, allow_redirects=False
        ) as response:
            # 403 is a valid key without permission, such as one whose own limit is used up.
            return response.status == 401
    except (ClientError, TimeoutError):
        return False


async def async_decide(hass: HomeAssistant, key: str, request: dict[str, Any]) -> Any:
    """Send one request and return the decoded answer."""
    async with async_get_clientsession(hass).post(
        DECISIONS_URL, json=request, headers=_header(key), allow_redirects=False
    ) as response:
        if response.status != 200:
            if response.status in _EXPLAINED:
                raise DecisionError(text(hass.config.language, f"openrouter_{response.status}"))
            raise DecisionError(f"HTTP {response.status}")
        return await response.json()

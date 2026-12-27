"""The language models the assistant can run on. Everything else in this app is model-independent.

To add one: write a class with this `reply` method and register it in PROVIDERS.

A conversation is a list of dicts:
    {"role": "user", "text": str}
    {"role": "assistant", "text": str, "calls": [{"id", "name", "args"}], "raw": <the provider's own message>}
    {"role": "tool", "id": str, "name": str, "content": str, "error": bool}

`raw` is handed back to the provider untouched, because some models need their own message
(such as its hidden reasoning) returned exactly as they wrote it.
"""

import logging
from dataclasses import dataclass, field
from typing import Protocol

import httpx
import ollama
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from showreserve.errors import ServiceUnavailable

logger = logging.getLogger(__name__)


@dataclass
class Reply:
    text: str
    calls: list[dict] = field(default_factory=list)
    raw: dict | None = None

    def as_message(self) -> dict:
        return {"role": "assistant", "text": self.text, "calls": self.calls, "raw": self.raw}


class Provider(Protocol):
    def reply(self, system: str, messages: list[dict], tools: list[dict], timeout: float) -> Reply:
        """Ask for the next message. `tools` are {"name", "description", "parameters": <JSON schema>}."""


class Ollama:
    """Free models on your own machine: https://ollama.com"""

    def reply(self, system, messages, tools, timeout):
        client = ollama.Client(host=settings.ASSISTANT_OLLAMA_URL, timeout=timeout)
        try:
            response = client.chat(
                model=settings.ASSISTANT_MODEL,
                messages=[{"role": "system", "content": system}, *map(self._encode, messages)],
                tools=[{"type": "function", "function": tool} for tool in tools],
                think=False,
                options={"temperature": 0, "num_ctx": 8192},
                keep_alive="10m",
            )
        except (ollama.ResponseError, ConnectionError, httpx.HTTPError) as exc:
            logger.warning("assistant.model_failed provider=ollama error=%s", exc)
            raise ServiceUnavailable("The assistant isn't available right now. You can still book as usual.") from exc
        message = response.message
        calls = [
            {"id": f"{len(messages)}-{i}", "name": call.function.name, "args": dict(call.function.arguments)}
            for i, call in enumerate(message.tool_calls or [])
        ]
        return Reply(message.content or "", calls, message.model_dump(exclude_none=True))

    @staticmethod
    def _encode(message: dict) -> dict:
        if message["role"] == "assistant":
            return message["raw"] or {"role": "assistant", "content": message["text"]}
        if message["role"] == "tool":
            return {"role": "tool", "tool_name": message["name"], "content": message["content"]}
        return {"role": "user", "content": message["text"]}


PROVIDERS = {"ollama": Ollama}


def get_provider() -> Provider | None:
    """The configured provider, or None when the assistant is switched off."""
    if not settings.ASSISTANT_PROVIDER:
        return None
    if settings.ASSISTANT_PROVIDER not in PROVIDERS:
        raise ImproperlyConfigured(f"ASSISTANT_PROVIDER must be one of: {', '.join(PROVIDERS)}.")
    return PROVIDERS[settings.ASSISTANT_PROVIDER]()

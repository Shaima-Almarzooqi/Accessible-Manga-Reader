"""OpenAI's chat completions protocol, which most other services and local servers speak too."""

import re
from collections.abc import Sequence
from typing import TYPE_CHECKING, Any

from core.texts import tr

from . import catalog
from .client import THINKING_ROOM, ServiceClient, Usage
from .content import Block, read_image
from .errors import (
    UNEXPLAINED_LIMIT,
    ApiError,
    RateLimitError,
    TryAgainError,
    retry_after,
    service_error,
)

if TYPE_CHECKING:
    from requests import Response

# Readers with a subscription expect it to cover this.
_NOT_CHATGPT_PLUS = " " + tr("service-note-chatgpt-plus-subscription")


# At OpenAI itself these ask more for everything they keep to use again, unless told what to
# keep. The instructions come back with every request, a page never does.
_PAID_CACHE = ("gpt-5.6", "gpt-6")


class OpenAIClient(ServiceClient):
    def __init__(self, *args: Any, **options: Any) -> None:
        super().__init__(*args, **options)
        # To think, on top of the script. Only for a model that is known: another can refuse a
        # request for more than it can give.
        self.room = THINKING_ROOM if self.thinking else 0

    @property
    def url(self) -> str:
        return f"{self.address}/chat/completions"

    @property
    def models_url(self) -> str:
        return f"{super().models_url}?{catalog.listing(self.address)}".rstrip("?")

    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.key}"}

    def payload(self, system_prompt: str, content: Sequence[Block]) -> dict[str, Any]:
        request: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": [_part(block) for block in content]},
            ],
            "max_completion_tokens": self.max_tokens + self.room,
        }
        if self.thinking:
            request["reasoning_effort"] = self.thinking
        own = self.address == catalog.SERVICES["openai"].address
        if own and self.model.startswith(_PAID_CACHE):
            keep = {"prompt_cache_breakpoint": {"mode": "explicit"}}
            request["messages"][0]["content"] = [{"type": "text", "text": system_prompt, **keep}]
            request["prompt_cache_options"] = {"mode": "explicit"}
        return request

    def cut_off(self, text: str) -> ApiError:
        """A model that is not known can think until it has no tokens left to write with. Then it
        gets room for that too, from now on."""
        problem = super().cut_off(text)
        if text.strip() or self.room:
            return problem
        self.room = THINKING_ROOM
        return TryAgainError(str(problem))

    def read_answer(self, data: dict[str, Any]) -> tuple[str, bool]:
        choices = data.get("choices") or [{}]
        finish = choices[0].get("finish_reason")
        if finish == "content_filter":
            raise ApiError(tr("service-content-filter", name=self.name))
        text = (choices[0].get("message") or {}).get("content") or ""
        # Some servers send along what the model thought, up to this sign, if it got that far.
        _thought, sign, said = text.rpartition("</think>")
        if not sign and said.lstrip().startswith("<think>"):
            said = ""
        return said, finish == "length"

    def read_usage(self, data: dict[str, Any]) -> Usage:
        told = data.get("usage") or {}
        return Usage(told.get("prompt_tokens") or 0, told.get("completion_tokens") or 0)

    def rate_limit(self, response: "Response") -> ApiError:
        error = service_error(response)
        explanation = str(error.get("message") or UNEXPLAINED_LIMIT)
        theirs = tr("service-explanation", name=self.name, explanation=explanation)
        if "insufficient_quota" in str(error.get("code") or error.get("type")):
            advice = _NOT_CHATGPT_PLUS if self.name == "OpenAI" else ""
            return ApiError(
                tr("service-your-account-has-no", name=self.name, advice=advice, theirs=theirs),
                key_exhausted=True,
            )
        if _asks_too_much_at_once(explanation):
            return ApiError(
                tr(
                    "service-single-batch-pages-needs",
                    name=self.name,
                    model=self.model,
                    theirs=theirs,
                )
            )
        if re.search(r"per day|\(rpd\)|tpd", explanation, re.IGNORECASE):
            return ApiError(
                tr("service-daily-limit", name=self.name, model=self.model, theirs=theirs),
                key_exhausted=True,
            )
        return RateLimitError(explanation, retry_after(response))

    def read_models(self, data: Any) -> list[str]:
        """Free models first. Together sends the list itself, others wrap it."""
        entries = data if isinstance(data, list) else data.get("data", [])
        names = {entry["id"] for entry in entries if entry.get("id") and _may_see(entry)}
        return sorted(names, key=lambda name: (not name.endswith(":free"), name))


def _may_see(entry: dict[str, Any]) -> bool:
    """Together says what a model is for, OpenRouter what it takes, Fireworks whether it takes
    images. Silence proves nothing."""
    takes = (entry.get("architecture") or {}).get("input_modalities") or ["image"]
    for_text = entry.get("type", "chat") in ("chat", "model")
    return for_text and "image" in takes and entry.get("supports_image_input", True)


def _asks_too_much_at_once(explanation: str) -> bool:
    """Whether one request is over the limit for a whole minute, as in
    "Limit 30,000, Requested 45,000"."""
    number = r"(\d[\d,]*)"
    found = re.search(rf"limit[:\s]+{number}.*?requested[:\s]+{number}", explanation, re.I | re.S)
    if not found:
        return False
    limit, requested = (int(group.replace(",", "")) for group in found.groups())
    return requested > limit


def _part(block: Block) -> dict[str, Any]:
    if block["type"] == "text":
        return {"type": "text", "text": block["text"]}
    kind, data = read_image(block)
    return {"type": "image_url", "image_url": {"url": f"data:{kind};base64,{data}"}}

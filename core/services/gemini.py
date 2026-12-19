"""Google's generateContent protocol, which Gemini speaks."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from core import diagnostics
from core.texts import tr

from .client import THINKING_ROOM, ServiceClient, Usage
from .content import Block, read_image
from .errors import UNEXPLAINED_LIMIT, ApiError, RateLimitError

if TYPE_CHECKING:
    from requests import Response

# Comics show invented violence, and a blind reader gets what a sighted reader gets.
_SAFETY = [
    {"category": f"HARM_CATEGORY_{category}", "threshold": "BLOCK_ONLY_HIGH"}
    for category in ("HARASSMENT", "HATE_SPEECH", "SEXUALLY_EXPLICIT", "DANGEROUS_CONTENT")
]


# These ask more for what they keep to use again, unless told not to. A page goes only once.
_PAID_CACHE = ("gemini-4", "gemini-helium")


class GeminiClient(ServiceClient):
    @property
    def url(self) -> str:
        return f"{self.address}/models/{self.model}:generateContent"

    @property
    def models_url(self) -> str:
        return f"{self.address}/models?pageSize=200"

    @property
    def headers(self) -> dict[str, str]:
        return {"x-goog-api-key": self.key}

    def payload(self, system_prompt: str, content: Sequence[Block]) -> dict[str, Any]:
        request: dict[str, Any] = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [_part(block) for block in content]}],
            "generationConfig": self._allowance(),
            "safetySettings": _SAFETY,
        }
        if self.model.startswith(_PAID_CACHE):
            request["cacheControl"] = {"mode": "OFF"}
        return request

    def _allowance(self) -> dict[str, Any]:
        allowance: dict[str, Any] = {"maxOutputTokens": self.max_tokens + THINKING_ROOM}
        if self.thinking:
            allowance["thinkingConfig"] = {"thinkingLevel": self.thinking}
        return allowance

    def read_answer(self, data: dict[str, Any]) -> tuple[str, bool]:
        if reason := data.get("promptFeedback", {}).get("blockReason"):
            raise ApiError(tr("service-blocked-batch-pages-reason", name=self.name, reason=reason))
        candidate = (data.get("candidates") or [{}])[0]
        finish = candidate.get("finishReason")
        if finish == "SAFETY":
            raise ApiError(tr("service-stopped-mid-response-on", name=self.name))
        parts = candidate.get("content", {}).get("parts", [])
        text = "".join(part.get("text", "") for part in parts if not part.get("thought"))
        return text, finish == "MAX_TOKENS"

    def read_usage(self, data: dict[str, Any]) -> Usage:
        told = data.get("usageMetadata") or {}
        return Usage(
            read=told.get("promptTokenCount") or 0,
            written=(told.get("candidatesTokenCount") or 0) + (told.get("thoughtsTokenCount") or 0),
        )

    def rate_limit(self, response: "Response") -> ApiError:
        try:
            limit = read_limit(response.json())
        except ValueError:
            limit = Limit()
        diagnostics.write(
            "api",
            "rate limited",
            service="gemini",
            model=self.model,
            daily=limit.daily,
            zero_allowance=limit.no_access,
            retry_seconds=limit.wait,
        )
        if limit.no_access:
            # This is about the kind of account, so another key would hear the same.
            return ApiError(tr("service-model-not-available-on"))
        if limit.daily:
            return ApiError(
                tr("service-daily-free-quota", name=self.name, explanation=limit.explanation),
                key_exhausted=True,
            )
        return RateLimitError(limit.explanation, limit.wait or 0.0)

    def read_models(self, data: Any) -> list[str]:
        return [
            entry.get("name", "").removeprefix("models/")
            for entry in data.get("models", [])
            if "generateContent" in entry.get("supportedGenerationMethods", [])
        ]


@dataclass(frozen=True)
class Limit:
    """What Google says when a request is one too many.

    daily:      the limit is per day, so waiting a few minutes is no use.
    no_access:  the limit is zero: this model needs a paid account.
    quota:      which of its limits it was.
    """

    explanation: str = UNEXPLAINED_LIMIT
    wait: float | None = None
    daily: bool = False
    no_access: bool = False
    quota: str | None = None


def read_limit(body: Any) -> Limit:
    """Reads the details by their shape: the @type that should mark them is sometimes missing."""
    error = (body or {}).get("error") or {}
    explanation = error.get("message") or Limit.explanation
    wait, quota = None, None
    said, values = [explanation], []
    for detail in _dicts(error.get("details")):
        if seconds := re.fullmatch(r"(\d+(?:\.\d+)?)s", str(detail.get("retryDelay"))):
            wait = float(seconds[1])
        for violation in _dicts(detail.get("violations")):
            quota = violation.get("quotaId") or violation.get("quotaMetric") or quota
            said += [str(violation.get(key) or "") for key in ("quotaId", "quotaMetric")]
            said.append(str(violation.get("description") or ""))
            values.append(str(violation.get("quotaValue")).strip())
    everything = " ".join(said)
    return Limit(
        explanation=explanation,
        wait=wait,
        daily=bool(re.search(r"per ?day|daily", everything, re.IGNORECASE)),
        no_access="0" in values or bool(re.search(r"limit:\s*0(?![.\d])", everything)),
        quota=quota,
    )


def _dicts(entries: Any) -> list[dict[str, Any]]:
    return [entry for entry in entries or [] if isinstance(entry, dict)]


def _part(block: Block) -> dict[str, Any]:
    if block["type"] == "text":
        return {"text": block["text"]}
    kind, data = read_image(block)
    return {"inline_data": {"mime_type": kind, "data": data}}

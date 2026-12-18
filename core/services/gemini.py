"""Google's generateContent protocol, which Gemini speaks."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from core import diagnostics

from .client import ServiceClient
from .content import Block, encode_image
from .errors import UNEXPLAINED_LIMIT, ApiError, RateLimitError, service_message

if TYPE_CHECKING:
    from requests import Response

# Comics show invented violence, and a blind reader gets what a sighted reader gets.
_SAFETY = [
    {"category": f"HARM_CATEGORY_{category}", "threshold": "BLOCK_ONLY_HIGH"}
    for category in ("HARASSMENT", "HATE_SPEECH", "SEXUALLY_EXPLICIT", "DANGEROUS_CONTENT")
]

# Reasoning is paid from the same allowance as the script. Upstream measured 3,000
# to 5,700 tokens of it on real pages, out of 8,000, which left larger batches too
# little for the script. A model may take the cap as a suggestion (one spent 2,063
# with a cap of 512), so it gets room on top of what the script may use.
_REASONING_CAP = 1024
_REASONING_ROOM = 4096

# These do not reason by themselves, and the cap would switch it on: 3.5 Flash-Lite
# then took 13.7 seconds instead of 6.3 for the same five pages.
_NOT_REASONING = "flash-lite"


class _CapRefusedError(ApiError):
    """The model does not know the cap on reasoning."""


class GeminiClient(ServiceClient):
    takes_cap = True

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
        return {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [_part(block) for block in content]}],
            "generationConfig": self._allowance(),
            "safetySettings": _SAFETY,
        }

    def _allowance(self) -> dict[str, Any]:
        if not self.takes_cap or _NOT_REASONING in self.model.lower():
            return {"maxOutputTokens": self.max_tokens}
        return {
            "maxOutputTokens": self.max_tokens + _REASONING_ROOM,
            "thinkingConfig": {"thinkingBudget": _REASONING_CAP},
        }

    def _ask(self, payload: dict[str, Any]) -> str:
        try:
            return super()._ask(payload)
        except _CapRefusedError:
            self.takes_cap = False
            payload["generationConfig"] = self._allowance()
            return super()._ask(payload)

    def _refusal(self, response: "Response") -> ApiError:
        error = super()._refusal(response)
        about_the_cap = "thinking" in service_message(response).lower()
        if response.status_code == 400 and self.takes_cap and about_the_cap:
            return _CapRefusedError(str(error))
        return error

    def read_answer(self, data: dict[str, Any]) -> tuple[str, bool]:
        if reason := data.get("promptFeedback", {}).get("blockReason"):
            raise ApiError(
                f"{self.name} blocked this batch of pages (reason: {reason}). Try processing "
                "again; if it persists, these pages may need a different model."
            )
        candidate = (data.get("candidates") or [{}])[0]
        finish = candidate.get("finishReason")
        if finish == "SAFETY":
            raise ApiError(
                f"{self.name} stopped mid-response on this batch for safety filtering. Try again, "
                "or switch model in Settings."
            )
        parts = candidate.get("content", {}).get("parts", [])
        return "".join(part.get("text", "") for part in parts), finish == "MAX_TOKENS"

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
            return ApiError(
                "This model is not available on your API key. Choose another model in Settings."
            )
        if limit.daily:
            return ApiError(
                f"{self.name}'s daily free-tier quota for this model is used up. It resets at "
                "midnight Pacific time; your progress is saved, so use Process again after the "
                "reset (or switch to a model with a higher daily limit, like a flash-lite model). "
                f"Google's explanation: {limit.explanation}",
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
    data = encode_image(block["path"])
    return {"inline_data": {"mime_type": "image/jpeg", "data": data}}

"""Provider-agnostic API clients.

Two providers are supported:

  - "gemini" (default): Google's Gemini API via plain REST. Has a genuine
    free tier through a Google AI Studio key -- no credit card needed.
  - "anthropic": Anthropic's Claude API via the official SDK. Paid
    (pay-as-you-go credits), typically the highest description quality.

Both share the same neutral content format built by build_content():
a list of {"type": "text", "text": ...} and
{"type": "image", "path": ...} blocks. Each client converts that into
its own wire format, so core/processor.py never cares which provider
is active.

Both clients retry rate-limit and transient server errors with
exponential backoff, polling cancel_check between waits.
"""

import base64
import functools
import re
import time

from . import diagnostics
from .services import api_keys, catalog


def http_hint(status):
    """A plain-language line explaining what an HTTP status means for
    the user and what to do about it. Appended to error messages so
    nobody has to look up what a number like 503 indicates."""
    if status in (500, 502, 503, 504, 529):
        return (
            "This means the service's servers are temporarily "
            "overloaded or having a problem. It is not caused by "
            "your key or settings. Wait a few minutes and use "
            "Process again to resume; if it keeps happening, try "
            "again later or switch to another model or service in "
            "Settings."
        )
    if status == 429:
        return (
            "This means the service received more requests than "
            "your allowance permits. If it is a per-minute limit, "
            "increasing the delay between requests in Settings "
            "helps; if the daily allowance is used up, it resets "
            "later (Gemini's at midnight Pacific time) and Process "
            "will resume where it stopped."
        )
    if status in (401, 403):
        return (
            "This means the service did not accept the API key. "
            "Check the key in Settings for missing characters, or "
            "create a new key and paste it in."
        )
    if status == 404:
        return (
            "This usually means the model name does not exist for "
            "your key. Use Refresh model list in Settings and pick "
            "one from the list."
        )
    if status in (400, 413, 422):
        return (
            "This usually means the request was too large or not "
            "accepted. Lowering Pages per request in Settings "
            "often fixes it."
        )
    return ""


NETWORK_HINT = (
    "This means the service could not be reached at all. "
    "Check your internet connection; if it is working, the "
    "service may be briefly unreachable, so try again in a "
    "few minutes."
)


class ApiError(Exception):
    """Raised with a user-presentable message when a request finally fails.

    key_exhausted marks failures that are specific to the API key in
    use (quota used up, key rejected), which means trying a different
    key could succeed. RotatingClient uses this to switch keys.

    retryable marks failures that say nothing about the request itself:
    the service answered, but with nothing usable. Asking again
    generally works, so these are retried rather than surfaced.
    """

    def __init__(self, message, key_exhausted=False, retryable=False):
        super().__init__(message)
        self.key_exhausted = key_exhausted
        self.retryable = retryable


def encode_image(path):
    with open(path, "rb") as f:
        return base64.standard_b64encode(f.read()).decode("ascii")


def build_content(page_numbers, image_paths, user_text, references=()):
    """Interleave 'Page N' labels with their images, then the instructions.

    Provider-neutral: images are referenced by path and encoded by the
    client at send time.

    `references` are (path, character name, description) pictures of
    the characters, sent ahead of the pages. Measured on one volume,
    a model given them named the right speaker 70% of the time against
    15% to 62% without, and stopped assigning a two-way conversation
    backwards. They are labelled and fenced because several images
    arriving with no explanation invites the model to describe the
    reference pictures as though they were pages of the book.
    """
    content = []
    if references:
        content.append(
            {
                "type": "text",
                "text": "REFERENCE PICTURES. The next %d images are "
                "pictures of individual characters, not pages. "
                "Do not describe them. Use them to recognise who "
                "is who on the pages that follow." % len(references),
            }
        )
        for path, name, description in references:
            label = "This is %s:" % name
            if description:
                label = "This is %s (%s):" % (name, description)
            content.append({"type": "text", "text": label})
            content.append({"type": "image", "path": path})
        content.append(
            {
                "type": "text",
                "text": "END OF REFERENCE PICTURES. The images after "
                "this are the pages to describe.",
            }
        )
    for number, path in zip(page_numbers, image_paths):
        content.append({"type": "text", "text": "Page %d:" % number})
        content.append({"type": "image", "path": path})
    content.append({"type": "text", "text": user_text})
    return content


def readable_error(response):
    """Extract the service's human-readable error sentence from a JSON
    error body (both Gemini and OpenAI use {"error": {"message": ...}}),
    falling back to trimmed raw text. Keeps log messages pleasant to
    hear through a screen reader instead of raw JSON.
    """
    try:
        message = (response.json().get("error") or {}).get("message", "")
        if message:
            return message[:400]
    except ValueError:
        pass
    return response.text[:300]


def gemini_allowance_is_zero(body_json):
    """True when a 429 says the key's tier has no model allowance.

    A model that needs billing reports "limit: 0" to a free-tier key.
    That is a model-access verdict, not a spent quota: waiting changes
    nothing, so reporting a reset time or rotating through the other
    saved keys would send a reader round the same loop.
    """
    error = (body_json or {}).get("error", {})
    texts = [error.get("message", "") or ""]
    for detail in error.get("details", []):
        if not isinstance(detail, dict):
            continue
        for violation in detail.get("violations", []) or []:
            if not isinstance(violation, dict):
                continue
            texts.append(violation.get("description", "") or "")
            value = violation.get("quotaValue")
            if value is not None and str(value).strip() == "0":
                return True
    return bool(re.search(r"limit:\s*0(?![.\d])", " ".join(texts)))


def parse_gemini_429(body_json):
    """Interpret a Gemini 429 body.

    Returns (message, retry_seconds, is_daily):
      message       Google's own explanation of which quota was hit.
      retry_seconds server-suggested wait from RetryInfo, or None.
      is_daily      True when a per-day quota was exceeded (retrying now
                    is pointless; it resets at midnight Pacific time).
    """
    error = (body_json or {}).get("error", {})
    message = error.get("message", "") or "Rate limit exceeded."
    retry_seconds = None
    is_daily = False
    haystacks = [message]
    # Read by shape, not by @type. The field is usually tagged, but
    # not always, and a tagged-only reader silently returns no delay
    # and no quota for a body that plainly carries both.
    for detail in error.get("details", []):
        if not isinstance(detail, dict):
            continue
        delay = detail.get("retryDelay", "")
        if isinstance(delay, str) and delay.endswith("s"):
            try:
                retry_seconds = float(delay[:-1])
            except ValueError:
                pass
        for violation in detail.get("violations", []) or []:
            if not isinstance(violation, dict):
                continue
            haystacks.append(violation.get("quotaId", ""))
            haystacks.append(violation.get("quotaMetric", ""))
            haystacks.append(violation.get("description", ""))
    joined = " ".join(haystacks).lower()
    if "perday" in joined or "per day" in joined or "daily" in joined:
        is_daily = True
    return message, retry_seconds, is_daily


def parse_openai_429(body_json):
    """Interpret an OpenAI 429 body.

    OpenAI's limits are per model (each model has its own RPM, TPM and
    RPD numbers, which is why different models show different values in
    their error messages). Returns a dict:

      message           OpenAI's own explanation, numbers included.
      insufficient      True: the account has no API credit. Retrying can
                        never succeed; the account must be funded at
                        platform.openai.com (ChatGPT Plus does not
                        include API usage).
      is_daily          True: a per-day limit was hit; retrying within
                        minutes is pointless.
      request_too_large True: this single request asks for more tokens
                        than the account's entire per-minute limit for
                        this model, so no amount of waiting helps -- the
                        request itself must shrink (fewer pages per
                        request).
    """
    error = (body_json or {}).get("error", {})
    message = error.get("message", "") or "Rate limit exceeded."
    code = str(error.get("code") or error.get("type") or "")
    lowered = message.lower()

    request_too_large = False
    match = re.search(r"limit[:\s]+([\d,]+).*?requested[:\s]+([\d,]+)", lowered, re.DOTALL)
    if match:
        try:
            limit = int(match.group(1).replace(",", ""))
            requested = int(match.group(2).replace(",", ""))
            request_too_large = requested > limit
        except ValueError:
            pass

    return {
        "message": message,
        "insufficient": "insufficient_quota" in code,
        "is_daily": ("per day" in lowered or "(rpd)" in lowered or "tpd" in lowered),
        "request_too_large": request_too_large,
    }


class _RetryMixin:
    MAX_ATTEMPTS = 5
    INITIAL_BACKOFF = 10.0

    # Set by RotatingClient when there are other keys to fall back on.
    # A per-minute rate limit is the one failure where another project's
    # key is instant relief, so waiting several minutes on this one
    # while the others sit idle is exactly the wrong move. When this is
    # true a rate limit is reported straight away so the caller can
    # switch; when it is false the client waits and retries as before,
    # which is right when there is nowhere else to go.
    rotate_on_rate_limit = False

    def _wait(self, seconds, cancel_check):
        waited = 0.0
        while waited < seconds:
            if cancel_check and cancel_check():
                raise ApiError("Cancelled.")
            time.sleep(1.0)
            waited += 1.0


class GeminiClient(_RetryMixin):
    """Google Gemini via the REST generateContent endpoint."""

    BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"

    # Relax safety filters to the highest-only threshold: manga routinely
    # depicts fictional action/violence, and this app exists to give a
    # blind reader the same access a sighted reader already has.
    SAFETY_SETTINGS = [
        {"category": category, "threshold": "BLOCK_ONLY_HIGH"}
        for category in (
            "HARM_CATEGORY_HARASSMENT",
            "HARM_CATEGORY_HATE_SPEECH",
            "HARM_CATEGORY_SEXUALLY_EXPLICIT",
            "HARM_CATEGORY_DANGEROUS_CONTENT",
        )
    ]

    # Gemini 3 models reason before they answer, and the tokens they
    # spend doing it come out of the SAME allowance as the script.
    # Measured against real pages, reasoning took 3,000 to 5,700
    # tokens of an 8,000 allowance; at larger batch sizes that
    # leaves too little for the script and the reply arrives empty.
    # Capping it keeps the allowance for what the reader actually
    # gets. Every model offered accepts the setting, and the ones
    # that do not reason are unaffected by it.
    THINKING_BUDGET = 1024

    # Room above the script allowance, because a model may treat
    # the cap as a suggestion: one tested model spent 2,063 tokens
    # against a cap of 512. The headroom keeps that overspend out
    # of the script rather than letting it cut the script short.
    THINKING_HEADROOM = 4096

    # The lite models do not reason on their own, and sending them
    # the cap does not leave them as they were: it switches
    # reasoning on. Timed on the same five pages, 3.5 Flash-Lite
    # went from no reasoning at all and 6.3 seconds to 3,412
    # reasoning tokens and 13.7, and 3.1 Flash-Lite from 4.9
    # seconds to 8.0. They never had the problem the cap solves --
    # nothing of their allowance was being spent before the script
    # -- so they are left alone.
    NON_REASONING = ("flash-lite",)

    def reasons_before_answering(self):
        """False for a model that does not reason unless asked."""
        name = (self.model or "").lower()
        return not any(mark in name for mark in self.NON_REASONING)

    def __init__(self, api_key, model, max_tokens=8000):
        self.api_key = api_key
        self.model = model
        self.max_tokens = max_tokens
        # Cleared if a model ever rejects the setting, so the retry
        # goes out without it instead of failing the batch.
        self.send_thinking_config = True

    def _generation_config(self):
        """The ceiling, plus a cap on how much of it reasoning
        may take -- for the models that reason.

        maxOutputTokens covers reasoning and script together, so
        the ceiling sent is the script allowance plus the room
        reasoning is allowed. The reader's own max_tokens setting
        then means what it looks like it means: how long the
        script may be, rather than a figure reasoning can quietly
        spend first.
        """
        if not self.send_thinking_config or not self.reasons_before_answering():
            return {"maxOutputTokens": self.max_tokens}
        return {
            "maxOutputTokens": self.max_tokens + self.THINKING_HEADROOM,
            "thinkingConfig": {"thinkingBudget": self.THINKING_BUDGET},
        }

    def _build_payload(self, system_prompt, content):
        parts = []
        for block in content:
            if block["type"] == "text":
                parts.append({"text": block["text"]})
            elif block["type"] == "image":
                parts.append(
                    {
                        "inline_data": {
                            "mime_type": "image/jpeg",
                            "data": encode_image(block["path"]),
                        }
                    }
                )
        return {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": self._generation_config(),
            "safetySettings": self.SAFETY_SETTINGS,
        }

    @staticmethod
    def extract_text(data):
        """Pull the response text out of a generateContent JSON body."""
        feedback = data.get("promptFeedback", {})
        if feedback.get("blockReason"):
            raise ApiError(
                "Gemini blocked this batch of pages (reason: %s). Try "
                "processing again; if it persists, these pages may need a "
                "different model." % feedback["blockReason"]
            )
        candidates = data.get("candidates") or []
        if not candidates:
            raise ApiError("Gemini returned an empty response.", retryable=True)
        candidate = candidates[0]
        if candidate.get("finishReason") == "SAFETY":
            raise ApiError(
                "Gemini stopped mid-response on this batch for safety "
                "filtering. Try again, or switch model in Settings."
            )
        parts = candidate.get("content", {}).get("parts", [])
        text = "".join(part.get("text", "") for part in parts)
        if candidate.get("finishReason") == "MAX_TOKENS":
            # The allowance ran out. Asking again changes nothing,
            # so this is not retryable: it needs fewer pages per
            # request. The messages name only that, because it is the
            # only lever a reader has. There is no Max tokens control
            # in Settings, and the stored value is a floor anyway:
            # processor.py already raises it to fit the verbosity and
            # the batch size.
            if not text.strip():
                raise ApiError(
                    "Gemini used up this batch's token allowance "
                    "before writing any of the script. Lower Pages "
                    "per request in Settings."
                )
            raise ApiError(
                "Gemini ran out of its token allowance partway "
                "through this batch, so the script is incomplete. "
                "Lower Pages per request in Settings."
            )
        if not text.strip():
            raise ApiError("Gemini returned an empty response.", retryable=True)
        return text

    def request_scripts(self, system_prompt, content, cancel_check=None):
        import requests

        url = "%s/%s:generateContent" % (self.BASE_URL, self.model)
        headers = {
            "x-goog-api-key": self.api_key,
            "Content-Type": "application/json",
        }
        payload = self._build_payload(system_prompt, content)
        delay = self.INITIAL_BACKOFF
        last_error = None

        for attempt in range(1, self.MAX_ATTEMPTS + 1):
            if cancel_check and cancel_check():
                raise ApiError("Cancelled.")
            try:
                response = requests.post(url, headers=headers, json=payload, timeout=600)
            except requests.RequestException as error:
                last_error = "network error: %s. %s" % (error, NETWORK_HINT)
                if attempt == self.MAX_ATTEMPTS:
                    break
                self._wait(delay, cancel_check)
                delay *= 2
                continue

            if response.status_code == 200:
                try:
                    return self.extract_text(response.json())
                except ValueError:
                    raise ApiError("Gemini returned an unreadable response.")
                except ApiError as error:
                    # A 200 that carries no usable text is a hiccup, not
                    # a verdict on the pages: it answered, just with
                    # nothing in it. Worth asking again before giving up
                    # on the batch.
                    if not getattr(error, "retryable", False):
                        raise
                    last_error = str(error)
                    if attempt == self.MAX_ATTEMPTS:
                        break
                    self._wait(min(delay, 120), cancel_check)
                    delay *= 2
                    continue
            if response.status_code in (401, 403):
                raise ApiError(
                    "Gemini rejected the API key. Check the API keys for "
                    "this service in Settings: %s" % readable_error(response),
                    key_exhausted=True,
                )
            if response.status_code == 404:
                raise ApiError(
                    "Gemini does not have a model called '%s'. Use the "
                    "Refresh model list button in Settings to see what "
                    "your key can use." % self.model
                )
            if response.status_code == 400:
                detail = readable_error(response)
                if self.send_thinking_config and "thinking" in detail.lower():
                    # This model does not take the reasoning cap.
                    # Drop it and ask again rather than failing
                    # the batch over a setting we added.
                    self.send_thinking_config = False
                    payload = self._build_payload(system_prompt, content)
                    continue
                raise ApiError("Gemini rejected the request: %s" % detail)
            if response.status_code == 429:
                try:
                    body = response.json()
                except ValueError:
                    body = {}
                message, retry_seconds, is_daily = parse_gemini_429(body)
                diagnostics.write(
                    "api",
                    "rate limited",
                    service="gemini",
                    model=self.model,
                    daily=is_daily,
                    zero_allowance=gemini_allowance_is_zero(body),
                    retry_seconds=retry_seconds,
                )
                if gemini_allowance_is_zero(body):
                    # Not a quota that resets, so no reset time is
                    # given. This is a verdict on the model's tier,
                    # not a spent key quota, so trying every saved key
                    # would only repeat the same answer.
                    raise ApiError(
                        "This model is not available on your API key. "
                        "Choose another model in Settings."
                    )
                if is_daily:
                    raise ApiError(
                        "Gemini's daily free-tier quota for this model is "
                        "used up. It resets at midnight Pacific time; your "
                        "progress is saved, so use Process again after the "
                        "reset (or switch to a model with a higher daily "
                        "limit, like a flash-lite model). Google's "
                        "explanation: %s" % message,
                        key_exhausted=True,
                    )
                if self.rotate_on_rate_limit:
                    raise ApiError(
                        "Gemini is limiting how often this key may be used right now. %s" % message,
                        key_exhausted=True,
                    )
                last_error = "rate limit: %s. %s" % (message, http_hint(429))
                if attempt == self.MAX_ATTEMPTS:
                    break
                wait = max(delay, retry_seconds or 0)
                self._wait(min(wait, 120), cancel_check)
                delay *= 2
                continue
            if response.status_code in (500, 502, 503, 504, 529):
                last_error = "HTTP %d. %s" % (response.status_code, http_hint(response.status_code))
                if attempt == self.MAX_ATTEMPTS:
                    break
                self._wait(delay, cancel_check)
                delay *= 2
                continue
            raise ApiError(
                "Gemini request failed: HTTP %d. %s %s"
                % (response.status_code, readable_error(response), http_hint(response.status_code))
            )

        raise ApiError(
            "Request failed after %d attempts. Last error: %s. Your "
            "progress is saved; use Process again to resume." % (self.MAX_ATTEMPTS, last_error),
            key_exhausted=True,
        )


class AnthropicClient(_RetryMixin):
    """Anthropic Claude via the REST messages endpoint."""

    URL = "https://api.anthropic.com/v1/messages"
    VERSION_HEADER = "2023-06-01"
    SERVICE_NAME = "Claude"

    def __init__(self, api_key, model, max_tokens=8000):
        self.api_key = api_key
        self.model = model
        self.max_tokens = max_tokens

    def _build_payload(self, system_prompt, content):
        blocks = []
        for block in content:
            if block["type"] == "text":
                blocks.append({"type": "text", "text": block["text"]})
            elif block["type"] == "image":
                blocks.append(
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": "image/jpeg",
                            "data": encode_image(block["path"]),
                        },
                    }
                )
        return {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "system": system_prompt,
            "messages": [{"role": "user", "content": blocks}],
        }

    @staticmethod
    def extract_text(data):
        if data.get("stop_reason") == "refusal":
            raise ApiError("Claude declined to process this batch of pages.")
        text = "".join(
            block.get("text", "")
            for block in data.get("content", [])
            if block.get("type") == "text"
        )
        # A cut-off reply still parses: the pages that did arrive
        # would be saved and the rest lost without a word, and a
        # resume would skip them because they are recorded as done.
        # Asking again runs out at the same place, so this is not
        # retryable.
        if data.get("stop_reason") == "max_tokens":
            if not text.strip():
                raise ApiError(
                    "Claude used up this batch's token allowance "
                    "before writing any of the script. Lower Pages "
                    "per request in Settings."
                )
            raise ApiError(
                "Claude ran out of its token allowance partway "
                "through this batch, so the script is incomplete. "
                "Lower Pages per request in Settings."
            )
        if not text.strip():
            raise ApiError("Claude returned an empty response.", retryable=True)
        return text

    def request_scripts(self, system_prompt, content, cancel_check=None):
        import requests

        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": self.VERSION_HEADER,
            "content-type": "application/json",
        }
        payload = self._build_payload(system_prompt, content)
        delay = self.INITIAL_BACKOFF
        last_error = None

        for attempt in range(1, self.MAX_ATTEMPTS + 1):
            if cancel_check and cancel_check():
                raise ApiError("Cancelled.")
            try:
                response = requests.post(self.URL, headers=headers, json=payload, timeout=600)
            except requests.RequestException as error:
                last_error = "network error: %s. %s" % (error, NETWORK_HINT)
                if attempt == self.MAX_ATTEMPTS:
                    break
                self._wait(delay, cancel_check)
                delay *= 2
                continue

            if response.status_code == 200:
                try:
                    return self.extract_text(response.json())
                except ValueError:
                    raise ApiError("Claude returned an unreadable response.")
                except ApiError as error:
                    if not error.retryable:
                        raise
                    last_error = str(error)
                    if attempt == self.MAX_ATTEMPTS:
                        break
                    self._wait(min(delay, 120), cancel_check)
                    delay *= 2
                    continue
            if response.status_code in (401, 403):
                raise ApiError(
                    "Claude rejected the API key. Check the API keys for "
                    "this service in Settings: %s" % readable_error(response),
                    key_exhausted=True,
                )
            if response.status_code == 404:
                raise ApiError(
                    "Claude does not have a model called '%s'. Use the "
                    "Refresh model list button in Settings to see what "
                    "your key can use." % self.model
                )
            if response.status_code == 400:
                raise ApiError("Claude rejected the request: %s" % readable_error(response))
            if response.status_code in (429, 500, 502, 503, 504, 529):
                if response.status_code == 429 and self.rotate_on_rate_limit:
                    raise ApiError(
                        "Claude is limiting how often this key may be "
                        "used right now. %s" % readable_error(response),
                        key_exhausted=True,
                    )
                last_error = "HTTP %d. %s" % (response.status_code, http_hint(response.status_code))
                if response.status_code == 429:
                    last_error = "rate limit: %s. %s" % (readable_error(response), http_hint(429))
                if attempt == self.MAX_ATTEMPTS:
                    break
                wait = delay
                if response.status_code == 429:
                    try:
                        wait = max(delay, float(response.headers.get("retry-after")))
                    except (TypeError, ValueError):
                        pass
                self._wait(min(wait, 120), cancel_check)
                delay *= 2
                continue
            raise ApiError(
                "Claude request failed: HTTP %d. %s %s"
                % (response.status_code, readable_error(response), http_hint(response.status_code))
            )

        raise ApiError(
            "Request failed after %d attempts. Last error: %s. Your "
            "progress is saved; use Process again to resume." % (self.MAX_ATTEMPTS, last_error),
            key_exhausted=True,
        )


class OpenAIClient(_RetryMixin):
    """Any service speaking the OpenAI chat completions protocol.

    base_url points at the API root (ending in /v1). OpenAI itself is
    the default; OpenRouter, Groq, Mistral, and local servers such as
    Ollama or LM Studio all work by changing it.
    """

    DEFAULT_BASE_URL = "https://api.openai.com/v1"
    SERVICE_NAME = "OpenAI"

    def __init__(self, api_key, model, max_tokens=8000, base_url=None, service_name=None):
        self.SERVICE_NAME = service_name or self.SERVICE_NAME
        self.api_key = api_key
        self.model = model
        self.max_tokens = max_tokens
        self.base_url = (base_url or self.DEFAULT_BASE_URL).rstrip("/")

    @property
    def URL(self):
        return self.base_url + "/chat/completions"

    def _build_payload(self, system_prompt, content):
        parts = []
        for block in content:
            if block["type"] == "text":
                parts.append({"type": "text", "text": block["text"]})
            elif block["type"] == "image":
                parts.append(
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": "data:image/jpeg;base64," + encode_image(block["path"]),
                        },
                    }
                )
        return {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": parts},
            ],
            "max_completion_tokens": self.max_tokens,
        }

    def extract_text(self, data):
        choices = data.get("choices") or []
        if not choices:
            raise ApiError("%s returned an empty response." % self.SERVICE_NAME, retryable=True)
        choice = choices[0]
        if choice.get("finish_reason") == "content_filter":
            raise ApiError(
                "%s's content filter stopped this batch of "
                "pages. Try again, or switch model or service in "
                "Settings." % self.SERVICE_NAME
            )
        text = (choice.get("message") or {}).get("content") or ""
        # A cut-off reply still parses: the pages that did arrive
        # would be saved and the rest lost without a word, and a
        # resume would skip them because they are recorded as done.
        # Asking again runs out at the same place, so this is not
        # retryable.
        if choice.get("finish_reason") == "length":
            if not text.strip():
                raise ApiError(
                    "%s used up this batch's token "
                    "allowance before writing any of the script. "
                    "Lower Pages per request in Settings." % self.SERVICE_NAME
                )
            raise ApiError(
                "%s ran out of its token allowance partway "
                "through this batch, so the script is incomplete. "
                "Lower Pages per request in Settings." % self.SERVICE_NAME
            )
        if not text.strip():
            raise ApiError("%s returned an empty response." % self.SERVICE_NAME, retryable=True)
        return text

    def request_scripts(self, system_prompt, content, cancel_check=None):
        import requests

        headers = {
            "Authorization": "Bearer " + self.api_key,
            "Content-Type": "application/json",
        }
        payload = self._build_payload(system_prompt, content)
        delay = self.INITIAL_BACKOFF
        last_error = None

        for attempt in range(1, self.MAX_ATTEMPTS + 1):
            if cancel_check and cancel_check():
                raise ApiError("Cancelled.")
            try:
                response = requests.post(self.URL, headers=headers, json=payload, timeout=600)
            except requests.RequestException as error:
                last_error = "network error: %s. %s" % (error, NETWORK_HINT)
                if attempt == self.MAX_ATTEMPTS:
                    break
                self._wait(delay, cancel_check)
                delay *= 2
                continue

            if response.status_code == 200:
                try:
                    return self.extract_text(response.json())
                except ValueError:
                    raise ApiError("%s returned an unreadable response." % self.SERVICE_NAME)
                except ApiError as error:
                    if not error.retryable:
                        raise
                    last_error = str(error)
                    if attempt == self.MAX_ATTEMPTS:
                        break
                    self._wait(min(delay, 120), cancel_check)
                    delay *= 2
                    continue
            if response.status_code in (401, 403):
                # 403 is this key lacking access to the model or the
                # project, which another key may well have.
                raise ApiError(
                    "%s rejected the API key. Check the API keys for "
                    "this service in Settings: %s" % (self.SERVICE_NAME, readable_error(response)),
                    key_exhausted=True,
                )
            if response.status_code == 404:
                raise ApiError(
                    "%s does not have a model called '%s'. Use the "
                    "Refresh model list button in Settings to see what "
                    "your key can use." % (self.SERVICE_NAME, self.model)
                )
            if response.status_code == 400:
                raise ApiError(
                    "%s rejected the request: %s" % (self.SERVICE_NAME, readable_error(response))
                )
            if response.status_code == 429:
                try:
                    body = response.json()
                except ValueError:
                    body = {}
                info = parse_openai_429(body)
                message = info["message"]
                if info["insufficient"]:
                    advice = (
                        " Note that a ChatGPT Plus subscription does NOT include API "
                        "usage -- API credit is bought separately at platform.openai.com."
                    )
                    raise ApiError(
                        "Your %s account has no API credit, so requests can never succeed "
                        "until it is funded.%s %s's explanation: %s"
                        % (
                            self.SERVICE_NAME,
                            advice if self.SERVICE_NAME == "OpenAI" else "",
                            self.SERVICE_NAME,
                            message,
                        ),
                        key_exhausted=True,
                    )
                if info["request_too_large"]:
                    raise ApiError(
                        "A single batch of pages needs more tokens than "
                        "your %s account's per-minute limit allows for "
                        "model %s, so retrying cannot help. Lower Pages "
                        "per request in Settings (try 1 or 2 -- each page "
                        "image costs thousands of tokens), or use a model "
                        "with higher limits. %s's explanation: %s"
                        % (self.SERVICE_NAME, self.model, self.SERVICE_NAME, message)
                    )
                if info["is_daily"]:
                    raise ApiError(
                        "%s's daily limit for model %s on your account "
                        "is used up; it resets over the next 24 hours. "
                        "Your progress is saved -- use Process again "
                        "later, or switch model or service in Settings. "
                        "%s's explanation: %s"
                        % (self.SERVICE_NAME, self.model, self.SERVICE_NAME, message),
                        key_exhausted=True,
                    )
                if self.rotate_on_rate_limit:
                    raise ApiError(
                        "%s is limiting how often this key may be used "
                        "right now. %s" % (self.SERVICE_NAME, message),
                        key_exhausted=True,
                    )
                last_error = "rate limit: %s. %s" % (message, http_hint(429))
                if attempt == self.MAX_ATTEMPTS:
                    break
                retry_after = response.headers.get("Retry-After", "")
                try:
                    wait = max(delay, float(retry_after))
                except ValueError:
                    wait = delay
                self._wait(min(wait, 120), cancel_check)
                delay *= 2
                continue
            if response.status_code in (500, 502, 503, 504, 529):
                last_error = "HTTP %d. %s" % (response.status_code, http_hint(response.status_code))
                if attempt == self.MAX_ATTEMPTS:
                    break
                self._wait(delay, cancel_check)
                delay *= 2
                continue
            raise ApiError(
                "%s request failed: HTTP %d. %s %s"
                % (
                    self.SERVICE_NAME,
                    response.status_code,
                    readable_error(response),
                    http_hint(response.status_code),
                )
            )

        raise ApiError(
            "Request failed after %d attempts. Last error: %s. Your "
            "progress is saved; use Process again to resume." % (self.MAX_ATTEMPTS, last_error),
            key_exhausted=True,
        )


class OpenRouterClient(OpenAIClient):
    """OpenRouter: one key, many models, several of them free.

    Speaks the OpenAI protocol, so only the base URL differs. Model IDs
    ending in :free cost nothing.
    """

    DEFAULT_BASE_URL = "https://openrouter.ai/api/v1"
    SERVICE_NAME = "OpenRouter"


class RotatingClient:
    """Wraps a client class and a list of API keys.

    When a request fails in a way that is specific to the current key
    (quota used up, key rejected), the next key is tried automatically
    and the request is repeated. Keys are used in the order given and
    the rotation wraps around, so a run continues as long as any key
    still has capacity.

    Note that Gemini and OpenAI enforce quotas per project rather
    than per key: Google's documentation says rate limits "are
    applied per project, not per API key". Several keys made in one
    project therefore draw on one pool, while keys from separate
    projects have separate quotas and rotate usefully -- including
    projects under the same account, which do not need separate
    Google accounts.
    """

    def __init__(self, client_class, api_keys, model, max_tokens=8000):
        self.client_class = client_class
        self.api_keys = list(api_keys)
        self.model = model
        self.max_tokens = max_tokens
        self.index = 0
        self.on_key_switch = None  # optional callable(new_index, total, reason)
        self.retry_overrides = {}  # see set_retry_limits
        self._cache = {}

    def _client_for(self, index):
        if index not in self._cache:
            client = self.client_class(self.api_keys[index], self.model, max_tokens=self.max_tokens)
            for attribute, value in self.retry_overrides.items():
                setattr(client, attribute, value)
            self._cache[index] = client
        return self._cache[index]

    def request_scripts(self, system_prompt, content, cancel_check=None):
        """Ask each key in turn, then wait if they are all limited.

        Two passes, because the two failures want opposite responses.
        A key that is rate limited right now is best abandoned at once:
        another project's key answers immediately, whereas waiting
        several minutes leaves every other key idle. But if every key
        is limited there is nowhere to go, and waiting is the only
        thing left -- so the second pass restores the ordinary
        wait-and-retry behaviour.
        """
        problems = []
        if len(self.api_keys) > 1:
            answer = self._try_each_key(
                system_prompt, content, cancel_check, problems, hand_back_rate_limits=True
            )
            if answer is not None:
                return answer
        answer = self._try_each_key(
            system_prompt,
            content,
            cancel_check,
            problems,
            hand_back_rate_limits=False,
            keys_to_try=1,
        )
        if answer is not None:
            return answer
        raise ApiError(
            "All %d API keys for this service are unavailable. Keys "
            "from the same project share one quota; keys from separate "
            "projects have their own. Details -- %s" % (len(self.api_keys), " | ".join(problems))
        )

    def _try_each_key(
        self,
        system_prompt,
        content,
        cancel_check,
        problems,
        hand_back_rate_limits,
        keys_to_try=None,
    ):
        """One sweep through the keys. Returns the reply, or None if
        every key tried refused in a way another key might survive."""
        rounds = keys_to_try or len(self.api_keys)
        for attempt in range(rounds):
            client = self._client_for(self.index)
            client.rotate_on_rate_limit = hand_back_rate_limits
            try:
                return client.request_scripts(system_prompt, content, cancel_check=cancel_check)
            except ApiError as error:
                if not getattr(error, "key_exhausted", False):
                    raise  # not key-specific (cancelled, bad request, ...)
                problems.append("key %d: %s" % (self.index + 1, error))
                if len(self.api_keys) == 1:
                    raise
                self.index = (self.index + 1) % len(self.api_keys)
                if attempt < rounds - 1 and self.on_key_switch:
                    self.on_key_switch(self.index + 1, len(self.api_keys), str(error))
        return None


def set_retry_limits(client, max_attempts, initial_backoff):
    """Give a client a different retry policy, including every per-key
    client inside a RotatingClient. Interactive callers use a shorter
    policy than batch processing does.
    """
    if isinstance(client, RotatingClient):
        client.retry_overrides = {"MAX_ATTEMPTS": max_attempts, "INITIAL_BACKOFF": initial_backoff}
        for cached in client._cache.values():
            cached.MAX_ATTEMPTS = max_attempts
            cached.INITIAL_BACKOFF = initial_backoff
    else:
        client.MAX_ATTEMPTS = max_attempts
        client.INITIAL_BACKOFF = initial_backoff
    return client


# ---------------------------------------------------------------------------
# Live model lists, used by the Refresh button in Settings. The parsers
# are pure functions so they can be tested without network access.
# ---------------------------------------------------------------------------

# Families that clearly cannot read manga pages. Exclusion rather than
# positive vision detection, so a capable model is never hidden. The
# settings box stays editable, so an excluded model can still be typed.
_GEMINI_EXCLUDE = ("embedding", "tts", "image-generation", "audio", "moderation")


def _version_key(name):
    """Sort key that compares version numbers as numbers.

    A plain string sort puts "gemini-3.9-flash" above
    "gemini-3.10-flash", because "9" sorts after "1". Splitting
    the digit runs out and comparing those as integers orders a
    list the way a reader expects, newest first.

    Splitting on digits alternates text and number, so two keys
    always compare text against text and number against number.
    """
    return [int(part) if part.isdigit() else part for part in re.split(r"(\d+)", name)]


def parse_gemini_model_list(data):
    models = []
    for entry in data.get("models", []):
        if "generateContent" not in entry.get("supportedGenerationMethods", []):
            continue
        name = entry.get("name", "")
        if name.startswith("models/"):
            name = name[len("models/") :]
        lowered = name.lower()
        if any(word in lowered for word in _GEMINI_EXCLUDE):
            continue
        if name.startswith("gemini"):
            models.append(name)
    return sorted(set(models), key=_version_key, reverse=True)


_OPENAI_EXCLUDE = (
    "embedding",
    "whisper",
    "tts",
    "dall-e",
    "audio",
    "realtime",
    "moderation",
    "image",
    "transcribe",
    "davinci",
    "babbage",
    "codex",
    "search",
)


def parse_openai_model_list(data):
    models = []
    for entry in data.get("data", []):
        model_id = entry.get("id", "")
        lowered = model_id.lower()
        if any(word in lowered for word in _OPENAI_EXCLUDE):
            continue
        if lowered.startswith(("gpt", "o1", "o3", "o4", "chatgpt")):
            models.append(model_id)
    return sorted(set(models), key=_version_key, reverse=True)


def parse_openai_compatible_model_list(data):
    """Parse an OpenAI-style /models response.

    Used for OpenRouter and any custom OpenAI-compatible endpoint, where
    model IDs look like "google/gemma-4-31b-it:free" rather than "gpt-*",
    so the OpenAI name filter does not apply.

    A model that says what it takes as input is left out when that is not
    images. One that says nothing is kept, since silence is not proof of
    absence. The same goes for the type some services give, such as image
    or audio. Free models are listed first.
    """
    models = []
    # Together sends the list itself, others wrap it.
    for entry in data if isinstance(data, list) else data.get("data", []):
        model_id = entry.get("id", "")
        if not model_id or entry.get("type", "chat") not in ("chat", "model"):
            continue
        modalities = (entry.get("architecture") or {}).get("input_modalities")
        if modalities and "image" not in modalities:
            continue
        models.append(model_id)
    models = sorted(set(models))
    free = [m for m in models if m.endswith(":free")]
    rest = [m for m in models if not m.endswith(":free")]
    return free + rest


def parse_anthropic_model_list(data):
    models = [entry.get("id", "") for entry in data.get("data", []) if entry.get("id")]
    return sorted(set(models), key=_version_key, reverse=True)


def check_keys(service, api_keys, base_url="", fetch=None):
    """Try each key against the service's own list-models endpoint.

    Returns one result per key, in the order they are saved:
    {"position": 1, "working": True, "detail": "42 models"}.

    The key itself is never returned or logged -- a reader reads
    these out loud, and a position is enough to find the bad line.
    Listing models costs nothing and uses no generation quota, so a
    key that is simply out of quota for processing still reports as
    working here; what this catches is a key that is wrong, revoked,
    or has no access to the service.

    `fetch` is for tests.
    """
    fetch = fetch or fetch_models
    results = []
    for position, api_key in enumerate(api_keys, start=1):
        if not (api_key or "").strip():
            results.append({"position": position, "working": False, "detail": "empty"})
            continue
        try:
            models = fetch(service, api_key, base_url=base_url)
        except ApiError as error:
            results.append({"position": position, "working": False, "detail": str(error)})
        except Exception as error:  # network down, bad URL, ...
            results.append(
                {
                    "position": position,
                    "working": False,
                    "detail": "%s: %s" % (type(error).__name__, error),
                }
            )
        else:
            results.append(
                {"position": position, "working": True, "detail": "%d models" % len(models)}
            )
    return results


def describe_key_check(results):
    """The check results as lines a screen reader can read out.

    The wording says "accepted" rather than "working" because that is
    all this can establish. Listing models uses no generation quota, so
    a key with nothing left for the day is accepted here exactly as a
    fresh one is; saying it was working invited the reading that it had
    quota.
    """
    if not results:
        return "No API keys are saved for this service."
    lines = []
    for result in results:
        lines.append(
            "Key %d: %s. %s"
            % (
                result["position"],
                "accepted" if result["working"] else "not accepted",
                result["detail"],
            )
        )
    accepted = sum(1 for r in results if r["working"])
    lines.insert(
        0,
        "%d of %d keys accepted. This does not check how "
        "much quota a key has left." % (accepted, len(results)),
    )
    return "\n".join(lines)


def fetch_models(service, api_key, base_url=""):
    """Query the service's own list-models endpoint. Returns model IDs.

    `api_key` is a single key (the first configured for the service);
    model availability is the same across keys of one account, so one is
    enough to list them. `base_url` is required for a custom
    OpenAI-compatible service and ignored otherwise.
    """
    import requests

    if not api_key:
        raise ApiError("Enter the API key for this service first, then refresh the model list.")
    try:
        if service == "openrouter":
            response = requests.get(
                "https://openrouter.ai/api/v1/models",
                headers={"Authorization": "Bearer " + api_key},
                timeout=30,
            )
            parser = parse_openai_compatible_model_list
        elif service == "custom":
            if not base_url.strip():
                raise ApiError(
                    "Enter the endpoint URL for this service first, then refresh the model list."
                )
            response = requests.get(
                base_url.strip().rstrip("/") + "/models",
                headers={"Authorization": "Bearer " + api_key},
                timeout=30,
            )
            parser = parse_openai_compatible_model_list
        elif service == "gemini":
            response = requests.get(
                "https://generativelanguage.googleapis.com/v1beta/models?pageSize=200",
                headers={"x-goog-api-key": api_key},
                timeout=30,
            )
            parser = parse_gemini_model_list
        elif service == "openai":
            response = requests.get(
                "https://api.openai.com/v1/models",
                headers={"Authorization": "Bearer " + api_key},
                timeout=30,
            )
            parser = parse_openai_model_list
        elif service == "anthropic":
            response = requests.get(
                "https://api.anthropic.com/v1/models?limit=100",
                headers={"x-api-key": api_key, "anthropic-version": "2023-06-01"},
                timeout=30,
            )
            parser = parse_anthropic_model_list
        else:
            raise ApiError("Unknown service: %s" % service)
    except requests.RequestException as error:
        raise ApiError("Could not reach the service: %s" % error)

    if response.status_code in (401, 403):
        raise ApiError("The service rejected the API key. %s" % http_hint(response.status_code))
    if response.status_code != 200:
        raise ApiError(
            "The service returned HTTP %d: %s %s"
            % (response.status_code, readable_error(response), http_hint(response.status_code))
        )
    try:
        models = parser(response.json())
    except ValueError:
        raise ApiError("The service returned an unreadable model list.")
    if not models:
        raise ApiError("The service returned no usable models.")
    return models


MISSING_KEY_MESSAGES = {
    "gemini": (
        "No Gemini API key is set. Get a free key at aistudio.google.com and enter it in Settings."
    ),
    "openrouter": (
        "No OpenRouter API key is set. Sign up free at "
        "openrouter.ai (no credit card needed), create a key, "
        "and enter it in Settings."
    ),
    "anthropic": ("No Claude API key is set. Enter one in Settings, or switch the AI service."),
    "openai": ("No OpenAI API key is set. Enter one in Settings, or switch the AI service."),
    "custom": (
        "No API key is set for this service. Enter one in Settings, or switch the AI service."
    ),
}


def service_clients():
    """Map service name to client class. Built on demand so this module
    never depends on the order the classes appear in the file."""
    return {
        "gemini": GeminiClient,
        "anthropic": AnthropicClient,
        "openai": OpenAIClient,
        "openrouter": OpenRouterClient,
        "custom": OpenAIClient,
    }


def create_client(settings):
    """Build a rotating client for the configured service."""
    clients = service_clients()
    provider = settings.get("provider", "gemini")
    if provider not in clients:
        provider = "gemini"
    keys = api_keys.for_service(settings, provider)
    if not keys:
        variable = catalog.key_variable(provider, settings.get("custom_base_url") or "")
        raise ApiError(
            "%s Or put it in the environment variable %s and start the app again."
            % (MISSING_KEY_MESSAGES[provider], variable)
        )
    model = settings.get("%s_model" % provider)
    if not model:
        raise ApiError(
            "No model is set for this service. Enter one in Settings, or use Refresh model list."
        )
    client_class = clients[provider]
    if provider == "custom":
        base_url = (settings.get("custom_base_url") or "").strip()
        if not base_url:
            raise ApiError(
                "This service needs an endpoint URL. Enter it in Settings "
                "(for example https://api.groq.com/openai/v1)."
            )
        client_class = functools.partial(
            OpenAIClient, base_url=base_url, service_name=catalog.name(provider, base_url)
        )
    return RotatingClient(
        client_class, keys, model, max_tokens=int(settings.get("max_tokens", 8000))
    )

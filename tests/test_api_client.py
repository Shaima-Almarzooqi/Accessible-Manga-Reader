import json
import os
import sys
import types
import unittest

from core import app_settings
from core.services import catalog
from tests.helpers import api_client_module, make_test_image


class TestProviderClients(unittest.TestCase):
    def test_build_content_is_provider_neutral(self):
        from core import api_client

        content = api_client.build_content(
            [3, 4], ["/tmp/a.jpg", "/tmp/b.jpg"], "instructions here"
        )
        self.assertEqual(content[0], {"type": "text", "text": "Page 3:"})
        self.assertEqual(content[1], {"type": "image", "path": "/tmp/a.jpg"})
        self.assertEqual(content[-1]["text"], "instructions here")

    def test_gemini_payload_structure(self):
        import tempfile

        from core import api_client

        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as f:
            make_test_image(10, 10).save(f, "JPEG")
            image_path = f.name
        try:
            client = api_client.GeminiClient("key", "gemini-3.6-flash", max_tokens=1234)
            content = api_client.build_content([1], [image_path], "go")
            payload = client._build_payload("system text", content)
            self.assertEqual(payload["system_instruction"]["parts"][0]["text"], "system text")
            parts = payload["contents"][0]["parts"]
            self.assertEqual(parts[0]["text"], "Page 1:")
            self.assertEqual(parts[1]["inline_data"]["mime_type"], "image/jpeg")
            self.assertTrue(parts[1]["inline_data"]["data"])
            # The ceiling covers reasoning and script together, so
            # it is the script allowance plus the room reasoning is
            # allowed -- not the bare setting, which reasoning would
            # otherwise eat into.
            generation = payload["generationConfig"]
            self.assertEqual(generation["maxOutputTokens"], 1234 + client.THINKING_HEADROOM)
            self.assertEqual(generation["thinkingConfig"]["thinkingBudget"], client.THINKING_BUDGET)
            self.assertEqual(len(payload["safetySettings"]), 4)
        finally:
            os.unlink(image_path)

    def test_gemini_extract_text_success(self):
        from core import api_client

        data = {
            "candidates": [
                {"content": {"parts": [{"text": "=== PAGE 1 ==="}, {"text": "\nPanel 1: hi."}]}}
            ]
        }
        self.assertEqual(api_client.GeminiClient.extract_text(data), "=== PAGE 1 ===\nPanel 1: hi.")

    def test_gemini_extract_text_blocked(self):
        from core import api_client

        with self.assertRaises(api_client.ApiError):
            api_client.GeminiClient.extract_text({"promptFeedback": {"blockReason": "SAFETY"}})

    def test_gemini_extract_text_safety_stop(self):
        from core import api_client

        with self.assertRaises(api_client.ApiError):
            api_client.GeminiClient.extract_text(
                {"candidates": [{"finishReason": "SAFETY", "content": {"parts": []}}]}
            )

    def test_gemini_extract_text_empty(self):
        from core import api_client

        with self.assertRaises(api_client.ApiError):
            api_client.GeminiClient.extract_text({"candidates": []})

    def test_factory_requires_key(self):
        from core import api_client

        settings = dict(app_settings.DEFAULTS)
        with self.assertRaises(api_client.ApiError):
            api_client.create_client(settings)  # no gemini keys set
        settings["provider"] = "anthropic"
        with self.assertRaises(api_client.ApiError):
            api_client.create_client(settings)  # no anthropic keys set

    def test_factory_returns_rotating_gemini_client(self):
        from core import api_client

        settings = dict(app_settings.DEFAULTS)
        settings["gemini_api_keys"] = ["abc"]
        client = api_client.create_client(settings)
        self.assertIsInstance(client, api_client.RotatingClient)
        self.assertIs(client.client_class, api_client.GeminiClient)
        self.assertEqual(client.model, "gemini-3.6-flash")


class TestGeminiThinkingBudget(unittest.TestCase):
    """Gemini 3 models reason before answering, and those tokens come
    out of the same allowance as the script.

    Measured against real pages at the app's own 8000 allowance:
    reasoning took 3129 tokens on one page and 5721 on eight, leaving
    too little for the script. Capping reasoning fixed the models that
    were returning nothing.
    """

    def _client(self, max_tokens=8000):
        from core import api_client

        return api_client.GeminiClient("key", "gemini-3.8-flash", max_tokens=max_tokens)

    def test_reasoning_is_capped(self):
        config_sent = self._client()._generation_config()
        self.assertEqual(
            config_sent["thinkingConfig"]["thinkingBudget"], self._client().THINKING_BUDGET
        )

    def test_the_ceiling_leaves_the_whole_allowance_for_the_script(self):
        # The ceiling covers reasoning and script together, so sending
        # the bare setting would let reasoning eat the script's share.
        client = self._client(8000)
        self.assertEqual(
            client._generation_config()["maxOutputTokens"], 8000 + client.THINKING_HEADROOM
        )

    def test_there_is_room_for_a_model_that_overspends(self):
        # One tested model spent 2063 tokens against a cap of 512, so
        # the headroom has to absorb more than the cap itself.
        client = self._client()
        self.assertGreater(client.THINKING_HEADROOM, client.THINKING_BUDGET)

    def test_a_model_that_refuses_the_cap_is_still_usable(self):
        # Every model offered accepted it when tested, but refusing it
        # must cost the reader a retry, not the batch.
        client = self._client()
        client.send_thinking_config = False
        config_sent = client._generation_config()
        self.assertNotIn("thinkingConfig", config_sent)
        self.assertEqual(config_sent["maxOutputTokens"], 8000)


class TestTheLiteModelsAreNotMadeToReason(unittest.TestCase):
    """Sending the cap to a model that does not reason does not leave
    it as it was -- it switches reasoning on.

    Timed on the same five pages: 3.5 Flash-Lite went from no
    reasoning tokens at all and 6.3 seconds to 3,412 reasoning tokens
    and 13.7, and 3.1 Flash-Lite from 4.9 seconds to 8.0. Neither ever
    had the problem the cap solves, so neither is sent it.
    """

    def _config(self, model):
        from core import api_client

        return api_client.GeminiClient("key", model, 8000)

    def test_the_lite_models_are_sent_the_plain_ceiling(self):
        for model in ("gemini-3.5-flash-lite", "gemini-3.1-flash-lite"):
            sent = self._config(model)._generation_config()
            self.assertNotIn("thinkingConfig", sent)
            self.assertEqual(8000, sent["maxOutputTokens"])

    def test_the_reasoning_models_still_get_the_cap(self):
        for model in (
            "gemini-3.8-flash",
            "gemini-3.7-flash",
            "gemini-3.6-flash",
            "gemini-3.5-flash",
        ):
            sent = self._config(model)._generation_config()
            self.assertIn("thinkingConfig", sent)

    def test_every_offered_model_is_classified(self):
        # A model added to the list later is treated as reasoning
        # until measured, which is the safe way round: the cap costs
        # a reasoning model nothing it needed.
        for model in catalog.SERVICES["gemini"].models.suggested:
            client = self._config(model)
            self.assertEqual("lite" in model, not client.reasons_before_answering())

    def test_the_decision_is_made_on_the_name_in_any_case(self):
        self.assertFalse(self._config("GEMINI-3.5-FLASH-LITE").reasons_before_answering())


class TestGeminiRunningOutOfTokens(unittest.TestCase):
    """Running out of allowance used to be reported as an empty
    response and retried, which could never succeed: the same request
    runs out at the same place every time."""

    def _extract(self, finish, text):
        from core import api_client

        parts = [{"text": text}] if text else []
        return api_client.GeminiClient.extract_text(
            {"candidates": [{"finishReason": finish, "content": {"parts": parts}}]}
        )

    def test_running_out_before_writing_anything_says_so(self):
        from core import api_client

        with self.assertRaises(api_client.ApiError) as caught:
            self._extract("MAX_TOKENS", "")
        self.assertIn("allowance", str(caught.exception))

    def test_running_out_partway_says_the_script_is_incomplete(self):
        from core import api_client

        with self.assertRaises(api_client.ApiError) as caught:
            self._extract("MAX_TOKENS", "=== PAGE 1 ===\nPanel 1: hi.")
        self.assertIn("incomplete", str(caught.exception))

    def test_it_is_not_retried(self):
        # Asking again changes nothing, so retrying only makes the
        # reader wait longer for the same failure.
        from core import api_client

        for text in ("", "=== PAGE 1 ===\nPanel 1: hi."):
            with self.assertRaises(api_client.ApiError) as caught:
                self._extract("MAX_TOKENS", text)
            self.assertFalse(getattr(caught.exception, "retryable", False), text)

    def test_it_points_at_the_setting_that_helps(self):
        # Only Pages per request. There is no Max tokens control in
        # Settings, and the stored value is a floor that processor.py
        # already raises to fit the batch, so naming it sent readers
        # looking for something that is not there and would not have
        # helped if it were.
        from core import api_client

        for text in ("", "=== PAGE 1 ===\nPanel 1: hi."):
            with self.assertRaises(api_client.ApiError) as caught:
                self._extract("MAX_TOKENS", text)
            message = str(caught.exception)
            self.assertIn("Pages per request", message)
            self.assertNotIn("Max tokens", message)

    def test_an_ordinary_empty_response_is_still_retried(self):
        # A 200 carrying nothing, with no reason given, is a hiccup
        # worth asking about again.
        from core import api_client

        with self.assertRaises(api_client.ApiError) as caught:
            self._extract("STOP", "")
        self.assertTrue(getattr(caught.exception, "retryable", False))

    def test_a_finished_script_is_returned_unchanged(self):
        self.assertEqual(self._extract("STOP", "=== PAGE 1 ==="), "=== PAGE 1 ===")


class TestClaudeAndChatGPTRunningOutOfTokens(unittest.TestCase):
    """Gemini reported a cut-off reply; these two did not.

    A truncated script still parses, so the pages that arrived were
    saved and the rest vanished without a message -- and because
    those pages are recorded as done, resuming the book skipped
    them. A blind reader cannot see a chapter that simply stops.
    """

    def _claude(self, stop_reason, text):
        from core import api_client

        blocks = [{"type": "text", "text": text}] if text else []
        return api_client.AnthropicClient.extract_text(
            {"stop_reason": stop_reason, "content": blocks}
        )

    def _openai(self, finish_reason, text):
        from core import api_client

        return api_client.OpenAIClient.extract_text(
            {"choices": [{"finish_reason": finish_reason, "message": {"content": text}}]}
        )

    def test_claude_running_out_partway_is_reported(self):
        from core import api_client

        with self.assertRaises(api_client.ApiError) as caught:
            self._claude("max_tokens", "=== PAGE 1 ===\nPanel 1: hi.")
        self.assertIn("incomplete", str(caught.exception))
        self.assertIn("Pages per request", str(caught.exception))

    def test_claude_running_out_before_writing_is_reported(self):
        from core import api_client

        with self.assertRaises(api_client.ApiError) as caught:
            self._claude("max_tokens", "")
        self.assertIn("allowance", str(caught.exception))

    def test_chatgpt_running_out_partway_is_reported(self):
        from core import api_client

        with self.assertRaises(api_client.ApiError) as caught:
            self._openai("length", "=== PAGE 1 ===\nPanel 1: hi.")
        self.assertIn("incomplete", str(caught.exception))
        self.assertIn("Pages per request", str(caught.exception))

    def test_chatgpt_running_out_before_writing_is_reported(self):
        from core import api_client

        with self.assertRaises(api_client.ApiError) as caught:
            self._openai("length", "")
        self.assertIn("allowance", str(caught.exception))

    def test_neither_is_retried(self):
        # The same request runs out at the same place, so a retry
        # only makes the reader wait for the same failure.
        from core import api_client

        for call, reason in ((self._claude, "max_tokens"), (self._openai, "length")):
            for text in ("", "=== PAGE 1 ===\nPanel 1: hi."):
                with self.assertRaises(api_client.ApiError) as caught:
                    call(reason, text)
                self.assertFalse(getattr(caught.exception, "retryable", False))

    def test_a_finished_script_is_returned_unchanged(self):
        script = "=== PAGE 1 ===\nPanel 1 (top): A boy runs."
        self.assertEqual(script, self._claude("end_turn", script))
        self.assertEqual(script, self._openai("stop", script))

    def test_an_empty_reply_with_no_reason_still_says_empty(self):
        from core import api_client

        for call, reason in ((self._claude, "end_turn"), (self._openai, "stop")):
            with self.assertRaises(api_client.ApiError) as caught:
                call(reason, "")
            self.assertIn("empty", str(caught.exception))


class TestOpenAIClient(unittest.TestCase):
    def test_payload_structure(self):
        import tempfile

        from core import api_client

        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as f:
            make_test_image(10, 10).save(f, "JPEG")
            image_path = f.name
        try:
            client = api_client.OpenAIClient("key", "gpt-5.1", max_tokens=2222)
            content = api_client.build_content([1], [image_path], "go")
            payload = client._build_payload("system text", content)
            self.assertEqual(payload["messages"][0]["role"], "system")
            self.assertEqual(payload["messages"][0]["content"], "system text")
            parts = payload["messages"][1]["content"]
            self.assertEqual(parts[0]["text"], "Page 1:")
            self.assertTrue(parts[1]["image_url"]["url"].startswith("data:image/jpeg;base64,"))
            self.assertEqual(payload["max_completion_tokens"], 2222)
        finally:
            os.unlink(image_path)

    def test_extract_text_success(self):
        from core import api_client

        data = {"choices": [{"message": {"content": "=== PAGE 1 ==="}, "finish_reason": "stop"}]}
        self.assertEqual(api_client.OpenAIClient.extract_text(data), "=== PAGE 1 ===")

    def test_extract_text_content_filter(self):
        from core import api_client

        with self.assertRaises(api_client.ApiError):
            api_client.OpenAIClient.extract_text(
                {"choices": [{"message": {"content": ""}, "finish_reason": "content_filter"}]}
            )

    def test_factory_returns_openai_client(self):
        from core import api_client

        settings = dict(app_settings.DEFAULTS)
        settings["provider"] = "openai"
        settings["openai_api_keys"] = ["abc"]
        client = api_client.create_client(settings)
        self.assertIs(client.client_class, api_client.OpenAIClient)


class TestModelListParsers(unittest.TestCase):
    def test_gemini_parser_filters_and_strips(self):
        from core import api_client

        data = {
            "models": [
                {
                    "name": "models/gemini-3-flash-preview",
                    "supportedGenerationMethods": ["generateContent"],
                },
                {
                    "name": "models/gemini-embedding-001",
                    "supportedGenerationMethods": ["embedContent"],
                },
                {"name": "models/imagen-4", "supportedGenerationMethods": ["generateContent"]},
            ]
        }
        self.assertEqual(api_client.parse_gemini_model_list(data), ["gemini-3-flash-preview"])

    def test_gemini_parser_excludes_non_vision_families(self):
        """Families that cannot read pages are hidden from the dropdown
        even when they support generateContent."""
        from core import api_client

        data = {
            "models": [
                {
                    "name": "models/gemini-2.5-flash",
                    "supportedGenerationMethods": ["generateContent"],
                },
                {
                    "name": "models/gemini-2.5-pro",
                    "supportedGenerationMethods": ["generateContent"],
                },
                {
                    "name": "models/gemini-2.5-flash-preview-tts",
                    "supportedGenerationMethods": ["generateContent"],
                },
                {
                    "name": "models/gemini-2.0-flash-preview-image-generation",
                    "supportedGenerationMethods": ["generateContent"],
                },
                {
                    "name": "models/gemini-2.5-flash-native-audio-dialog",
                    "supportedGenerationMethods": ["generateContent"],
                },
                {
                    "name": "models/gemini-embedding-exp",
                    "supportedGenerationMethods": ["generateContent"],
                },
            ]
        }
        self.assertEqual(
            api_client.parse_gemini_model_list(data), ["gemini-2.5-pro", "gemini-2.5-flash"]
        )

    def test_openai_parser_excludes_non_chat(self):
        from core import api_client

        data = {
            "data": [
                {"id": "gpt-5.1"},
                {"id": "whisper-1"},
                {"id": "text-embedding-3-large"},
                {"id": "dall-e-3"},
                {"id": "gpt-4o"},
            ]
        }
        models = api_client.parse_openai_model_list(data)
        self.assertIn("gpt-5.1", models)
        self.assertIn("gpt-4o", models)
        self.assertNotIn("whisper-1", models)
        self.assertNotIn("dall-e-3", models)

    def test_openai_parser_excludes_non_vision_families(self):
        """Audio, TTS, image-generation and moderation variants are
        hidden; ordinary chat/vision models remain."""
        from core import api_client

        data = {
            "data": [
                {"id": "gpt-4o"},
                {"id": "gpt-4o-audio-preview"},
                {"id": "gpt-4o-mini-tts"},
                {"id": "gpt-4o-transcribe"},
                {"id": "gpt-image-1"},
                {"id": "gpt-4o-realtime-preview"},
                {"id": "omni-moderation-latest"},
                {"id": "o3"},
            ]
        }
        models = api_client.parse_openai_model_list(data)
        self.assertEqual(sorted(models), ["gpt-4o", "o3"])

    def test_anthropic_parser(self):
        from core import api_client

        data = {"data": [{"id": "claude-sonnet-4-6"}, {"id": "claude-opus-4-8"}]}
        models = api_client.parse_anthropic_model_list(data)
        self.assertEqual(models, ["claude-sonnet-4-6", "claude-opus-4-8"])


class Test429Parsing(unittest.TestCase):
    def test_gemini_daily_quota_detected(self):
        from core import api_client

        body = {
            "error": {
                "message": "You exceeded your current quota.",
                "details": [
                    {
                        "@type": "type.googleapis.com/google.rpc.QuotaFailure",
                        "violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel"}],
                    },
                    {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "37s"},
                ],
            }
        }
        message, retry_seconds, is_daily = api_client.parse_gemini_429(body)
        self.assertTrue(is_daily)
        self.assertEqual(retry_seconds, 37.0)
        self.assertIn("exceeded", message)

    def test_gemini_per_minute_quota_is_retryable(self):
        from core import api_client

        body = {
            "error": {
                "message": "Resource has been exhausted.",
                "details": [
                    {
                        "@type": "type.googleapis.com/google.rpc.QuotaFailure",
                        "violations": [{"quotaId": "GenerateRequestsPerMinutePerProject"}],
                    },
                ],
            }
        }
        _message, _retry, is_daily = api_client.parse_gemini_429(body)
        self.assertFalse(is_daily)

    def test_a_model_the_key_cannot_use_is_not_a_daily_quota(self):
        """A paid-only model answers a free-tier key with "limit: 0".

        That allowance never refills, so telling a reader it resets
        overnight sends them round the same loop every day.
        """
        from core import api_client

        body = {
            "error": {
                "code": 429,
                "message": (
                    "Quota exceeded for metric: "
                    "generativelanguage.googleapis.com/"
                    "generate_content_free_tier_requests, limit: 0, "
                    "model: gemini-4-argon, description: Generate content "
                    "requests per day limit exceeded on Free Tier."
                ),
                "details": [
                    {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "47837s"}
                ],
            }
        }
        self.assertTrue(api_client.gemini_allowance_is_zero(body))

    def test_a_model_with_zero_allowance_does_not_try_every_key(self):
        """Zero allowance describes the model tier, not a spent key."""
        from core import api_client

        body = {
            "error": {
                "code": 429,
                "message": (
                    "Quota exceeded for metric: "
                    "generate_content_free_tier_requests, limit: 0, "
                    "model: gemini-4-argon."
                ),
            }
        }

        class FakeResponse:
            status_code = 429
            headers = {}
            text = json.dumps(body)

            def json(self):
                return body

        real_requests = sys.modules.get("requests")
        fake = types.ModuleType("requests")
        calls = []

        def post(*args, **kwargs):
            calls.append(kwargs["headers"]["x-goog-api-key"])
            return FakeResponse()

        fake.post = post
        sys.modules["requests"] = fake
        try:
            client = api_client.RotatingClient(
                api_client.GeminiClient,
                ["key%d" % number for number in range(1, 7)],
                "gemini-4-argon",
            )
            switches = []
            client.on_key_switch = lambda *args: switches.append(args)
            with self.assertRaises(api_client.ApiError) as caught:
                client.request_scripts("system", [])
        finally:
            if real_requests is None:
                sys.modules.pop("requests", None)
            else:
                sys.modules["requests"] = real_requests

        self.assertEqual(calls, ["key1"])
        self.assertEqual(switches, [])
        self.assertEqual(
            str(caught.exception),
            "This model is not available on your API key. Choose another model in Settings.",
        )
        self.assertNotIn("All 6 API keys", str(caught.exception))

    def test_a_zero_quota_value_counts_too(self):
        from core import api_client

        body = {
            "error": {
                "code": 429,
                "message": "Quota exceeded.",
                "details": [
                    {
                        "@type": "type.googleapis.com/google.rpc.QuotaFailure",
                        "violations": [{"quotaValue": "0", "description": "no allowance"}],
                    }
                ],
            }
        }
        self.assertTrue(api_client.gemini_allowance_is_zero(body))

    def test_an_ordinary_daily_quota_is_not_mistaken_for_zero(self):
        # limit: 250 is a real allowance that has been spent, and it
        # does reset overnight.
        from core import api_client

        body = {
            "error": {
                "code": 429,
                "message": (
                    "Quota exceeded for metric: "
                    "generate_content_free_tier_requests, limit: 250, "
                    "model: gemini-3.6-flash, description: Generate content "
                    "requests per day limit exceeded on Free Tier."
                ),
            }
        }
        self.assertFalse(api_client.gemini_allowance_is_zero(body))
        self.assertTrue(api_client.parse_gemini_429(body)[2])

    def test_a_limit_that_merely_starts_with_zero_is_not_zero(self):
        from core import api_client

        body = {"error": {"code": 429, "message": "Quota exceeded, limit: 0.5"}}
        self.assertFalse(api_client.gemini_allowance_is_zero(body))

    def test_empty_body_has_no_zero_allowance(self):
        from core import api_client

        self.assertFalse(api_client.gemini_allowance_is_zero({}))

    def test_gemini_empty_body_is_safe(self):
        from core import api_client

        message, retry_seconds, is_daily = api_client.parse_gemini_429({})
        self.assertTrue(message)
        self.assertIsNone(retry_seconds)
        self.assertFalse(is_daily)

    def test_openai_insufficient_quota_detected(self):
        from core import api_client

        body = {
            "error": {
                "message": "You exceeded your current quota, please check "
                "your plan and billing details.",
                "type": "insufficient_quota",
                "code": "insufficient_quota",
            }
        }
        info = api_client.parse_openai_429(body)
        self.assertTrue(info["insufficient"])
        self.assertIn("billing", info["message"])

    def test_openai_plain_rate_limit_is_retryable(self):
        from core import api_client

        body = {
            "error": {
                "message": "Rate limit reached for gpt-5.1 on requests per "
                "min (RPM): Limit 500, Used 500, Requested 1. "
                "Please try again in 120ms.",
                "type": "requests",
                "code": "rate_limit_exceeded",
            }
        }
        info = api_client.parse_openai_429(body)
        self.assertFalse(info["insufficient"])
        self.assertFalse(info["is_daily"])
        # Requested (1) is under Limit (500): retrying can succeed.
        self.assertFalse(info["request_too_large"])

    def test_openai_single_request_exceeds_tpm(self):
        from core import api_client

        body = {
            "error": {
                "message": "Rate limit reached for gpt-4o on tokens per min "
                "(TPM): Limit 30000, Used 0, Requested 45123. "
                "Please reduce your prompt.",
                "type": "tokens",
                "code": "rate_limit_exceeded",
            }
        }
        info = api_client.parse_openai_429(body)
        self.assertTrue(info["request_too_large"])
        self.assertFalse(info["insufficient"])

    def test_openai_daily_limit_detected(self):
        from core import api_client

        body = {
            "error": {
                "message": "Rate limit reached for gpt-5.1 on requests per "
                "day (RPD): Limit 200, Used 200, Requested 1.",
                "type": "requests",
                "code": "rate_limit_exceeded",
            }
        }
        info = api_client.parse_openai_429(body)
        self.assertTrue(info["is_daily"])
        self.assertFalse(info["request_too_large"])

    def test_openai_limit_numbers_with_commas(self):
        from core import api_client

        body = {
            "error": {
                "message": "Rate limit reached on tokens per min (TPM): "
                "Limit 30,000, Used 0, Requested 61,500.",
                "type": "tokens",
                "code": "rate_limit_exceeded",
            }
        }
        info = api_client.parse_openai_429(body)
        self.assertTrue(info["request_too_large"])


class TestReadableError(unittest.TestCase):
    class FakeResponse:
        def __init__(self, json_data=None, text=""):
            self._json = json_data
            self.text = text

        def json(self):
            if self._json is None:
                raise ValueError("not json")
            return self._json

    def test_extracts_error_message(self):
        from core import api_client

        response = self.FakeResponse({"error": {"message": "Invalid model name.", "code": 400}})
        self.assertEqual(api_client.readable_error(response), "Invalid model name.")

    def test_falls_back_to_raw_text(self):
        from core import api_client

        response = self.FakeResponse(None, "<html>Bad gateway</html>")
        self.assertEqual(api_client.readable_error(response), "<html>Bad gateway</html>")


class TestKeyRotation(unittest.TestCase):
    def _rotating(self, behaviours, keys=("k1", "k2", "k3")):
        """behaviours: dict key -> callable(...) returning text or raising."""
        from core import api_client

        class FakeClient:
            def __init__(self, api_key, model, max_tokens=8000):
                self.api_key = api_key

            def request_scripts(self, system_prompt, content, cancel_check=None):
                return behaviours[self.api_key]()

        return api_client.RotatingClient(FakeClient, list(keys), "model")

    def test_switches_to_next_key_when_quota_exhausted(self):
        from core import api_client

        def exhausted():
            raise api_client.ApiError("daily quota used up", key_exhausted=True)

        client = self._rotating(
            {
                "k1": exhausted,
                "k2": lambda: "=== PAGE 1 ===\nPanel 1 (top right): ok.",
                "k3": exhausted,
            }
        )
        switches = []
        client.on_key_switch = lambda i, t, r: switches.append((i, t))
        result = client.request_scripts("sys", [])
        self.assertIn("PAGE 1", result)
        self.assertEqual(switches, [(2, 3)])
        # The working key stays current for the next request.
        self.assertEqual(client.index, 1)

    def test_all_keys_exhausted_raises_with_advice(self):
        from core import api_client

        def exhausted():
            raise api_client.ApiError("quota used up", key_exhausted=True)

        client = self._rotating({k: exhausted for k in ("k1", "k2", "k3")})
        with self.assertRaises(api_client.ApiError) as caught:
            client.request_scripts("sys", [])
        message = str(caught.exception)
        self.assertIn("All 3 API keys", message)
        self.assertIn("same project share one quota", message)
        # Google documents rate limits as applied per project,
        # not per account, so a second project in the same
        # account adds capacity and the message must not send
        # anyone off making a second Google account.
        self.assertNotIn("or account", message)

    def test_non_key_errors_do_not_rotate(self):
        from core import api_client

        def bad_request():
            raise api_client.ApiError("The API rejected the request")

        client = self._rotating({k: bad_request for k in ("k1", "k2", "k3")})
        with self.assertRaises(api_client.ApiError) as caught:
            client.request_scripts("sys", [])
        self.assertIn("rejected the request", str(caught.exception))
        self.assertEqual(client.index, 0)  # never rotated

    def test_single_key_raises_original_error(self):
        from core import api_client

        def exhausted():
            raise api_client.ApiError("daily quota used up", key_exhausted=True)

        client = self._rotating({"k1": exhausted}, keys=("k1",))
        with self.assertRaises(api_client.ApiError) as caught:
            client.request_scripts("sys", [])
        self.assertIn("daily quota used up", str(caught.exception))


class TestEveryProviderFlagsKeyFailures(unittest.TestCase):
    """Rotation only happens when a client marks a failure as
    key-specific. The wrapper is shared, so if one provider forgets
    the flag, that provider silently never rotates however many keys
    the reader has saved.

    These drive each real client with fake HTTP replies, so every
    provider is held to the same contract without touching a key or
    a quota.
    """

    def setUp(self):
        self.real_requests = sys.modules.get("requests")

    def tearDown(self):
        if self.real_requests is None:
            sys.modules.pop("requests", None)
        else:
            sys.modules["requests"] = self.real_requests

    def _answer(self, status, body=None, headers=None):
        """Make every POST return one canned reply."""

        class FakeResponse:
            status_code = status
            text = json.dumps(body or {})

            def json(self):
                return body or {}

        FakeResponse.headers = headers or {}
        fake = types.ModuleType("requests")
        fake.post = lambda *a, **kw: FakeResponse()
        sys.modules["requests"] = fake

    def _clients(self):
        from core import api_client

        return [
            ("Gemini", api_client.GeminiClient),
            ("Claude", api_client.AnthropicClient),
            ("ChatGPT", api_client.OpenAIClient),
        ]

    def _call(self, client_class, status, headers=None):
        from core import api_client

        self._answer(status, {"error": {"message": "no"}}, headers)
        client = client_class("key", "model")
        api_client.set_retry_limits(client, 1, 0)
        try:
            client.request_scripts("sys", [])
        except api_client.ApiError as error:
            return error
        self.fail("expected an error for HTTP %d" % status)

    def test_a_rejected_key_is_key_specific_everywhere(self):
        # 401 means this key is wrong. Another key may well work.
        for name, client_class in self._clients():
            error = self._call(client_class, 401)
            self.assertTrue(getattr(error, "key_exhausted", False), name)

    def test_being_out_of_quota_is_key_specific_everywhere(self):
        # 429 after the retries are spent: this key has nothing left.
        for name, client_class in self._clients():
            error = self._call(client_class, 429)
            self.assertTrue(getattr(error, "key_exhausted", False), name)

    def test_a_bad_request_never_rotates(self):
        # 400 is the request's fault, not the key's. Rotating would
        # burn every key on the same broken request.
        for name, client_class in self._clients():
            error = self._call(client_class, 400)
            self.assertFalse(getattr(error, "key_exhausted", False), name)

    def test_an_unknown_model_never_rotates(self):
        for name, client_class in self._clients():
            error = self._call(client_class, 404)
            self.assertFalse(getattr(error, "key_exhausted", False), name)

    def test_a_key_without_access_is_key_specific_everywhere(self):
        # 403 is this key lacking access to the model or project.
        # Another key may have it, so the run should not stop.
        for name, client_class in self._clients():
            error = self._call(client_class, 403)
            self.assertTrue(getattr(error, "key_exhausted", False), name)

    def _count_requests(self, client_class, status, rotate):
        """How many times a client asks before giving the key back."""
        from core import api_client

        calls = []

        class FakeResponse:
            status_code = status
            headers = {}
            text = json.dumps({"error": {"message": "slow down"}})

            def json(self):
                return {"error": {"message": "slow down"}}

        fake = types.ModuleType("requests")

        def post(*args, **kwargs):
            calls.append(1)
            return FakeResponse()

        fake.post = post
        sys.modules["requests"] = fake
        client = client_class("key", "model")
        api_client.set_retry_limits(client, 5, 0)
        client.rotate_on_rate_limit = rotate
        with self.assertRaises(api_client.ApiError):
            client.request_scripts("sys", [])
        return len(calls)

    def test_a_rate_limited_key_is_handed_back_at_once(self):
        # The wrapper asks for this on its first pass: another key may
        # be free right now, and waiting out the backoff first leaves
        # every other key idle for minutes.
        for name, client_class in self._clients():
            self.assertEqual(1, self._count_requests(client_class, 429, rotate=True), name)

    def test_with_nowhere_to_go_it_still_waits_and_retries(self):
        # On the last pass there is no other key, so the ordinary
        # wait-and-retry behaviour has to survive the change above.
        for name, client_class in self._clients():
            self.assertEqual(5, self._count_requests(client_class, 429, rotate=False), name)


class TestCheckingTheKeys(unittest.TestCase):
    """Settings can try each saved key and say which ones answer.

    It asks the service for its model list, which costs nothing and
    uses no generation quota -- so this finds a key that is wrong,
    revoked or has no access, and deliberately does not try to tell
    you whether a working key still has quota left for processing.
    """

    def _fake(self, **answers):

        def fetch(service, api_key, base_url=""):
            outcome = answers[api_key]
            if isinstance(outcome, Exception):
                raise outcome
            return outcome

        return fetch

    def test_each_key_is_reported_by_position(self):
        from core import api_client

        fetch = self._fake(a=["m1", "m2"], b=api_client.ApiError("rejected the API key"))
        results = api_client.check_keys("gemini", ["a", "b"], fetch=fetch)
        self.assertEqual([1, 2], [r["position"] for r in results])
        self.assertEqual([True, False], [r["working"] for r in results])
        self.assertIn("2 models", results[0]["detail"])

    def test_the_key_itself_is_never_reported(self):
        # A reader reads this out loud, and may be screen sharing.
        from core import api_client

        secret = "sk-do-not-leak-me"
        fetch = self._fake(**{secret: ["m1"]})
        results = api_client.check_keys("openai", [secret], fetch=fetch)
        self.assertNotIn(secret, str(results))
        self.assertNotIn(secret, api_client.describe_key_check(results))

    def test_a_blank_line_is_not_a_key(self):
        from core import api_client

        results = api_client.check_keys("gemini", ["   "], fetch=self._fake())
        self.assertFalse(results[0]["working"])
        self.assertEqual("empty", results[0]["detail"])

    def test_a_network_failure_is_reported_not_raised(self):
        # One unreachable service must not stop the other keys being
        # tried, and must not take the dialog down.
        from core import api_client

        fetch = self._fake(a=OSError("connection refused"), b=["m1"])
        results = api_client.check_keys("gemini", ["a", "b"], fetch=fetch)
        self.assertFalse(results[0]["working"])
        self.assertIn("connection refused", results[0]["detail"])
        self.assertTrue(results[1]["working"])

    def test_the_summary_counts_the_working_ones(self):
        from core import api_client

        fetch = self._fake(a=["m1"], b=api_client.ApiError("no"), c=["m1", "m2"])
        text = api_client.describe_key_check(
            api_client.check_keys("gemini", ["a", "b", "c"], fetch=fetch)
        )
        self.assertIn("2 of 3 keys accepted", text)
        self.assertIn("Key 2: not accepted", text)
        # Listing models costs no quota, so this cannot speak for quota
        # and must not be read as doing so.
        self.assertIn("does not check how much quota", text)

    def test_no_keys_says_so(self):
        from core import api_client

        self.assertIn(
            "No API keys",
            api_client.describe_key_check(api_client.check_keys("gemini", [], fetch=self._fake())),
        )


class TestRateLimitRotation(unittest.TestCase):
    """A rate limited key should be left alone, not waited on.

    Waiting several minutes on one key while keys from other projects
    sit idle was why a reader with ten keys still hit "quota" after a
    handful of chapters. A daily quota is different -- that key really
    is finished -- but a per-minute limit clears on its own, and another
    project's key answers straight away.
    """

    def _rotating(self, keys=("k1", "k2", "k3")):
        from core import api_client

        waited = []

        class FakeClient(api_client._RetryMixin):
            def __init__(self, api_key, model, max_tokens=8000):
                self.api_key = api_key

            def request_scripts(self, system_prompt, content, cancel_check=None):
                if self.api_key in ("k1", "k2"):
                    if self.rotate_on_rate_limit:
                        raise api_client.ApiError("rate limited", key_exhausted=True)
                    waited.append(self.api_key)
                    raise api_client.ApiError("still limited", key_exhausted=True)
                return "=== PAGE 1 ===\nPanel 1 (top right): ok."

        return api_client.RotatingClient(FakeClient, list(keys), "model"), waited

    def test_a_limited_key_is_passed_over_without_waiting(self):
        client, waited = self._rotating()
        self.assertIn("ok.", client.request_scripts("s", []))
        self.assertEqual(waited, [])

    def test_the_working_key_is_reached(self):
        client, _ = self._rotating()
        client.request_scripts("s", [])
        self.assertEqual(client.api_keys[client.index], "k3")

    def test_waiting_still_happens_when_every_key_is_limited(self):
        # Nowhere left to go, so waiting is the only thing left.
        from core import api_client

        waited = []

        class AlwaysLimited(api_client._RetryMixin):
            def __init__(self, api_key, model, max_tokens=8000):
                self.api_key = api_key

            def request_scripts(self, system_prompt, content, cancel_check=None):
                if not self.rotate_on_rate_limit:
                    waited.append(self.api_key)
                raise api_client.ApiError("limited", key_exhausted=True)

        client = api_client.RotatingClient(AlwaysLimited, ["k1", "k2"], "model")
        with self.assertRaises(api_client.ApiError):
            client.request_scripts("s", [])
        self.assertTrue(waited)

    def test_a_single_key_still_waits_rather_than_giving_up(self):
        from core import api_client

        waited = []

        class OneKey(api_client._RetryMixin):
            def __init__(self, api_key, model, max_tokens=8000):
                self.api_key = api_key

            def request_scripts(self, system_prompt, content, cancel_check=None):
                self.assertFalse = None
                if not self.rotate_on_rate_limit:
                    waited.append(self.api_key)
                raise api_client.ApiError("limited", key_exhausted=True)

        client = api_client.RotatingClient(OneKey, ["only"], "model")
        with self.assertRaises(api_client.ApiError):
            client.request_scripts("s", [])
        self.assertEqual(waited, ["only"])


class TestEmptyResponseRetry(unittest.TestCase):
    """A 200 carrying no text is a hiccup, not a verdict on the pages.

    It used to fail the batch outright, which is why a reader saw
    "Gemini returned an empty response" and then found it working
    again moments later.
    """

    def test_an_empty_reply_is_marked_retryable(self):
        from core import api_client

        with self.assertRaises(api_client.ApiError) as caught:
            api_client.GeminiClient.extract_text(
                {"candidates": [{"content": {"parts": [{"text": " "}]}}]}
            )
        self.assertTrue(caught.exception.retryable)

    def test_no_candidates_is_marked_retryable(self):
        from core import api_client

        with self.assertRaises(api_client.ApiError) as caught:
            api_client.GeminiClient.extract_text({"candidates": []})
        self.assertTrue(caught.exception.retryable)

    def test_a_blocked_batch_is_not_retryable(self):
        # That is a decision about the content, not a blip, so repeating
        # the request would only waste the reader's allowance.
        from core import api_client

        with self.assertRaises(api_client.ApiError) as caught:
            api_client.GeminiClient.extract_text({"promptFeedback": {"blockReason": "SAFETY"}})
        self.assertFalse(caught.exception.retryable)

    def test_good_text_is_returned(self):
        from core import api_client

        self.assertEqual(
            api_client.GeminiClient.extract_text(
                {"candidates": [{"content": {"parts": [{"text": "hi"}]}}]}
            ),
            "hi",
        )


class TestOpenAICompatibleServices(unittest.TestCase):
    def test_openrouter_uses_its_own_endpoint(self):
        from core import api_client

        settings = dict(app_settings.DEFAULTS)
        settings["provider"] = "openrouter"
        settings["openrouter_api_keys"] = ["k"]
        client = api_client.create_client(settings)
        inner = client._client_for(0)
        self.assertEqual(inner.URL, "https://openrouter.ai/api/v1/chat/completions")
        self.assertEqual(inner.SERVICE_NAME, "OpenRouter")

    def test_openai_endpoint_unchanged(self):
        from core import api_client

        settings = dict(app_settings.DEFAULTS)
        settings["provider"] = "openai"
        settings["openai_api_keys"] = ["k"]
        inner = api_client.create_client(settings)._client_for(0)
        self.assertEqual(inner.URL, "https://api.openai.com/v1/chat/completions")

    def test_custom_endpoint_url_is_used(self):
        from core import api_client

        settings = dict(app_settings.DEFAULTS)
        settings.update(
            {
                "provider": "custom",
                "custom_api_keys": ["k"],
                "custom_model": "llama-4-scout",
                "custom_base_url": "https://api.groq.com/openai/v1/",
            }
        )
        inner = api_client.create_client(settings)._client_for(0)
        self.assertEqual(inner.URL, "https://api.groq.com/openai/v1/chat/completions")

    def test_custom_without_url_raises(self):
        from core import api_client

        settings = dict(app_settings.DEFAULTS)
        settings.update(
            {
                "provider": "custom",
                "custom_api_keys": ["k"],
                "custom_model": "m",
                "custom_base_url": "",
            }
        )
        with self.assertRaises(api_client.ApiError):
            api_client.create_client(settings)

    def test_missing_model_raises(self):
        from core import api_client

        settings = dict(app_settings.DEFAULTS)
        settings.update(
            {
                "provider": "custom",
                "custom_api_keys": ["k"],
                "custom_model": "",
                "custom_base_url": "https://example.com/v1",
            }
        )
        with self.assertRaises(api_client.ApiError):
            api_client.create_client(settings)

    def test_openrouter_payload_is_openai_shaped(self):
        import tempfile

        from core import api_client

        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as f:
            make_test_image(10, 10).save(f, "JPEG")
            image_path = f.name
        try:
            client = api_client.OpenRouterClient("k", "google/gemma-4-31b-it:free")
            content = api_client.build_content([1], [image_path], "go")
            payload = client._build_payload("sys", content)
            self.assertEqual(payload["model"], "google/gemma-4-31b-it:free")
            parts = payload["messages"][1]["content"]
            self.assertTrue(parts[1]["image_url"]["url"].startswith("data:image/jpeg;base64,"))
        finally:
            os.unlink(image_path)


class TestOpenAICompatibleModelList(unittest.TestCase):
    DATA = {
        "data": [
            {"id": "text/only-model:free", "architecture": {"input_modalities": ["text"]}},
            {
                "id": "google/gemma-4-31b-it:free",
                "architecture": {"input_modalities": ["text", "image"]},
            },
            {"id": "paid/vision-model", "architecture": {"input_modalities": ["text", "image"]}},
            {"id": "unknown/no-metadata"},
        ]
    }

    def test_vision_filter_keeps_image_models_and_unknowns(self):
        from core import api_client

        models = api_client.parse_openai_compatible_model_list(self.DATA, vision_only=True)
        self.assertIn("google/gemma-4-31b-it:free", models)
        self.assertIn("paid/vision-model", models)
        # Text-only models are useless for reading manga pages.
        self.assertNotIn("text/only-model:free", models)
        # No declared modalities is not proof of no vision: keep it.
        self.assertIn("unknown/no-metadata", models)

    def test_free_models_are_listed_first(self):
        from core import api_client

        models = api_client.parse_openai_compatible_model_list(self.DATA)
        self.assertTrue(models[0].endswith(":free"))
        self.assertFalse(models[-1].endswith(":free"))

    def test_without_filter_keeps_everything(self):
        from core import api_client

        models = api_client.parse_openai_compatible_model_list(self.DATA)
        self.assertEqual(len(models), 4)


class TestAnthropicRestClient(unittest.TestCase):
    def test_payload_shape(self):
        import tempfile

        from core import api_client

        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as f:
            make_test_image(10, 10).save(f, "JPEG")
            image_path = f.name
        try:
            client = api_client.AnthropicClient("k", "claude-sonnet-4-6", max_tokens=4321)
            content = api_client.build_content([1], [image_path], "go")
            payload = client._build_payload("system text", content)
            self.assertEqual(payload["model"], "claude-sonnet-4-6")
            self.assertEqual(payload["max_tokens"], 4321)
            self.assertEqual(payload["system"], "system text")
            blocks = payload["messages"][0]["content"]
            self.assertEqual(blocks[0]["text"], "Page 1:")
            self.assertEqual(blocks[1]["source"]["media_type"], "image/jpeg")
            self.assertTrue(blocks[1]["source"]["data"])
        finally:
            os.unlink(image_path)

    def test_extract_text(self):
        from core import api_client

        data = {
            "content": [
                {"type": "text", "text": "=== PAGE 1 ==="},
                {"type": "text", "text": "\nPanel 1: x."},
            ],
            "stop_reason": "end_turn",
        }
        self.assertEqual(
            api_client.AnthropicClient.extract_text(data), "=== PAGE 1 ===\nPanel 1: x."
        )

    def test_refusal_is_reported(self):
        from core import api_client

        with self.assertRaises(api_client.ApiError):
            api_client.AnthropicClient.extract_text({"content": [], "stop_reason": "refusal"})

    def test_no_sdk_dependency(self):
        # The exe bundles no Anthropic SDK, so the client must work
        # through plain REST like the other services.
        import core.api_client as module

        source = open(module.__file__).read()
        self.assertNotIn("import anthropic", source)


class TestInteractiveRetryPolicy(unittest.TestCase):
    def test_ask_uses_a_short_retry_policy(self):
        from core import ask

        self.assertLess(ask.ASK_MAX_ATTEMPTS, api_client_module().GeminiClient.MAX_ATTEMPTS)
        self.assertLess(ask.ASK_INITIAL_BACKOFF, api_client_module().GeminiClient.INITIAL_BACKOFF)

    def test_limits_apply_to_a_plain_client(self):
        from core import api_client

        client = api_client.GeminiClient("key", "model")
        api_client.set_retry_limits(client, 2, 4.0)
        self.assertEqual(client.MAX_ATTEMPTS, 2)
        self.assertEqual(client.INITIAL_BACKOFF, 4.0)

    def test_limits_reach_every_key_of_a_rotating_client(self):
        from core import api_client

        rotating = api_client.RotatingClient(api_client.GeminiClient, ["one", "two"], "model")
        first = rotating._client_for(0)
        api_client.set_retry_limits(rotating, 2, 4.0)
        second = rotating._client_for(1)
        for client in (first, second):
            self.assertEqual(client.MAX_ATTEMPTS, 2)
            self.assertEqual(client.INITIAL_BACKOFF, 4.0)


class TestErrorHints(unittest.TestCase):
    def test_server_errors_explained(self):
        from core import api_client

        for code in (500, 502, 503, 504):
            hint = api_client.http_hint(code)
            self.assertIn("overloaded", hint)
            self.assertIn("not caused by your key", hint)

    def test_quota_error_explained(self):
        from core import api_client

        hint = api_client.http_hint(429)
        self.assertIn("delay between requests", hint)
        self.assertIn("resets", hint)

    def test_key_model_and_size_errors_explained(self):
        from core import api_client

        self.assertIn("API key", api_client.http_hint(401))
        self.assertIn("Refresh model list", api_client.http_hint(404))
        self.assertIn("Pages per request", api_client.http_hint(400))

    def test_unknown_status_adds_nothing(self):
        from core import api_client

        self.assertEqual(api_client.http_hint(418), "")


class TestModelListsSortByVersionNumber(unittest.TestCase):
    """A plain string sort puts 3.9 above 3.10, because "9" sorts after
    "1". The list is shown newest first and Refresh falls back to its
    first entry when a saved model has gone, so the wrong order can
    quietly select an older model.
    """

    def test_ten_sorts_above_nine(self):
        from core import api_client

        names = ["gemini-3.9-flash", "gemini-3.10-flash", "gemini-3.8-flash"]
        self.assertEqual(
            ["gemini-3.10-flash", "gemini-3.9-flash", "gemini-3.8-flash"],
            sorted(names, key=api_client._version_key, reverse=True),
        )

    def test_the_gemini_parser_orders_by_number(self):
        from core import api_client

        data = {
            "models": [
                {"name": "models/" + name, "supportedGenerationMethods": ["generateContent"]}
                for name in ("gemini-3.9-flash", "gemini-3.10-flash")
            ]
        }
        self.assertEqual(
            ["gemini-3.10-flash", "gemini-3.9-flash"], api_client.parse_gemini_model_list(data)
        )

    def test_the_openai_parser_orders_by_number(self):
        from core import api_client

        data = {"data": [{"id": "gpt-5.9"}, {"id": "gpt-5.10"}]}
        self.assertEqual(["gpt-5.10", "gpt-5.9"], api_client.parse_openai_model_list(data))

    def test_a_name_without_digits_still_sorts(self):
        from core import api_client

        names = ["gemini-pro", "gemini-3.8-flash", "gemini-flash-latest"]
        self.assertEqual(len(names), len(sorted(names, key=api_client._version_key)))

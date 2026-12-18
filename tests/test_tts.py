import json
import os
import shutil
import tempfile
import unittest

from core import library


class TestAudioKeyRotation(unittest.TestCase):
    """Audio export had the same flaw the page reader did: a piece
    stuck to one key and waited it out while other keys sat idle."""

    def _limited(self, working=("k3",)):
        import io
        import json as _json
        import urllib.error

        tried = []

        def speak(text, key):
            tried.append(key)
            if key in working:
                return b"\x00\x00" * 100
            body = _json.dumps({"error": {"details": [{"retryDelay": "60s"}]}})
            raise urllib.error.HTTPError("u", 429, "Too Many", {}, io.BytesIO(body.encode()))

        return speak, tried

    def setUp(self):
        from core import tts

        self.tts = tts
        self.waits = []
        self.real_wait = tts._wait
        tts._wait = lambda seconds, cancel_check=None: self.waits.append(seconds) or True

    def tearDown(self):
        self.tts._wait = self.real_wait

    def test_a_limited_key_is_passed_over(self):
        speak, tried = self._limited()
        self.tts._speak_with_retry(speak, "hi", ["k1", "k2", "k3"], 0)
        self.assertEqual(tried, ["k1", "k2", "k3"])
        self.assertEqual(self.waits, [])

    def test_pieces_start_on_different_keys(self):
        # Work is spread rather than piled onto the first key.
        speak, tried = self._limited(working=("k1", "k2", "k3"))
        self.tts._speak_with_retry(speak, "hi", ["k1", "k2", "k3"], 1)
        self.assertEqual(tried, ["k2"])

    def test_waiting_returns_once_every_key_is_limited(self):
        speak, tried = self._limited(working=())
        with self.assertRaises(self.tts.SpeechError):
            self.tts._speak_with_retry(speak, "hi", ["k1", "k2"], 0)
        self.assertTrue(self.waits)

    def test_a_single_key_still_waits(self):
        speak, tried = self._limited(working=())
        with self.assertRaises(self.tts.SpeechError):
            self.tts._speak_with_retry(speak, "hi", ["only"], 0)
        self.assertTrue(self.waits)


class TestSpeech(unittest.TestCase):
    """Speaking a book. The service is stubbed throughout: what matters
    here is that the text is cut in sensible places, that a piece the
    service fumbles is retried rather than losing the whole run, and
    that cancellation saves completed audio only when explicitly chosen."""

    def setUp(self):
        from core import tts

        self.tts = tts
        # Real backoffs would make the suite sit for half a minute.
        self._real_wait = tts._wait
        tts._wait = lambda seconds, cancel_check=None: True
        self.tmp = tempfile.mkdtemp()
        workspace = os.path.join(self.tmp, "ws")
        os.makedirs(os.path.join(workspace, "pages"))
        self.book = library.Book(workspace)
        self.book.title = "Riverside Diary"
        self.book.page_count = 2
        self.book.scripts = {
            1: 'Panel 1 (top right): A street.\nAiko: "Late."',
            2: "Panel 1 (top right): A clock.",
        }
        self.settings = {"gemini_api_keys": ["key"]}
        self.silence = b"\x00\x00" * 240  # a tenth of a second

    def tearDown(self):
        self.tts._wait = self._real_wait
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _path(self, name="book.mp3"):
        return os.path.join(self.tmp, name)

    # ----- what gets spoken -------------------------------------------

    def test_page_numbers_are_not_read_by_default(self):
        # In a written export a heading is something to skim past; in a
        # recording it is a sentence read aloud between every page, and
        # there is nothing to jump to in an audio file anyway.
        spoken = self.tts.book_text(self.book)
        self.assertFalse(any(line.startswith("Page ") for line in spoken))

    def test_page_numbers_can_be_asked_for(self):
        spoken = self.tts.book_text(self.book, say_page_numbers=True)
        self.assertTrue(any(line.startswith("Page ") for line in spoken))

    def test_leaving_them_out_keeps_everything_else(self):
        without = self.tts.book_text(self.book)
        with_them = self.tts.book_text(self.book, say_page_numbers=True)
        for line in without:
            self.assertIn(line, with_them)

    def test_headings_are_given_an_ending(self):
        # A heading running straight into the next sentence is hard to
        # follow when read aloud.
        lines = self.tts.book_text(self.book, say_page_numbers=True)
        self.assertTrue(lines[0].endswith("."))
        self.assertIn("Page 1 of 2.", lines)

    def test_speech_follows_the_same_outline_as_other_exports(self):
        lines = self.tts.book_text(self.book)
        self.assertTrue(any("A street" in line for line in lines))
        self.assertTrue(any("Late" in line for line in lines))

    def test_story_narration_does_not_speak_internal_panel_markers(self):
        self.book.script_style = "story"
        spoken = " ".join(self.tts.book_text(self.book, show_panel_labels=True))
        self.assertNotIn("Panel 1", spoken)
        self.assertIn("A street", spoken)

    # ----- splitting ---------------------------------------------------

    def test_pieces_stay_under_the_limit(self):
        lines = ["a" * 30 for _ in range(10)]
        for chunk in self.tts.split_for_speech(lines, limit=100):
            self.assertLessEqual(len(chunk), 100)

    def test_a_line_is_never_cut_in_half(self):
        # A sentence split across two requests would join audibly.
        lines = ["first line here", "second line here", "third line here"]
        chunks = self.tts.split_for_speech(lines, limit=20)
        for line in lines:
            self.assertTrue(any(line in chunk for chunk in chunks))

    def test_an_overlong_line_is_left_whole(self):
        long_line = "x" * 500
        chunks = self.tts.split_for_speech([long_line], limit=100)
        self.assertEqual(chunks, [long_line])

    # ----- talking to the service --------------------------------------

    def test_audio_is_read_out_of_a_reply(self):
        import base64

        data = {
            "candidates": [
                {
                    "content": {
                        "parts": [{"inlineData": {"data": base64.b64encode(b"pcm").decode()}}]
                    }
                }
            ]
        }
        self.assertEqual(self.tts.extract_audio(data), b"pcm")

    def test_a_reply_with_words_instead_of_speech_is_named(self):
        # Google documents this as an occasional response, so the
        # message has to explain it rather than look like a crash.
        data = {"candidates": [{"content": {"parts": [{"text": "hello"}]}}]}
        with self.assertRaises(self.tts.SpeechError) as caught:
            self.tts.extract_audio(data)
        self.assertIn("words back instead of speech", str(caught.exception))

    def test_a_fumbled_piece_is_retried(self):
        attempts = []

        def flaky(text):
            attempts.append(text)
            if len(attempts) == 1:
                raise self.tts.SpeechError("no audio this time")
            return self.silence

        self.tts.write_mp3(self.book, self._path(), self.settings, request=flaky)
        self.assertEqual(len(attempts), 2)
        self.assertTrue(os.path.exists(self._path()))

    def test_a_piece_that_keeps_failing_stops_the_run(self):
        def broken(text):
            raise self.tts.SpeechError("no audio")

        with self.assertRaises(self.tts.SpeechError):
            self.tts.write_mp3(self.book, self._path(), self.settings, request=broken)
        self.assertFalse(os.path.exists(self._path()))

    def test_a_missing_key_is_explained(self):
        with self.assertRaises(self.tts.SpeechError) as caught:
            self.tts.write_mp3(self.book, self._path(), {}, request=lambda t: self.silence)
        self.assertIn("Gemini API key", str(caught.exception))

    # ----- cancelling ---------------------------------------------------

    def test_cancelling_writes_no_file(self):
        result = self.tts.write_mp3(
            self.book,
            self._path(),
            self.settings,
            request=lambda t: self.silence,
            cancel_check=lambda: True,
        )
        self.assertIsNone(result)
        self.assertFalse(os.path.exists(self._path()))

    def test_cancelled_gemini_export_can_save_completed_audio(self):
        import threading
        import time as _time

        import core.tts as module

        cancelled = threading.Event()
        real_split = module.split_for_speech
        module.split_for_speech = lambda lines, limit=None: ["first", "second"]
        calls = []

        def speak(text):
            calls.append(text)
            if text == "second":
                _time.sleep(0.5)
            return self.silence

        def progress(message, done, total):
            if "percent" in message and not cancelled.is_set():
                cancelled.set()

        try:
            seconds = module.write_mp3(
                self.book,
                self._path("partial-gemini.mp3"),
                self.settings,
                request=speak,
                workers=1,
                on_progress=progress,
                cancel_check=cancelled.is_set,
                save_partial_check=lambda: True,
            )
        finally:
            module.split_for_speech = real_split
        self.assertGreater(seconds, 0)
        path = self._path("partial-gemini.mp3")
        self.assertTrue(os.path.exists(path))
        with open(path, "rb") as handle:
            head = handle.read(3)
        self.assertTrue(head.startswith(b"ID3") or head[0] == 0xFF)

    def test_cancelled_gemini_export_can_still_discard_completed_audio(self):
        import threading
        import time as _time

        import core.tts as module

        cancelled = threading.Event()
        real_split = module.split_for_speech
        module.split_for_speech = lambda lines, limit=None: ["first", "second"]

        def speak(text):
            if text == "second":
                _time.sleep(0.5)
            return self.silence

        def progress(message, done, total):
            if "percent" in message and not cancelled.is_set():
                cancelled.set()

        path = self._path("discarded-gemini.mp3")
        with open(path, "wb") as handle:
            handle.write(b"existing audio")
        try:
            result = module.write_mp3(
                self.book,
                path,
                self.settings,
                request=speak,
                workers=1,
                on_progress=progress,
                cancel_check=cancelled.is_set,
                save_partial_check=lambda: False,
            )
        finally:
            module.split_for_speech = real_split
        self.assertIsNone(result)
        with open(path, "rb") as handle:
            self.assertEqual(handle.read(), b"existing audio")

    def test_progress_is_reported(self):
        seen = []
        self.tts.write_mp3(
            self.book,
            self._path(),
            self.settings,
            request=lambda t: self.silence,
            on_progress=lambda m, d, t: seen.append(m),
        )
        self.assertTrue(seen)
        self.assertTrue(any("Saving the audio file" in m for m in seen))

    # ----- the file itself ----------------------------------------------

    def test_the_result_is_a_real_mp3(self):
        self.tts.write_mp3(self.book, self._path(), self.settings, request=lambda t: self.silence)
        head = open(self._path(), "rb").read(3)
        self.assertTrue(head.startswith(b"ID3") or head[0] == 0xFF)

    def test_mp3_is_far_smaller_than_the_raw_audio(self):
        # The reason the audio is not simply saved as it arrives: a full
        # volume would be most of a gigabyte.
        pcm = b"\x00\x00" * self.tts.SAMPLE_RATE  # one second
        self.assertLess(len(self.tts.encode_mp3(pcm)), len(pcm) / 4)

    def test_audio_length_is_measured_for_progress(self):
        one_second = b"\x00\x00" * self.tts.SAMPLE_RATE
        self.assertAlmostEqual(self.tts.seconds_of(one_second), 1.0, places=2)

    def test_pieces_are_reassembled_in_order(self):
        # Pieces are spoken several at a time and come back in whatever
        # order they finish. A book assembled in arrival order would be
        # scrambled, so this is the invariant that matters most.
        import core.tts as module

        lines = ["line number %d with enough words to matter" % n for n in range(40)]
        chunks = self.tts.split_for_speech(lines, limit=120)
        self.book.scripts = {1: "\n".join(lines)}
        self.book.page_count = 1

        real_split = module.split_for_speech
        module.split_for_speech = lambda ls, limit=None: chunks
        real_encoder = module.mp3_encoder

        class PassThroughEncoder:
            def encode(self, pcm):
                return pcm

            def flush(self):
                return b""

        module.mp3_encoder = lambda *args, **kwargs: PassThroughEncoder()
        try:
            lookup = {c: i for i, c in enumerate(chunks)}
            import time as _time

            def slow_in_reverse(text):
                index = lookup[text]
                # Later pieces finish first.
                _time.sleep(0.01 * (len(chunks) - index))
                return bytes([index + 1, 0]) * 50

            path = self._path("ordered.bin")
            self.tts.write_mp3(self.book, path, self.settings, request=slow_in_reverse)
            raw = open(path, "rb").read()
        finally:
            module.split_for_speech = real_split
            module.mp3_encoder = real_encoder

        markers = [raw[i * 100] for i in range(len(chunks))]
        self.assertEqual(markers, list(range(1, len(chunks) + 1)))

    def test_several_pieces_are_spoken_at_once(self):
        # The whole reason a ten page book was slow: each request takes
        # about as long as the speech it produces, and they were done
        # one after another.
        import threading

        active = []
        peak = [0]
        lock = threading.Lock()

        def counting(text):
            with lock:
                active.append(1)
                peak[0] = max(peak[0], len(active))
            import time as _time

            _time.sleep(0.05)
            with lock:
                active.pop()
            return self.silence

        # Long enough to split into several pieces; a book small enough
        # to be one piece has nothing to do in parallel.
        # Long enough to still be several pieces at the current size.
        lines = ["line %d, %s" % (n, "word " * 40) for n in range(120)]
        self.book.scripts = {1: "\n".join(lines)}
        self.book.page_count = 1
        self.assertGreater(len(self.tts.split_for_speech(self.tts.book_text(self.book))), 3)
        self.tts.write_mp3(
            self.book, self._path("par.mp3"), self.settings, request=counting, workers=3
        )
        self.assertGreater(peak[0], 1)

    def test_only_the_chosen_pages_are_spoken(self):
        # A whole volume is hours of speech and a large part of a
        # service's allowance, so a range is how that cost is kept down.
        self.book.page_count = 6
        self.book.scripts = {n: "Panel 1 (top right): this is page %d." % n for n in range(1, 7)}
        spoken = self.tts.book_text(self.book, pages=[2, 3])
        joined = " ".join(spoken)
        self.assertIn("page 2", joined)
        self.assertIn("page 3", joined)
        self.assertNotIn("page 1.", joined)
        self.assertNotIn("page 6", joined)

    def test_a_range_keeps_the_books_real_page_numbers(self):
        # Renumbering a range from one would lose the reader's place.
        self.book.page_count = 20
        self.book.scripts = {n: "Panel 1 (top right): x." for n in range(1, 21)}
        spoken = self.tts.book_text(self.book, pages=[12, 13], say_page_numbers=True)
        self.assertIn("Page 12 of 20.", spoken)
        self.assertNotIn("Page 1 of 2.", spoken)

    def test_an_empty_range_is_explained(self):
        self.book.page_count = 4
        self.book.scripts = {}
        with self.assertRaises(self.tts.SpeechError) as caught:
            self.tts.write_mp3(
                self.book, self._path(), self.settings, request=lambda t: self.silence, pages=[2]
            )
        self.assertIn("range", str(caught.exception))

    def test_unprocessed_pages_are_not_read_aloud(self):
        # An audiobook that keeps announcing "this page has not been
        # processed yet" is worse than one that simply omits it.
        self.book.page_count = 4
        self.book.scripts = {1: "Panel 1 (top right): the only page."}
        spoken = " ".join(self.tts.book_text(self.book))
        self.assertIn("the only page", spoken)
        self.assertNotIn("not been processed", spoken)
        self.assertNotIn("Page 2 of 4", spoken)

    def test_a_range_reaches_the_audio(self):
        seen = []
        self.book.page_count = 6
        self.book.scripts = {n: "Panel 1 (top right): page %d text." % n for n in range(1, 7)}

        def capture(text):
            seen.append(text)
            return self.silence

        self.tts.write_mp3(self.book, self._path(), self.settings, request=capture, pages=[4, 5])
        joined = " ".join(seen)
        self.assertIn("page 4", joined)
        self.assertNotIn("page 1 ", joined)

    def test_a_rate_limit_waits_rather_than_giving_up(self):
        # 429 is not a fault, it means slow down. Abandoning a book most
        # of the way through because of one is the wrong response.
        import urllib.error

        attempts = []

        def limited(text, key=None):
            attempts.append(text)
            if len(attempts) < 3:
                raise urllib.error.HTTPError("u", 429, "Too Many Requests", {}, None)
            return self.silence

        result = self.tts._speak_with_retry(lambda text, key: limited(text), "some text", "k", 0)
        self.assertEqual(result, self.silence)
        self.assertEqual(len(attempts), 3)

    def test_the_services_own_retry_delay_is_used(self):
        import io
        import urllib.error

        body = io.BytesIO(
            json.dumps(
                {
                    "error": {
                        "details": [
                            {
                                "@type": "type.googleapis.com/google.rpc.RetryInfo",
                                "retryDelay": "37s",
                            }
                        ]
                    }
                }
            ).encode()
        )
        error = urllib.error.HTTPError("u", 429, "x", {}, body)
        self.assertEqual(self.tts.retry_delay_from(error), 37)

    def test_a_missing_retry_delay_is_tolerated(self):
        import io
        import urllib.error

        error = urllib.error.HTTPError("u", 429, "x", {}, io.BytesIO(b"not json"))
        self.assertIsNone(self.tts.retry_delay_from(error))

    def test_persistent_rate_limiting_explains_itself(self):
        import urllib.error

        def always_limited(text, key=None):
            raise urllib.error.HTTPError("u", 429, "x", {}, None)

        with self.assertRaises(self.tts.SpeechError) as caught:
            self.tts._speak_with_retry(lambda text, key: always_limited(text), "t", "k", 0)
        message = str(caught.exception)
        self.assertIn("kept refusing", message)
        self.assertNotIn("429", message)
        self.assertIn("fewer pages", message)

    def test_a_key_problem_is_not_retried(self):
        import urllib.error

        attempts = []

        def refused(text, key=None):
            attempts.append(text)
            raise urllib.error.HTTPError("u", 403, "Forbidden", {}, None)

        with self.assertRaises(self.tts.SpeechError):
            self.tts._speak_with_retry(lambda text, key: refused(text), "t", "k", 0)
        self.assertEqual(len(attempts), 1)

    def test_a_daily_allowance_is_not_retried(self):
        # A per-minute limit is worth waiting out. A daily one will not
        # clear until it resets, so trying for several minutes and then
        # failing anyway is worse than saying so at once.
        import io
        import json as _json
        import urllib.error

        body = _json.dumps(
            {
                "error": {
                    "details": [
                        {"violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel"}]},
                        {"retryDelay": "31s"},
                    ]
                }
            }
        )

        def exhausted(text):
            raise urllib.error.HTTPError(
                "u", 429, "Too Many Requests", {}, io.BytesIO(body.encode())
            )

        with self.assertRaises(self.tts.SpeechError) as caught:
            self.tts.write_mp3(self.book, self._path(), self.settings, request=exhausted)
        message = str(caught.exception)
        # Plain language: no quota identifiers or error codes.
        self.assertIn("Today's Gemini limit", message)
        self.assertIn("midnight", message)
        self.assertNotIn("429", message)
        self.assertNotIn("quota", message.lower())

    def test_the_quota_that_ran_out_is_named(self):
        import io
        import json as _json
        import urllib.error

        body = _json.dumps(
            {
                "error": {
                    "details": [
                        {"violations": [{"quotaId": "GenerateRequestsPerMinute"}]},
                        {"retryDelay": "12s"},
                    ]
                }
            }
        )
        error = urllib.error.HTTPError("u", 429, "Too Many", {}, io.BytesIO(body.encode()))
        delay, quota, daily, unavailable = self.tts.rate_limit_details(error)
        self.assertEqual(delay, 12)
        self.assertEqual(quota, "GenerateRequestsPerMinute")
        self.assertFalse(daily)
        self.assertFalse(unavailable)

    def test_requests_are_spaced_apart(self):
        # Firing as fast as possible is what earns a refusal on a free
        # allowance of a few requests a minute.
        import time as _time

        import core.tts as module

        stubbed = module._wait
        module._wait = self._real_wait  # this test needs real time
        try:
            pacer = module.Pacer(spacing=0.2)
            start = _time.time()
            for _ in range(3):
                pacer.wait_turn()
            self.assertGreater(_time.time() - start, 0.3)
        finally:
            module._wait = stubbed

    def test_the_pace_eases_off_after_a_refusal(self):
        pacer = self.tts.Pacer(spacing=1.0)
        before = pacer.spacing
        pacer.slow_down()
        self.assertGreater(pacer.spacing, before)

    def test_one_request_at_a_time_by_default(self):
        # Two at once on a per-minute allowance simply earns two
        # refusals, and they then wake together and collide again.
        self.assertEqual(self.tts.DEFAULT_WORKERS, 1)

    def test_a_long_wait_can_be_cancelled(self):
        # A rate-limit backoff can run well over a minute. Someone who
        # has changed their mind should not have to sit through it.
        import time as _time

        real_wait = self._real_wait
        start = _time.time()
        finished = real_wait(30, cancel_check=lambda: _time.time() - start > 0.4)
        self.assertFalse(finished)
        self.assertLess(_time.time() - start, 5)

    def test_a_sample_is_playable_audio(self):
        # Previews are wrapped in a WAV container: Windows can play that
        # without a decoder, unlike the MP3 the book is saved as.
        wav = self.tts.sample_voice("Kore", self.settings, request=lambda text: self.silence)
        self.assertTrue(wav.startswith(b"RIFF"))
        self.assertIn(b"WAVE", wav[:16])

    def test_a_sample_needs_a_key(self):
        with self.assertRaises(self.tts.SpeechError):
            self.tts.sample_voice("Kore", {}, request=lambda text: self.silence)

    def test_audio_is_encoded_at_the_rate_it_was_spoken(self):
        # A Windows voice picks its own rate; encoding at Gemini's
        # would play the book back at the wrong speed.
        pcm = b"\x00\x00" * 16000
        at_16k = self.tts.encode_mp3(pcm, sample_rate=16000)
        at_24k = self.tts.encode_mp3(pcm, sample_rate=24000)
        self.assertTrue(at_16k and at_24k)
        self.assertNotEqual(at_16k, at_24k)

    def test_every_model_has_a_description(self):
        # Offered in the dialog, so each needs something to tell a
        # reader why they might pick it.
        self.assertGreaterEqual(len(self.tts.TTS_MODELS), 2)
        for name, note in self.tts.TTS_MODELS:
            self.assertTrue(name and note)
        self.assertEqual(self.tts.DEFAULT_TTS_MODEL, self.tts.TTS_MODELS[0][0])

    def test_the_chosen_model_is_used(self):
        seen = {}

        def capture(text):
            return self.silence

        import core.tts as module

        real = module._request_audio
        module._request_audio = lambda text, key, model, voice, timeout=None: (
            seen.update(model=model, voice=voice) or self.silence
        )
        try:
            module.write_mp3(
                self.book,
                self._path(),
                dict(self.settings, tts_model="gemini-2.5-flash-preview-tts", tts_voice="Puck"),
            )
        finally:
            module._request_audio = real
        self.assertEqual(seen["model"], "gemini-2.5-flash-preview-tts")
        self.assertEqual(seen["voice"], "Puck")

    def test_fewer_requests_than_before(self):
        # Every extra piece is another request, another wait for a turn
        # and another chance of being refused.
        lines = ["a line of narration about this panel" for _ in range(200)]
        self.assertLess(
            len(self.tts.split_for_speech(lines)), len(self.tts.split_for_speech(lines, limit=1600))
        )

    def test_every_voice_has_a_description(self):
        self.assertGreater(len(self.tts.VOICES), 10)
        for name, description in self.tts.VOICES:
            self.assertTrue(name and description)
        self.assertIn(self.tts.DEFAULT_VOICE, [name for name, _ in self.tts.VOICES])


class TestKokoroScheduling(unittest.TestCase):
    """How a selection is divided between workers.

    Kokoro's real unit of work is a 500-phoneme batch, which is fixed by
    the model. What we control is how many scheduling pieces a selection
    becomes, and a short export that is a single piece leaves every
    worker but one idle -- which is why a few pages felt no faster than
    many.
    """

    def setUp(self):
        from core import tts

        self.tts = tts

    def _lines(self, characters):
        line = "a" * 99
        return [line] * max(1, characters // 100)

    def test_a_short_selection_is_divided_between_the_workers(self):
        lines = self._lines(4000)
        size = self.tts.kokoro_chunk_size(lines, workers=2)
        self.assertGreater(len(self.tts.split_for_kokoro(lines, size)), 1)

    def test_a_long_selection_keeps_the_full_piece_size(self):
        # Fewer, larger pieces mean less overhead once there is plenty
        # for every worker to do.
        lines = self._lines(40000)
        self.assertEqual(
            self.tts.kokoro_chunk_size(lines, workers=2), self.tts.KOKORO_CHUNK_CHARACTERS
        )

    def test_pieces_never_fall_below_the_floor(self):
        # Smaller pieces are not worth their own phonemisation.
        lines = self._lines(200)
        self.assertGreaterEqual(
            self.tts.kokoro_chunk_size(lines, workers=8), self.tts.KOKORO_MIN_CHUNK_CHARACTERS
        )

    def test_a_single_worker_gains_nothing_from_dividing(self):
        lines = self._lines(4000)
        self.assertEqual(
            self.tts.kokoro_chunk_size(lines, workers=1), self.tts.KOKORO_CHUNK_CHARACTERS
        )

    def test_dividing_loses_no_text(self):
        lines = ["line number %d" % n for n in range(60)]
        size = self.tts.kokoro_chunk_size(lines, workers=2)
        joined = " ".join(self.tts.split_for_kokoro(lines, size))
        for line in lines:
            self.assertIn(line, joined)


class TestAudioKeepsUpWithThePageSide(unittest.TestCase):
    """Fixes made for processing pages have to reach reading aloud.

    Audio export had its own reader for Gemini's rate-limit replies,
    and the two drifted: a voice model that needs billing was reported
    as a daily limit that resets overnight, which it never does.
    """

    def setUp(self):
        from core import tts

        self.tts = tts

    def _error(self, body):
        import io
        import json as _json
        import urllib.error

        return urllib.error.HTTPError(
            "u", 429, "Too Many", {}, io.BytesIO(_json.dumps(body).encode())
        )

    def test_a_voice_model_the_key_cannot_use_is_not_a_daily_limit(self):
        error = self._error(
            {
                "error": {
                    "message": (
                        "Quota exceeded for metric: "
                        "generate_content_free_tier_requests, limit: 0, model: "
                        "gemini-3.8-flash-tts, description: requests per day limit "
                        "exceeded on Free Tier."
                    )
                }
            }
        )
        _delay, _quota, _daily, unavailable = self.tts.rate_limit_details(error)
        self.assertTrue(unavailable)

    def test_a_spent_daily_allowance_is_still_a_daily_allowance(self):
        error = self._error(
            {
                "error": {
                    "message": (
                        "Quota exceeded, limit: 250, description: requests per day "
                        "limit exceeded on Free Tier."
                    )
                }
            }
        )
        _delay, _quota, daily, unavailable = self.tts.rate_limit_details(error)
        self.assertTrue(daily)
        self.assertFalse(unavailable)

    def test_the_wait_is_read_whether_or_not_the_detail_is_tagged(self):
        # Gemini usually tags the detail with an @type and sometimes
        # does not; a reader that insists on the tag loses the wait.
        tagged = self._error(
            {
                "error": {
                    "details": [
                        {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "12s"}
                    ]
                }
            }
        )
        untagged = self._error({"error": {"details": [{"retryDelay": "12s"}]}})
        self.assertEqual(12, self.tts.rate_limit_details(tagged)[0])
        self.assertEqual(12, self.tts.rate_limit_details(untagged)[0])

    def test_a_rejected_key_does_not_stop_a_whole_book(self):
        # With several keys saved, one revoked key should cost a
        # moment, not the export.
        import urllib.error

        tried = []

        def speak(text, key):
            tried.append(key)
            if key == "bad":
                raise urllib.error.HTTPError("u", 403, "Forbidden", {}, None)
            return b"audio"

        result = self.tts._speak_with_retry(speak, "a line", ["bad", "good"], 0)
        self.assertEqual(b"audio", result)
        self.assertIn("good", tried)

    def test_every_key_being_rejected_is_reported(self):
        import urllib.error

        def speak(text, key):
            raise urllib.error.HTTPError("u", 401, "No", {}, None)

        with self.assertRaises(self.tts.SpeechError):
            self.tts._speak_with_retry(speak, "a line", ["one", "two"], 0)

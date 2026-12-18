import io
import os
import shutil
import tempfile
import unittest

from core import library


class TestKokoroAudio(unittest.TestCase):
    """The local catalogue, verified download, and atomic MP3 export."""

    def setUp(self):
        from core import kokoro, tts

        self.kokoro = kokoro
        self.tts = tts
        self.tmp = tempfile.mkdtemp(prefix="amr_kokoro_test_")
        workspace = os.path.join(self.tmp, "book")
        os.makedirs(os.path.join(workspace, "pages"))
        self.book = library.Book(workspace)
        self.book.title = "Local Voices"
        self.book.page_count = 1
        self.book.scripts = {1: "Narration: A quiet street at dusk."}
        self.silence = b"\x00\x00" * 240

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _path(self, name="kokoro.mp3"):
        return os.path.join(self.tmp, name)

    def _long_book(self):
        self.book.scripts = {1: "\n".join("Narration: " + "word " * 35 for _ in range(100))}
        self.assertGreater(len(self.tts.split_for_kokoro(self.tts.book_text(self.book))), 1)

    def test_current_catalogue_has_every_official_voice(self):
        self.assertEqual(len(self.kokoro.LANGUAGES), 9)
        voices = [voice for group in self.kokoro.VOICES_BY_LANGUAGE.values() for voice, _ in group]
        self.assertEqual(len(voices), 54)
        self.assertEqual(len(set(voices)), 54)
        for language, _ in self.kokoro.LANGUAGES:
            self.assertIn(
                self.kokoro.default_voice(language),
                [voice for voice, _ in self.kokoro.VOICES_BY_LANGUAGE[language]],
            )

    def test_voice_labels_are_factual(self):
        labels = [
            label.lower()
            for language, _ in self.kokoro.LANGUAGES
            for _, label in self.kokoro.voice_options(language)
        ]
        self.assertTrue(all("female" in label or "male" in label for label in labels))
        for claim in ("better", "natural", "expressive", "free", "quota"):
            self.assertFalse(any(claim in label for label in labels), claim)

    def test_book_language_selects_a_supported_locale(self):
        for book_language, expected in (
            ("English", "en-us"),
            ("en-GB", "en-gb"),
            ("Japanese", "ja"),
            ("Chinese (Traditional)", "zh"),
            ("French", "fr-fr"),
            ("Portuguese", "pt-br"),
        ):
            self.book.output_language = book_language
            self.assertEqual(self.kokoro.language_for_book(self.book, {}), expected)
        self.book.output_language = "Arabic"
        self.assertEqual(self.kokoro.language_for_book(self.book, {"kokoro_language": "it"}), "it")

    def test_long_local_lines_are_not_truncated(self):
        line = " ".join("word%d" % number for number in range(300))
        chunks = self.tts.split_for_kokoro([line], limit=120)
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(len(chunk) <= 120 for chunk in chunks))
        self.assertEqual(" ".join(chunks).split(), line.split())
        japanese = "長い文章です。" * 80
        cjk_chunks = self.tts.split_for_kokoro([japanese], limit=60)
        self.assertTrue(all(len(chunk) <= 60 for chunk in cjk_chunks))
        # Sentence boundaries become newlines so the voice pauses there; the
        # original characters themselves must all remain present.
        self.assertEqual("".join(cjk_chunks).replace("\n", ""), japanese)

    def test_kokoro_uses_far_fewer_outer_parts(self):
        lines = ["Narration: " + "word " * 35 for _ in range(400)]
        current = self.tts.split_for_kokoro(lines)
        old = self.tts.split_for_kokoro(lines, limit=1000)
        self.assertGreaterEqual(self.tts.KOKORO_CHUNK_CHARACTERS, 8000)
        self.assertLess(len(current), len(old) / 5)

    def test_phoneme_batches_never_cross_the_runtime_limit(self):
        phonemes = ("phoneme sequence, " * 90).strip()
        pieces = self.kokoro.split_phonemes(phonemes)
        self.assertGreater(len(pieces), 1)
        self.assertTrue(all(len(piece) <= self.kokoro.MAX_PHONEME_CHARACTERS for piece in pieces))
        self.assertEqual("".join(pieces).replace(" ", ""), phonemes.replace(" ", ""))

    def test_long_phonemes_are_all_sent_to_the_model(self):
        import numpy as np

        seen = []

        class Engine:
            def create(self, phonemes, **kwargs):
                seen.append(phonemes)
                return np.zeros(10, dtype=np.float32), 24000

        phonemes = "x" * 1200
        pcm, rate, channels = self.kokoro.synthesize_phonemes(phonemes, "af_heart", engine=Engine())
        self.assertEqual("".join(seen), phonemes)
        self.assertTrue(all(len(piece) <= 500 for piece in seen))
        self.assertEqual((rate, channels), (24000, 1))
        self.assertEqual(len(pcm), len(seen) * 20)

    def test_verified_download_becomes_ready(self):
        import hashlib

        payloads = {"model": b"model bytes", "voices": b"voice bytes"}
        assets = tuple(
            {
                "name": name + ".bin",
                "size": len(payloads[url]),
                "sha256": hashlib.sha256(payloads[url]).hexdigest(),
                "url": url,
            }
            for name, url in (("model", "model"), ("voices", "voices"))
        )

        class Response(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *args):
                self.close()

        paths = self.kokoro.download_models(
            directory=self.tmp,
            assets=assets,
            opener=lambda url, timeout=None: Response(payloads[url]),
        )
        self.assertEqual(
            [open(path, "rb").read() for path in paths], [payloads["model"], payloads["voices"]]
        )
        self.assertTrue(self.kokoro.models_ready(self.tmp, assets))
        # A ready model makes no second network request.
        again = self.kokoro.download_models(
            directory=self.tmp, assets=assets, opener=lambda *args: self.fail("downloaded twice")
        )
        self.assertEqual(paths, again)

    def test_cancelled_download_leaves_no_partial_model(self):
        import hashlib

        data = b"a" * 100
        assets = (
            {
                "name": "model.bin",
                "size": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
                "url": "model",
            },
        )

        class Response(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *args):
                self.close()

        checks = []
        with self.assertRaises(self.kokoro.DownloadCancelled):
            self.kokoro.download_models(
                directory=self.tmp,
                assets=assets,
                opener=lambda url, timeout=None: Response(data),
                cancel_check=lambda: checks.append(True) or len(checks) > 2,
            )
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "model.bin")))
        self.assertFalse(any(name.endswith(".download") for name in os.listdir(self.tmp)))
        self.assertFalse(self.kokoro.models_ready(self.tmp, assets))

    def test_invalid_download_is_not_installed(self):
        assets = (
            {
                "name": "model.bin",
                "size": 3,
                "sha256": "0" * 64,
                "url": "model",
            },
        )

        class Response(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *args):
                self.close()

        with self.assertRaises(self.kokoro.KokoroError):
            self.kokoro.download_models(
                directory=self.tmp, assets=assets, opener=lambda url, timeout=None: Response(b"bad")
            )
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "model.bin")))

    def test_kokoro_export_needs_no_api_key(self):
        seconds = self.tts.write_mp3(
            self.book,
            self._path(),
            {"tts_engine": "kokoro", "kokoro_language": "en-us", "kokoro_voice": "af_heart"},
            request=lambda text: (self.silence, 24000, 1),
        )
        self.assertGreater(seconds, 0)
        self.assertTrue(os.path.exists(self._path()))

    def test_failed_kokoro_export_keeps_the_existing_file(self):
        self._long_book()
        path = self._path()
        with open(path, "wb") as handle:
            handle.write(b"original")
        calls = []

        def fails_after_one(text):
            calls.append(text)
            if len(calls) > 1:
                raise RuntimeError("test failure")
            return self.silence, 24000, 1

        with self.assertRaises(self.tts.SpeechError):
            self.tts.write_mp3(
                self.book,
                path,
                {"tts_engine": "kokoro", "kokoro_language": "en-us", "kokoro_voice": "af_heart"},
                request=fails_after_one,
                workers=1,
            )
        self.assertEqual(open(path, "rb").read(), b"original")
        self.assertFalse(
            any(name.startswith(".accessible-manga-audio-") for name in os.listdir(self.tmp))
        )

    def test_cancelled_kokoro_export_writes_no_file(self):
        result = self.tts.write_mp3(
            self.book,
            self._path(),
            {"tts_engine": "kokoro", "kokoro_language": "en-us", "kokoro_voice": "af_heart"},
            request=lambda text: (self.silence, 24000, 1),
            cancel_check=lambda: True,
        )
        self.assertIsNone(result)
        self.assertFalse(os.path.exists(self._path()))

    def test_cancelled_kokoro_export_can_save_completed_audio(self):
        import threading
        import time as _time

        self._long_book()
        cancelled = threading.Event()
        calls = []

        def speak(text):
            calls.append(text)
            if len(calls) > 1:
                _time.sleep(0.5)
            return self.silence, 24000, 1

        def progress(message, done, total):
            if "percent" in message and not cancelled.is_set():
                cancelled.set()

        path = self._path("partial-kokoro.mp3")
        seconds = self.tts.write_mp3(
            self.book,
            path,
            {"tts_engine": "kokoro", "kokoro_language": "en-us", "kokoro_voice": "af_heart"},
            request=speak,
            workers=1,
            on_progress=progress,
            cancel_check=cancelled.is_set,
            save_partial_check=lambda: True,
        )
        self.assertGreater(seconds, 0)
        self.assertTrue(os.path.exists(path))
        with open(path, "rb") as handle:
            head = handle.read(3)
        self.assertTrue(head.startswith(b"ID3") or head[0] == 0xFF)

    def test_sample_button_activation_includes_enter_and_space(self):
        import wx

        from gui import audio_dialog

        for key in (wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER, wx.WXK_SPACE):
            self.assertTrue(audio_dialog._is_button_activation_key(key))
        self.assertFalse(audio_dialog._is_button_activation_key(ord("A")))

    def test_playing_either_sample_returns_focus_to_the_voice(self):
        from gui import audio_dialog

        class FakeVoiceList:
            def __init__(self):
                self.focused = False

            def IsEnabled(self):
                return True

            def GetSelection(self):
                return 0

            def SetFocus(self):
                self.focused = True

        class FakeDialog:
            def __init__(self, engine):
                self.engine = engine
                self.played = None
                self._closed = False
                self.voices = FakeVoiceList()

            def chosen_engine(self):
                return self.engine

            def _ensure_kokoro(self, callback):
                callback()

            def _play_kokoro_sample(self):
                self.played = self.tts.ENGINE_KOKORO

            def _play_kokoro_sample_and_focus(self):
                self._play_kokoro_sample()
                self._focus_chosen_voice()

            def _play_gemini_sample(self):
                self.played = self.tts.ENGINE_GEMINI

        original_call_after = audio_dialog.wx.CallAfter
        audio_dialog.wx.CallAfter = lambda callback, *args: callback(*args)
        try:
            for engine in (self.tts.ENGINE_KOKORO, self.tts.ENGINE_GEMINI):
                dialog = FakeDialog(engine)
                dialog.tts = self.tts
                dialog._focus_chosen_voice = lambda dialog=dialog: (
                    audio_dialog.AudioOptionsDialog._focus_chosen_voice(dialog)
                )
                audio_dialog.AudioOptionsDialog.on_play(dialog, None)
                self.assertEqual(dialog.played, engine)
                self.assertTrue(dialog.voices.focused)
        finally:
            audio_dialog.wx.CallAfter = original_call_after

    def test_audio_dialog_describes_each_engines_language_support(self):
        from gui import audio_dialog

        explanation = audio_dialog.ENGINE_EXPLANATION
        self.assertIn("nine language and locale choices", explanation)
        self.assertIn("detects the input language automatically", explanation)
        self.assertIn("supports 78 documented languages", explanation)
        self.assertNotIn("supports any language", explanation.lower())

    def test_audio_dialog_explains_the_kokoro_download(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "gui", "audio_dialog.py"), encoding="utf-8") as handle:
            source = handle.read()
        self.assertIn("About the options", source)
        self.assertIn("model and voice", source)
        self.assertIn("before a sample", source)

    def test_new_ui_copy_does_not_rank_the_engines(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "gui", "audio_dialog.py"), encoding="utf-8") as handle:
            source = handle.read().lower()
        for phrase in (
            "better but",
            "free and much faster",
            "more expressive",
            "natural local voices",
            "uses your allowance",
        ):
            self.assertNotIn(phrase, source)

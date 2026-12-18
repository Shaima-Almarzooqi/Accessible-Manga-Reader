import json
import os
import shutil
import tempfile
import unittest

from core import config, prompts


class TestConfig(unittest.TestCase):
    def test_defaults_fill_missing_keys(self):
        tmp = tempfile.mkdtemp(prefix="amr_cfg_")
        original = os.environ.get("APPDATA")
        os.environ["APPDATA"] = tmp
        try:
            with open(config.settings_path(), "w", encoding="utf-8") as f:
                json.dump({"gemini_model": "gemini-3.1-flash-lite"}, f)
            settings = config.load_settings()
            self.assertEqual(settings["gemini_model"], "gemini-3.1-flash-lite")
            self.assertEqual(settings["provider"], "gemini")
            self.assertEqual(settings["verbosity"], config.DEFAULT_SETTINGS["verbosity"])
        finally:
            if original is None:
                del os.environ["APPDATA"]
            else:
                os.environ["APPDATA"] = original
            shutil.rmtree(tmp, ignore_errors=True)

    def test_corrupt_settings_fall_back_to_defaults(self):
        tmp = tempfile.mkdtemp(prefix="amr_cfg_")
        original = os.environ.get("APPDATA")
        os.environ["APPDATA"] = tmp
        try:
            with open(config.settings_path(), "w", encoding="utf-8") as f:
                f.write("{ this is not json")
            settings = config.load_settings()
            self.assertEqual(settings, config.DEFAULT_SETTINGS)
        finally:
            if original is None:
                del os.environ["APPDATA"]
            else:
                os.environ["APPDATA"] = original
            shutil.rmtree(tmp, ignore_errors=True)


class TestSettingsMigration(unittest.TestCase):
    def test_old_single_key_settings_migrate(self):
        tmp = tempfile.mkdtemp(prefix="amr_cfg_")
        original = os.environ.get("APPDATA")
        os.environ["APPDATA"] = tmp
        try:
            with open(config.settings_path(), "w", encoding="utf-8") as f:
                json.dump({"api_key": "sk-old", "model": "claude-opus-4-8"}, f)
            settings = config.load_settings()
            self.assertEqual(settings["anthropic_api_keys"], ["sk-old"])
            self.assertEqual(settings["anthropic_model"], "claude-opus-4-8")
            # A user who had a working Anthropic key keeps using it.
            self.assertEqual(settings["provider"], "anthropic")
            self.assertEqual(settings["gemini_api_keys"], [])
        finally:
            if original is None:
                del os.environ["APPDATA"]
            else:
                os.environ["APPDATA"] = original
            shutil.rmtree(tmp, ignore_errors=True)


class TestKeyParsing(unittest.TestCase):
    def test_parse_lines_strips_and_dedupes(self):
        text = "  key-one \n\nkey-two\nkey-one\n   \nkey-three"
        self.assertEqual(config.parse_api_keys(text), ["key-one", "key-two", "key-three"])

    def test_parse_empty(self):
        self.assertEqual(config.parse_api_keys("   \n\n"), [])


class TestTellingSavedKeysApart(unittest.TestCase):
    """Saved keys are listed one per entry, so each has to be nameable.

    Ten keys in a single text box cannot be told apart by ear, and
    deleting one by hand risks damaging the key above it. Settings
    lists them instead, which means every entry has to carry enough to
    identify it: the position the rest of the app counts by, and enough
    of the key itself to tell two of them apart.
    """

    def test_entry_names_the_position_and_the_last_four(self):
        self.assertEqual(
            config.describe_api_key(3, "AIzaSyAbCdEfGhIjKlMnOp4f7a"), "Key 3, ending 4f7a"
        )

    def test_two_keys_from_one_project_are_still_told_apart(self):
        # Keys issued together share a long prefix, so the start of a
        # key identifies nothing; the end is what differs.
        first = config.describe_api_key(1, "AIzaSyCommonPrefix_aaaa1111")
        second = config.describe_api_key(2, "AIzaSyCommonPrefix_bbbb2222")
        self.assertNotEqual(first, second)

    def test_surrounding_space_is_ignored(self):
        self.assertEqual(
            config.describe_api_key(1, "  AIzaSyAbCdEfGhIjKl9z8y  "), "Key 1, ending 9z8y"
        )

    def test_a_short_key_is_listed_by_position_alone(self):
        # Reading out most of a four-character key would show the key
        # rather than identify it.
        self.assertEqual(config.describe_api_key(2, "abcd"), "Key 2")

    def test_a_blank_key_still_gets_an_entry(self):
        # Nothing blank should reach the list, but an entry with no
        # text at all would be unreachable if one ever did.
        self.assertEqual(config.describe_api_key(1, ""), "Key 1")
        self.assertEqual(config.describe_api_key(1, None), "Key 1")

    def test_the_whole_key_is_never_in_the_entry(self):
        key = "AIzaSyAbCdEfGhIjKlMnOpQrSt"
        self.assertNotIn(key, config.describe_api_key(1, key))

    def test_positions_match_what_the_key_test_reports(self):
        # check_keys and the quota messages both report by position, so
        # "Key 2" has to mean the same thing in all three places.
        keys = ["AIzaSyFirstKeyaaaa1111", "AIzaSySecondKeybbbb2222"]
        listed = [config.describe_api_key(position, key) for position, key in enumerate(keys, 1)]
        self.assertTrue(listed[0].startswith("Key 1,"))
        self.assertTrue(listed[1].startswith("Key 2,"))
        from core import api_client

        checked = api_client.check_keys("gemini", keys, fetch=lambda *a, **k: ["gemini-3.6-flash"])
        self.assertEqual([r["position"] for r in checked], [1, 2])

    def test_no_cap_on_how_many_keys_are_stored(self):
        # The old ten-key cap was ours, not the services'.
        self.assertFalse(hasattr(config, "MAX_API_KEYS"))
        many = ["AIzaSyKeyNumber%04d" % n for n in range(25)]
        self.assertEqual(len(config.parse_api_keys("\n".join(many))), 25)


class TestRetiredModels(unittest.TestCase):
    """Somebody sitting on a shut-down model is moved off it quietly.

    Otherwise their next book stops working with a message about a
    model they never chose.
    """

    def setUp(self):
        self.appdata = tempfile.mkdtemp()
        self.previous = os.environ.get("APPDATA")
        os.environ["APPDATA"] = self.appdata
        os.makedirs(config.data_dir(), exist_ok=True)

    def tearDown(self):
        if self.previous is None:
            os.environ.pop("APPDATA", None)
        else:
            os.environ["APPDATA"] = self.previous
        shutil.rmtree(self.appdata, ignore_errors=True)

    def _load_with(self, model):
        with open(config.settings_path(), "w", encoding="utf-8") as handle:
            json.dump(
                {"provider": "gemini", "gemini_model": model, "gemini_api_keys": ["k"]}, handle
            )
        return config.load_settings()

    def test_a_shutdown_model_is_replaced(self):
        self.assertEqual(self._load_with("gemini-2.5-flash")["gemini_model"], "gemini-3.6-flash")

    def test_the_lite_model_moves_to_a_lite_model(self):
        # Somebody chose a cheap, fast model on purpose; the
        # replacement should keep that character.
        self.assertEqual(
            self._load_with("gemini-2.5-flash-lite")["gemini_model"], "gemini-3.5-flash-lite"
        )

    def test_a_current_model_is_left_alone(self):
        self.assertEqual(self._load_with("gemini-3.6-flash")["gemini_model"], "gemini-3.6-flash")

    def test_other_settings_survive_the_move(self):
        self.assertEqual(self._load_with("gemini-2.5-flash")["gemini_api_keys"], ["k"])

    def test_no_offered_model_is_a_retired_one(self):
        retired = config.RETIRED_MODELS["gemini_model"]
        for model in config.SUGGESTED_MODELS["gemini"]:
            self.assertNotIn(model, retired)

    def test_every_replacement_is_one_we_offer(self):
        for replacement in config.RETIRED_MODELS["gemini_model"].values():
            self.assertIn(replacement, config.SUGGESTED_MODELS["gemini"])


class TestOriginalLanguage(unittest.TestCase):
    """Leaving a comic in its own language is now a choice.

    Before this the app always translated, so someone who reads
    Japanese got their Japanese manga rendered into English unless
    they knew to go and change a setting.
    """

    def test_it_is_offered_first(self):
        self.assertEqual(config.SUGGESTED_LANGUAGES[0], config.ORIGINAL_LANGUAGE)

    def test_the_prompt_stops_asking_for_a_translation(self):
        prompt = prompts.build_system_prompt("manga", "detailed", config.ORIGINAL_LANGUAGE)
        self.assertIn("Do not translate", prompt)
        self.assertNotIn("translate it into", prompt)

    def test_a_named_language_still_translates(self):
        prompt = prompts.build_system_prompt("manga", "detailed", "Arabic")
        self.assertIn("translate it into Arabic", prompt)
        self.assertNotIn("Do not translate", prompt)

    def test_the_structural_markers_survive_either_way(self):
        # The parser depends on these, so they stay English regardless.
        for language in (config.ORIGINAL_LANGUAGE, "Japanese"):
            prompt = prompts.build_system_prompt("manga", "detailed", language)
            self.assertIn("=== PAGE n ===", prompt)
            self.assertIn("=== CHARACTER NOTES ===", prompt)

    def test_exports_do_not_claim_a_language_they_cannot_know(self):
        # Saying "English" would have a screen reader read a Japanese
        # book in an English voice.
        self.assertEqual(config.language_code(config.ORIGINAL_LANGUAGE), "")

    def test_a_named_language_still_gets_a_code(self):
        self.assertEqual(config.language_code("Japanese"), "ja")


class TestKeyListMigration(unittest.TestCase):
    def test_single_key_becomes_list(self):
        tmp = tempfile.mkdtemp(prefix="amr_keys_")
        original = os.environ.get("APPDATA")
        os.environ["APPDATA"] = tmp
        try:
            with open(config.settings_path(), "w", encoding="utf-8") as f:
                json.dump(
                    {"provider": "gemini", "gemini_api_key": "AIza-old", "openai_api_key": ""}, f
                )
            settings = config.load_settings()
            self.assertEqual(settings["gemini_api_keys"], ["AIza-old"])
            self.assertEqual(settings["openai_api_keys"], [])
        finally:
            if original is None:
                del os.environ["APPDATA"]
            else:
                os.environ["APPDATA"] = original
            shutil.rmtree(tmp, ignore_errors=True)


class TestLocalEndpoints(unittest.TestCase):
    def test_recognises_local_urls(self):
        for url in (
            "http://localhost:11434/v1",
            "http://127.0.0.1:1234/v1",
            "HTTP://LocalHost:8080/v1",
            "http://[::1]:5000/v1",
        ):
            self.assertTrue(config.is_local_endpoint(url), url)

    def test_remote_and_empty_urls_are_not_local(self):
        for url in (
            "https://api.groq.com/openai/v1",
            "https://openrouter.ai/api/v1",
            "",
            None,
            "https://localhost.evil.com/v1",
        ):
            self.assertFalse(config.is_local_endpoint(url), url)

    def test_local_server_needs_no_api_key(self):
        from core import api_client

        settings = dict(config.DEFAULT_SETTINGS)
        settings.update(
            {
                "provider": "custom",
                "custom_api_keys": [],
                "custom_model": "qwen3-vl:8b",
                "custom_base_url": "http://localhost:11434/v1",
            }
        )
        client = api_client.create_client(settings)
        self.assertEqual(client.api_keys, ["local"])
        self.assertEqual(client._client_for(0).URL, "http://localhost:11434/v1/chat/completions")

    def test_remote_service_still_requires_a_key(self):
        from core import api_client

        settings = dict(config.DEFAULT_SETTINGS)
        settings.update(
            {
                "provider": "custom",
                "custom_api_keys": [],
                "custom_model": "llama-4-scout",
                "custom_base_url": "https://api.groq.com/openai/v1",
            }
        )
        with self.assertRaises(api_client.ApiError):
            api_client.create_client(settings)


class TestComicTypeSettings(unittest.TestCase):
    def test_default_comic_type_and_custom_prompts(self):
        self.assertEqual(config.DEFAULT_SETTINGS["comic_type"], "manga")
        cp = config.DEFAULT_SETTINGS["custom_prompts"]
        for key in ("manga", "manhwa", "webtoon", "western"):
            self.assertEqual(cp[key], "")

    def test_migration_from_reading_direction(self):
        tmp = tempfile.mkdtemp(prefix="amr_ctype_")
        original = os.environ.get("APPDATA")
        os.environ["APPDATA"] = tmp
        try:
            with open(config.settings_path(), "w", encoding="utf-8") as f:
                json.dump({"reading_direction": "ltr"}, f)
            settings = config.load_settings()
            self.assertEqual(settings["comic_type"], "western")
            self.assertNotIn("reading_direction", settings)
        finally:
            if original is None:
                os.environ.pop("APPDATA", None)
            else:
                os.environ["APPDATA"] = original
            shutil.rmtree(tmp, ignore_errors=True)


class TestModelDefaultsAndLists(unittest.TestCase):
    def test_gemini_default_is_stable_flash(self):
        # Read against real pages, 3.6 Flash found more of the
        # dialogue than any other Gemini model and never reported an
        # inner thought on a page that has none. Over the same runs
        # 3.8 Flash answered one request in five, the rest timing out
        # or returning high-demand errors, so it stays on the list
        # but not as the default.
        self.assertEqual(config.SUGGESTED_MODELS["gemini"][0], "gemini-3.6-flash")
        self.assertEqual(config.DEFAULT_SETTINGS["gemini_model"], "gemini-3.6-flash")
        self.assertIn(config.DEFAULT_SETTINGS["gemini_model"], config.SUGGESTED_MODELS["gemini"])

    def test_every_default_model_is_in_its_suggested_list(self):
        for service in ("gemini", "anthropic", "openai", "openrouter"):
            default = config.DEFAULT_SETTINGS["%s_model" % service]
            self.assertIn(default, config.SUGGESTED_MODELS[service], service)

    def test_the_reading_options_window_is_shown_by_default(self):
        self.assertTrue(config.DEFAULT_SETTINGS["show_reading_options"])

    def test_the_settings_the_book_now_owns_are_gone(self):
        # Script style, the instructions prompt and the bank offer all
        # moved onto the book or into one window. A key left behind in
        # the defaults would be read by nothing.
        for retired in (
            "script_style",
            "ask_instructions_before_processing",
            "ask_character_bank_after_processing",
        ):
            self.assertNotIn(retired, config.DEFAULT_SETTINGS)

    def test_gemini_list_offers_several_current_models(self):
        models = config.SUGGESTED_MODELS["gemini"]
        # Four, since the 2.5 pair were removed ahead of their
        # October shutdown and the preview id with them.
        self.assertGreaterEqual(len(models), 4)
        self.assertEqual(len(set(models)), len(models))  # no duplicates


class TestNewProviderModels(unittest.TestCase):
    """Models added after 1.0.0. Adding one never moves a default by
    itself, and when a default does move it reaches new installs
    only: a reader whose books were processed by a given model keeps
    it, because their saved choice is what the app reads."""

    def test_the_current_anthropic_pair_is_offered(self):
        models = config.SUGGESTED_MODELS["anthropic"]
        self.assertIn("claude-sonnet-5-5", models)
        self.assertIn("claude-opus-5-5", models)

    def test_the_older_opus_stays(self):
        # Anthropic lists it as active into 2027, so there is no
        # reason to take a working model away from anyone.
        models = config.SUGGESTED_MODELS["anthropic"]
        self.assertIn("claude-opus-5", models)

    def test_the_anthropic_default_reads_lettering_closest(self):
        # Haiku 5.5 found more of the dialogue on real pages than
        # either Sonnet, kept the lettering's own capitals, and
        # costs a fraction as much.
        self.assertEqual(config.DEFAULT_SETTINGS["anthropic_model"], "claude-haiku-5-5")

    def test_the_gpt_6_family_is_offered(self):
        models = config.SUGGESTED_MODELS["openai"]
        for name in ("gpt-6-astra", "gpt-6.1-sol", "gpt-6-luna"):
            self.assertIn(name, models)

    def test_the_5_6_models_stay(self):
        # None of them are deprecated, so they keep working.
        models = config.SUGGESTED_MODELS["openai"]
        for name in ("gpt-5.6", "gpt-5.6-terra", "gpt-5.6-luna"):
            self.assertIn(name, models)

    def test_the_openai_default_reads_images_for_less(self):
        # "gpt-5.6" routes to GPT-5.6 Sol, a reasoning model at
        # $4/$20 -- the dearest non-flagship on the list, and a
        # strange thing to describe comic pages with. 6.1 Terra is
        # the only model either provider calls built for reading
        # images, at a quarter the price.
        self.assertEqual(config.DEFAULT_SETTINGS["openai_model"], "gpt-6.1-terra")

    def test_the_gemini_default_is_the_one_that_read_best(self):
        self.assertEqual(config.DEFAULT_SETTINGS["gemini_model"], "gemini-3.6-flash")
        self.assertIn("gemini-3.8-flash", config.SUGGESTED_MODELS["gemini"])

    def test_no_list_repeats_a_model(self):
        for service, models in config.SUGGESTED_MODELS.items():
            self.assertEqual(len(set(models)), len(models), service)


class TestVoiceModelsAreSettledReleases(unittest.TestCase):
    """The voice models were all previews, which is why their
    allowances were so tight. Both offered now are settled releases."""

    def _tts(self):
        from core import tts

        return tts

    def test_only_the_settled_pair_is_offered(self):
        names = [name for name, _ in self._tts().TTS_MODELS]
        self.assertEqual(names, ["gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts"])

    def test_no_preview_voice_model_is_offered(self):
        for name, _ in self._tts().TTS_MODELS:
            self.assertNotIn("preview", name)

    def test_the_default_is_the_first_offered(self):
        self.assertEqual(self._tts().DEFAULT_TTS_MODEL, self._tts().TTS_MODELS[0][0])

    def test_the_default_setting_matches(self):
        self.assertEqual(config.DEFAULT_SETTINGS["tts_model"], self._tts().DEFAULT_TTS_MODEL)

    def test_a_saved_legacy_voice_model_is_moved_on(self):
        # Otherwise the setting points at a model marked legacy, or at
        # one served only to projects that already used it, and the
        # export fails for a reason the reader cannot act on.
        for old in (
            "gemini-3.1-flash-tts-preview",
            "gemini-2.5-flash-preview-tts",
            "gemini-2.5-pro-preview-tts",
        ):
            moved = config._migrate({"tts_model": old})["tts_model"]
            self.assertEqual(moved, "gemini-3.8-flash-tts", old)

    def test_a_chosen_voice_model_is_left_alone(self):
        kept = config._migrate({"tts_model": "gemini-3.8-flash-lite-tts"})["tts_model"]
        self.assertEqual(kept, "gemini-3.8-flash-lite-tts")

    def test_every_retired_model_points_at_one_we_offer(self):
        # Covers every service at once, so a future retirement cannot
        # be added with a replacement that is not on the list.
        offered = {
            "gemini_model": config.SUGGESTED_MODELS["gemini"],
            "tts_model": [name for name, _ in self._tts().TTS_MODELS],
            "anthropic_model": config.SUGGESTED_MODELS["anthropic"],
        }
        for setting, replacements in config.RETIRED_MODELS.items():
            self.assertIn(setting, offered, setting)
            for old, new in replacements.items():
                self.assertIn(new, offered[setting], new)
                self.assertNotIn(old, offered[setting], old)


class TestConvertedPagesSetting(unittest.TestCase):
    """The processing window shows converted pages one at a time by
    default, so the box can be navigated and does not move under a
    reader as more pages land."""

    def test_one_page_at_a_time_is_the_default(self):
        self.assertTrue(config.DEFAULT_SETTINGS["converted_pages_one_page"])

    def test_setting_survives_a_save_and_load(self):
        appdata = tempfile.mkdtemp()
        old = os.environ.get("APPDATA")
        os.environ["APPDATA"] = appdata
        try:
            settings = config.load_settings()
            self.assertTrue(settings["converted_pages_one_page"])
            settings["converted_pages_one_page"] = False
            config.save_settings(settings)
            self.assertFalse(config.load_settings()["converted_pages_one_page"])
        finally:
            if old is None:
                os.environ.pop("APPDATA", None)
            else:
                os.environ["APPDATA"] = old
            shutil.rmtree(appdata, ignore_errors=True)


class TestDeprecatedGeminiModelsAreGone(unittest.TestCase):
    """Google deprecated 3.7 Flash and 3.5 Flash in October 2026 and
    routes their requests to 3.8 Flash and 3.6 Flash. Offering them
    would list the same two models twice under older names, and a
    reader picking 3.7 would be told they were using a model they
    were not.
    """

    def _loaded(self, model):
        saved = {"gemini_model": model}
        config._migrate(saved)
        return saved["gemini_model"]

    def test_neither_is_offered(self):
        for model in ("gemini-3.7-flash", "gemini-3.5-flash"):
            self.assertNotIn(model, config.SUGGESTED_MODELS["gemini"])

    def test_a_saved_choice_moves_where_google_routes_it(self):
        self.assertEqual("gemini-3.8-flash", self._loaded("gemini-3.7-flash"))
        self.assertEqual("gemini-3.6-flash", self._loaded("gemini-3.5-flash"))

    def test_the_lite_pair_is_untouched(self):
        for model in ("gemini-3.5-flash-lite", "gemini-3.1-flash-lite"):
            self.assertIn(model, config.SUGGESTED_MODELS["gemini"])
            self.assertEqual(model, self._loaded(model))

    def test_every_replacement_is_a_model_still_offered(self):
        # 2.5 Flash used to be moved to 3.5 Flash, which this change
        # removes. A replacement that is no longer on the list leaves
        # the reader pointed at something they cannot select again.
        for setting, moves in config.RETIRED_MODELS.items():
            if setting != "gemini_model":
                continue
            for gone, replacement in moves.items():
                self.assertIn(replacement, config.SUGGESTED_MODELS["gemini"], gone)


class TestRecommendedModelLabel(unittest.TestCase):
    """One model in the Gemini box is marked, so a reader who does not
    follow model releases has somewhere obvious to start. The mark is
    on the label only: the box is editable and what gets saved has to
    stay a plain model id.
    """

    def test_only_the_recommended_model_is_marked(self):
        self.assertEqual(
            "gemini-3.6-flash (recommended)", config.model_label("gemini", "gemini-3.6-flash")
        )
        self.assertEqual("gemini-3.8-flash", config.model_label("gemini", "gemini-3.8-flash"))

    def test_other_services_are_not_marked(self):
        for service in ("openai", "anthropic", "openrouter", "custom"):
            for model in config.SUGGESTED_MODELS[service]:
                self.assertEqual(model, config.model_label(service, model))

    def test_the_label_turns_back_into_the_id(self):
        for service, model in config.RECOMMENDED_MODELS.items():
            label = config.model_label(service, model)
            self.assertEqual(model, config.model_from_label(label))

    def test_a_plain_id_survives_untouched(self):
        self.assertEqual("gemini-3.6-flash", config.model_from_label("  gemini-3.6-flash  "))

    def test_a_model_the_reader_typed_is_left_alone(self):
        self.assertEqual("my-own-model", config.model_from_label("my-own-model"))
        self.assertEqual("", config.model_from_label(""))

    def test_the_recommendation_is_a_model_that_exists(self):
        for service, model in config.RECOMMENDED_MODELS.items():
            self.assertIn(model, config.SUGGESTED_MODELS[service])

    def test_the_recommendation_matches_the_default(self):
        # Two places saying different things would be worse than
        # saying nothing: the Settings box would recommend one model
        # and arrive set to another.
        for service, model in config.RECOMMENDED_MODELS.items():
            self.assertEqual(model, config.DEFAULT_SETTINGS[service + "_model"], service)


class TestNovemberModelRefresh(unittest.TestCase):
    """The November 2026 pass over Claude and OpenAI.

    Nothing either provider lists was deprecated, so this is about one
    model on each side that arrived after the October refresh, and two
    defaults that were costing more than they needed to.
    """

    def _loaded(self, setting, model):
        saved = {setting: model}
        config._migrate(saved)
        return saved[setting]

    def test_the_new_cheap_claude_is_offered(self):
        # Released 7 October 2026 at a twentieth of Sonnet's input
        # price, and it reads images just the same.
        self.assertIn("claude-haiku-5-5", config.SUGGESTED_MODELS["anthropic"])

    def test_the_old_haiku_is_gone_and_moves_on(self):
        # Anthropic's "not sooner than" floor for Haiku 4.5 passed in
        # October 2026, so it can be put on a 60-day clock at any time.
        self.assertNotIn("claude-haiku-4-5-20251001", config.SUGGESTED_MODELS["anthropic"])
        self.assertEqual(
            "claude-haiku-5-5", self._loaded("anthropic_model", "claude-haiku-4-5-20251001")
        )

    def test_the_vision_openai_model_is_offered_first(self):
        models = config.SUGGESTED_MODELS["openai"]
        self.assertIn("gpt-6.1-terra", models)
        self.assertEqual("gpt-6.1-terra", models[0])

    def test_the_older_defaults_are_still_selectable(self):
        # Moving a default must not take the old one away: a reader
        # part-way through a book keeps the model that started it.
        self.assertIn("claude-sonnet-5-5", config.SUGGESTED_MODELS["anthropic"])
        self.assertIn("gpt-5.6", config.SUGGESTED_MODELS["openai"])

    def test_a_saved_choice_survives_the_new_defaults(self):
        for setting, saved in (
            ("anthropic_model", "claude-sonnet-5-5"),
            ("openai_model", "gpt-5.6"),
            ("gemini_model", "gemini-3.6-flash"),
        ):
            self.assertEqual(saved, self._loaded(setting, saved))

    def test_the_mistranscribing_claude_is_gone_and_moves_on(self):
        # On real pages it wrote the script in a language the comic
        # was not printed in and left the prompt's own label
        # placeholders in the text.
        self.assertNotIn("claude-sonnet-5", config.SUGGESTED_MODELS["anthropic"])
        self.assertEqual("claude-haiku-5-5", self._loaded("anthropic_model", "claude-sonnet-5"))

    def test_every_default_is_a_model_on_its_own_list(self):
        for service in ("gemini", "anthropic", "openai", "openrouter"):
            self.assertIn(
                config.DEFAULT_SETTINGS[service + "_model"],
                config.SUGGESTED_MODELS[service],
                service,
            )

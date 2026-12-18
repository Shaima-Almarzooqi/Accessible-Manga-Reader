import os
import shutil
import tempfile
import types
import unittest

from core import config, library, prompts


class TestPromptParsing(unittest.TestCase):
    SAMPLE = """=== PAGE 12 ===
Panel 1: Two students at the school gate.
Aiko: "You're late again!"
SFX: zaaa -- wind through the trees

=== PAGE 13 ===
Panel 1: Silent. Kenta stares at the ground.

=== CHARACTER NOTES ===
Aiko: short dark hair, class representative.
Kenta: messy hair, always late."""

    def test_parses_pages_and_notes(self):
        scripts, notes = prompts.parse_response(self.SAMPLE)
        self.assertEqual(sorted(scripts), [12, 13])
        self.assertIn("You're late again!", scripts[12])
        self.assertIn("Silent", scripts[13])
        self.assertIn("Kenta: messy hair", notes)
        # Notes must not leak into page scripts.
        self.assertNotIn("CHARACTER NOTES", scripts[13])

    def test_missing_notes_is_tolerated(self):
        text = "=== PAGE 1 ===\nPanel 1: A cover page."
        scripts, notes = prompts.parse_response(text)
        self.assertEqual(list(scripts), [1])
        self.assertEqual(notes, "")

    def test_garbage_response_raises(self):
        with self.assertRaises(ValueError):
            prompts.parse_response("Sorry, I chatted instead of working.")

    def test_system_prompt_includes_settings(self):
        prompt = prompts.build_system_prompt("rtl", "concise", "Arabic")
        self.assertIn("RIGHT-TO-LEFT", prompt)
        self.assertIn("CONCISE", prompt)
        self.assertIn("Arabic", prompt)

    def test_user_text_first_batch_and_later_batch(self):
        first = prompts.build_user_text([1, 2], "", "Vol 1")
        self.assertIn("none yet", first)
        later = prompts.build_user_text([3, 4], "Aiko: short hair", "Vol 1")
        self.assertIn("Aiko: short hair", later)
        self.assertIn("pages 3, 4", later)


class TestPanelSplitting(unittest.TestCase):
    SCRIPT = """Panel 1: Two students at the school gate.
Aiko: "You're late again!"
SFX: zaaa -- wind through the trees
Panel 2: Close-up of Kenta's embarrassed smile.
Kenta: "Sorry."
Panel 3: Silent. Aiko turns away."""

    def test_splits_into_units_with_dialogue_attached(self):
        units = prompts.split_panels(self.SCRIPT)
        self.assertEqual(len(units), 3)
        self.assertIn("You're late again!", units[0])
        self.assertIn("SFX: zaaa", units[0])
        self.assertTrue(units[1].startswith("Panel 2:"))
        self.assertIn("Silent", units[2])

    def test_preamble_attaches_to_first_unit(self):
        script = "Cover page of volume two.\n" + self.SCRIPT
        units = prompts.split_panels(script)
        self.assertEqual(len(units), 3)
        self.assertTrue(units[0].startswith("Cover page"))

    def test_no_markers_is_single_unit(self):
        units = prompts.split_panels("A title page reading Volume 3.")
        self.assertEqual(units, ["A title page reading Volume 3."])

    def test_empty_script(self):
        self.assertEqual(prompts.split_panels("   "), [])


class TestPanelPositions(unittest.TestCase):
    SCRIPT = """Panel 1 (top right): Two students at the school gate.
Aiko: "You're late again!"
Panel 2 (top left): Close-up of Kenta's embarrassed smile.
Panel 3 (bottom half): Silent. Aiko turns away."""

    def test_split_handles_position_parentheticals(self):
        units = prompts.split_panels(self.SCRIPT)
        self.assertEqual(len(units), 3)
        self.assertIn("You're late again!", units[0])
        self.assertTrue(units[2].startswith("Panel 3 (bottom half):"))

    def test_position_extraction(self):
        units = prompts.split_panels(self.SCRIPT)
        self.assertEqual(prompts.panel_position(units[0]), "top right")
        self.assertEqual(prompts.panel_position(units[2]), "bottom half")

    def test_old_scripts_without_positions_still_work(self):
        script = "Panel 1: A quiet street.\nPanel 2: A cat appears."
        units = prompts.split_panels(script)
        self.assertEqual(len(units), 2)
        self.assertEqual(prompts.panel_position(units[0]), "")

    def test_system_prompt_teaches_positions_and_strict_rtl(self):
        prompt = prompts.build_system_prompt("rtl", "detailed", "English")
        self.assertIn("(<position>)", prompt)
        self.assertIn("top right", prompt)
        self.assertIn("EVERY level", prompt)
        self.assertIn("Vertical Japanese text columns", prompt)


class TestUserInstructions(unittest.TestCase):
    def test_instructions_included_in_user_text(self):
        text = prompts.build_user_text(
            [1, 2], "", "Vol 1", user_instructions="Aiko: short dark hair. Kenta: messy hair."
        )
        self.assertIn("READER'S INSTRUCTIONS", text)
        self.assertIn("Kenta: messy hair.", text)
        # Instructions come before the character notes section.
        self.assertLess(text.index("READER'S INSTRUCTIONS"), text.index("CHARACTER NOTES"))

    def test_blank_instructions_add_nothing(self):
        text = prompts.build_user_text([1], "", "Vol 1", user_instructions="   ")
        self.assertNotIn("READER'S INSTRUCTIONS", text)

    def test_instructions_round_trip_in_book(self):
        tmp = tempfile.mkdtemp(prefix="amr_instr_")
        try:
            book = library.Book(tmp)
            book.user_instructions = "Main character is Yuki."
            book.save()
            loaded = library.Book.load(tmp)
            self.assertEqual(loaded.user_instructions, "Main character is Yuki.")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class TestVerbosityAndObjectivity(unittest.TestCase):
    def test_extensive_verbosity_present(self):
        prompt = prompts.build_system_prompt("rtl", "extensive", "English")
        self.assertIn("EXTENSIVE", prompt)
        self.assertIn("length is unlimited", prompt)
        self.assertIn("speed lines", prompt)
        self.assertIn("objectivity rule applies in full", prompt)

    def test_extensive_list_is_framed_as_a_checklist(self):
        # The numbered points are what to cover, not sections to print.
        # Presenting them as output structure is what made some models
        # emit "Composition:" / "Characters:" headings.
        prompt = prompts.build_system_prompt("rtl", "extensive", "English")
        self.assertIn("checklist of what to COVER", prompt)
        self.assertIn("not a structure to reproduce", prompt)
        self.assertIn("never print their names as headings", prompt)
        self.assertIn("weave them into", prompt)

    def test_extensive_does_not_ask_to_name_absent_categories(self):
        # The old wording told the model to say a category was empty,
        # which produced category labels in the output.
        prompt = prompts.build_system_prompt("rtl", "extensive", "English")
        self.assertNotIn("say so in a few words", prompt)
        self.assertNotIn("plain white background", prompt)
        self.assertIn("do not name the category to say so", prompt)

    def test_objectivity_rule_at_every_level(self):
        for verbosity in ("concise", "detailed", "extensive"):
            prompt = prompts.build_system_prompt("rtl", verbosity, "English")
            self.assertIn("camera, not a critic", prompt)
            self.assertIn("only what is visibly drawn", prompt)

    def test_unknown_verbosity_falls_back_to_detailed(self):
        prompt = prompts.build_system_prompt("rtl", "nonsense", "English")
        self.assertIn("DETAILED", prompt)


class TestStoryNarrationStyle(unittest.TestCase):
    """Story prose is optional and keeps the established parser shell."""

    def test_panel_scripts_remain_the_default(self):
        book = types.SimpleNamespace(script_style="", scripts={})
        self.assertEqual(library.processing_settings(book, {})["script_style"], "panel")
        prompt = prompts.build_system_prompt("manga", "detailed", "English")
        self.assertIn('<Speaker>: "<dialogue>"', prompt)
        self.assertNotIn("writing a continuous story", prompt)

    def test_story_prompt_keeps_layout_and_parser_markers(self):
        prompt = prompts.build_system_prompt("manga", "detailed", "English", script_style="story")
        self.assertIn("RIGHT-TO-LEFT", prompt)
        self.assertIn("=== PAGE <number> ===", prompt)
        self.assertIn("Panel <n> (<position>):", prompt)
        self.assertIn("natural third-person present-tense prose", prompt)
        self.assertIn("Do not write separate speaker", prompt)
        self.assertNotIn('<Speaker>: "<dialogue>"', prompt)
        self.assertNotIn("<SFX>: <sound>", prompt)

    def test_story_prompt_keeps_exact_text_and_objectivity(self):
        prompt = prompts.build_system_prompt(
            "western", "extensive", "English", script_style="story"
        )
        self.assertIn("Preserve its words, order, capitalisation", prompt)
        self.assertIn("Never invent anything", prompt)
        self.assertIn("every panel and every piece of printed text", prompt)
        self.assertIn("without headings, checklists, or interpretation", prompt)

    def test_original_language_story_instructions_read_naturally(self):
        prompt = prompts.build_system_prompt(
            "manga", "detailed", config.ORIGINAL_LANGUAGE, script_style="story"
        )
        self.assertNotIn(config.ORIGINAL_LANGUAGE, prompt)
        self.assertIn("the language the comic's dialogue is printed in", prompt)

    def test_story_continuity_is_context_not_text_to_repeat(self):
        text = prompts.build_user_text(
            [5, 6],
            "",
            "Example Book",
            script_style="story",
            previous_ending="A figure closes the door behind them.",
        )
        self.assertIn("PREVIOUS ENDING FOR CONTINUITY ONLY", text)
        self.assertIn("do not repeat", text)
        self.assertIn("A figure closes the door", text)
        self.assertIn("Produce the story narration now.", text)

    def test_panel_user_text_does_not_gain_story_context(self):
        text = prompts.build_user_text([5], "", previous_ending="This must not be included.")
        self.assertNotIn("PREVIOUS ENDING", text)
        self.assertNotIn("This must not be included", text)
        self.assertIn("Produce the script now.", text)

    def test_a_partial_book_cannot_silently_mix_styles(self):
        book = types.SimpleNamespace(script_style="panel", scripts={1: "Panel 1: A door."})
        settings = library.processing_settings(book, {"script_style": "story"})
        self.assertEqual(settings["script_style"], "panel")

    def test_an_empty_book_takes_the_style_chosen_for_it(self):
        # The style lives on the book, so a global preference cannot
        # reach in and change what an unread book will be read as.
        book = types.SimpleNamespace(script_style="story", scripts={})
        settings = library.processing_settings(book, {"script_style": "panel"})
        self.assertEqual(settings["script_style"], "story")

    def test_a_book_with_no_style_of_its_own_reads_as_panels(self):
        book = types.SimpleNamespace(script_style="", scripts={})
        settings = library.processing_settings(book, {"script_style": "story"})
        self.assertEqual(settings["script_style"], "panel")


class TestLanguageSetting(unittest.TestCase):
    def test_suggested_languages_offered(self):
        self.assertIn("English", config.SUGGESTED_LANGUAGES)
        self.assertIn("Arabic", config.SUGGESTED_LANGUAGES)
        self.assertIn("Japanese", config.SUGGESTED_LANGUAGES)

    def test_any_language_reaches_the_prompt(self):
        # The box stays editable, so a language not on the list must
        # still be honoured.
        prompt = prompts.build_system_prompt("rtl", "detailed", "Swahili")
        self.assertIn("WRITE THE ENTIRE SCRIPT IN Swahili", prompt)

    def test_listed_language_reaches_the_prompt(self):
        prompt = prompts.build_system_prompt("rtl", "detailed", "Arabic")
        self.assertIn("WRITE THE ENTIRE SCRIPT IN Arabic", prompt)

    def test_language_covers_descriptions_not_only_text(self):
        # The setting governs the whole script -- panel descriptions as
        # well as translated dialogue -- so a non-English target does
        # not produce a mixed-language script.
        prompt = prompts.build_system_prompt("manga", "detailed", "Spanish")
        self.assertIn("every panel description", prompt)
        self.assertIn("all dialogue", prompt)

    def test_labels_and_speaker_names_are_in_target_language(self):
        # The labels used to be printed in English in the template with
        # a note underneath saying they were only English because the
        # instructions were. Models copied the template and ignored the
        # note, so the template now carries placeholders instead and
        # there is no English label left to copy.
        for comic_type in prompts.COMIC_TYPE_TEXT:
            for language in ("English", "Arabic", config.ORIGINAL_LANGUAGE):
                prompt = prompts.build_system_prompt(comic_type, "detailed", language)
                self.assertIn("<NARRATION>", prompt)
                self.assertIn("<SFX>", prompt)
                self.assertIn("<TEXT>", prompt)
                self.assertIn("<THINKING>", prompt)
                self.assertIn("placeholders, not words to copy", prompt)
                for literal in ("Narration:", "SFX:", "Text:", "(thinking)", "(off-panel)"):
                    self.assertNotIn(literal, prompt)
        # The instruction has to name the language the labels are
        # to be written in, whichever language that is.
        self.assertIn(
            "in the language this script is being written in, which is Arabic",
            prompts.build_system_prompt("manga", "detailed", "Arabic"),
        )

    def test_the_labels_are_settled_once_and_kept(self):
        # A book whose labels change halfway through reads as two
        # different books, and batches are separate requests.
        prompt = prompts.build_system_prompt("manga", "detailed", "Arabic")
        self.assertIn("LABELS:", prompt)
        self.assertIn("reuse those exact four words", prompt)

    def test_only_structural_markers_stay_in_english(self):
        prompt = prompts.build_system_prompt("manga", "detailed", "Arabic")
        self.assertIn("three structural markers", prompt)
        self.assertIn('the "=== PAGE n ===" line', prompt)
        self.assertIn('"Panel n (position):" prefix', prompt)
        self.assertIn('"=== CHARACTER NOTES ===" line', prompt)

    def test_character_notes_are_written_in_target_language(self):
        # The notes carry between batches, so they must use the same
        # transliterated names as the script or names would drift.
        prompt = prompts.build_system_prompt("manga", "detailed", "Arabic")
        self.assertIn("Write the list in Arabic too", prompt)
        # The language is named earlier in the same sentence, so
        # the spelling clause no longer repeats it: naming it here
        # read as "the same the comic's own language spelling"
        # once the language was a phrase rather than a name.
        self.assertIn("the same spelling you use in the script", prompt)

    def test_fallback_labels_follow_the_language(self):
        prompt = prompts.build_system_prompt("manga", "detailed", "Arabic")
        self.assertIn('the equivalent in Arabic of "Off-panel voice:" or "Unknown:"', prompt)

    def test_names_are_transliterated_into_the_target_alphabet(self):
        # Character names now follow the target language's alphabet, and
        # the speaker label matches the spelling used in the description
        # so the two never diverge.
        prompt = prompts.build_system_prompt("manga", "detailed", "Arabic")
        self.assertIn("transliterated into the Arabic alphabet", prompt)
        self.assertIn(
            "the speaker label for that same character uses that identical spelling", prompt
        )


class TestStricterPromptRules(unittest.TestCase):
    def test_worked_example_present(self):
        prompt = prompts.build_system_prompt("rtl", "detailed", "English")
        self.assertIn("top right, 2) top center, 3) top left", prompt)
        self.assertIn("RETURN TO ITS RIGHT EDGE", prompt)
        # The instruction to map the page before writing now lives in
        # its own MAPPING THE PAGE section rather than inline here.
        self.assertIn("work out its actual layout", prompt)

    def test_completeness_rule_present_at_every_verbosity(self):
        for verbosity in ("concise", "detailed", "extensive"):
            prompt = prompts.build_system_prompt("rtl", verbosity, "English")
            self.assertIn("COMPLETENESS IS MANDATORY", prompt)
            self.assertIn("(illegible)", prompt)


class TestCopyingTheTextRatherThanRewordingIt(unittest.TestCase):
    """Read against real pages, models reworded the lettering,
    flattened its capitals into sentence case, merged two bubbles
    into one line, counted bubble-only background as panels, and
    wrote the descriptions in a language the comic was not printed
    in. Each of those has a rule of its own now."""

    def _prompt(self, language="English"):
        return prompts.build_system_prompt("manga", "detailed", language)

    def test_the_text_is_copied_not_reworded(self):
        prompt = self._prompt()
        self.assertIn("TRANSCRIBING THE TEXT", prompt)
        self.assertIn("Copy all text exactly as it is printed", prompt)
        self.assertIn("the same capital letters", prompt)
        self.assertIn("Do not correct spelling or grammar", prompt)

    def test_one_bubble_is_one_line(self):
        prompt = self._prompt()
        self.assertIn("Write exactly one line per bubble", prompt)
        self.assertIn("write two lines", prompt)

    def test_a_chain_of_bubbles_is_still_several_lines(self):
        # The tail rules call a joined chain "one speaker
        # continuing", which was read as one line: a model merged
        # two bubbles of a real page into a single line.
        prompt = self._prompt()
        self.assertIn("they are still separate bubbles", prompt)
        self.assertIn("write one line for each of them", prompt)

    def test_text_with_no_bubble_still_gets_a_line(self):
        # Pages carry bold text printed straight onto the
        # background, and the tail rules treat it as monologue or
        # narration. Counting lines by bubbles alone would drop it.
        prompt = self._prompt()
        self.assertIn("with no bubble around it gets a line of its own", prompt)

    def test_the_text_rule_does_not_reorder_the_output(self):
        # OUTPUT FORMAT puts the panel description first and the
        # dialogue beneath it. Nothing here may suggest otherwise.
        prompt = self._prompt()
        self.assertIn("Take the words from what is printed on the page", prompt)
        self.assertIn("Dialogue lines come AFTER the panel description line", prompt)

    def test_the_rules_hold_when_translating_too(self):
        # Translating changes the choice of words and nothing else:
        # the capitals and the one-line-per-bubble count still hold.
        for language in ("English", "Arabic", config.ORIGINAL_LANGUAGE):
            prompt = self._prompt(language)
            self.assertIn(
                "Translate an all-capitals line into all capital letters", prompt, language
            )
            self.assertIn("Still write one line per bubble", prompt, language)

    def test_a_bubble_on_the_background_is_not_a_panel(self):
        prompt = self._prompt()
        self.assertIn("A panel is one drawn picture", prompt)
        self.assertIn("holds no drawn picture of its own is not a panel", prompt)
        self.assertIn("Do not count a bubble", prompt)

    def test_an_unframed_panel_still_counts(self):
        # A vertical scroll separates panels by a gap in the
        # background rather than a frame, and a panel elsewhere can
        # be drawn borderless on purpose. Both are still panels.
        for comic_type in ("manga", "manhwa", "webtoon", "western"):
            prompt = prompts.build_system_prompt(comic_type, "detailed", "English")
            self.assertIn("A panel may also have no frame at all", prompt, comic_type)
            self.assertIn("Count those as panels too", prompt, comic_type)

    def test_the_language_is_read_off_the_bubbles(self):
        # Two models wrote their descriptions in a language with no
        # presence on the page at all.
        prompt = self._prompt(config.ORIGINAL_LANGUAGE)
        self.assertIn("inside the speech bubbles", prompt)
        self.assertIn("Do not decide it from the setting", prompt)
        self.assertIn("printed in English is an English comic", prompt)

    def test_a_watermark_is_transcribed_like_any_other_text(self):
        prompt = self._prompt()
        self.assertIn("the publisher's or scanlation group's watermark or logo", prompt)
        self.assertIn("for a watermark say that it is a watermark", prompt)

    def test_unbubbled_lettering_is_not_scene_text(self):
        # A character's inner voice printed over the art is literally
        # visible in the art, so it was landing on a text line and
        # reaching the reader as though it were a sign on a wall.
        for comic_type in ("manga", "manhwa", "webtoon", "western"):
            prompt = prompts.build_system_prompt(comic_type, "detailed", "English")
            self.assertIn("with no bubble, no box, and no object it belongs to", prompt, comic_type)
            self.assertIn("is a character's voice or narration instead", prompt, comic_type)

    def test_the_watermark_is_not_caught_by_that(self):
        # A watermark is also printed straight onto the page, so the
        # two rules would contradict each other unless the allowed
        # list names it.
        prompt = self._prompt()
        allowed = prompt.find("A <TEXT> line is for words that belong")
        excluded = prompt.find("Lettering printed straight onto the page")
        self.assertNotEqual(-1, allowed)
        self.assertLess(allowed, excluded)
        self.assertIn("watermark", prompt[allowed:excluded])

    def test_a_plain_bubble_is_speech_not_thought(self):
        # One model marked thirteen of seventeen lines on a page of
        # plain oval bubbles as inner thought, which turns a
        # conversation into one character's monologue.
        for comic_type in ("manga", "manhwa", "webtoon", "western"):
            prompt = prompts.build_system_prompt(comic_type, "detailed", "English")
            self.assertIn(
                "Mark a line as thought only when its bubble is cloud-shaped", prompt, comic_type
            )
            self.assertIn("is speech, with or without a tail", prompt, comic_type)
            self.assertIn("Most lines on a page are speech", prompt, comic_type)

    def test_the_circle_trail_must_be_looked_for(self):
        # A blanket "write it as speech when unsure" made one model
        # drop real thought lines whose bubbles are marked by a faint
        # trail of circles rather than a cloud outline. The absence of
        # a trail has to be established, not assumed.
        for comic_type in ("manga", "manhwa", "webtoon", "western"):
            prompt = prompts.build_system_prompt(comic_type, "detailed", "English")
            self.assertIn("Look for that trail of circles", prompt, comic_type)
            self.assertIn("no cloud outline and no trail of circles", prompt, comic_type)

    def test_text_outside_a_bubble_is_still_monologue(self):
        # The new rule settles what a BUBBLE is. The vertical
        # formats also rule on text with no bubble at all, and that
        # must not be swept up by it.
        for comic_type in ("manhwa", "webtoon"):
            prompt = prompts.build_system_prompt(comic_type, "detailed", "English")
            self.assertIn("is usually internal monologue", prompt, comic_type)

    def test_the_label_placeholders_are_left_alone(self):
        # The substitution these drive is what keeps <SFX> and
        # <TEXT> out of a reader's script; the new rules must not
        # disturb the contract it depends on.
        prompt = self._prompt()
        self.assertIn("are placeholders, not words to copy", prompt)
        for slot in prompts.LABEL_SLOTS:
            self.assertIn("<%s>" % slot, prompt)
        self.assertIn("LABELS:", prompt)


class TestPanelLabelStripping(unittest.TestCase):
    SCRIPT = (
        "Panel 1 (top right): A boy runs down the street.\n"
        'Aiko: "Wait for me!"\n'
        "Panel 2: Silent. She stops.\n"
        "The sign says Panel 3 is next."
    )

    def test_prefixes_removed_content_kept(self):
        stripped = prompts.strip_panel_labels(self.SCRIPT)
        self.assertNotIn("Panel 1", stripped)
        self.assertIn("A boy runs down the street.", stripped)
        self.assertIn('Aiko: "Wait for me!"', stripped)
        self.assertIn("Silent. She stops.", stripped)

    def test_midline_mentions_untouched(self):
        stripped = prompts.strip_panel_labels(self.SCRIPT)
        self.assertIn("The sign says Panel 3 is next.", stripped)

    def test_page_markers_untouched(self):
        text = "Page 2 of 9\nPanel 1 (top left): x."
        stripped = prompts.strip_panel_labels(text)
        self.assertIn("Page 2 of 9", stripped)

    def test_default_setting_shows_labels(self):
        self.assertTrue(config.DEFAULT_SETTINGS["show_panel_labels"])


class TestComicTypes(unittest.TestCase):
    def test_all_four_types_have_rules(self):
        for ctype in ("manga", "manhwa", "webtoon", "western"):
            prompt = prompts.build_system_prompt(ctype, "detailed", "English")
            self.assertIn("READING ORDER", prompt)

    def test_manga_is_right_to_left(self):
        p = prompts.build_system_prompt("manga", "detailed", "English")
        self.assertIn("RIGHT-TO-LEFT", p)
        self.assertIn("top right, 2) top center", p)

    def test_manhwa_is_left_to_right_and_colour(self):
        p = prompts.build_system_prompt("manhwa", "detailed", "English")
        self.assertIn("LEFT to RIGHT", p)
        self.assertIn("manhua", p)
        self.assertIn("colour", p)
        self.assertNotIn("RIGHT-TO-LEFT rule is absolute", p)

    def test_webtoon_is_vertical(self):
        p = prompts.build_system_prompt("webtoon", "detailed", "English")
        self.assertIn("TOP to BOTTOM", p)
        self.assertIn("vertical-scroll", p)

    def test_western_is_z_path(self):
        p = prompts.build_system_prompt("western", "detailed", "English")
        self.assertIn("Z-path", p)
        self.assertIn("LEFT to RIGHT", p)

    def test_legacy_direction_values_still_work(self):
        # Old settings saved rtl/ltr/vertical; these must still resolve.
        self.assertIn("RIGHT-TO-LEFT", prompts.build_system_prompt("rtl", "detailed", "English"))
        self.assertIn("Z-path", prompts.build_system_prompt("ltr", "detailed", "English"))
        self.assertIn(
            "vertical-scroll", prompts.build_system_prompt("vertical", "detailed", "English")
        )

    def test_unknown_type_falls_back_to_manga(self):
        p = prompts.build_system_prompt("nonsense", "detailed", "English")
        self.assertIn("RIGHT-TO-LEFT", p)


class TestPromptEnhancements(unittest.TestCase):
    def test_text_association_rule_present(self):
        p = prompts.build_system_prompt("manga", "detailed", "English")
        self.assertIn("CONNECTING TEXT TO WHAT IT BELONGS TO", p)
        self.assertIn("diagram", p)

    def test_no_honorific_instruction(self):
        # The AI must not be told to add or keep Japanese honorifics; it
        # transcribes whatever the text shows.
        for ctype in ("manga", "manhwa", "webtoon", "western"):
            p = prompts.build_system_prompt(ctype, "detailed", "English")
            self.assertNotIn("-san", p)
            self.assertNotIn("-kun", p)
            self.assertIn("add or remove honorifics", p)

    def test_custom_prompt_included_when_present(self):
        p = prompts.build_system_prompt(
            "manga",
            "detailed",
            "English",
            custom_prompt="Always name the weather in each outdoor scene.",
        )
        self.assertIn("ADDITIONAL INSTRUCTIONS FOR THIS COMIC TYPE", p)
        self.assertIn("name the weather", p)

    def test_custom_prompt_absent_when_empty(self):
        p = prompts.build_system_prompt("manga", "detailed", "English", custom_prompt="   ")
        self.assertNotIn("ADDITIONAL INSTRUCTIONS FOR THIS COMIC TYPE", p)


class TestPageLayoutMap(unittest.TestCase):
    """The model works out the page's panel layout before describing
    it, and sweeps each panel in the tradition's own direction. Grid
    positions suit page-based comics; a vertical webtoon has no columns,
    so it gets a sequence instead."""

    GRID_TYPES = ("manga", "manhwa", "western")
    ALL_TYPES = GRID_TYPES + ("webtoon",)

    def _prompt(self, comic_type="manga", verbosity="detailed"):
        return prompts.build_system_prompt(comic_type, verbosity, "English")

    def test_every_type_maps_the_page_first(self):
        for comic_type in self.ALL_TYPES:
            prompt = self._prompt(comic_type)
            self.assertIn("MAPPING THE PAGE", prompt)
            self.assertIn(prompts.LAYOUT_TEXT[comic_type], prompt)

    def test_manga_orders_rows_right_to_left(self):
        block = prompts.LAYOUT_TEXT["manga"]
        self.assertIn("from RIGHT to LEFT", block)
        self.assertIn("rows from top to bottom", block)

    def test_western_and_manhwa_order_rows_left_to_right(self):
        for comic_type in ("western", "manhwa"):
            block = prompts.LAYOUT_TEXT[comic_type]
            self.assertIn("from LEFT to RIGHT", block)

    def test_the_real_layout_is_read_not_assumed(self):
        # The nine position names are vocabulary, not a template: a
        # page has whatever panels it has.
        for comic_type in self.ALL_TYPES:
            block = prompts.LAYOUT_TEXT[comic_type]
            self.assertIn("actually drawn", block)
            self.assertIn("never assume", block)
            self.assertIn("fixed number of panels", block)

    def test_grid_types_say_the_cells_are_not_a_template(self):
        for comic_type in self.GRID_TYPES:
            block = prompts.LAYOUT_TEXT[comic_type]
            self.assertIn("not a grid the page must fit", block)
            self.assertIn("Only use the nine cell names", block)

    def test_irregular_layouts_are_given_as_examples(self):
        # Rows of two and four, banners and full-page images all need
        # naming or a model will reach for the nine-cell default.
        for comic_type in ("manga", "western"):
            block = prompts.LAYOUT_TEXT[comic_type]
            self.assertIn("two panels is", block)
            self.assertIn("full width top", block)
            self.assertIn("full page", block)

    def test_within_panel_direction_matches_the_tradition(self):
        self.assertIn("sweep the same way: right to left", prompts.LAYOUT_TEXT["manga"])
        for comic_type in ("manhwa", "webtoon", "western"):
            self.assertIn("sweep left to right", prompts.LAYOUT_TEXT[comic_type])

    def test_within_panel_rule_covers_art_and_dialogue(self):
        for comic_type in self.ALL_TYPES:
            block = prompts.LAYOUT_TEXT[comic_type]
            self.assertIn("visual description and to the order of the dialogue lines", block)

    def test_webtoon_gets_no_grid_positions(self):
        # A scrolling strip has no left, centre or right, so grid words
        # would describe a layout the page does not have.
        block = prompts.LAYOUT_TEXT["webtoon"]
        for grid_word in (
            "top right",
            "top left",
            "middle right",
            "middle left",
            "bottom right",
            "bottom left",
            "bottom center",
            "right half",
            "left half",
        ):
            self.assertNotIn(grid_word, block)
        self.assertIn("top, middle, bottom, and full width", block)
        self.assertIn("strictly top to bottom", block)

    def test_manhwa_handles_both_page_shapes(self):
        # The same manhwa can mix grid pages and vertical strips.
        block = prompts.LAYOUT_TEXT["manhwa"]
        self.assertIn("If the page is a grid of panels", block)
        self.assertIn("single vertical strip", block)
        self.assertIn("The same book may contain both", block)

    def test_wide_panels_have_a_form_in_grid_types(self):
        for comic_type in self.GRID_TYPES:
            block = prompts.LAYOUT_TEXT[comic_type]
            self.assertIn("full width top", block)
            self.assertIn("full page", block)

    def test_rows_are_not_assumed_to_hold_three_panels(self):
        for comic_type in ("manga", "western"):
            block = prompts.LAYOUT_TEXT[comic_type]
            self.assertIn("two or four", block)
            self.assertIn("Whatever the layout, that is the sequence", block)

    def test_the_map_is_never_written_out(self):
        # Building a map must not become a preamble in the output.
        prompt = self._prompt()
        self.assertIn("working-out for your own use", prompt)
        self.assertIn("never written out as a list", prompt)

    def test_blocks_are_specific_to_each_tradition(self):
        self.assertEqual(len(set(prompts.LAYOUT_TEXT.values())), 4)

    def test_legacy_direction_values_get_layout_rules(self):
        for legacy, expected in (("rtl", "manga"), ("ltr", "western"), ("vertical", "webtoon")):
            prompt = prompts.build_system_prompt(legacy, "detailed", "English")
            self.assertIn(prompts.LAYOUT_TEXT[expected], prompt)

    def test_unknown_comic_type_falls_back_to_manga_layout(self):
        prompt = prompts.build_system_prompt("nonsense", "detailed", "English")
        self.assertIn(prompts.LAYOUT_TEXT["manga"], prompt)

    def test_layout_applies_at_every_verbosity(self):
        for verbosity in ("concise", "detailed", "extensive"):
            prompt = self._prompt("manga", verbosity)
            self.assertIn("MAPPING THE PAGE", prompt)

    def test_position_vocabulary_points_at_the_map(self):
        prompt = self._prompt()
        self.assertIn("Pick the position from the page map", prompt)


class TestOutputDiscipline(unittest.TestCase):
    """The script must contain the comic and nothing else: no remarks
    from the model about its own work, and no reorganising the page
    into general image-description categories. Both were seen from
    Gemini models in real use."""

    COMIC_TYPES = ("manga", "manhwa", "webtoon", "western")

    def _prompt(self, comic_type="manga", verbosity="detailed"):
        return prompts.build_system_prompt(comic_type, verbosity, "English")

    def test_self_commentary_is_banned_in_every_type(self):
        for comic_type in self.COMIC_TYPES:
            prompt = self._prompt(comic_type)
            self.assertIn("NEVER WRITE ABOUT YOURSELF", prompt)

    def test_the_specific_leaked_phrases_are_named(self):
        # Naming the actual phrases works better than a general rule.
        prompt = self._prompt()
        for phrase in ('"I forgot"', '"oops"', '"correction"', '"apologies"', '"as an AI"'):
            self.assertIn(phrase, prompt)

    def test_self_correction_is_silent(self):
        prompt = self._prompt()
        self.assertIn("do not narrate the fix", prompt)

    def test_unclear_art_is_settled_without_narration(self):
        # The model carries on writing rather than explaining its
        # difficulty, but the wording stays light -- it must not read
        # as another push toward answering Unknown.
        prompt = self._prompt()
        self.assertIn("carry on writing the script", prompt)

    def test_category_headings_are_banned_in_every_type(self):
        for comic_type in self.COMIC_TYPES:
            prompt = self._prompt(comic_type)
            self.assertIn("THE PANEL FORMAT IS THE ONLY STRUCTURE", prompt)

    def test_the_specific_categories_are_named(self):
        prompt = self._prompt()
        for heading in (
            '"Composition"',
            '"Setting"',
            '"Characters"',
            '"Context"',
            '"Summary"',
            '"Mood"',
            '"Art style"',
        ):
            self.assertIn(heading, prompt)

    def test_grouping_across_panels_is_banned(self):
        prompt = self._prompt()
        self.assertIn("never group all the characters", prompt)
        self.assertIn("never gather all the characters", prompt)

    def test_panels_are_completed_one_at_a_time(self):
        for comic_type in self.COMIC_TYPES:
            prompt = self._prompt(comic_type)
            self.assertIn("one panel at a time", prompt)
            self.assertIn("finishing each panel completely", prompt)

    def test_markdown_and_invented_headings_are_banned(self):
        for comic_type in self.COMIC_TYPES:
            prompt = self._prompt(comic_type)
            self.assertIn("NO HEADINGS, LABELS, OR MARKDOWN", prompt)

    def test_no_opening_or_closing_sentence(self):
        prompt = self._prompt()
        self.assertIn("first line of a page is its page header", prompt)

    def test_rules_apply_at_every_verbosity(self):
        for verbosity in ("concise", "detailed", "extensive"):
            prompt = self._prompt("manga", verbosity)
            self.assertIn("NEVER WRITE ABOUT YOURSELF", prompt)
            self.assertIn("THE PANEL FORMAT IS THE ONLY STRUCTURE", prompt)

    def test_existing_objectivity_rule_is_kept(self):
        # The new rules sit alongside the interpretive-commentary ban,
        # they do not replace it.
        prompt = self._prompt()
        self.assertIn("OBJECTIVITY IS STRICT", prompt)
        self.assertIn("Do not add commentary, summaries, chapter recaps", prompt)


class TestPreambleStillReachesTheReader(unittest.TestCase):
    """If a model does emit stray text despite the rules, the reader
    shows it rather than silently dropping it -- losing real content
    would be worse than showing a stray line."""

    def test_preamble_is_attached_to_the_first_panel(self):
        script = (
            "Composition: a wide establishing shot.\n"
            "Panel 1 (top right): A street at dusk.\n"
            'Aiko: "We\'re late."'
        )
        units = prompts.split_panels(script)
        self.assertEqual(len(units), 1)
        self.assertIn("Composition:", units[0])
        self.assertIn("Panel 1", units[0])

    def test_a_script_with_no_panel_markers_is_one_unit(self):
        units = prompts.split_panels("Summary: nothing was parsed.")
        self.assertEqual(len(units), 1)

    def test_normal_scripts_are_unaffected(self):
        script = 'Panel 1 (top right): A street.\nAiko: "Late again."\nPanel 2 (top left): A clock.'
        units = prompts.split_panels(script)
        self.assertEqual(len(units), 2)
        self.assertTrue(units[0].startswith("Panel 1"))
        self.assertTrue(units[1].startswith("Panel 2"))


class TestTailRules(unittest.TestCase):
    """Speech-bubble tails: the artist's own mark of who is speaking.
    The tail outranks proximity, which is what previously caused wrong
    speaker names."""

    COMIC_TYPES = ("manga", "manhwa", "webtoon", "western")

    def _prompt(self, comic_type):
        return prompts.build_system_prompt(comic_type, "detailed", "English")

    def test_every_comic_type_has_tail_rules(self):
        for comic_type in self.COMIC_TYPES:
            self.assertIn(comic_type, prompts.TAIL_TEXT)
            self.assertGreater(len(prompts.TAIL_TEXT[comic_type]), 500)

    def test_tail_section_reaches_every_prompt(self):
        for comic_type in self.COMIC_TYPES:
            prompt = self._prompt(comic_type)
            self.assertIn("WHICH CHARACTER IS SPEAKING", prompt)
            self.assertIn(prompts.TAIL_TEXT[comic_type], prompt)

    def test_tail_outranks_proximity_in_every_type(self):
        for comic_type in self.COMIC_TYPES:
            prompt = self._prompt(comic_type)
            self.assertIn("Proximity is not attribution", prompt)

    def test_bubble_chains_are_one_speaker(self):
        for comic_type in self.COMIC_TYPES:
            self.assertIn("chain", self._prompt(comic_type))

    def test_tailless_bubbles_carry_the_speaker_forward(self):
        # A tail-less bubble should resolve to the previous speaker, NOT
        # become a reason to give up on naming anyone.
        for comic_type in self.COMIC_TYPES:
            prompt = self._prompt(comic_type)
            self.assertIn("no tail", prompt)
            self.assertIn("carry that speaker forward", prompt)

    def test_narration_and_thought_are_not_dialogue(self):
        for comic_type in self.COMIC_TYPES:
            prompt = self._prompt(comic_type)
            self.assertIn("narration", prompt.lower())
            self.assertIn("<THINKING>", prompt)

    def test_rules_are_specific_to_each_tradition(self):
        manga = prompts.TAIL_TEXT["manga"]
        western = prompts.TAIL_TEXT["western"]
        webtoon = prompts.TAIL_TEXT["webtoon"]
        manhwa = prompts.TAIL_TEXT["manhwa"]
        self.assertIn("vertical text", manga)
        self.assertIn("narrow bands", western)
        self.assertNotIn("narrow bands", manga)
        self.assertIn("ABOVE or BELOW", webtoon)
        self.assertIn("ABOVE or BELOW", manhwa)
        self.assertNotIn("ABOVE or BELOW", manga)
        self.assertEqual(len({manga, manhwa, webtoon, western}), 4)

    def test_legacy_direction_values_get_tail_rules(self):
        for legacy, expected in (("rtl", "manga"), ("ltr", "western"), ("vertical", "webtoon")):
            prompt = prompts.build_system_prompt(legacy, "detailed", "English")
            self.assertIn(prompts.TAIL_TEXT[expected], prompt)

    def test_unknown_comic_type_falls_back_to_manga_tails(self):
        prompt = prompts.build_system_prompt("nonsense", "detailed", "English")
        self.assertIn(prompts.TAIL_TEXT["manga"], prompt)

    def test_tail_rules_apply_at_every_verbosity(self):
        for verbosity in ("concise", "detailed", "extensive"):
            prompt = prompts.build_system_prompt("manga", verbosity, "English")
            self.assertIn("Proximity is not attribution", prompt)


class TestLabelsLineDoesNotPoisonLaterBatches(unittest.TestCase):
    """A book read correctly for its first batch and wrongly after it.

    The notes carry a LABELS line naming the words chosen for the four
    labels. The instruction for writing that line used to show the
    placeholders as its template, so a model could copy them into it.
    Handed back as the notes for the next batch, that line then said
    those names WERE the labels, and the script from that batch on
    carried <SFX> and <TEXT> where the reader's own words belonged.
    """

    POISONED = (
        "LABELS: <THINKING>, <NARRATION>, <SFX>, <TEXT>\n"
        "Conan Edogawa: boy with glasses\n"
        "Ran Mouri: long dark hair"
    )
    GOOD = (
        "LABELS: \u062a\u0641\u0643\u064a\u0631, \u0633\u0631\u062f, "
        "\u0645\u0624\u062b\u0631 \u0635\u0648\u062a\u064a, \u0646\u0635\n"
        "Conan Edogawa: boy with glasses"
    )

    def test_a_poisoned_labels_line_is_dropped(self):
        cleaned = prompts.clean_character_notes(self.POISONED)
        self.assertNotIn("LABELS", cleaned)
        self.assertNotIn("<SFX>", cleaned)

    def test_the_character_list_survives_the_cleaning(self):
        # Only the labels have to be chosen again; the names are good.
        cleaned = prompts.clean_character_notes(self.POISONED)
        self.assertIn("Conan Edogawa: boy with glasses", cleaned)
        self.assertIn("Ran Mouri: long dark hair", cleaned)

    def test_a_real_labels_line_is_kept(self):
        # The whole point of the line is that labels stay put across
        # batches, so a good one must not be thrown away with the bad.
        self.assertEqual(prompts.clean_character_notes(self.GOOD), self.GOOD)

    def test_notes_without_a_labels_line_are_untouched(self):
        notes = "Conan Edogawa: boy with glasses"
        self.assertEqual(prompts.clean_character_notes(notes), notes)

    def test_nothing_poisoned_is_stored_from_a_response(self):
        text = (
            "=== PAGE 11 ===\nPanel 1 (center): a room.\n=== CHARACTER NOTES ===\n" + self.POISONED
        )
        scripts, notes = prompts.parse_response(text)
        self.assertIn(11, scripts)
        self.assertNotIn("<SFX>", notes)

    def test_notes_already_saved_are_cleaned_on_the_way_out(self):
        # A book part-processed before the fix still has the bad line
        # in its saved notes, and must not carry it into a new batch.
        text = prompts.build_user_text([12], self.POISONED, "Conan")
        self.assertNotIn("<SFX>", text)
        self.assertNotIn("<TEXT>", text)
        self.assertIn("Conan Edogawa", text)

    def test_the_instruction_no_longer_shows_a_copyable_template(self):
        # The placeholders must not sit directly after "LABELS:",
        # which is what made copying them look correct.
        for language in ("English", "Arabic"):
            prompt = prompts.build_system_prompt("manga", "detailed", language)
            self.assertNotIn("LABELS: <THINKING>", prompt)

    def test_names_may_not_be_wrapped_in_markup(self):
        prompt = prompts.build_system_prompt("manga", "detailed", "Arabic")
        self.assertIn("never wrapped in square brackets", prompt)


class TestOriginalLanguageReadsProperly(unittest.TestCase):
    """With "Original (same as the comic)" chosen there is no language
    name to put in the prompt, so the phrase "the comic's own language"
    goes in instead. Dropped into a slot expecting a name, that produced
    "the ordinary the comic's own language word for ...", which a model
    cannot act on -- and the ones that could not fell back to printing
    the placeholder itself.
    """

    def _prompt(self, language):
        return prompts.build_system_prompt("manga", "extensive", language)

    def test_no_doubled_article_anywhere(self):
        prompt = self._prompt(config.ORIGINAL_LANGUAGE)
        for stutter in ("the the ", "the ordinary the ", "a the "):
            self.assertNotIn(stutter, prompt, stutter)

    def test_the_placeholder_instruction_is_readable(self):
        prompt = self._prompt(config.ORIGINAL_LANGUAGE)
        self.assertIn(
            "in the language this script is being written in, "
            "which is the language the comic's dialogue is "
            "printed in",
            prompt,
        )

    def test_the_language_is_judged_by_the_dialogue(self):
        """Every mention has to carry the dialogue test.

        Said as just "the comic's own language", it was read as the
        language of the signage drawn in the artwork. On an English
        scanlation of a Japanese comic that produced Japanese panel
        descriptions and Japanese speaker names around dialogue that
        was correctly left in English -- a script its reader cannot
        read. ORIGINAL_RULE always said "the language its dialogue is
        printed in"; the shorter phrase lost that.
        """
        prompt = self._prompt(config.ORIGINAL_LANGUAGE)
        self.assertNotIn("the comic's own language", prompt)
        self.assertIn("the language the comic's dialogue is printed in", prompt)

    def test_a_named_language_is_unaffected(self):
        # The description is only for the mode with no name to use.
        prompt = self._prompt("English")
        self.assertNotIn("the language the comic's dialogue", prompt)
        self.assertIn("which is English", prompt)

    def test_the_slot_names_are_not_spelled_out_as_a_warning(self):
        # Warning against the mistake meant naming the four slots
        # again, twice over, and the scripts came back carrying
        # them. The note introduces them once and stops there. A
        # LABELS line that names them instead of words is dropped
        # in code, where the model never sees it.
        for language in ("English", "Arabic", config.ORIGINAL_LANGUAGE):
            prompt = self._prompt(language)
            self.assertNotIn("is not replacing them", prompt)
            self.assertNotIn("are not words and must never appear", prompt)
            self.assertNotIn("LABELS: <THINKING>", prompt)
            self.assertEqual(1, prompt.count("<THINKING>, <NARRATION>, <SFX> and <TEXT>"))


class TestLabelsLineWithoutBrackets(unittest.TestCase):
    """A LABELS line naming the placeholders but with the brackets
    stripped -- "LABELS: THINKING, NARRATION, SFX, TEXT" -- was carried
    into the next batch as though those were the chosen words, so the
    script came back labelled with them. Guarding only the bracketed
    spelling missed it.
    """

    def _clean(self, labels):
        return prompts.clean_character_notes(labels + "\nConan Edogawa: boy with glasses")

    def test_bare_placeholder_names_are_dropped(self):
        cleaned = self._clean("LABELS: THINKING, NARRATION, SFX, TEXT")
        self.assertNotIn("LABELS", cleaned)
        self.assertIn("Conan Edogawa: boy with glasses", cleaned)

    def test_the_bracketed_spelling_is_still_dropped(self):
        self.assertNotIn("LABELS", self._clean("LABELS: <THINKING>, <NARRATION>, <SFX>, <TEXT>"))

    def test_case_does_not_matter(self):
        self.assertNotIn("LABELS", self._clean("labels: thinking, narration, sfx, text"))

    def test_real_words_are_kept(self):
        # The line exists to hold labels steady across batches, so a
        # good one must survive. "Text" is the German word, and in
        # English the real labels are these words themselves -- only
        # the whole line being the template gives it away.
        for good in (
            "LABELS: \u062a\u0641\u0643\u064a\u0631, \u0633\u0631\u062f, "
            "\u0645\u0624\u062b\u0631 \u0635\u0648\u062a\u064a, \u0646\u0635",
            "LABELS: thinking, narration, sound effect, text",
            "LABELS: Gedanken, Erzaehlung, Geraeusch, Text",
            "LABELS: \u601d\u8003, \u30ca\u30ec\u30fc\u30b7\u30e7\u30f3, "
            "\u52b9\u679c\u97f3, \u30c6\u30ad\u30b9\u30c8",
        ):
            self.assertIn("LABELS", self._clean(good), good)

    def test_a_poisoned_line_never_reaches_the_next_batch(self):
        text = prompts.build_user_text(
            [11], "LABELS: THINKING, NARRATION, SFX, TEXT\nConan: boy", "Conan"
        )
        self.assertNotIn("LABELS", text)
        self.assertIn("Conan: boy", text)

    def test_nothing_poisoned_is_stored_from_a_response(self):
        response = (
            "=== PAGE 1 ===\nPanel 1 (center): a room.\n"
            "=== CHARACTER NOTES ===\n"
            "LABELS: THINKING, NARRATION, SFX, TEXT\nConan: boy"
        )
        scripts, notes = prompts.parse_response(response)
        self.assertIn(1, scripts)
        self.assertNotIn("LABELS", notes)


class TestUnknownIsNotEncouraged(unittest.TestCase):
    """Regression guard. An earlier draft of the tail rules also told
    the model that answering "Unknown" was an expected, non-failing
    outcome. In testing that made it answer Unknown far too often, so
    the tail rules must never grow that framing back: the single
    existing rule in the output format is the only place uncertainty is
    licensed."""

    COMIC_TYPES = ("manga", "manhwa", "webtoon", "western")

    def test_unknown_is_mentioned_exactly_once(self):
        # Once, in the OUTPUT FORMAT rules -- the 0.15.0 wording. More
        # than that starts nudging models toward using it, which is
        # what made the reverted 0.16.0 draft over-trigger.
        for comic_type in self.COMIC_TYPES:
            prompt = prompts.build_system_prompt(comic_type, "detailed", "English")
            self.assertEqual(
                prompt.count("Unknown"),
                1,
                "%s prompt mentions Unknown %d times" % (comic_type, prompt.count("Unknown")),
            )

    def test_original_attribution_rule_is_untouched(self):
        prompt = prompts.build_system_prompt("manga", "detailed", "English")
        # The 0.15.0 rule, with the fallback labels allowed in the
        # output language rather than pinned to English, and the
        # language moved after "equivalent": written the other way
        # round it became "the the comic's own language equivalent"
        # whenever the reader chose the comic's own language.
        # What this guards is unchanged -- uncertainty is licensed
        # here and nowhere else, exactly once.
        self.assertIn(
            "Attribute every line of dialogue to a character. Use bubble "
            "tail position, who is shown speaking, and the CHARACTER "
            "NOTES to identify speakers. If genuinely uncertain, use "
            'the equivalent in English of "Off-panel voice:" or '
            '"Unknown:" rather than guessing a name.',
            prompt,
        )

    def test_tail_rules_never_frame_uncertainty_as_desirable(self):
        banned = (
            "not a failure",
            "expected outcome",
            "correct, expected",
            "expect to use it",
            "do not guess a name",
            "rather than guessing",
        )
        for comic_type in self.COMIC_TYPES:
            block = prompts.TAIL_TEXT[comic_type]
            for phrase in banned:
                self.assertNotIn(phrase, block, "%s tail rules contain %r" % (comic_type, phrase))

    def test_off_panel_bullets_push_toward_naming(self):
        # Where a tail leads off-panel, the rules must send the model to
        # neighbouring panels to find a name first.
        for comic_type in self.COMIC_TYPES:
            block = prompts.TAIL_TEXT[comic_type]
            self.assertIn("surrounding panels to name them", block)

    def test_no_standalone_attribution_procedure_block(self):
        # The four-step "WHO IS SPEAKING" block was part of the reverted
        # design and must not return.
        self.assertFalse(hasattr(prompts, "ATTRIBUTION_TEXT"))
        prompt = prompts.build_system_prompt("manga", "detailed", "English")
        self.assertNotIn("WHO IS SPEAKING", prompt)


class TestLabelsAreCarriedIntoTheScript(unittest.TestCase):
    """The model settles on four words, writes them into its LABELS
    line, and then labels the script lines from the template anyway:
    "<TEXT>: ..." where the reader needs "Text: ...". Measured against
    the real service, 3.6 left five of them on five pages and 3.7 left
    eighteen bare ones, both having reported perfectly good words. The
    words it chose are put where the slot names were left standing.
    """

    NOTES = "LABELS: Thought, Narration, Sound Effect, Text\nConan Edogawa: boy with glasses"

    def _labels(self):
        return prompts.labels_from_notes(self.NOTES)

    def test_the_four_words_are_read_off_the_labels_line(self):
        self.assertEqual(
            {
                "THINKING": "Thought",
                "NARRATION": "Narration",
                "SFX": "Sound Effect",
                "TEXT": "Text",
            },
            self._labels(),
        )

    def test_english_words_are_not_mistaken_for_the_template(self):
        # In English the chosen words ARE "thinking" and "narration".
        self.assertEqual(
            {
                "THINKING": "thinking",
                "NARRATION": "narration",
                "SFX": "sound effect",
                "TEXT": "text",
            },
            prompts.labels_from_notes("LABELS: thinking, narration, sound effect, text"),
        )

    def test_the_template_echoed_back_gives_nothing(self):
        for line in (
            "LABELS: <THINKING>, <NARRATION>, <SFX>, <TEXT>",
            "LABELS: THINKING, NARRATION, SFX, TEXT",
        ):
            self.assertEqual({}, prompts.labels_from_notes(line))

    def test_notes_without_a_labels_line_give_nothing(self):
        self.assertEqual({}, prompts.labels_from_notes("Conan: a boy"))
        self.assertEqual({}, prompts.labels_from_notes(""))

    def test_a_short_labels_line_is_not_trusted(self):
        self.assertEqual({}, prompts.labels_from_notes("LABELS: a, b"))

    def test_a_bracketed_label_becomes_the_word(self):
        self.assertEqual(
            'Text: "KenScans" -- top banner',
            prompts.apply_labels('<TEXT>: "KenScans" -- top banner', self._labels()),
        )

    def test_a_bare_shouted_label_becomes_the_word(self):
        self.assertEqual(
            "Sound Effect: zaaa -- wind in the trees",
            prompts.apply_labels("SFX: zaaa -- wind in the trees", self._labels()),
        )

    def test_the_thinking_slot_inside_a_speaker_is_replaced(self):
        self.assertEqual(
            "Conan Edogawa (Thought): I knew it",
            prompts.apply_labels("Conan Edogawa (<THINKING>): I knew it", self._labels()),
        )

    def test_a_label_already_written_properly_is_left_alone(self):
        for line in ('Text: "KenScans" -- top banner', "text: a model that did as it was told"):
            self.assertEqual(line, prompts.apply_labels(line, self._labels()))

    def test_ordinary_lines_are_untouched(self):
        for line in (
            'Woman: "I AM THE VICTIM HERE"',
            "Panel 2 (middle): Indoors, a young man stands",
            "=== PAGE 4 ===",
        ):
            self.assertEqual(line, prompts.apply_labels(line, self._labels()))

    def test_nothing_is_changed_without_words_to_use(self):
        self.assertEqual("<TEXT>: untouched", prompts.apply_labels("<TEXT>: untouched", {}))

    def test_a_parsed_response_comes_back_labelled(self):
        response = (
            "=== PAGE 1 ===\n"
            "Panel 1 (top): A banner over the title.\n"
            '<TEXT>: "KenScans" -- top banner\n'
            "Conan (<THINKING>): so that is how it was done\n"
            "SFX: zaaa -- wind in the trees\n"
            "=== CHARACTER NOTES ===\n" + self.NOTES
        )
        scripts, notes = prompts.parse_response(response)
        page = scripts[1]
        self.assertIn('Text: "KenScans" -- top banner', page)
        self.assertIn("Conan (Thought): so that is how it was done", page)
        self.assertIn("Sound Effect: zaaa -- wind in the trees", page)
        for leftover in ("<TEXT>", "<THINKING>", "SFX:"):
            self.assertNotIn(leftover, page)
        self.assertIn("LABELS: Thought", notes)

    def test_the_previous_notes_cover_a_batch_that_reports_none(self):
        # Notes are optional in a reply; the labels must not change
        # halfway through a book because one batch omitted them.
        response = (
            '=== PAGE 7 ===\nPanel 1 (top): A sign on the wall.\n<TEXT>: "CLOSED" -- on the door'
        )
        scripts, _ = prompts.parse_response(response, previous_notes=self.NOTES)
        self.assertIn('Text: "CLOSED" -- on the door', scripts[7])

    def test_without_any_notes_a_plain_label_is_used(self):
        # A reply with no notes gives nothing to substitute, and the
        # first batch of a book has no earlier notes either. The slot
        # name still has to come out of the script.
        response = (
            "=== PAGE 7 ===\n"
            '<TEXT>: "CLOSED" -- on the door\n'
            "Conan (<THINKING>): the door is locked\n"
            "SFX: click -- the lock turning"
        )
        scripts, _ = prompts.parse_response(response)
        page = scripts[7]
        self.assertIn('Text: "CLOSED" -- on the door', page)
        self.assertIn("Conan (Thought): the door is locked", page)
        self.assertIn("Sound effect: click -- the lock turning", page)
        self.assertNotIn("<", page)

    def test_the_models_own_words_beat_the_plain_label(self):
        response = '=== PAGE 7 ===\n<TEXT>: "CLOSED" -- on the door'
        scripts, _ = prompts.parse_response(response, previous_notes=self.NOTES)
        self.assertIn('Text: "CLOSED" -- on the door', scripts[7])
        self.assertNotIn("Sound effect", scripts[7])


class TestWhatTheReaderSInstructionsClaimToOverride(unittest.TestCase):
    """The instructions box is for anything the reader wants done.

    It used to tell the model that the instructions outranked its own
    identification of characters. With reference pictures in the bank,
    that wording pointed the model at the weaker signal.
    """

    def test_the_instructions_are_sent_as_a_general_override(self):
        text = prompts.build_user_text(
            [1], "", book_title="Harbour Lights", user_instructions="Leave out the margin notes."
        )
        self.assertIn("READER'S INSTRUCTIONS", text)
        self.assertIn("Leave out the margin notes.", text)
        self.assertNotIn("character names", text)

    def test_no_instructions_means_no_block(self):
        text = prompts.build_user_text([1], "", book_title="Harbour Lights")
        self.assertNotIn("READER'S INSTRUCTIONS", text)

    def test_the_import_offer_does_not_call_them_character_names(self):
        source = open(os.path.join("gui", "main_frame.py"), encoding="utf-8-sig").read()
        start = source.index('"Imported %d pages.')
        end = source.index('"Import complete"', start)
        offer = source[start:end]
        self.assertIn("content to include or", offer)
        self.assertIn("character bank", offer)
        self.assertNotIn("like character", offer)

    def test_the_book_menu_opens_the_reading_options(self):
        source = open(os.path.join("gui", "main_frame.py"), encoding="utf-8-sig").read()
        start = source.index('"Reading &options for this book')
        end = source.index("self.on_character_bank", start)
        menu_item = source[start:end]
        self.assertIn("Script style", menu_item)
        self.assertNotIn("character names", menu_item)

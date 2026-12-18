import os
import shutil
import tempfile
import unittest

from core import config
from tests.helpers import make_test_image


class TestCuttingReferencePicturesFromThePages(unittest.TestCase):
    """Where the bank's pictures come from.

    A reader who cannot see the book cannot choose one, and fetching
    from the internet risks the wrong character, the wrong series or a
    plot spoiler, none of which they could detect. So the model points
    at each character and the app crops the reader's own page.
    """

    def setUp(self):
        from core import capture

        self.capture = capture

    def test_a_plain_answer_is_read(self):
        boxes = self.capture.parse_boxes(
            '[{"name": "Vale", "page": 3, "description": "pale coat", "box": [100, 200, 600, 500]}]'
        )
        self.assertEqual(1, len(boxes))
        self.assertEqual("Vale", boxes[0]["name"])
        self.assertEqual(3, boxes[0]["page"])

    def test_an_answer_wrapped_in_prose_is_still_read(self):
        # Models put JSON in a code fence and add a sentence either
        # side often enough that the answer has to be searched for.
        boxes = self.capture.parse_boxes(
            'Here you go:\n```json\n[{"name": "Alcott", "page": 4,'
            ' "box": [0, 0, 400, 300]}]\n```\nHope that helps.'
        )
        self.assertEqual("Alcott", boxes[0]["name"])

    def test_a_backwards_box_is_dropped(self):
        self.assertEqual(
            [], self.capture.parse_boxes('[{"name": "A", "box": [500, 500, 100, 100]}]')
        )

    def test_an_entry_with_no_name_is_dropped(self):
        self.assertEqual([], self.capture.parse_boxes('[{"name": "", "box": [0, 0, 100, 100]}]'))

    def test_an_answer_that_is_not_json_is_not_a_crash(self):
        for answer in ("I could not see anyone.", "", None, "[]", "{}"):
            self.assertEqual([], self.capture.parse_boxes(answer))

    def test_a_crop_too_small_to_show_anything_is_refused(self):
        # A bank entry nobody can see is worse than no entry.
        workspace = tempfile.mkdtemp()
        try:
            page = os.path.join(workspace, "page.jpg")
            make_test_image().save(page, "JPEG")
            target = os.path.join(workspace, "out.png")
            self.assertFalse(self.capture.crop_from_page(page, (0, 0, 1, 1), target))
        finally:
            shutil.rmtree(workspace, ignore_errors=True)

    def test_a_missing_page_is_not_a_crash(self):
        self.assertFalse(
            self.capture.crop_from_page("/no/such/page.jpg", (0, 0, 500, 500), "/no/such/out.png")
        )

    def test_a_character_who_already_has_a_picture_is_left_alone(self):
        # A reader's own choice is never pushed aside by an automatic
        # one.
        from core import series

        appdata = tempfile.mkdtemp()
        previous = os.environ.get("APPDATA")
        os.environ["APPDATA"] = appdata
        try:
            os.makedirs(config.data_dir(), exist_ok=True)
            record = series.blank_series("Riverside Diary")
            folder = series.pictures_dir("Riverside Diary")
            make_test_image().save(os.path.join(folder, "mine.png"), "PNG")
            series.add_picture(record, "Vale", "mine.png", "chosen by hand", "by hand")
            pages = tempfile.mkdtemp()
            page = os.path.join(pages, "0001.jpg")
            make_test_image(600, 900).save(page, "JPEG")
            book = type("Book", (), {"title": "Riverside Diary v2"})()
            saved = self.capture.store(
                record,
                book,
                [{"name": "Vale", "page": 1, "description": "x", "box": (0, 0, 800, 800)}],
                {1: page},
            )
            self.assertEqual([], saved)
            self.assertEqual(
                "mine.png", series.find_character(record, "Vale")["pictures"][0]["file"]
            )
        finally:
            if previous is None:
                os.environ.pop("APPDATA", None)
            else:
                os.environ["APPDATA"] = previous
            shutil.rmtree(appdata, ignore_errors=True)

    def test_only_characters_with_no_picture_are_asked_about(self):
        from core import series

        record = series.blank_series("Riverside Diary")
        series.set_character(record, "Vale", "")
        series.set_character(record, "Alcott", "")
        record["characters"][0]["pictures"] = [{"file": "a.png"}]
        self.assertEqual(
            ["Alcott"], self.capture.characters_without_pictures(record, ["Vale", "Alcott"])
        )

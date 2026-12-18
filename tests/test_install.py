import os
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from unittest import mock


class TestInstallKind(unittest.TestCase):
    """The app reaches people in three shapes and each updates
    differently, so getting this wrong means downloading the wrong
    thing or replacing the wrong folder."""

    def setUp(self):
        from core import install

        self.install = install
        self.installed = "/home/me/AppData/Local/Programs/AMR"

    def test_a_copy_under_the_install_folder_is_installed(self):
        self.assertEqual(
            self.install.install_kind(
                executable=self.installed + "/app.exe",
                meipass=self.installed + "/_internal",
                frozen=True,
                installed=self.installed,
            ),
            self.install.INSTALLED,
        )

    def test_a_copy_beside_its_parts_is_a_folder(self):
        self.assertEqual(
            self.install.install_kind(
                executable="/portable/amr/app.exe",
                meipass="/portable/amr/_internal",
                frozen=True,
                installed=self.installed,
            ),
            self.install.FOLDER,
        )

    def test_a_copy_unpacked_elsewhere_is_the_single_file(self):
        # A one-file build extracts itself to a temporary folder to
        # run, which is what distinguishes it.
        self.assertEqual(
            self.install.install_kind(
                executable="/downloads/app.exe",
                meipass="/tmp/_MEI123",
                frozen=True,
                installed=self.installed,
            ),
            self.install.SINGLE,
        )

    def test_running_from_source_is_recognised(self):
        self.assertEqual(self.install.install_kind(frozen=False), self.install.SOURCE)


class TestChoosingADownload(unittest.TestCase):
    """Handing somebody the wrong download means a program their
    machine cannot run, so the name has to match on both counts."""

    def setUp(self):
        from core import install, updates

        self.install = install
        self.assets = [
            updates.Asset("AccessibleMangaReader-x64-setup.exe", "a", 1),
            updates.Asset("AccessibleMangaReader-x64.exe", "b", 2),
            updates.Asset("AccessibleMangaReader-x64.zip", "c", 3),
            updates.Asset("AccessibleMangaReader-arm64-setup.exe", "d", 4),
            updates.Asset("AccessibleMangaReader-arm64.exe", "e", 5),
            updates.Asset("AccessibleMangaReader-arm64.zip", "f", 6),
        ]

    def _pick(self, kind, arch):
        chosen = self.install.choose_asset(self.assets, kind, arch)
        return chosen.name if chosen else None

    def test_an_installed_copy_gets_the_installer(self):
        self.assertEqual(
            self._pick(self.install.INSTALLED, "x64"), "AccessibleMangaReader-x64-setup.exe"
        )

    def test_a_folder_copy_gets_the_zip(self):
        self.assertEqual(
            self._pick(self.install.FOLDER, "arm64"), "AccessibleMangaReader-arm64.zip"
        )

    def test_a_single_file_copy_gets_the_plain_exe(self):
        # Not the installer, even though both end in .exe.
        self.assertEqual(self._pick(self.install.SINGLE, "x64"), "AccessibleMangaReader-x64.exe")

    def test_the_architecture_is_respected(self):
        for kind in (self.install.INSTALLED, self.install.FOLDER, self.install.SINGLE):
            self.assertIn("arm64", self._pick(kind, "arm64"))
            self.assertNotIn("arm64", self._pick(kind, "x64"))

    def test_nothing_suitable_returns_nothing(self):
        self.assertIsNone(self.install.choose_asset([], self.install.FOLDER, "x64"))


class TestUpdateRefusals(unittest.TestCase):
    """Better to say why an update cannot be applied than to try and
    leave somebody with a broken copy."""

    def setUp(self):
        from core import install

        self.install = install

    def test_the_single_file_explains_itself(self):
        reason = self.install.can_update_here(self.install.SINGLE)
        self.assertIn("cannot replace itself", reason)

    def test_source_checkouts_are_left_alone(self):
        self.assertIn("git", self.install.can_update_here(self.install.SOURCE))

    def test_an_unwritable_folder_is_caught_before_downloading(self):
        reason = self.install.can_update_here(
            self.install.FOLDER, folder="/definitely/not/writable/here"
        )
        self.assertIsNotNone(reason)

    def test_a_writable_folder_is_fine(self):
        self.assertIsNone(
            self.install.can_update_here(self.install.FOLDER, folder=tempfile.mkdtemp())
        )


class TestUpdateDownload(unittest.TestCase):
    """A half-finished download must never be mistaken for an
    installer and run."""

    def setUp(self):
        from core import install

        self.install = install
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _serve(self, payload, length=None):
        import core.install as module

        class FakeResponse:
            headers = {"Content-Length": str(length if length is not None else len(payload))}

            def raise_for_status(self):
                pass

            def iter_content(self, chunk_size=1):
                for start in range(0, len(payload), chunk_size):
                    yield payload[start : start + chunk_size]

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        replaced = mock.patch("requests.get", lambda url, **kw: FakeResponse())
        replaced.start()
        self.addCleanup(replaced.stop)
        return module

    def test_a_complete_download_is_kept(self):
        module = self._serve(b"installer bytes")
        target = os.path.join(self.tmp, "setup.exe")
        result = module.download("http://x", target, expected_size=len(b"installer bytes"))
        self.assertEqual(result, target)
        with open(target, "rb") as handle:
            self.assertEqual(handle.read(), b"installer bytes")

    def test_a_truncated_download_is_discarded(self):
        # The server promised more than it sent.
        module = self._serve(b"short", length=999)
        target = os.path.join(self.tmp, "setup.exe")
        with self.assertRaises(OSError):
            module.download("http://x", target, expected_size=999)
        self.assertFalse(os.path.exists(target))

    def test_nothing_is_left_behind_when_cancelled(self):
        module = self._serve(b"abcdefgh" * 100)
        target = os.path.join(self.tmp, "setup.exe")
        result = module.download("http://x", target, cancel_check=lambda: True)
        self.assertIsNone(result)
        self.assertFalse(os.path.exists(target))
        self.assertFalse(os.path.exists(target + ".part"))


class TestFolderUpdate(unittest.TestCase):
    """Unpack fully before moving anything, so a bad download is found
    while the working copy is still untouched."""

    def setUp(self):
        from core import install

        self.install = install
        self.tmp = tempfile.mkdtemp()
        self.folder = os.path.join(self.tmp, "amr")
        os.makedirs(self.folder)
        with open(os.path.join(self.folder, "app.exe"), "w") as handle:
            handle.write("old")
        self.launched = []
        self.real_popen = subprocess.Popen
        subprocess.Popen = lambda *a, **k: self.launched.append(a[0]) or type("P", (), {})()

    def tearDown(self):
        subprocess.Popen = self.real_popen
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _zip(self, entries):
        path = os.path.join(self.tmp, "update.zip")
        with zipfile.ZipFile(path, "w") as archive:
            for name, body in entries.items():
                archive.writestr(name, body)
        return path

    def test_the_working_copy_is_untouched_until_the_app_exits(self):
        self.install.apply_folder_update(
            self._zip({"app.exe": "new"}),
            folder=self.folder,
            executable=os.path.join(self.folder, "app.exe"),
        )
        with open(os.path.join(self.folder, "app.exe")) as handle:
            self.assertEqual(handle.read(), "old")

    def test_the_new_copy_is_unpacked_beside_it(self):
        self.install.apply_folder_update(
            self._zip({"app.exe": "new", "_internal/lib.dll": "x"}),
            folder=self.folder,
            executable=os.path.join(self.folder, "app.exe"),
        )
        self.assertTrue(os.path.isdir(self.folder + ".new"))
        with open(os.path.join(self.folder + ".new", "app.exe")) as handle:
            self.assertEqual(handle.read(), "new")

    def test_the_swap_is_handed_to_a_script(self):
        script = self.install.apply_folder_update(
            self._zip({"app.exe": "new"}),
            folder=self.folder,
            executable=os.path.join(self.folder, "app.exe"),
        )
        self.assertTrue(script.endswith(".bat"))
        self.assertEqual(self.launched[0][:2], ["cmd", "/c"])

    def test_an_empty_archive_changes_nothing(self):
        with self.assertRaises(OSError):
            self.install.apply_folder_update(
                self._zip({}), folder=self.folder, executable=os.path.join(self.folder, "app.exe")
            )
        with open(os.path.join(self.folder, "app.exe")) as handle:
            self.assertEqual(handle.read(), "old")


class TestSwapScript(unittest.TestCase):
    """The folder swap happens after the app exits, from a script that
    outlives it. If it goes wrong the reader must still have a working
    app, so the old copy is moved aside rather than deleted."""

    def setUp(self):
        from core import install

        self.script = install.swap_script(
            r"C:\amr", r"C:\amr.new", r"C:\amr\app.exe", r"C:\amr.old"
        )

    def test_the_old_copy_is_kept_until_the_new_one_is_in_place(self):
        moved = self.script.index('move "C:\\amr" "C:\\amr.old"')
        replaced = self.script.index('move "C:\\amr.new" "C:\\amr"')
        self.assertLess(moved, replaced)

    def test_a_failure_puts_the_old_copy_back(self):
        self.assertIn(":restore", self.script)
        self.assertIn('move "C:\\amr.old" "C:\\amr"', self.script)

    def test_the_app_restarts_whether_or_not_it_worked(self):
        self.assertEqual(self.script.count('start ""'), 2)

    def test_it_waits_before_touching_anything(self):
        # Windows holds the running program's files open.
        self.assertIn("ping", self.script.split("move")[0])

    def test_it_removes_itself(self):
        self.assertIn('del "%~f0"', self.script)

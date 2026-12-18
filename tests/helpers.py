"""What several test files need."""

import os
import shutil
import tempfile
import unittest

from PIL import Image


def make_test_image(width=200, height=300, color=(120, 60, 200)):
    return Image.new("RGB", (width, height), color)


class WorkspaceTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="amr_test_")
        self.workspace = os.path.join(self.tmp, "ws")
        os.makedirs(self.workspace)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


def api_client_module():
    from core import api_client

    return api_client

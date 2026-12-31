import io
import os
import runpy
import sys
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from urllib.error import HTTPError


class StudioLogin(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.file = Path(directory.name) / "private" / "lyzr.key"
        self.main = runpy.run_path(
            str(Path(__file__).resolve().parents[1] / "scripts/lyzr")
        )["main"]
        self.main.__globals__["KEY"] = self.file
        self.output = io.StringIO()

    def invoke(self, command, reply=None, error=None):
        with (
            patch.object(sys, "argv", ["lyzr", command]),
            patch.dict(os.environ, {"LYZR_API_KEY": ""}),
            patch("sys.stdin.isatty", return_value=True),
            patch("getpass.getpass", return_value="dummy-for-offline-test"),
            patch.dict(self.main.__globals__, {"build_opener": self.opener}),
            redirect_stdout(self.output),
        ):
            self.reply, self.error = reply, error
            self.main()

    def opener(self, handler):
        self.assertIsNone(handler.redirect_request())
        return self

    def open(self, request, timeout):
        self.assertEqual(
            request.full_url, "https://agent-prod.studio.lyzr.ai/v3/agents/"
        )
        self.assertEqual(request.get_method(), "GET")
        self.assertEqual(request.get_header("X-api-key"), "dummy-for-offline-test")
        if self.error:
            raise self.error
        return io.BytesIO(self.reply)

    def test_private_login_and_status(self):
        self.invoke("login", b'{"agents":[{"name":"private content"}]}')
        self.assertEqual(self.file.stat().st_mode & 0o777, 0o600)
        self.invoke("status", b"[]")
        self.assertNotIn("private content", self.output.getvalue())
        self.assertNotIn("dummy-for-offline-test", self.output.getvalue())
        self.file.chmod(0o644)
        with self.assertRaises(SystemExit):
            self.invoke("status")

    def test_failed_login_preserves_prior_file(self):
        self.file.parent.mkdir()
        self.file.write_text("sentinel")
        with self.assertRaisesRegex(SystemExit, "HTTP 403"):
            self.invoke("login", error=HTTPError("", 403, "denied", {}, None))
        with self.assertRaisesRegex(SystemExit, "Unexpected response"):
            self.invoke("login", b'{"error": "denied"}')
        self.assertEqual(self.file.read_text(), "sentinel")

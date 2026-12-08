# Copyright 2026 - The Android Open Source Project
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

_SERVERS_DIR = Path(__file__).resolve().parent.parent
if str(_SERVERS_DIR) not in sys.path:
    sys.path.insert(0, str(_SERVERS_DIR))

from host import build_environment
from services.sym_upload import Symuploader

PROD = "https://prod-crashsymbolcollector-pa.googleapis.com"
STAGING = "https://staging-crashsymbolcollector-pa.googleapis.com"
TOOL = "@breakpad//symbol_tools:upload_symbols"


class SymUploadTest(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.zip = Path(self.temp_dir.name) / "测试_🚀_é" / "symbols.zip"
        self.zip.parent.mkdir()
        self.zip.write_bytes(b"PK\x05\x06" + b"\0" * 18)

        self.mock_env = MagicMock(spec=build_environment.BuildEnvironment)
        self.mock_env.crashpad_server = PROD
        self.mock_env.crashpad_symbol_server_key = "test_key_123"
        self.mock_env.is_cross_compile.return_value = False

        self.mock_bzl = MagicMock()
        self.uploader = Symuploader(self.mock_env, self.mock_bzl)

    def tearDown(self):
        self.temp_dir.cleanup()

    def run_params(self, bzl=None):
        bzl = bzl or self.mock_bzl
        bzl.run.assert_called_once()
        args, kwargs = bzl.run.call_args
        self.assertEqual(args, (TOOL,))
        return kwargs

    def test_upload_from_zip_runs_breakpad_tool_with_all_servers(self):
        self.uploader.upload_from_zip(self.zip, servers=[PROD, STAGING])

        kwargs = self.run_params()
        self.assertEqual(
            kwargs["params"],
            [
                f"--server={PROD}",
                f"--server={STAGING}",
                "--key-env=BREAKPAD_SYMBOL_SERVER_KEY",
                "--jobs=16",
                str(self.zip.resolve()),
            ],
        )
        self.assertTrue(kwargs["allow_analysis_cache_discard"])

    def test_key_is_passed_in_environment_not_on_command_line(self):
        self.uploader.upload_from_zip(self.zip)

        kwargs = self.run_params()
        self.assertEqual(
            kwargs["env"], {"BREAKPAD_SYMBOL_SERVER_KEY": "test_key_123"}
        )
        self.assertFalse(any("test_key_123" in p for p in kwargs["params"]))

    def test_default_server_is_crashpad_server(self):
        self.uploader.upload_from_zip(self.zip)

        self.assertIn(f"--server={PROD}", self.run_params()["params"])

    def test_ignore_failures_is_forwarded(self):
        self.uploader.upload_from_zip(self.zip, ignore_failures=True)

        self.assertIn("--ignore-failures", self.run_params()["params"])

    def test_failures_are_not_ignored_by_default(self):
        self.uploader.upload_from_zip(self.zip)

        self.assertNotIn("--ignore-failures", self.run_params()["params"])

    def test_tool_failure_propagates(self):
        self.mock_bzl.run.side_effect = build_environment.CommandFailedException(
            "bazel run failed", MagicMock(returncode=1)
        )

        with self.assertRaises(build_environment.CommandFailedException):
            self.uploader.upload_from_zip(self.zip)

    def test_upload_from_zip_missing_raises_file_not_found(self):
        with self.assertRaises(FileNotFoundError):
            self.uploader.upload_from_zip(Path(self.temp_dir.name) / "missing.zip")
        self.mock_bzl.run.assert_not_called()

    def test_cross_compile_runs_tool_for_host_platform(self):
        self.mock_env.is_cross_compile.return_value = True
        host_bzl = MagicMock()
        self.mock_bzl.with_host_platform.return_value = host_bzl

        self.uploader.upload_from_zip(self.zip)

        self.mock_bzl.with_host_platform.assert_called_once_with()
        self.mock_bzl.run.assert_not_called()
        self.run_params(host_bzl)


if __name__ == "__main__":
    unittest.main()

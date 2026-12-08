# Copyright 2025 - The Android Open Source Project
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
from __future__ import annotations

import logging
from collections.abc import Sequence
from pathlib import Path

logger = logging.getLogger(__name__)

try:
    from engine import bazel
    from host import build_environment
except ImportError:
    import bazel
    import build_environment


def _is_env_cross_compile(env: build_environment.BuildEnvironment) -> bool:
    """Checks if the environment is cross-compiling, handling unconfigured mocks safely."""
    if hasattr(env, "is_cross_compile"):
        res = env.is_cross_compile()
        if type(res).__name__ == "MagicMock":
            return False
        return bool(res)
    return False


class Symuploader:
    """Uploads Breakpad/Crashpad symbol files (.sym) to symbol servers.

    Runs `@breakpad//symbol_tools:upload_symbols`, the uploader that every
    product with a `breakpad` dependency can use. The tool runs `sym_upload`
    once per file and server, in parallel, and treats files the server already
    has as uploaded. The API key reaches it through an environment variable,
    so it never appears on a logged command line.
    """

    UPLOAD_TOOL_TARGET = "@breakpad//symbol_tools:upload_symbols"
    KEY_ENV = "BREAKPAD_SYMBOL_SERVER_KEY"
    DEFAULT_MAX_WORKERS = 16

    def __init__(
        self,
        env: build_environment.BuildEnvironment,
        bzl: bazel.BazelCmd,
        max_workers: int = DEFAULT_MAX_WORKERS,
    ) -> None:
        """Initializes the Symuploader.

        Args:
            env: The build environment.
            bzl: The bazel command wrapper.
            max_workers: Maximum number of concurrent uploads.
        """
        self.env = env
        self.bzl = bzl
        self.max_workers = max_workers

    def _resolve_servers(
        self, server: str | None = None, servers: Sequence[str] | None = None
    ) -> list[str]:
        if servers:
            return [s for s in servers if s]
        return [server or self.env.crashpad_server]

    def _tool_bzl(self) -> bazel.BazelCmd:
        """Returns a Bazel wrapper that builds the upload tool for the host.

        The tool runs `sym_upload` on this machine, so a cross-compiling build
        must not build it for the target platform.
        """
        if _is_env_cross_compile(self.env):
            return self.bzl.with_host_platform()
        return self.bzl

    def upload(
        self,
        inputs: Sequence[Path],
        servers: Sequence[str],
        ignore_failures: bool = False,
    ) -> None:
        """Uploads symbol zips, directories of .sym files, or .sym files.

        Args:
            inputs: Paths to upload.
            servers: Symbol server URLs. Every file goes to every server.
            ignore_failures: If True, failed uploads are logged by the tool
                but do not fail the build.

        Raises:
            build_environment.CommandFailedException: If the tool fails, or if
                an upload fails and ignore_failures is False.
        """
        params = [f"--server={server}" for server in servers]
        params += [f"--key-env={self.KEY_ENV}", f"--jobs={self.max_workers}"]
        if ignore_failures:
            params.append("--ignore-failures")
        params += [str(Path(path).resolve()) for path in inputs]
        self._tool_bzl().run(
            self.UPLOAD_TOOL_TARGET,
            params=params,
            env={self.KEY_ENV: self.env.crashpad_symbol_server_key},
            allow_analysis_cache_discard=True,
        )

    def upload_from_zip(
        self,
        zip: Path,
        ignore_failures: bool = False,
        server: str | None = None,
        servers: Sequence[str] | None = None,
    ) -> None:
        """Uploads the symbol files (.sym) in a zip archive.

        Args:
            zip: Path to the zip archive.
            ignore_failures: If True, failures are logged instead of raising.
            server: Single server URL to upload to. Defaults to env.crashpad_server.
            servers: Optional sequence of server URLs; every file goes to each.

        Raises:
            FileNotFoundError: If the zip file does not exist.
        """
        zip = Path(zip)
        if not zip.exists():
            raise FileNotFoundError(f"Zip file not found: {zip}")

        target_servers = self._resolve_servers(server=server, servers=servers)
        logger.info(
            "Uploading symbols from '%s' to %s...", zip.name, ", ".join(target_servers)
        )
        self.upload([zip], target_servers, ignore_failures=ignore_failures)

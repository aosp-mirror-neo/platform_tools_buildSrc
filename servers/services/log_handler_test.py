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
import unittest
from pathlib import Path

_SERVERS_DIR = Path(__file__).resolve().parent.parent
if str(_SERVERS_DIR) not in sys.path:
    sys.path.insert(0, str(_SERVERS_DIR))

from services import log_handler


class RedactSecretsTest(unittest.TestCase):

    def tearDown(self):
        log_handler.clear_registered_secrets()

    def test_masks_every_secret_env_var_assignment(self):
        for name in log_handler.SECRET_ENV_VARS:
            with self.subTest(name=name):
                self.assertEqual(
                    log_handler.redact_secrets(f"{name}=unregistered_value_1 next"),
                    f"{name}=****** next",
                )

    def test_env_var_mask_keeps_java_collection_delimiters(self):
        # Bazel's java.log prints arguments and the client env as Java lists.
        line = (
            "[--client_env=BREAKPAD_SYMBOL_SERVER_KEY=breakpad_value_2, "
            "--test_env=GEMINI_API_KEY=gemini_value_3] "
            "{GEMINI_API_KEY=gemini_value_4} (EMULATOR_SYMBOL_SERVER_KEY=emu_value_5)"
        )
        self.assertEqual(
            log_handler.redact_secrets(line),
            "[--client_env=BREAKPAD_SYMBOL_SERVER_KEY=******, "
            "--test_env=GEMINI_API_KEY=******] "
            "{GEMINI_API_KEY=******} (EMULATOR_SYMBOL_SERVER_KEY=******)",
        )

    def test_masks_registered_secret_without_env_var_name(self):
        log_handler.register_secret("registered_value_6")
        self.assertEqual(
            log_handler.redact_secrets("key: registered_value_6, next"),
            "key: ******, next",
        )

    def test_masks_keep_xml_markup(self):
        xml = (
            "<a>?key=url_value_7</a><b><![CDATA[Bearer token_value_8]]></b>"
            '<c v="GEMINI_API_KEY=gemini_value_9"/>'
        )
        self.assertEqual(
            log_handler.redact_secrets(xml),
            "<a>?key=******</a><b><![CDATA[Bearer ******]]></b>"
            '<c v="GEMINI_API_KEY=******"/>',
        )

    def test_masks_quoted_sym_upload_and_env_values(self):
        self.assertEqual(
            log_handler.redact_secrets(
                'sym_upload -k "sym_secret_1" -p win foo.sym '
                "sym-upload-v2 -k 'sym_secret_2' "
                'GEMINI_API_KEY="gemini_secret_3" '
                "BREAKPAD_SYMBOL_SERVER_KEY='breakpad_secret_4'"
            ),
            'sym_upload -k "******" -p win foo.sym '
            "sym-upload-v2 -k '******' "
            'GEMINI_API_KEY="******" '
            "BREAKPAD_SYMBOL_SERVER_KEY='******'",
        )


if __name__ == "__main__":
    unittest.main()

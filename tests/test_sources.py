import base64
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import sources


def github_payload(text):
    return json.dumps(dict(type="file", path="src/app.py", encoding="base64",
                           content=base64.b64encode(text.encode()).decode())).encode()


class EvidenceTests(unittest.TestCase):
    def test_masking_preserves_diagnostics_and_is_idempotent(self):
        raw = '\n'.join([
            'HTTP 401 Authorization: Bearer confidential01',
            'HUOSHAN_API_KEY=confidential02',
            'Cookie: sid=confidential03; second=confidential04',
            'Set-Cookie: token=confidential05; Path=/',
            '{"Cookie":"sid=confidential06; other=confidential07", "status":403}',
            '{"clientSecret":"confidential08", "refreshToken":"confidential09"}',
            'https://user:confidential10@example.org/?access_token=confidential11&mode=debug',
            'password="confidential12 has spaces" email=confidential13@example.org',
            'sk-confidential14 github_pat_confidential15 glpat-confidential16',
            'eyJconfidential17.eyJpayload.signature',
        ])
        masked = sources.redact(raw)
        self.assertNotIn("confidential", masked)
        self.assertIn("HTTP 401", masked)
        self.assertIn('"status":403', masked)
        self.assertIn("mode=debug", masked)
        self.assertEqual(sources.redact(masked), masked)

    def test_github_resolves_branch_and_retains_original_line_numbers(self):
        sha = "a" * 40
        text = "start\r\n-----BEGIN PRIVATE KEY-----\r\nprivate\r\n-----END PRIVATE KEY-----\r\nvisible"
        link = "https://github.com/sample/repo/blob/main/src/app.py#L3-L5"
        with patch.object(sources, "_fetch", side_effect=[sha.encode(), github_payload(text)]) as fetch:
            result = sources.github_file(link)
        self.assertEqual(result["url"], link.replace("/main/", f"/{sha}/"))
        self.assertEqual(fetch.call_args.args[0], f"sample/repo/contents/src/app.py?ref={sha}")
        self.assertEqual(result["text"].splitlines(), [sources.MASK, sources.MASK, "visible"])

    def test_invalid_source_urls_never_trigger_network(self):
        bad = ["http://github.com/o/r/blob/main/file", "https://github.com@localhost/o/r/blob/main/file",
               "https://github.com/o/r/blob/main/%2e%2e/file", "https://github.com/o/r/blob/main/file#L0"]
        with patch.object(sources, "_fetch") as fetch:
            for url in bad:
                with self.subTest(url=url), self.assertRaises(ValueError):
                    sources.github_file(url)
            fetch.assert_not_called()

    def test_pinned_file_rejects_invalid_range_and_binary(self):
        url = "https://github.com/sample/repo/blob/" + "b" * 40 + "/src/app.py"
        for fragment, text in [("#L2", "one line"), ("#L2-L1", "one\ntwo"), ("", "a\x00b")]:
            with patch.object(sources, "_fetch", return_value=github_payload(text)) as fetch:
                with self.assertRaises(ValueError):
                    sources.github_file(url + fragment)
                fetch.assert_called_once()

    def test_log_tail_masks_and_reopens_rotated_utf8_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "app.log"
            with patch.dict(os.environ, ISSUEDESK_LOG_FILE=str(path)):
                path.write_text("开机完成\n" * 35000 + "HTTP 401 token=hidden", encoding="utf8")
                snapshot = sources.tail_log()
                self.assertLessEqual(len(snapshot), sources.TAIL_CHARS)
                self.assertNotIn("hidden", snapshot)
                self.assertIn("HTTP 401", snapshot)
                path.rename(path.with_suffix(".old"))
                path.write_text("恢复", encoding="utf8")
                self.assertEqual(sources.tail_log(), "恢复")
                path.write_bytes(b"\xff\xfe\x00")
                with self.assertRaises(ValueError):
                    sources.tail_log()

    def test_unconfigured_tail_rejects_read(self):
        with patch.dict(os.environ, ISSUEDESK_LOG_FILE=""):
            with self.assertRaises(ValueError):
                sources.tail_log()

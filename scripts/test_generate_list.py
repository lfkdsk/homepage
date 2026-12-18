import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import HTTPError

import generate_list as generator


def record(name, kind="CNAME", tags=()):
    return {"name": name, "type": kind, "tags": list(tags)}


def page(records, cursor=None):
    return io.StringIO(json.dumps({
        "success": True, "result_info": ({"cursor": cursor} if cursor is not None else {}),
        "result": records,
    }))


class DiscoveryTests(unittest.TestCase):
    def test_cloudflare_pages_and_public_filter(self):
        opener = Mock()
        tag = ["homepage:public"]
        opener.open.side_effect = [
            page([record("blog.lfkdsk.org"), record("private.lfkdsk.org"),
                        record("*.lfkdsk.org", tags=tag), record("mail.lfkdsk.org", tags=tag)], "next"),
            page([record("NEW.lfkdsk.org.", tags=tag),
                        record("new.lfkdsk.org", "A", tag),
                        dict(record("free.lfkdsk.org"), comment="homepage:public"),
                        record("deep.new.lfkdsk.org", tags=tag),
                        record("bad.lfkdsk.org", "TXT", tag),
                        record("other.example.com", tags=tag)]),
        ]
        with patch.object(generator, "build_opener", return_value=opener):
            rows = generator.fetch_dns_records("test-token", "a" * 32)
        self.assertEqual(generator.public_hosts(rows, {"private"}),
                         ["blog.lfkdsk.org", "free.lfkdsk.org", "new.lfkdsk.org"])
        self.assertIn("cursor=next", opener.open.call_args.args[0].full_url)

    def test_default_listing_and_private_overrides(self):
        rows = [
            record("One.lfkdsk.org.", "A"), record("one.lfkdsk.org", "AAAA"),
            record("two.lfkdsk.org"), record("three.lfkdsk.org", "AAAA"),
            record("hide.lfkdsk.org", tags=["homepage:public"]),
            dict(record("hide.lfkdsk.org", "AAAA"), comment="homepage:private"),
            record("hidden.lfkdsk.org", tags=["homepage:private"]),
            record("secret.lfkdsk.org", tags=["homepage:public"]),
            record("smtp.lfkdsk.org"), record("lfkdsk.org"), record("-bad.lfkdsk.org"),
        ]
        blocked = generator.excluded_labels('["SECRET"]')
        self.assertEqual(generator.public_hosts(rows, blocked),
                         ["one.lfkdsk.org", "three.lfkdsk.org", "two.lfkdsk.org"])

    def test_missing_or_invalid_exclusions_fail_closed(self):
        for value in ("", "null", "{}", "[1]", '["host.lfkdsk.org"]', "bad"):
            with self.subTest(value=value), self.assertRaises(generator.DiscoveryError):
                generator.excluded_labels(value)
        self.assertEqual(generator.excluded_labels("[]"), set())

    def test_second_page_502_rejects_partial_data(self):
        opener = Mock()
        opener.open.side_effect = [
            page([record("blog.lfkdsk.org")], "next"),
            HTTPError("https://example.com", 502, "Bad gateway", {}, None),
        ]
        with patch.object(generator, "build_opener", return_value=opener):
            with self.assertRaises(generator.DiscoveryError):
                generator.fetch_dns_records("test-token", "a" * 32)

    def test_invalid_success_response_rejected(self):
        for data in (
            {"success": False, "result": [], "result_info": {}},
            {"success": True, "result": ["invalid record"], "result_info": {}},
            {"success": True, "result": [record("blog.lfkdsk.org")],
             "result_info": {"page": 1, "total_pages": 2}},
            {"success": True, "result": [], "result_info": {"cursor": "next"}},
        ):
            with self.subTest(data=data):
                opener = Mock()
                opener.open.return_value = io.StringIO(json.dumps(data))
                with patch.object(generator, "build_opener", return_value=opener):
                    with self.assertRaises(generator.DiscoveryError):
                        generator.fetch_dns_records("test-token", "a" * 32)

    def test_wrong_zone_rejected(self):
        opener = Mock()
        opener.open.return_value = page([record("other.example.com")])
        with patch.object(generator, "build_opener", return_value=opener):
            with self.assertRaises(generator.DiscoveryError):
                generator.fetch_dns_records("test-token", "a" * 32)

    def test_main_preserves_old_page_on_failure_and_noop(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "list.html"
            meta = Path(directory) / "meta.json"
            meta.write_text("{}")
            current = generator.render([], {}).replace(
                generator.datetime.now(generator.UTC).strftime("%Y-%m-%d %H:%M UTC"),
                "2000-01-01 00:00 UTC")
            output.write_text(current)
            with patch.object(generator, "META_FILE", meta), patch.object(generator, "OUTPUT_FILE", output), patch.dict(os.environ, {"HOMEPAGE_EXCLUDE": "[]"}, clear=True):
                self.assertEqual(generator.main(), 1)
                self.assertEqual(output.read_text(), current)
                with patch.object(generator, "fetch_dns_records", return_value=[]):
                    self.assertEqual(generator.main(), 0)
                    self.assertEqual(output.read_text(), current)
                with patch.object(generator, "fetch_dns_records", return_value=[
                    record("new.lfkdsk.org")
                ]):
                    self.assertEqual(generator.main(), 0)
                    self.assertIn('href="https://new.lfkdsk.org"', output.read_text())


if __name__ == "__main__":
    unittest.main()

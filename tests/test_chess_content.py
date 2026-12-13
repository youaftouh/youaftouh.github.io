import io
import json
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "update_content.py"
NEW_POST = {
    "id": 3, "type": "blog", "url": "yasser-blog/newest", "title": "Newest",
    "localized_date": "Dec 5, 2026", "image": "https://example.com/new.png",
}


def activity_response(*items, expired=False):
    return io.BytesIO(json.dumps({"recentContents": items, "expired": expired}).encode())


class ChessContentTest(unittest.TestCase):
    def setUp(self):
        self.update_blogs = runpy.run_path(str(SCRIPT))["update_chess_blogs"]
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data_path = Path(tmp.name) / "chess_blogs.yml"
        data_file = patch.dict(self.update_blogs.__globals__, CHESS_FILE=str(self.data_path))
        data_file.start()
        self.addCleanup(data_file.stop)
        self.original = (
            '# Chess.com blogs\n'
            '- title: "A \\"quoted\\" title"\n'
            '  url: "https://www.chess.com/blog/yasser-blog/saved"\n'
            '  thumbnail: "https://example.com/saved.png"\n'
            '  date: "Nov 25, 2026"\n'
            '  excerpt: "An older excerpt"\n'
        )
        self.data_path.write_text(self.original, encoding="utf-8")

    def test_reads_past_non_blog_activity_and_merges_in_date_order(self):
        older = {
            "id": 1, "type": "blog", "url": "/blog/yasser-blog/older", "title": "Older",
            "localized_date": "Oct 2, 2026", "image": "https://example.com/older.png",
        }
        with patch("urllib.request.urlopen", side_effect=[
            activity_response(NEW_POST),
            activity_response({"id": 2, "type": "forum_topic"}),
            activity_response(older),
            activity_response(),
        ]) as open_url:
            self.update_blogs()

        queries = [parse_qs(urlsplit(call.args[0].full_url).query) for call in open_url.call_args_list]
        self.assertEqual([query["page"] for query in queries], [["1"], ["2"], ["3"], ["4"]])
        self.assertTrue(all(query.get("fresh") for query in queries))
        titles = [line for line in self.data_path.read_text(encoding="utf-8").splitlines()
                  if line.startswith("- title: ")]
        self.assertEqual(titles, ['- title: "Newest"', '- title: "A \\"quoted\\" title"', '- title: "Older"'])

    def test_retries_expired_empty_response_and_imports_fresh_data(self):
        with patch("time.sleep"), patch("urllib.request.urlopen", side_effect=[
            activity_response(expired=True),
            activity_response(NEW_POST),
            activity_response(),
        ]) as open_url:
            self.update_blogs()
        requests = [call.args[0].full_url for call in open_url.call_args_list]
        self.assertNotEqual(requests[0], requests[1])
        self.assertIn('title: "Newest"', self.data_path.read_text(encoding="utf-8"))

    def test_uses_populated_cached_response_when_refresh_fails(self):
        with patch("time.sleep"), patch("urllib.request.urlopen", side_effect=[
            activity_response(NEW_POST, expired=True),
            activity_response(expired=True),
            activity_response(expired=True),
            activity_response(),
        ]), patch("builtins.print") as log:
            self.update_blogs()
        log.assert_any_call("::warning::Using cached Chess.com activity on page 1")
        self.assertIn('title: "Newest"', self.data_path.read_text(encoding="utf-8"))

    def test_expired_empty_responses_keep_existing_data_and_report_failure(self):
        with patch("time.sleep"), patch("urllib.request.urlopen", side_effect=[
            activity_response(NEW_POST),
            activity_response(expired=True),
            activity_response(expired=True),
            activity_response(expired=True),
        ]):
            with self.assertRaisesRegex(RuntimeError, "page 2: expired activity"):
                self.update_blogs()

        self.assertEqual(self.data_path.read_text(encoding="utf-8"), self.original)

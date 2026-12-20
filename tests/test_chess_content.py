import io
import json
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import call, patch
from urllib.error import HTTPError


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "update_content.py"
ACTIVITY_URL = "https://www.chess.com/callback/member/activity/yasseruski"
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

    def test_adds_only_unique_blog_urls_from_recent_activity(self):
        older = {
            "id": 1, "type": "blog", "url": "/blog/yasser-blog/older", "title": "Older",
            "localized_date": "Oct 2, 2026", "image": "https://example.com/older.png",
        }
        saved = dict(NEW_POST, url="yasser-blog/saved", title="Do not overwrite")
        items = (NEW_POST, {"id": 2, "type": "forum_topic"}, older, NEW_POST, saved)
        with patch("urllib.request.urlopen", return_value=activity_response(*items)) as open_url:
            self.update_blogs()

        self.assertEqual(open_url.call_count, 1)
        self.assertEqual(open_url.call_args.args[0].full_url, ACTIVITY_URL)
        titles = [line for line in self.data_path.read_text(encoding="utf-8").splitlines()
                  if line.startswith("- title: ")]
        self.assertEqual(titles, ['- title: "Newest"', '- title: "A \\"quoted\\" title"', '- title: "Older"'])

    def test_known_posts_leave_the_file_untouched(self):
        original_bytes = self.data_path.read_bytes()
        saved = dict(NEW_POST, url="yasser-blog/saved", title="Do not overwrite")
        with patch("urllib.request.urlopen", return_value=activity_response(saved)), patch("builtins.open", wraps=open) as open_file:
            self.update_blogs()

        self.assertEqual(open_file.call_count, 1)
        self.assertEqual(self.data_path.read_bytes(), original_bytes)

    def test_retries_expired_empty_response_and_imports_fresh_data(self):
        with patch("time.sleep"), patch("urllib.request.urlopen", side_effect=[
            io.BytesIO(b'{"recentContents": {}, "expired": true}'),
            activity_response(NEW_POST),
        ]) as open_url:
            self.update_blogs()
        requests = [call.args[0].full_url for call in open_url.call_args_list]
        self.assertEqual(requests, [ACTIVITY_URL, ACTIVITY_URL])
        self.assertIn('title: "Newest"', self.data_path.read_text(encoding="utf-8"))

    def test_uses_populated_cached_response_when_refresh_fails(self):
        with patch("time.sleep"), patch("urllib.request.urlopen", side_effect=[
            activity_response(NEW_POST, expired=True),
            activity_response(expired=True),
            activity_response(expired=True),
        ]), patch("builtins.print") as log:
            self.update_blogs()
        log.assert_any_call("::warning::Using cached Chess.com activity")
        self.assertIn('title: "Newest"', self.data_path.read_text(encoding="utf-8"))

    def test_expired_empty_responses_keep_existing_data_and_report_failure(self):
        with patch("time.sleep"), patch("urllib.request.urlopen", side_effect=[
            activity_response(expired=True),
            activity_response(expired=True),
            activity_response(expired=True),
        ]):
            with self.assertRaisesRegex(RuntimeError, "expired activity"):
                self.update_blogs()

        self.assertEqual(self.data_path.read_text(encoding="utf-8"), self.original)

    def test_scheduled_403_preserves_saved_posts(self):
        forbidden = HTTPError(None, 403, "Forbidden", None, None)
        original_bytes = self.data_path.read_bytes()
        responses = [forbidden] * 6
        with patch("time.sleep") as sleep, patch(
            "urllib.request.urlopen", side_effect=responses
        ) as open_url, patch("builtins.print") as log:
            self.update_blogs(keep_saved_chess_on_403=True)

        self.assertEqual(open_url.call_count, 6)
        self.assertEqual(sleep.call_args_list, [call(60)] * 5)
        log.assert_any_call(
            "::warning::Unable to refresh Chess.com activity: "
            "HTTP Error 403: Forbidden. Keeping the saved chess posts."
        )
        self.assertEqual(self.data_path.read_bytes(), original_bytes)

    def test_403_remains_an_error_in_manual_runs_or_without_saved_posts(self):
        forbidden = HTTPError(None, 403, "Forbidden", None, None)
        with patch("time.sleep"), patch("urllib.request.urlopen", side_effect=forbidden):
            with self.assertRaisesRegex(RuntimeError, "HTTP Error 403"):
                self.update_blogs()
            self.assertEqual(self.data_path.read_text(encoding="utf-8"), self.original)
            self.data_path.unlink()
            with self.assertRaisesRegex(RuntimeError, "HTTP Error 403"):
                self.update_blogs(keep_saved_chess_on_403=True)
            self.assertFalse(self.data_path.exists())

    def test_imports_when_the_last_403_retry_succeeds(self):
        forbidden = HTTPError(None, 403, "Forbidden", None, None)
        responses = [forbidden] * 5 + [activity_response(NEW_POST)]
        with patch("time.sleep") as sleep, patch("urllib.request.urlopen", side_effect=responses):
            self.update_blogs()

        self.assertEqual(sleep.call_args_list, [call(60)] * 5)
        self.assertIn('title: "Newest"', self.data_path.read_text(encoding="utf-8"))

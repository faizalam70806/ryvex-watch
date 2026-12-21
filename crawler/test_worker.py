"""Local regression tests. No live network requests."""

import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock, patch

from worker import Crawler, match, summarize

ARM = "cp315-win_arm64"
X64 = "cp315-win_amd64"


def index(*files):
    return {
        "name": "numpy",
        "meta": {"_last-serial": 123},
        "files": [{"filename": "numpy-" + f, "yanked": False} for f in files],
    }


class TestWorker(unittest.TestCase):
    def worker(self, load):
        crawler = Crawler(":memory:", load)
        self.addCleanup(crawler.db.close)
        return crawler

    def test_platform_and_stable_abi(self):
        data = summarize("numpy", index("1.0-cp312-abi3-win_arm64.whl"))
        self.assertIsNotNone(match(data, ARM))
        self.assertIsNone(match(data, X64))

    def test_source_only_latest(self):
        data = summarize(
            "numpy", index("1.0-py3-none-any.whl", "2.0.tar.gz", "3.0rc1-py3-none-any.whl")
        )
        self.assertEqual(data["version"], "2.0")
        self.assertIsNone(match(data, ARM))

    def test_python_bound_and_yank(self):
        doc = index("2.0-py3-none-any.whl", "3.0-py3-none-any.whl")
        doc["files"][0]["requires-python"] = "<3.15"
        doc["files"][1]["yanked"] = "withdrawn"
        data = summarize("numpy", doc)
        self.assertIsNone(match(data, ARM))
        self.assertEqual(match(data, "cp314-win_arm64"), "numpy-2.0-py3-none-any.whl")

    def test_no_unapproved_sources(self):
        fetch = Mock()
        crawler = self.worker(fetch)
        for name, target in [("https://example.org", ARM), ("numpy", "other")]:
            with self.assertRaises(ValueError):
                crawler.scan(name, target)
        fetch.assert_not_called()

    def test_multiple_targets_share_one_fetch(self):
        fetch = Mock(return_value=(summarize("numpy", index("1.0-cp315-cp315-win_arm64.whl")), "tag"))
        crawler = self.worker(fetch)
        with ThreadPoolExecutor(max_workers=2) as pool:
            a, b = list(pool.map(lambda t: crawler.scan("numpy", t), [ARM, X64]))
        self.assertEqual({a["source"], b["source"]}, {"200", "cache"})
        self.assertTrue(a["file"])
        self.assertIsNone(b["file"])
        self.assertEqual(a["checked"], b["checked"])
        fetch.assert_called_once_with("numpy", None)

    def test_failure_is_not_a_gap(self):
        crawler = self.worker(Mock(side_effect=TimeoutError("timeout")))
        with self.assertRaises(TimeoutError):
            crawler.scan("numpy", X64)
        self.assertIsNone(crawler.db.execute("SELECT * FROM latest").fetchone())

    def test_revalidation(self):
        facts = summarize("numpy", index("1.0-py3-none-any.whl"))
        fetch = Mock(side_effect=[(facts, "tag"), (None, "tag")])
        crawler = self.worker(fetch)
        with patch("worker.time.time", return_value=1000):
            a = crawler.scan("numpy", X64)
        crawler.after = 0
        with patch("worker.time.time", return_value=1700):
            b = crawler.scan("numpy", X64)
        fetch.assert_called_with("numpy", "tag")
        self.assertEqual(b["source"], "304")
        self.assertNotEqual(a["checked"], b["checked"])
        self.assertEqual(a["file"], b["file"])


if __name__ == "__main__":
    unittest.main()

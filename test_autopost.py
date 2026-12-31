"""python3 -m unittest: posting rules and the publish flow, with no network access."""
import json
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

import autopost

MONDAY = date(2026, 12, 28)


def data(updated="2026-12-28", percent=1.0, empty=()):
    slugs = ["mega-evolution", "ascended-heroes", "delta-reign", "flowing-fists"]
    def card(i):
        return {"id": i, "name": "Mew", "number": "1/1", "usd": 100 + i, "week": {"percent": percent}}

    return {"pricesUpdated": updated + "T20:00:00+0000",
            "sets": [{"slug": s, "released": s not in empty, "cards": [] if s in empty else [card(i)]} for i, s in enumerate(slugs)]}


class Plan(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(autopost, "EXTRAS", {})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_three_weeks(self):
        posted, seen = [], []
        for offset in range(21):
            day = MONDAY + timedelta(days=offset)
            name, kind, hold = autopost.plan(data(day.isoformat(), empty=["flowing-fists"]), posted, day)
            self.assertIsNone(hold)
            if name:
                seen.append((day.strftime("%a"), name, kind))
                posted.append({"date": day.isoformat(), "name": name, "kind": kind})
        self.assertEqual(seen, [
            ("Mon", "movers", "reel"), ("Wed", "guess-2", "reel"), ("Fri", "etb", "reel"),
            ("Mon", "movers", "reel"), ("Wed", "guess-1", "reel"), ("Fri", "mega-era", "reel"),
            ("Mon", "movers", "reel"), ("Wed", "guess-0", "reel"), ("Fri", "ascended-heroes", "reel")])

    def test_once_a_day(self):
        posted = [{"date": MONDAY.isoformat(), "name": "movers", "kind": "image"}]
        self.assertIsNone(autopost.plan(data(), posted, MONDAY)[0])

    def test_only_in_posting_hours(self):
        due = {hour for hour in range(24) if autopost.plan(data(), [], MONDAY, hour=hour)[0]}
        self.assertEqual(due, set(range(16, 23)))
        self.assertEqual(autopost.plan(data(), [], MONDAY, "movers", True, hour=1)[0], "movers")

    def test_no_second_box_reel_soon_after_one(self):
        friday = date(2027, 1, 1)
        posted = [{"date": "2026-12-28", "name": "etb", "kind": "reel", "status": "publish"}]
        self.assertEqual(autopost.plan(data("2027-01-01"), posted, friday)[0], "mega-era")
        self.assertEqual(autopost.plan(data("2027-02-05"), posted, date(2027, 2, 5))[0], "etb-center")
        posted.append({**posted[0], "name": "etb-center"})
        self.assertEqual(autopost.plan(data("2027-01-01"), posted, friday)[0], "mega-era")
        self.assertEqual(autopost.plan(data("2027-02-05"), posted, date(2027, 2, 5))[0], "etb")
        posted.pop()
        posted[0]["status"] = "draft"
        self.assertEqual(autopost.plan(data("2027-01-01"), posted, friday)[0], "etb")

    def test_extra_reel_posts_once(self):
        def due(day, posted=()):
            return autopost.plan(data(day.isoformat()), list(posted), day)[0]

        with mock.patch.object(autopost, "EXTRAS", {"versus-ascended-heroes": "2027-01-02"}):
            self.assertIsNone(due(date(2026, 12, 31)))
            self.assertEqual(due(date(2027, 1, 2)), "versus-ascended-heroes")
            self.assertEqual(due(date(2027, 1, 3)), "versus-ascended-heroes")  # Saturday was missed
            self.assertEqual(due(date(2027, 1, 4)), "movers")
            done = [{"date": "2027-01-02", "name": "versus-ascended-heroes", "kind": "reel", "status": "publish"}]
            self.assertIsNone(due(date(2027, 1, 3), done))

    def test_new_set_goes_next(self):
        posted = [{"date": f"2026-12-0{i}", "name": n, "kind": "reel"}
                  for i, n in enumerate(["mega-era", "ascended-heroes", "mega-evolution", "delta-reign"], 1)]
        self.assertEqual(autopost.plan(data("2027-01-08"), posted, date(2027, 1, 8))[:2], ("flowing-fists", "reel"))

    def test_holds(self):
        self.assertIn("days old", autopost.plan(data("2026-12-20"), [], MONDAY)[2])
        self.assertIn("+55.0%", autopost.plan(data(percent=55.0), [], MONDAY)[2])
        self.assertIn("+55.0%", autopost.plan(data(percent=55.0), [], MONDAY, "guess")[2])

    def test_box_hold_ignores_preorders(self):
        for name, key in autopost.BOX_REELS.items():
            prices = data(empty=["flowing-fists"])
            prices["sets"][-1][key] = {"name": "Box", "usd": 195, "week": {"percent": -60.0}}
            self.assertIsNone(autopost.plan(prices, [], MONDAY, name)[2])
            prices["sets"][0][key] = prices["sets"][-1][key]
            self.assertIn("-60.0%", autopost.plan(prices, [], MONDAY, name)[2])


class Publish(unittest.TestCase):
    def run_publish(self, kind, existing=(), status="FINISHED"):
        calls = []

        def call(method, path, **params):
            calls.append((method, path, params))
            if path.endswith("assigned_instagram_accounts"):
                return {"data": [{"id": "9", "username": "x"}]}
            if method == "GET" and path == "9/media":
                return {"data": list(existing)}
            return {"9/media": {"id": "c1"}, "c1": {"status_code": status}, "9/media_publish": {"id": "m1"}}[path]

        with mock.patch.object(autopost, "call", call), mock.patch.object(autopost, "reachable", lambda *a: True):
            return autopost.publish(kind, "https://x/y", "Hello\n"), [c for c in calls if c[0] == "POST"]

    def test_image_and_reel(self):
        result, posts = self.run_publish("image")
        self.assertEqual((result, len(posts), posts[0][2]["image_url"]), ("m1", 2, "https://x/y"))
        self.assertEqual(self.run_publish("reel")[1][0][2]["media_type"], "REELS")

    def test_story_has_no_caption(self):
        posts = self.run_publish("story", [{"id": "old", "caption": "Hello", "media_product_type": "FEED"}])[1]
        self.assertEqual(posts[0][2], {"media_type": "STORIES", "video_url": "https://x/y"})

    def test_never_twice(self):
        result, posts = self.run_publish("image", [{"id": "old", "caption": "Hello", "media_product_type": "FEED"}])
        self.assertEqual((result, posts), ("old", []))

    def test_slow_status_check_is_retried(self):
        answers = [{"data": [{"id": "9", "username": "x"}]}, {"id": "c1"}, TimeoutError("timed out"),
                   {"status_code": "FINISHED"}, {"id": "m1"}]
        with mock.patch.object(autopost, "call", side_effect=answers), \
                mock.patch.object(autopost, "reachable", lambda *a: True), mock.patch("time.sleep"):
            self.assertEqual(autopost.publish("story", "https://x/y", ""), "m1")

    def test_processing_error(self):
        with self.assertRaises(autopost.InstagramError):
            self.run_publish("image", status="ERROR")


class Files(unittest.TestCase):
    def test_workflow_offers_every_set(self):
        root = Path(__file__).parent
        workflow = (root / ".github/workflows/post.yml").read_text()
        for item in json.loads((root / "data.json").read_text())["sets"]:
            self.assertIn(item["slug"], workflow)


if __name__ == "__main__":
    unittest.main()

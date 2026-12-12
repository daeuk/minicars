import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from operations import build, image_info


class ReleaseTest(unittest.TestCase):
    def test_rights_handoff_and_revocation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            public = root / "public"
            public.mkdir()
            for name in ("app.js", "index.html", "style.css", "watch.js"):
                (public / name).touch()
            (root / "ops").mkdir()
            (root / "ops/business.json").write_text(json.dumps(dict(pageviews=10000, page_rpm=1000, monthly_cost=30000)))
            (root / "ops/partners.json").write_text("{}")
            image = public / "car.jpg"
            image.write_bytes(b"\xff\xd8\xffsample\xff\xd9")
            url = "https://example.com/car"
            now = datetime.now(timezone.utc)
            item = dict(name="자동차", price=100, shop="매장", url=url, image=image.name, checked=now.isoformat())
            (public / "inventory.json").write_text(json.dumps(dict(updated=now.isoformat(), items=[item], shops=["매장"], issues=[])))
            review = dict(photos={}, sources={})
            def run(name):
                (root / "ops/reviews.json").write_text(json.dumps(review))
                return build(root, root / name, now)
            self.assertEqual(run("pending")["photos"], 0)
            review["restored_photos"] = {url: image_info(image)[1]}
            self.assertEqual(run("restored")["photos"], 1)
            review["photos"][url] = {"status": "revoked"}
            self.assertEqual(run("revoked")["photos"], 0)
            review["photos"][url] = dict(status="approved", scope="public-thumbnail", reviewer="ops",
                evidence="permission-1", sha256=image_info(image)[1])
            summary = run("approved")
            self.assertEqual(summary["photos"], 1)
            self.assertEqual(summary["monthly_scenario_krw"]["contribution"], -20000)
            self.assertEqual(summary["monthly_scenario_krw"]["breakeven_pageviews"], 30000)
            self.assertAlmostEqual(summary["monthly_scenario_krw"]["roi_percent"], -200/3)
            image.write_bytes(b"\xff\xd8\xffchanged\xff\xd9")
            self.assertEqual(run("changed")["photos"], 0)
            review["sources"]["매장"] = {"status":"paused"}
            self.assertEqual(run("paused")["offers"], 0)

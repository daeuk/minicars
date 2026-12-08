import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from watch_history import model_key, update_history


class HistoryTest(unittest.TestCase):
    def test_model_variants(self):
        row = dict(shop="다캐64", brand="MINI GT", name="미니지티(1207) 현대 N Vision 74", url="https://a.test/1")
        other = dict(row, shop="카자몰", name="카자몰 " + row["name"], url="https://b.test/2")
        self.assertEqual(model_key(row), model_key(other))
        for suffix in [" 블랙", " 블리스터 패키지", " 체이스"]:
            self.assertNotEqual(model_key(row), model_key(dict(row, name=row["name"] + suffix)))
        self.assertNotEqual(model_key(dict(row, name="핫휠 랜덤")), model_key(dict(other, name="핫휠 랜덤")))

    def test_snapshot_retry_and_failed_shop(self):
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp)
            file = site / "history.json"
            url = "https://test.example/car"
            inv = dict(updated="2026-12-01T00:00:00+00:00", shops=["매장"], issues=[], items=[], sold_out={url:"매장"})
            update_history(site, inv, file)
            inv.update(updated="2026-12-08T00:00:00+00:00", issues=["매장"])
            update_history(site, inv, file)
            update_history(site, inv, file)
            frames = json.loads(file.read_text())
            self.assertEqual(len(frames), 2)
            self.assertIn(url, frames[0]["sold"])
            self.assertFalse(frames[1]["sold"])
            self.assertEqual(frames[1]["issues"], ["매장"])

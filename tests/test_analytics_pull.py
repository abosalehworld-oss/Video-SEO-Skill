# -*- coding: utf-8 -*-
"""Offline test: analytics_pull.pull/render against a fake YouTube Analytics service (no OAuth needed)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import analytics_pull as ap


class Exec:
    def __init__(self, v): self.v = v
    def execute(self):
        if isinstance(self.v, Exception): raise self.v
        return self.v


class FakeReports:
    def query(self, **kw):
        m, dims = kw["metrics"], kw.get("dimensions")
        if dims == "video" and "videoThumbnail" in m:
            return Exec(Exception("Unknown identifier (videoThumbnailImpressions)"))
        cols = (dims.split(",") if dims else []) + m.split(",")
        rows = {None: [[1000, 3000, 180, 42.5, 10, 50, 5, 2]],
                "video": [["vid1", 600, 2000, 200, 55.0, 7, 30, 3, 1], ["vid2", 400, 1000, 150, 25.0, 3, 20, 2, 1]],
                "insightTrafficSourceType": [["YT_SEARCH", 300, 900], ["SUBSCRIBER", 700, 2100]],
                "insightTrafficSourceDetail": [["حق الحضانة بعد الطلاق", 120, 400]],
                "country": [["EG", 900, 2700]], "deviceType": [["MOBILE", 800]]}[dims]
        return Exec({"columnHeaders": [{"name": c} for c in cols], "rows": rows})


class FakeYA:
    def reports(self): return FakeReports()


class FakeList:
    def __init__(self, kind): self.kind = kind
    def list(self, **kw):
        if self.kind == "videos":
            return Exec({"items": [{"id": i, "snippet": {"title": f"عنوان {i}"}} for i in kw["id"].split(",")]})
        return Exec({"items": [{"id": "UCx", "snippet": {"title": "قناة تجربة"}, "statistics": {"subscriberCount": "5"}}]})


class FakeYD:
    def videos(self): return FakeList("videos")
    def channels(self): return FakeList("channels")


def test_pull_and_render():
    d = ap.pull(FakeYA(), FakeYD(), 28)
    assert d["ctr"]["rows"] == [] and "Unknown" in d["ctr"]["error"]
    md = ap.render(d)
    assert "قناة تجربة" in md
    assert "نسبة بحث يوتيوب: 30.0%" in md and "🟡 متوسط" in md
    assert "حق الحضانة بعد الطلاق: 120" in md
    assert "الـ API مرجّعش الضغط" in md          # graceful CTR fallback
    assert "عنوان vid2" in md and "🔴 ضعيف" in md   # 25% view percentage


def test_thresholds():
    assert ap.ctr_pct(0.045) == 4.5 and ap.ctr_pct(4.5) == 4.5
    assert ap.judge_ctr(1.5).startswith("🔴") and ap.judge_ctr(5).startswith("🟢")


if __name__ == "__main__":
    ap.utf8_console()
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("✅", name)

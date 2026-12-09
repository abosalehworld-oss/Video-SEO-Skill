# -*- coding: utf-8 -*-
"""Tests for video_package_gate: one good package passes; each rule fails on its own broken copy."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import video_package_gate as g  # noqa: E402

FX = ROOT / "tests" / "fixtures"
GOOD = (FX / "good.md").read_text(encoding="utf-8")
BANK = g.load_bank([FX / "bank.csv"])


def run(text, bank=BANK):
    res = g.gate(g.parse_package(text), bank)
    return [(s, c) for s, c, _ in res if s == "FAIL"], res


def test_good_passes():
    fails, res = run(GOOD)
    assert fails == [], res


def test_invented_keyword_fails():
    t = GOOD.replace("حق الحضانة بعد الطلاق, سن الحضانة", "حق الحضانة بعد الطلاق, سن الحضانة, محامي شاطر")
    fails, _ = run(t)
    assert any(c.startswith("1.") for _, c in fails)


def test_empty_source_fails():
    fails, _ = run(GOOD.replace("| vidIQ |", "| [المصدر] |"))
    assert any(c.startswith("1.") for _, c in fails)


def test_no_bank_fails():
    fails, _ = run(GOOD, bank=None)
    assert any(c.startswith("1.") for _, c in fails)


def test_keyword_after_40_chars_fails():
    t = GOOD.replace("حق الحضانة بعد الطلاق: 3 أسئلة لازم تعرف إجابتها قبل المحكمة",
                     "3 أسئلة لازم تعرف إجابتها قبل المحكمة عن حق الحضانة بعد الطلاق")
    fails, _ = run(t)
    assert any(c.startswith("2. الكلمة في أول 40") for _, c in fails)


def test_missing_chapters_fails():
    t = GOOD.replace("0:00 - مقدمة\n", "")
    fails, _ = run(t)
    assert any(c.startswith("3.") for _, c in fails)


def test_short_chapter_fails():
    t = GOOD.replace("0:40 - مين", "0:05 - مين")
    fails, _ = run(t)
    assert any(c.startswith("3.") for _, c in fails)


def test_number_mismatch_fails():
    t = GOOD.replace("3 أسئلة لازم", "5 أسئلة لازم")
    fails, _ = run(t)
    assert any(c.startswith("4.") for _, c in fails)


def test_title_promise_not_delivered_fails():
    t = GOOD.replace("حق الحضانة بعد الطلاق: 3 أسئلة لازم تعرف إجابتها قبل المحكمة",
                     "حق الحضانة بعد الطلاق: خطوات رفع دعوى الخلع وتوثيق الطلاق")
    fails, _ = run(t)
    assert any(c.startswith("4.") for _, c in fails)


def test_ymyl_disclaimer_fails():
    fails, _ = run(GOOD.replace("تنويه: المعلومات دي عامة ولا تغني عن استشارة محامي في حالتك.", ""))
    assert any(c.startswith("5.") for _, c in fails)


def test_cli_exit_codes(tmp=ROOT / "tests" / "_tmp"):
    tmp.mkdir(exist_ok=True)
    ok, bad = tmp / "ok.md", tmp / "bad.md"
    ok.write_text(GOOD, encoding="utf-8")
    bad.write_text(GOOD.replace("3 أسئلة لازم", "7 أسئلة لازم"), encoding="utf-8")
    cmd = [sys.executable, str(ROOT / "scripts" / "video_package_gate.py"), "--bank", str(FX / "bank.csv"), "--package"]
    assert subprocess.run(cmd + [str(ok)], capture_output=True).returncode == 0
    assert subprocess.run(cmd + [str(bad)], capture_output=True).returncode == 1
    assert (tmp / "bad.gate.md").read_text(encoding="utf-8").count("FAIL") >= 1


if __name__ == "__main__":
    g.utf8_console()
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("✅", name)

# -*- coding: utf-8 -*-
"""new_client.py — يعمل فولدر عميل جديد من القالب (الذاكرة، وفولدرات الشغل، وبنك كلمات فاضي، وقالب ملف فيديو).

  python scripts/new_client.py --name "المحامية" --channel "https://www.youtube.com/@..." --ymyl نعم

مبيمسحش ولا بيكتب فوق أي ملف موجود.
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import CLIENT_DIRS, CLIENTS_DIR, MEMORY_NAME, SKILL_DIR, TEMPLATES_DIR, safe_name, today, utf8_console


def fill(text: str, **kv) -> str:
    for k, v in kv.items():
        text = text.replace("{{%s}}" % k, str(v))
    return text


def main():
    utf8_console()
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--channel", default="⏳")
    ap.add_argument("--ymyl", default="⏳", help="نعم / لا")
    a = ap.parse_args()
    name = safe_name(a.name)
    d = CLIENTS_DIR / name
    for sub in CLIENT_DIRS.values():
        (d / sub).mkdir(parents=True, exist_ok=True)
    kv = dict(CLIENT=name, DATE=today(), SKILL_DIR=SKILL_DIR, CHANNEL=a.channel, YMYL=a.ymyl)
    made = []
    mem = d / MEMORY_NAME
    if not mem.exists():
        mem.write_text(fill((TEMPLATES_DIR / "client" / MEMORY_NAME).read_text(encoding="utf-8"), **kv), encoding="utf-8")
        made.append(MEMORY_NAME)
    kw = d / CLIENT_DIRS["keywords"] / "keywords.csv"
    if not kw.exists():
        shutil.copyfile(TEMPLATES_DIR / "client" / "keywords.csv", kw)
        made.append("keywords.csv")
    tpl = d / CLIENT_DIRS["videos"] / "_قالب-ملف-فيديو.md"
    if not tpl.exists():
        tpl.write_text(fill((TEMPLATES_DIR / "client" / "video-package.md").read_text(encoding="utf-8"), **kv), encoding="utf-8")
        made.append(tpl.name)
    print(f"✅ {d}")
    print("   اتعمل: " + ("، ".join(made) if made else "مفيش جديد — العميل موجود"))
    print(f"   الخطوة الجاية: python scripts/doctor.py --client \"{name}\"")


if __name__ == "__main__":
    main()

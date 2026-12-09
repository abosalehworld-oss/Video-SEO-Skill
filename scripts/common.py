# -*- coding: utf-8 -*-
"""Shared helpers for the Video SEO skill scripts (paths, secrets, client folders, text normalisation).

Nothing secret is ever written in code: the API key comes from an environment variable or a file under secrets/.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = SKILL_DIR / "scripts"
TEMPLATES_DIR = SKILL_DIR / "templates"
CLIENTS_DIR = SKILL_DIR / "clients"
SKILL_SECRETS = SKILL_DIR / "secrets"
MEMORY_NAME = "00-ذاكرة.md"
SKILL_VERSION = "2.2.0"

# client folder layout (same idea as the content-plan skill: one folder per client, memory file first)
CLIENT_DIRS = {
    "audit": "01-تشخيص",
    "analytics": "02-أرقام",
    "keywords": "03-الكلمات",
    "videos": "04-ملفات-الفيديوهات",
    "secrets": "secrets",
}

API_KEY_ENV = "YOUTUBE_API_KEY"
API_KEY_FILE = "youtube_api_key.txt"


def utf8_console():
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except Exception:  # noqa
            pass


def today() -> str:
    return dt.date.today().isoformat()


def die(msg: str, code: int = 2):
    print("❌ " + msg)
    sys.exit(code)


def load_json(p: Path, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:  # noqa
        return default


def save_json(p: Path, data):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


# ---------------------------------------------------------------- clients
def safe_name(name: str) -> str:
    n = re.sub(r'[<>:"/\\|?*]+', "-", (name or "").strip()).strip(" .-")
    if not n:
        die("اسم العميل فاضي")
    return n


def client_dir(name: str, must_exist: bool = True) -> Path:
    d = CLIENTS_DIR / safe_name(name)
    if must_exist and not d.is_dir():
        die(f"العميل «{name}» مش موجود — اعمله الأول: python scripts/new_client.py --name \"{name}\"")
    return d


def client_sub(name: str, key: str) -> Path:
    d = client_dir(name) / CLIENT_DIRS[key]
    d.mkdir(parents=True, exist_ok=True)
    return d


# ---------------------------------------------------------------- secrets
def find_api_key(client: str | None = None) -> tuple[str | None, str]:
    """Returns (key, where-it-came-from). Order: env var, client secrets/, skill secrets/. Never prints the key."""
    v = os.environ.get(API_KEY_ENV, "").strip()
    if v:
        return v, f"متغير البيئة {API_KEY_ENV}"
    places = []
    if client and (CLIENTS_DIR / safe_name(client)).is_dir():
        places.append(CLIENTS_DIR / safe_name(client) / "secrets" / API_KEY_FILE)
    places.append(SKILL_SECRETS / API_KEY_FILE)
    for p in places:
        if p.is_file():
            k = p.read_text(encoding="utf-8").strip().splitlines()
            k = k[0].strip() if k else ""
            if k and not k.startswith("#"):
                return k, str(p)
    return None, ""


def mask(key: str) -> str:
    return (key[:4] + "…" + key[-3:]) if key and len(key) > 10 else "…"


API_KEY_HELP = f"""مفتاح YouTube Data API مش موجود. اعمله مرة واحدة (5 دقايق، ببلاش):
  1) افتح https://console.cloud.google.com/ واعمل مشروع جديد (أو اختار مشروع عندك).
  2) APIs & Services ← Library ← دوّر على «YouTube Data API v3» ← Enable.
  3) APIs & Services ← Credentials ← Create credentials ← API key.
  4) (مستحسن) Edit API key ← API restrictions ← Restrict key ← اختار YouTube Data API v3 بس.
  5) احفظ المفتاح في ملف نصي سطر واحد هنا:
       {SKILL_SECRETS / API_KEY_FILE}
     أو في متغير بيئة اسمه {API_KEY_ENV}.
  الفولدر secrets/ متجاهَل في git، فالمفتاح مش هيترفع. متبعتوش في الشات."""


# ---------------------------------------------------------------- text
_AR_DIAC = re.compile(r"[ؐ-ًؚ-ٰٟۖ-ۭـ]")
_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def norm(s: str) -> str:
    """Arabic/English normalisation for matching (not for display): diacritics, tatweel, alef/ya/taa variants, digits."""
    s = (s or "").translate(_AR_DIGITS)
    s = _AR_DIAC.sub("", s)
    s = re.sub("[إأآٱ]", "ا", s)
    s = s.replace("ى", "ي").replace("ة", "ه").replace("ؤ", "و").replace("ئ", "ي")
    s = s.lower()
    s = re.sub(r"[^\w\s#]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def iso_duration_seconds(d: str) -> int:
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", d or "")
    if not m:
        return 0
    days, h, mi, s = (int(x or 0) for x in m.groups())
    return days * 86400 + h * 3600 + mi * 60 + s


def fmt_seconds(s: int) -> str:
    s = int(s or 0)
    h, r = divmod(s, 3600)
    m, sec = divmod(r, 60)
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"


TIMESTAMP_RE = re.compile(r"^\s*[\[(]?((?:\d{1,2}:)?\d{1,2}:\d{2})[\])]?\s*[-–—:|.]?\s*(.*)$")


def parse_chapters(description: str) -> list[tuple[int, str]]:
    """Timestamp lines of a description -> [(seconds, title)] in the order written."""
    out = []
    for line in (description or "").translate(_AR_DIGITS).splitlines():
        m = TIMESTAMP_RE.match(line)
        if not m:
            continue
        parts = [int(x) for x in m.group(1).split(":")]
        secs = parts[0] * 3600 + parts[1] * 60 + parts[2] if len(parts) == 3 else parts[0] * 60 + parts[1]
        out.append((secs, m.group(2).strip()))
    return out


def chapters_problems(chapters: list[tuple[int, str]]) -> list[str]:
    """YouTube Help 'Video Chapters' (answer/9884579, read 2026-12-09): first = 00:00, >= 3 ascending, each >= 10s."""
    p = []
    if len(chapters) < 3:
        p.append(f"عدد الفصول {len(chapters)} — لازم 3 على الأقل")
    if chapters and chapters[0][0] != 0:
        p.append("أول فصل مش بيبدأ من 0:00")
    for (a, _), (b, t) in zip(chapters, chapters[1:]):
        if b <= a:
            p.append(f"الترتيب مش تصاعدي عند «{t[:30]}»")
        elif b - a < 10:
            p.append(f"فصل أقل من 10 ثواني قبل «{t[:30]}»")
    return p


def log_client(client: str | None, text: str):
    """Adds a dated line at the top of the 🔴 section of clients/<name>/00-ذاكرة.md (scripts record where we stopped)."""
    if not client:
        return
    p = CLIENTS_DIR / safe_name(client) / MEMORY_NAME
    if not p.is_file():
        return
    t = p.read_text(encoding="utf-8")
    i = t.find("## 🔴")
    if i < 0:
        t += f"\n\n## 🔴 الشغل المفتوح (أحدث واحد فوق)\n"
        i = t.find("## 🔴")
    j = t.find("\n", i) + 1
    stamp = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    p.write_text(t[:j] + f"- {stamp} 🤖 {text}\n" + t[j:], encoding="utf-8")

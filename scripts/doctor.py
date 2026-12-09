# -*- coding: utf-8 -*-
"""doctor.py — فحص أول كل جلسة: كل حاجة المهارة محتاجاها شغالة؟ وفين وقفنا مع العميل؟

  python scripts/doctor.py                      ← فحص المهارة + قايمة العملاء
  python scripts/doctor.py --client "المحامية"  ← + ذاكرة العميل، والتذكيرات المفتوحة، وآخر تشخيص، وملفات الفيديو
  python scripts/doctor.py --online             ← + يجرّب المفتاح بطلب واحد (1 وحدة)

مبيطبعش أي مفتاح ولا رمز دخول.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import importlib.util
import json
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import (API_KEY_HELP, CLIENT_DIRS, CLIENTS_DIR, MEMORY_NAME, SKILL_DIR, SKILL_VERSION, TEMPLATES_DIR, find_api_key,
                    mask, today, utf8_console)

OK, WARN, BAD = "✅", "⚠️", "❌"
problems = []


def line(state, msg):
    print(f"{state} {msg}")
    if state == BAD:
        problems.append(msg)


def check_skill(online: bool, client: str | None):
    print("## المهارة")
    v = sys.version_info
    line(OK if v >= (3, 9) else BAD, f"بايثون {v.major}.{v.minor}")
    for mod, pkg, why in (("googleapiclient", "google-api-python-client", "analytics_pull"),
                          ("google_auth_oauthlib", "google-auth-oauthlib", "analytics_pull --auth")):
        ok = importlib.util.find_spec(mod) is not None
        line(OK if ok else WARN, f"{pkg}" + ("" if ok else f" مش متسطب (محتاجه {why}): python -m pip install {pkg}"))
    for f in ("مهاره_سيو_الفيديو_SKILL_VIDEO_SEO.md", "scripts/channel_audit.py", "scripts/analytics_pull.py",
              "scripts/video_package_gate.py", f"templates/client/{MEMORY_NAME}", "templates/client/video-package.md"):
        line(OK if (SKILL_DIR / f).exists() else BAD, f"{f}" + ("" if (SKILL_DIR / f).exists() else " ناقص"))

    key, src = find_api_key(client)
    if not key:
        line(BAD, "مفتاح YouTube Data API مش موجود")
        print(API_KEY_HELP)
    else:
        line(OK, f"مفتاح YouTube Data API ({mask(key)}) من: {src}")
        if online:
            url = "https://www.googleapis.com/youtube/v3/channels?" + urllib.parse.urlencode(
                {"part": "id", "forHandle": "@YouTube", "key": key})
            try:
                with urllib.request.urlopen(url, timeout=20) as r:
                    json.load(r)
                line(OK, "المفتاح اتجرّب وشغال (1 وحدة)")
            except urllib.error.HTTPError as e:
                try:
                    msg = json.loads(e.read()).get("error", {}).get("message", "")
                except Exception:  # noqa
                    msg = ""
                line(BAD, f"المفتاح رجّع HTTP {e.code}: {msg[:120]}")
            except Exception as e:  # noqa
                line(WARN, f"مقدرتش أوصل لجوجل ({str(e)[:80]}) — النت؟")

    gi = (SKILL_DIR / ".gitignore").read_text(encoding="utf-8") if (SKILL_DIR / ".gitignore").exists() else ""
    line(OK if "secrets/" in gi and "clients/*" in gi else BAD, ".gitignore بيتجاهل secrets/ و clients/")
    try:
        tracked = subprocess.run(["git", "-C", str(SKILL_DIR), "ls-files"], capture_output=True, text=True,
                                 encoding="utf-8").stdout.splitlines()
        leaked = [f for f in tracked if re.search(r"(^|/)secrets/|client_secret|yt_token|api_key", f)
                  or (f.startswith("clients/") and f != "clients/README.md")]
        line(BAD if leaked else OK, "ملفات سرية أو بيانات عملاء متسجلة في git: " + "، ".join(leaked) if leaked
             else "مفيش أسرار ولا بيانات عملاء متسجلة في git")
    except Exception:  # noqa
        line(WARN, "git مش متاح — مقدرتش أتأكد إن الأسرار مش متسجلة")
    print()


def open_reminders(mem: str) -> list[str]:
    i = mem.find("## ⏰")
    if i < 0:
        return []
    j = mem.find("\n## ", i + 3)
    out = []
    for l in mem[i:j if j > 0 else len(mem)].splitlines():
        cells = [c.strip() for c in l.strip().strip("|").split("|")]
        if l.startswith("|") and len(cells) >= 4 and "⏳" in cells[-1] and "~~" not in l:
            out.append(f"{cells[0]}. {cells[1][:110]}")
    return out


def red_section(mem: str) -> list[str]:
    i = mem.find("## 🔴")
    if i < 0:
        return []
    j = mem.find("\n## ", i + 3)
    return [l for l in mem[i:j if j > 0 else len(mem)].splitlines()[1:] if l.strip()][:5]


ROW = re.compile(r"^\|\s*~*(\d+(?:-\S+)?)~*\s*\|")
NL = chr(10)
VERSION_RE = re.compile(r"^إصدار المهارة: .*$", re.M)


def sync_memory(name: str) -> list[str]:
    """Like the content-plan skill: reminder rows added to the template in a newer skill version are appended (⏳) to
    the client's memory by number; nothing is deleted or changed. Also stamps the skill version."""
    mem_p = CLIENTS_DIR / name / MEMORY_NAME
    tpl_p = TEMPLATES_DIR / "client" / MEMORY_NAME
    if not (mem_p.is_file() and tpl_p.is_file()):
        return []
    mem, tpl = mem_p.read_text(encoding="utf-8"), tpl_p.read_text(encoding="utf-8")
    done = []

    def section(text):
        i = text.find("## ⏰")
        j = text.find(NL + "## ", i + 3) if i >= 0 else -1
        return i, (j if j > 0 else len(text))

    ti, tj = section(tpl)
    mi, mj = section(mem)
    if ti >= 0 and mi >= 0:
        have = {ROW.match(l).group(1) for l in mem[mi:mj].splitlines() if ROW.match(l)}
        new = []
        for l in tpl[ti:tj].splitlines():
            m = ROW.match(l)
            if m and m.group(1) not in have:
                new.append(l.replace("{{CLIENT}}", name).replace("{{DATE}}", today()).replace("{{SKILL_DIR}}", str(SKILL_DIR)))
        if new:
            block = mem[mi:mj].rstrip(NL) + NL + NL.join(new) + NL
            mem = mem[:mi] + block + mem[mj:]
            done.append(f"اتضاف {len(new)} تذكير جديد من القالب: " + "، ".join(ROW.match(l).group(1) for l in new))
    stamp = f"إصدار المهارة: {SKILL_VERSION} (آخر مزامنة {today()})"
    if VERSION_RE.search(mem):
        old = VERSION_RE.search(mem).group(0)
        if not old.startswith(f"إصدار المهارة: {SKILL_VERSION} "):
            done.append(f"الذاكرة اتحدّثت من «{old}» لـ {SKILL_VERSION}")
        mem = VERSION_RE.sub(stamp, mem, count=1)
    else:
        k = mem.find(NL, mem.find("آخر تحديث")) + 1 if "آخر تحديث" in mem else mem.find(NL) + 1
        mem = mem[:k] + stamp + NL + mem[k:]
        done.append(f"اتكتب إصدار المهارة {SKILL_VERSION}")
    mem_p.write_text(mem, encoding="utf-8")
    return done


def check_client(name: str):
    d = CLIENTS_DIR / name
    print(f"## العميل: {name}")
    if not d.is_dir():
        line(BAD, f"مش موجود — python scripts/new_client.py --name \"{name}\"")
        return
    mem_p = d / MEMORY_NAME
    if not mem_p.exists():
        line(BAD, f"{MEMORY_NAME} ناقص — شغّل new_client.py تاني (مش هيكتب فوق حاجة)")
        return
    for msg in sync_memory(name):
        line(OK, "مزامنة مع المهارة: " + msg)
    mem = mem_p.read_text(encoding="utf-8")
    red = red_section(mem)
    if red:
        print("🔴 الشغل المفتوح:")
        for l in red:
            print("   " + l)
    rem = open_reminders(mem)
    line(WARN if rem else OK, f"تذكيرات مفتوحة: {len(rem)}")
    for r in rem:
        print("   ⏳ " + r)

    audits = sorted((d / CLIENT_DIRS["audit"]).glob("*/report.md"))
    if audits:
        age = (dt.date.today() - dt.date.fromtimestamp(audits[-1].stat().st_mtime)).days
        line(OK if age <= 45 else WARN, f"آخر تشخيص: {audits[-1].parent.name} (من {age} يوم)" + (" — قديم، عيده" if age > 45 else ""))
        ver = audits[-1].parent / "verification.md"
        if not ver.exists():
            line(WARN, "التشخيص ده لسه متراجعش من مصدر مستقل — verify_audit.py قبل أي رقم للعميل")
        elif "❌ فيه" in ver.read_text(encoding="utf-8"):
            line(BAD, "المراجعة المزدوجة لقت اختلاف — ممنوع الإرسال (verification.md)")
        else:
            line(OK, "المراجعة المزدوجة: مطابق (verification.md) — واقرا نصوص العينة بعينك")
    else:
        line(WARN, "لسه مفيش تشخيص — channel_audit.py")

    sec = d / "secrets"
    if (sec / "yt_token.json").exists():
        line(OK, "صلاحية الأرقام مربوطة (yt_token.json موجود)")
    elif (sec / "client_secret.json").exists():
        line(WARN, "ملف بيانات الدخول موجود والربط لسه — analytics_pull.py --auth")
    else:
        line(WARN, "مفيش صلاحية أرقام (عادي قبل موافقة العميل)")

    kw = d / CLIENT_DIRS["keywords"]
    n = 0
    for p in kw.glob("*.csv"):
        with p.open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        n += len(rows)
        nosrc = [r.get("keyword", "") for r in rows if not (r.get("source") or "").strip()]
        if nosrc:
            line(BAD, f"{p.name}: {len(nosrc)} كلمة من غير مصدر — {'، '.join(nosrc[:5])}")
    line(OK if n else WARN, f"بنك الكلمات: {n} كلمة")

    vids = [p for p in (d / CLIENT_DIRS["videos"]).glob("*.md") if not p.name.endswith(".gate.md") and not p.name.startswith("_")]
    for p in sorted(vids):
        g = p.with_suffix(".gate.md")
        if not g.exists():
            line(WARN, f"{p.name}: البوابة متشغلتش")
        elif g.stat().st_mtime < p.stat().st_mtime:
            line(WARN, f"{p.name}: اتعدل بعد آخر فحص — شغّل البوابة تاني")
        elif "❌ FAIL" in g.read_text(encoding="utf-8").splitlines()[0]:
            line(BAD, f"{p.name}: آخر فحص FAIL — ممنوع التسليم")
        else:
            line(OK, f"{p.name}: PASS")
    if not vids:
        print("   (لسه مفيش ملفات فيديو)")
    print()


def main():
    utf8_console()
    ap = argparse.ArgumentParser()
    ap.add_argument("--client")
    ap.add_argument("--online", action="store_true")
    a = ap.parse_args()
    check_skill(a.online, a.client)
    names = [p.name for p in CLIENTS_DIR.iterdir() if p.is_dir()] if CLIENTS_DIR.exists() else []
    if a.client:
        check_client(a.client)
    else:
        for n in names:  # every client memory gets the template's new reminders + version (no deletes)
            for msg in sync_memory(n):
                print(f"✅ {n}: {msg}")
        print("## العملاء: " + ("، ".join(names) if names else "مفيش لسه — new_client.py"))
    print(f"\n{'❌ فيه ' + str(len(problems)) + ' مشكلة لازم تتحل' if problems else '✅ جاهز'}")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()

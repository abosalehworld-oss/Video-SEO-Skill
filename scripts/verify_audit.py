# -*- coding: utf-8 -*-
"""verify_audit.py — المراجعة المزدوجة لتشخيص channel_audit: نفس الأرقام من مصدر **مستقل** (مش الـ API).

  python scripts/verify_audit.py --client "<العميل>"            ← آخر تشخيص للعميل
  python scripts/verify_audit.py --audit "<فولدر التشخيص>" --sample 8

ليه: قاعدة المراجعة المزدوجة (GEMINI.md): الأداة اللي طلّعت الرقم متنفعش تبقى هي اللي بتأكده.
المصادر المستقلة: صفحة القناة (عدد المشتركين والفيديوهات والروابط اللي فوق)، و oEmbed (العنوان كما هو)،
وصفحة كل فيديو (الوصف كما هو). بيفحص عينة عشوائية ثابتة، ويكتب verification.md جنب report.md:
✅ اتأكد · ❌ مختلف (ممنوع يتقال للعميل قبل ما يتفهم) · ⛔ متفحصش (صفحة متحملتش ≠ «مفيش»).
السكريبت مش بديل عن عين الإيجنت: الملاحظات اللي معناها مهم (زي «مفيش طريق تواصل») لازم الإيجنت يقرا
نصوص العينة بنفسه — السكريبت بيطبعها علشان كده.
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import CLIENT_DIRS, client_dir, die, log_client, today, utf8_console

UA = {"User-Agent": "Mozilla/5.0", "Accept-Language": "ar,en;q=0.8"}
CONTACT = re.compile(r"wa\.me|whatsapp|واتس|واتساب|\+?\d[\d\s-]{9,}\d|calendly|احجز|حجز استشار", re.I)
DISCLAIMER = re.compile(r"تنويه|لا يغني|لا تغني|إخلاء مسؤولية|disclaimer", re.I)


def get(url: str) -> str | None:
    for attempt in range(2):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30).read().decode("utf-8", "ignore")
        except Exception:  # noqa
            time.sleep(2)
    return None


def num(s: str) -> float | None:
    s = s.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")).replace(",", "").replace("٬", "")
    m = re.search(r"([\d.]+)\s*(ألف|K|k|مليون|M)?", s)
    if not m:
        return None
    v = float(m.group(1))
    return v * {"ألف": 1e3, "K": 1e3, "k": 1e3, "مليون": 1e6, "M": 1e6}.get(m.group(2) or "", 1)


def main():
    utf8_console()
    ap = argparse.ArgumentParser()
    ap.add_argument("--client")
    ap.add_argument("--audit")
    ap.add_argument("--sample", type=int, default=8)
    a = ap.parse_args()
    if a.audit:
        d = Path(a.audit)
    elif a.client:
        runs = sorted((client_dir(a.client) / CLIENT_DIRS["audit"]).glob("*/raw.json"))
        if not runs:
            die("مفيش تشخيص للعميل ده — channel_audit.py الأول")
        d = runs[-1].parent
    else:
        die("--client أو --audit")
    raw = json.loads((d / "raw.json").read_text(encoding="utf-8"))
    ch, vids = raw["channel"], raw["videos"]
    rows = []  # (status, item, api value, independent value)

    page = get(f"https://www.youtube.com/channel/{ch['id']}/about")
    if not page:
        rows.append(("⛔", "صفحة القناة", "-", "متحملتش — اعد الفحص"))
    else:
        subs_api = int(ch["statistics"].get("subscriberCount", 0) or 0)
        m = re.search(r'"([^"]{0,15}?[\d٠-٩.,]+[^"]{0,12}?(?:subscribers|مشترك)[^"]{0,6})"', page)
        sv = num(m.group(1)) if m else None
        rows.append(("✅" if sv is not None and abs(sv - subs_api) <= max(0.02 * subs_api, 5) else ("⛔" if sv is None else "❌"),
                     "المشتركين", subs_api, m.group(1) if m else "مش لاقيه في الصفحة"))
        vc_api = int(ch["statistics"].get("videoCount", 0) or 0)
        m = re.search(r'"([\d٠-٩.,]+\s*(?:videos|فيديو)[^"]{0,4})"', page)
        vv = num(m.group(1)) if m else None
        rows.append(("✅" if vv == vc_api else ("⛔" if vv is None else "❌"), "عدد الفيديوهات", vc_api, m.group(1) if m else "مش لاقيه"))
        ext = sorted(set(re.findall(r'"(?:url|content)":"(https?://(?!(?:www\.|m\.|music\.|studio\.)?youtube\.com|youtu\.be|[^"/]*(?:ytimg|gstatic|google|googleapis|ggpht|googleusercontent)\.)[^"]{4,150})"', page)))
        rows.append(("⛔", "روابط أعلى صفحة القناة", "مش في الـ API",
                     ("، ".join(ext[:6]) if ext else "مالقيتش في الصفحة (بتتحمل متأخر) — اتأكد بالعين في المتصفح")))

    random.seed(len(vids))
    sample = random.sample(vids, min(a.sample, len(vids)))
    texts = []
    for v in sample:
        vid, t_api = v["id"], v["snippet"]["title"]
        o = get("https://www.youtube.com/oembed?format=json&url=" + urllib.parse.quote(f"https://www.youtube.com/watch?v={vid}"))
        t_live = json.loads(o)["title"] if o else None
        rows.append(("⛔" if t_live is None else "✅" if t_live == t_api else "❌", f"عنوان {vid}", t_api[:60], (t_live or "متحملش")[:60]))
        w = get(f"https://www.youtube.com/watch?v={vid}")
        m = re.search(r'"shortDescription":"(.*?)","isCrawlable', w or "")
        d_live = json.loads('"' + m.group(1) + '"') if m else None
        d_api = v["snippet"].get("description", "")
        if d_live is None:
            rows.append(("⛔", f"وصف {vid}", len(d_api), "متحملش"))
            continue
        same = (bool(CONTACT.search(d_api)), bool(DISCLAIMER.search(d_api))) == (bool(CONTACT.search(d_live)), bool(DISCLAIMER.search(d_live)))
        rows.append(("✅" if same else "❌", f"وصف {vid} (تواصل/تنويه)",
                     f"تواصل={bool(CONTACT.search(d_api))} تنويه={bool(DISCLAIMER.search(d_api))}",
                     f"تواصل={bool(CONTACT.search(d_live))} تنويه={bool(DISCLAIMER.search(d_live))}"))
        hits = [x.group(0) for x in CONTACT.finditer(d_live)]
        texts.append(f"- {vid}: أول 200 حرف: «{d_live[:200].replace(chr(10), ' / ')}»" + (f" · كلمات تواصل لقيتها: {hits[:3]}" if hits else ""))
        time.sleep(1)

    bad = sum(r[0] == "❌" for r in rows)
    pend = sum(r[0] == "⛔" for r in rows)
    L = [f"# المراجعة المزدوجة لتشخيص {d.name} — {today()}", "",
         f"**النتيجة:** {'❌ فيه ' + str(bad) + ' اختلاف — ممنوع الإرسال قبل ما يتفهم' if bad else '✅ مفيش اختلاف'} · ⛔ متفحصش: {pend}", "",
         "| الحالة | البند | من الـ API (channel_audit) | من مصدر مستقل |", "|---|---|---|---|",
         *[f"| {s} | {i} | {str(x).replace('|', '/')} | {str(y).replace('|', '/')} |" for s, i, x, y in rows], "",
         "## نصوص العينة — اقراها بعينك (الإيجنت)",
         "> السكريبت بيقارن أرقام وكلمات. المعنى (مثلاً «تواصل» = «التواصل الاجتماعي» مش دعوة للتواصل) بيتحكم عليه بالقراية.",
         *texts]
    out = d / "verification.md"
    out.write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L))
    if a.client:
        log_client(a.client, f"verify_audit: {d.name} ← {'❌ ' + str(bad) + ' اختلاف' if bad else '✅ مطابق'}، ⛔ {pend} متفحصش")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()

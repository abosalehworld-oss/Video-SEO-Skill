# -*- coding: utf-8 -*-
"""channel_audit.py — تشخيص أولي لأي قناة يوتيوب من بياناتها العامة (من غير أي صلاحية على القناة).

  python scripts/channel_audit.py --channel "https://www.youtube.com/@handle" --client "المحامية"
  python scripts/channel_audit.py --channel @handle --out "D:\\مجلد" --max 300 --comments 10

بيسحب بمفتاح YouTube Data API v3 (secrets/youtube_api_key.txt أو متغير البيئة YOUTUBE_API_KEY):
بيانات القناة، وكل الفيديوهات (العنوان، والوصف، والتاجز، والمدة، والمشاهدات، والإعجابات، والتعليقات، والترجمة)،
ومعدل النشر. ويكتب: videos.csv و report.md و raw.json (و comments.csv لو --comments).
التكلفة تقريباً: 1 وحدة لكل 50 فيديو مرتين + 1 لكل فيديو في --comments (الحد اليومي 10,000).
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import re
import statistics as st
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import (API_KEY_HELP, SKILL_DIR, chapters_problems, client_sub, die, fmt_seconds, find_api_key,
                    iso_duration_seconds, log_client, parse_chapters, save_json, today, utf8_console)

API = "https://www.googleapis.com/youtube/v3/"
SHORT_MAX = 180  # Shorts up to 3 min since 2024-10 — the API has no "is short" flag, so this is ⚠️ approximate
TAGS_NOTE = ("> 📡 مساعدة يوتيوب الرسمية (support.google.com/youtube/answer/146402): التاجز «tags play a minimal role "
             "in your video's discovery» — العنوان والصورة والوصف أهم. فالتاجز هنا للعلم بس، مش أولوية إصلاح.")


class Api:
    def __init__(self, key: str):
        self.key, self.units = key, 0

    def get(self, ep: str, cost: int = 1, **params) -> dict:
        params["key"] = self.key
        url = API + ep + "?" + urllib.parse.urlencode(params)
        self.units += cost
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            try:
                err = json.loads(e.read()).get("error", {})
            except Exception:  # noqa
                err = {}
            reason = ((err.get("errors") or [{}])[0]).get("reason", "")
            if reason in ("quotaExceeded", "dailyLimitExceeded"):
                die("الحد اليومي للمفتاح خلص — جرّب بكره (بيتجدد منتصف الليل بتوقيت المحيط الهادي).")
            if reason in ("keyInvalid", "API_KEY_INVALID") or "API key not valid" in err.get("message", ""):
                die("المفتاح مش صالح. " + API_KEY_HELP)
            if reason in ("accessNotConfigured", "SERVICE_DISABLED") or e.code == 403 and "has not been used" in err.get("message", ""):
                die("YouTube Data API v3 مش متفعّلة في مشروع المفتاح — فعّلها من APIs & Services ← Library.")
            raise RuntimeError(f"{ep}: HTTP {e.code} {reason} {err.get('message', '')[:150]}")


# ---------------------------------------------------------------- resolve + fetch
def resolve_channel(api: Api, ref: str) -> str:
    ref = ref.strip()
    m = re.search(r"(UC[\w-]{22})", ref)
    if m:
        return m.group(1)
    m = re.search(r"youtube\.com/@([^/?#]+)", ref) or re.fullmatch(r"@?([\w.\-\u0600-\u06FF]+)", ref)
    if m and "/user/" not in ref and "/c/" not in ref:
        handle = urllib.parse.unquote(m.group(1))
        items = api.get("channels", part="id", forHandle="@" + handle).get("items") or []
        if items:
            return items[0]["id"]
    m = re.search(r"youtube\.com/user/([^/?#]+)", ref)
    if m:
        items = api.get("channels", part="id", forUsername=m.group(1)).get("items") or []
        if items:
            return items[0]["id"]
    m = re.search(r"youtube\.com/c/([^/?#]+)", ref)
    if m:  # legacy custom URL: only search can find it (100 units)
        items = api.get("search", cost=100, part="snippet", type="channel", q=urllib.parse.unquote(m.group(1)),
                        maxResults=1).get("items") or []
        if items:
            print("⚠️ رابط /c/ قديم — القناة اتلقت بالبحث، اتأكد إن الاسم صح في التقرير.")
            return items[0]["snippet"]["channelId"]
    m = re.search(r"(?:v=|youtu\.be/|/shorts/)([\w-]{11})", ref)
    if m:  # a video link -> its channel
        items = api.get("videos", part="snippet", id=m.group(1)).get("items") or []
        if items:
            return items[0]["snippet"]["channelId"]
    die(f"مقدرتش ألاقي القناة من «{ref}» — ابعت رابط زي https://www.youtube.com/@اسم أو /channel/UC…")


def fetch(api: Api, cid: str, max_videos: int) -> tuple[dict, list[dict]]:
    ch = (api.get("channels", part="snippet,statistics,contentDetails,brandingSettings,topicDetails", id=cid)
          .get("items") or [None])[0]
    if not ch:
        die("القناة مش موجودة أو مخفية.")
    uploads = ch["contentDetails"]["relatedPlaylists"]["uploads"]
    ids, token = [], None
    while len(ids) < max_videos:
        p = {"part": "contentDetails", "playlistId": uploads, "maxResults": 50}
        if token:
            p["pageToken"] = token
        try:
            r = api.get("playlistItems", **p)
        except RuntimeError as e:
            if "404" in str(e):  # channel with no uploads
                break
            raise
        ids += [i["contentDetails"]["videoId"] for i in r.get("items", [])]
        token = r.get("nextPageToken")
        if not token:
            break
    ids = ids[:max_videos]
    videos = []
    for i in range(0, len(ids), 50):
        r = api.get("videos", part="snippet,contentDetails,statistics,status", id=",".join(ids[i:i + 50]))
        videos += r.get("items", [])
    return ch, videos


def fetch_comments(api: Api, rows: list[dict], n_videos: int, per_video: int = 20) -> list[dict]:
    out = []
    for r in sorted(rows, key=lambda x: -x["views"])[:n_videos]:
        try:
            d = api.get("commentThreads", part="snippet", videoId=r["id"], maxResults=per_video, order="relevance",
                        textFormat="plainText")
        except RuntimeError as e:  # comments disabled
            print(f"  (تعليقات {r['id']} مقفولة أو مش متاحة: {str(e)[:60]})")
            continue
        for it in d.get("items", []):
            s = it["snippet"]["topLevelComment"]["snippet"]
            out.append({"video_id": r["id"], "video_title": r["title"], "likes": s.get("likeCount", 0),
                        "published": s.get("publishedAt", "")[:10], "text": s.get("textDisplay", "").replace("\n", " "),
                        "replies": it["snippet"].get("totalReplyCount", 0)})
    return out


QUESTION_RE = re.compile(r"[؟?]|^(هل|ازاي|إزاي|كيف|ليه|لماذا|امتى|إمتى|متى|ايه|إيه|ما هو|ما هي|فين|اين|أين|ممكن|how|what|why|when|can|is|does)\b",
                         re.I)


# ---------------------------------------------------------------- rows
def to_rows(videos: list[dict]) -> list[dict]:
    now = dt.datetime.now(dt.timezone.utc)
    rows = []
    for v in videos:
        sn, cd, s = v["snippet"], v["contentDetails"], v.get("statistics", {})
        dur = iso_duration_seconds(cd.get("duration", ""))
        pub = dt.datetime.fromisoformat(sn["publishedAt"].replace("Z", "+00:00"))
        age = max((now - pub).days, 1)
        views = int(s.get("viewCount", 0) or 0)
        likes = int(s["likeCount"]) if "likeCount" in s else None
        comments = int(s["commentCount"]) if "commentCount" in s else None
        desc = sn.get("description", "")
        chs = parse_chapters(desc)
        tags = sn.get("tags", []) or []
        status = v.get("status", {})
        rows.append({
            "id": v["id"], "url": f"https://www.youtube.com/watch?v={v['id']}",
            "published": sn["publishedAt"][:10], "age_days": age, "title": sn.get("title", ""),
            "title_len": len(sn.get("title", "")), "duration_s": dur, "duration": fmt_seconds(dur),
            "format": "live/premiere" if cd.get("duration") in ("P0D", "") else ("short?" if dur <= SHORT_MAX else "long"),
            "views": views, "views_per_day": round(views / age, 1),
            "likes": likes, "comments": comments,
            "engagement_pct": round(100 * ((likes or 0) + (comments or 0)) / views, 2) if views else 0.0,
            "tags_count": len(tags), "tags": " | ".join(tags),
            "desc_len": len(desc), "desc_first150": desc[:150].replace("\n", " "),
            "chapters": len(chs), "chapters_ok": "yes" if chs and not chapters_problems(chs) else ("no" if chs else ""),
            "hashtags": len(re.findall(r"#[\w\u0600-\u06FF]+", desc)),
            "links": len(re.findall(r"https?://", desc)),
            "captions": cd.get("caption", "false"), "definition": cd.get("definition", ""),
            "category": sn.get("categoryId", ""), "language": sn.get("defaultAudioLanguage") or sn.get("defaultLanguage") or "",
            "made_for_kids": status.get("madeForKids", ""),
        })
    rows.sort(key=lambda r: r["published"], reverse=True)
    return rows


# ---------------------------------------------------------------- report
def pct(n, d):
    return f"{round(100 * n / d)}%" if d else "-"


def med(xs):
    xs = [x for x in xs if x is not None]
    return round(st.median(xs), 1) if xs else 0


def report(ch: dict, rows: list[dict], comments: list[dict], units: int, ref: str) -> str:
    sn, stt, br = ch["snippet"], ch.get("statistics", {}), ch.get("brandingSettings", {}).get("channel", {})
    about = (sn.get("description") or "").strip()
    n = len(rows)
    L = [f"# تشخيص أولي لقناة «{sn.get('title')}» — {today()}", "",
         f"> المصدر: 📡 YouTube Data API v3 (بيانات عامة، من غير صلاحية على القناة) · الرابط: {ref} · "
         f"القناة: https://www.youtube.com/channel/{ch['id']} · وحدات مستهلكة: {units}",
         "> اللي في التقرير ده أرقام من يوتيوب نفسه. الأحكام المكتوبة جنبها 📐 تقديرية (عتبات عامة) — مش حقيقة عن القناة دي.", "",
         "## 1) ملخص القناة", "| البند | القيمة |", "|---|---|",
         f"| المشتركين | {'مخفي' if stt.get('hiddenSubscriberCount') else stt.get('subscriberCount', '-')} |",
         f"| إجمالي المشاهدات | {stt.get('viewCount', '-')} |",
         f"| عدد الفيديوهات (حسب يوتيوب) / اللي اتسحب | {stt.get('videoCount', '-')} / {n} |",
         f"| تاريخ إنشاء القناة | {sn.get('publishedAt', '')[:10]} |",
         f"| الدولة | {sn.get('country', '-') } |",
         f"| الرابط المختصر | {sn.get('customUrl', '-')} |",
         f"| وصف «حول» About | {len(about)} حرف" + (" — ⚠️ قصير/فاضي" if len(about) < 150 else "") + " |",
         f"| كلمات القناة (Channel keywords) | {br.get('keywords', '— مفيش')} |", ""]
    if about:
        L += ["**أول 300 حرف من «حول»:**", "> " + about[:300].replace("\n", " "), ""]
    if not rows:
        return "\n".join(L + ["⚠️ القناة مفيهاش فيديوهات عامة."])

    # cadence
    dates = sorted(dt.date.fromisoformat(r["published"]) for r in rows)
    gaps = [(b - a).days for a, b in zip(dates, dates[1:])]
    last_days = (dt.date.today() - dates[-1]).days
    months = Counter(d.strftime("%Y-%m") for d in dates)
    m_keys = []
    y, mo = dt.date.today().year, dt.date.today().month
    for _ in range(12):
        m_keys.append(f"{y}-{mo:02d}")
        mo -= 1
        if mo == 0:
            y, mo = y - 1, 12
    L += ["## 2) معدل النشر", f"- أول فيديو في العينة: {dates[0]} · آخر فيديو: {dates[-1]} (من {last_days} يوم)"
          + (" — ⚠️ القناة واقفة أكتر من شهر" if last_days > 30 else ""),
          f"- متوسط الفرق بين فيديو والتاني: {med(gaps)} يوم (الوسيط) · أطول انقطاع: {max(gaps) if gaps else 0} يوم",
          f"- آخر 90 يوم: {sum(1 for d in dates if (dt.date.today() - d).days <= 90)} فيديو", "",
          "| الشهر | فيديوهات |", "|---|---|", *[f"| {k} | {months.get(k, 0)} |" for k in m_keys], ""]

    # formats
    longs = [r for r in rows if r["format"] == "long"]
    shorts = [r for r in rows if r["format"] == "short?"]
    L += ["## 3) طويل مقابل قصير", "| النوع | العدد | وسيط المشاهدات | وسيط التفاعل % | وسيط المدة |", "|---|---|---|---|---|"]
    for name, grp in (("طويل (> 3 دقايق)", longs), ("قصير ⚠️ تقريبي (≤ 3 دقايق)", shorts)):
        if grp:
            L.append(f"| {name} | {len(grp)} | {med([r['views'] for r in grp])} | {med([r['engagement_pct'] for r in grp])} | "
                     f"{fmt_seconds(med([r['duration_s'] for r in grp]))} |")
    L += ["> ⚠️ الـ API مش بيقول الفيديو شورت ولا لأ؛ التقسيم هنا بالمدة بس. الشورت الأكيد يتأكد من Studio.", ""]

    # performance
    mv = med([r["views"] for r in rows])
    top = sorted(rows, key=lambda r: -r["views"])[:10]
    outl = [r for r in rows if mv and r["views"] >= 3 * mv]
    L += ["## 4) الأداء", f"- وسيط المشاهدات: {mv} · وسيط التفاعل ((إعجاب + تعليق) ÷ مشاهدات): {med([r['engagement_pct'] for r in rows])}%",
          f"- فيديوهات شاذة (3 أضعاف الوسيط أو أكتر): {len(outl)} — دي اللي الجمهور قال «عايز أكتر من ده».", "",
          "**أعلى 10 مشاهدة:**", "| # | العنوان | النشر | المدة | مشاهدات | في اليوم | تفاعل % |", "|---|---|---|---|---|---|---|",
          *[f"| {i} | [{r['title'][:70]}]({r['url']}) | {r['published']} | {r['duration']} | {r['views']} | {r['views_per_day']} | {r['engagement_pct']} |"
            for i, r in enumerate(top, 1)], ""]
    low = [r for r in sorted(rows, key=lambda r: r["views"]) if r["age_days"] >= 30][:5]
    if low:
        L += ["**أضعف 5 (عمرهم 30 يوم أو أكتر):**", *[f"- [{r['title'][:70]}]({r['url']}) — {r['views']} مشاهدة" for r in low], ""]

    # titles
    tl = [r["title_len"] for r in rows]
    L += ["## 5) العناوين (📐 العتبة العامة 40–70 حرف)",
          f"- أقل من 40: {pct(sum(x < 40 for x in tl), n)} · 40–70: {pct(sum(40 <= x <= 70 for x in tl), n)} · أكتر من 70: {pct(sum(x > 70 for x in tl), n)}",
          f"- فيها رقم: {pct(sum(bool(re.search(r'[0-9٠-٩]', r['title'])) for r in rows), n)} · فيها سؤال: {pct(sum(('؟' in r['title'] or '?' in r['title']) for r in rows), n)}",
          f"- فيها | أو - (فواصل): {pct(sum(bool(re.search(r'[|\-–]', r['title'])) for r in rows), n)}"]
    firsts = Counter(" ".join(r["title"].split()[:2]) for r in rows)
    rep = [(k, c) for k, c in firsts.most_common(5) if c >= 3]
    if rep:
        L.append("- بدايات متكررة (ممكن قالب واحد): " + " · ".join(f"«{k}» ×{c}" for k, c in rep))
    L.append("")

    # descriptions
    long8 = [r for r in longs if r["duration_s"] >= 480]
    L += ["## 6) الوصف",
          f"- وسيط طول الوصف: {med([r['desc_len'] for r in rows])} حرف · أقل من 200 حرف: {pct(sum(r['desc_len'] < 200 for r in rows), n)}",
          f"- فيديوهات 8 دقايق أو أكتر: {len(long8)} — فيها فصول: {pct(sum(r['chapters'] > 0 for r in long8), len(long8))}، "
          f"وفصولها سليمة: {pct(sum(r['chapters_ok'] == 'yes' for r in long8), len(long8))}",
          "  > 📡 شروط يوتيوب للفصول (answer/9884579): أول توقيت 00:00، و 3 توقيتات على الأقل بترتيب تصاعدي، وكل فصل 10 ثواني على الأقل.",
          f"- فيها روابط: {pct(sum(r['links'] > 0 for r in rows), n)} · فيها هاشتاج: {pct(sum(r['hashtags'] > 0 for r in rows), n)} · "
          f"أكتر من 15 هاشتاج (يوتيوب بيتجاهلهم كلهم): {sum(r['hashtags'] > 15 for r in rows)}", ""]

    # tags + captions
    L += ["## 7) التاجز والترجمة",
          f"- فيها تاجز: {pct(sum(r['tags_count'] > 0 for r in rows), n)} · وسيط العدد: {med([r['tags_count'] for r in rows])}",
          TAGS_NOTE,
          f"- عليها ترجمة مرفوعة (مش التلقائية): {pct(sum(r['captions'] == 'true' for r in rows), n)}",
          f"- لغة الصوت المتحددة: {dict(Counter(r['language'] or 'مش متحددة' for r in rows).most_common(3))}", ""]

    # comments
    if comments:
        qs = [c for c in comments if QUESTION_RE.search(c["text"].strip())]
        qs.sort(key=lambda c: -int(c["likes"] or 0))
        L += [f"## 8) أسئلة الجمهور من التعليقات ({len(qs)} سؤال من {len(comments)} تعليق)",
              "> دي **أفكار** مواضيع، مش كلمات بحث. أي كلمة منها لازم تتأكد بأداة بحث (المهارة: المرحلة 1) قبل ما تدخل عنوان.",
              *[f"- ({c['likes']} 👍) {c['text'][:160]} — على «{c['video_title'][:40]}»" for c in qs[:25]], ""]

    L += ["## 9) حاجات مش باينة من البيانات العامة (محتاجة صلاحية صاحب القناة)",
          "- نسبة الضغط على الفيديو (CTR) ومرات الظهور · مدة المشاهدة ونسبتها · مصادر الزيارات · **كلمات البحث الحقيقية اللي جابت مشاهدات**.",
          "- دي بتتسحب بـ `scripts/analytics_pull.py` بعد ما صاحب القناة يوافق (OAuth).", "",
          "## 10) للإيجنت قبل ما يكتب التقرير للعميل",
          "- الأرقام فوق 📡 حقيقية بتاريخ النهارده. الأحكام والنصايح 💡/📐 لازم تتكتب كده.",
          "- متطلعش كلمات مفتاحية من هنا. ده تشخيص؛ الكلمات بتيجي من المرحلة 1 بأدوات البحث.",
          "- بص على الفيديوهات الشاذة الأول (فيها إيه مختلف: موضوع؟ عنوان؟ مدة؟) قبل أي حكم على القناة."]
    return "\n".join(L)


def main():
    utf8_console()
    ap = argparse.ArgumentParser(description="تشخيص أولي لقناة يوتيوب من البيانات العامة")
    ap.add_argument("--channel", required=True, help="رابط القناة أو @handle أو UC… أو رابط فيديو منها")
    ap.add_argument("--client", help="اسم العميل (المخرجات تتحفظ في clients/<الاسم>/01-تشخيص/)")
    ap.add_argument("--out", help="فولدر مخرجات بديل (لو مفيش --client)")
    ap.add_argument("--max", type=int, default=500, help="أقصى عدد فيديوهات (الافتراضي 500)")
    ap.add_argument("--comments", type=int, default=0, help="اسحب تعليقات أعلى N فيديو (1 وحدة لكل فيديو)")
    a = ap.parse_args()

    key, src = find_api_key(a.client)
    if not key:
        die(API_KEY_HELP)
    api = Api(key)
    cid = resolve_channel(api, a.channel)
    print(f"🔎 القناة {cid} — بسحب الفيديوهات…")
    ch, videos = fetch(api, cid, a.max)
    rows = to_rows(videos)
    comments = fetch_comments(api, rows, a.comments) if a.comments else []

    stamp = today()
    slug = re.sub(r"[^\w\u0600-\u06FF-]+", "-", ch["snippet"].get("title", cid)).strip("-")[:40] or cid
    if a.client:
        out = client_sub(a.client, "audit") / f"{stamp}-{slug}"
    else:
        out = Path(a.out) if a.out else SKILL_DIR / "output" / f"audit-{stamp}-{slug}"
    out.mkdir(parents=True, exist_ok=True)

    if rows:
        with (out / "videos.csv").open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
    if comments:
        with (out / "comments.csv").open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(comments[0].keys()))
            w.writeheader()
            w.writerows(comments)
    save_json(out / "raw.json", {"date": stamp, "ref": a.channel, "channel": ch, "videos": videos, "units": api.units})
    md = report(ch, rows, comments, api.units, a.channel)
    (out / "report.md").write_text(md, encoding="utf-8")
    print(f"✅ {len(rows)} فيديو · {len(comments)} تعليق · {api.units} وحدة · المفتاح من: {src}")
    print(f"📁 {out}")
    log_client(a.client, f"channel_audit: {len(rows)} فيديو، {len(comments)} تعليق، {api.units} وحدة ← `{out.name}/report.md`")


if __name__ == "__main__":
    main()

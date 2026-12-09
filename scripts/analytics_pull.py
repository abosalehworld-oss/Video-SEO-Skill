# -*- coding: utf-8 -*-
"""analytics_pull.py — أرقام YouTube Analytics الحقيقية لقناة عميل وافق يدّي صلاحية (OAuth، قراية بس).

  python scripts/analytics_pull.py --client "المحامية" --auth          # مرة واحدة: صاحب القناة يدوس Allow
  python scripts/analytics_pull.py --client "المحامية" --days 28       # التقرير
  python scripts/analytics_pull.py --client "المحامية" --video VIDEO_ID # فيديو واحد (بعد 48–72 ساعة من النشر)

الملفات:
  clients/<اسم>/secrets/client_secret.json  ← بيانات دخول «Desktop app» من مشروع جوجل كلاود بتاع شغل العملاء
  clients/<اسم>/secrets/yt_token.json       ← بيتعمل لوحده بعد --auth (متتبعتش لحد، ومتترفعش)
المخرجات: clients/<اسم>/02-أرقام/analytics-<تاريخ>.md و .json و search_terms.csv

بيسحب: مشاهدات كل فيديو، ودقايق المشاهدة، ومتوسط مدة ونسبة المشاهدة، والمشتركين، ونسبة الضغط على الفيديو
(videoThumbnailImpressions و ClickRate — لو الحساب مرجّعهاش التقرير بيقول كده)، ومصادر الزيارات، وكلمات البحث
الحقيقية من بحث يوتيوب، والدول. ويحكم عليهم بعتبات المرحلة 5 في المهارة (⚙️ FALLBACK).
مأخوذ من scripts/analytics.py في مهارة المصنع (نفس الاستعلامات ونفس مستقبِل الدخول).
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import client_dir, client_sub, die, fmt_seconds, log_client, save_json, today, utf8_console

SCOPES = ["https://www.googleapis.com/auth/yt-analytics.readonly",
          "https://www.googleapis.com/auth/youtube.readonly"]
PORT = 8766  # different from the factory skill's 8765, so both can run

SETUP_HELP = """ملف بيانات الدخول مش موجود: {cs}
اعمله مرة واحدة (في مشروع جوجل كلاود المخصص لشغل العملاء، مش مشروع المصنع):
  1) APIs & Services ← Library: فعّل «YouTube Analytics API» و «YouTube Data API v3».
  2) Google Auth Platform ← Branding: اسم التطبيق = اسم شغلك (ده اللي العميل هيشوفه وهو بيوافق).
  3) Audience: لو التطبيق في وضع Testing ضيف جيميل العميل (اللي ماسك القناة) في Test users.
  4) Clients ← Create client ← Desktop app ← نزّل الـ JSON ساعتها (مش هيتعرض تاني) وحطه في المسار فوق.
ملحوظة ⚠️: في وضع Testing جوجل ممكن تخلّي الموافقة تنتهي بعد 7 أيام → تتعاد --auth. اتأكد من الحالة الحالية في
صفحة «Unverified apps / Testing» على Google قبل ما تقول للعميل."""


# ---------------------------------------------------------------- auth
def secrets_dir(client: str) -> Path:
    d = client_dir(client) / "secrets"
    d.mkdir(exist_ok=True)
    return d


def creds(client: str, interactive: bool = False):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    tok = secrets_dir(client) / "yt_token.json"
    c = Credentials.from_authorized_user_file(str(tok), SCOPES) if tok.exists() else None
    if c and c.valid and not interactive:
        return c
    if c and c.expired and c.refresh_token and not interactive:
        try:
            c.refresh(Request())
            tok.write_text(c.to_json(), encoding="utf-8")
            return c
        except Exception as e:  # revoked / expired testing-mode grant
            die(f"الموافقة انتهت أو اتلغت ({str(e)[:80]}) — صاحب القناة يعيد: --auth")
    if not interactive:
        die("القناة مش مربوطة — شغّل: python scripts/analytics_pull.py --client \"%s\" --auth" % client)
    cs = secrets_dir(client) / "client_secret.json"
    if not cs.exists():
        die(SETUP_HELP.format(cs=cs))
    # Own loopback receiver (factory skill lesson 2026-12-01): google's run_local_server serves ONE request and
    # hangs on Chrome's empty pre-connect sockets. A threading server ignores idle sockets.
    import http.server
    import os
    import threading
    import time
    import webbrowser
    from google_auth_oauthlib.flow import InstalledAppFlow
    os.environ["OAUTHLIB_INSECURE_TRANSPORT"] = "1"  # loopback http redirect is the official desktop flow
    redirect = f"http://localhost:{PORT}/"
    flow = InstalledAppFlow.from_client_secrets_file(str(cs), SCOPES, redirect_uri=redirect)
    url, _ = flow.authorization_url(access_type="offline", prompt="consent")
    got = {}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if "code=" in self.path or "error=" in self.path:
                got["path"] = self.path
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write("<h2 style='font-family:sans-serif'>✅ تم — اقفل الصفحة دي.</h2>".encode())

        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), H)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    print("صاحب القناة يسجّل دخول بالحساب اللي ماسك القناة ويدوس Allow.\nلو المتصفح مافتحش افتح الرابط:\n" + url)
    webbrowser.open(url)
    t0 = time.time()
    while "path" not in got and time.time() - t0 < 1800:
        time.sleep(0.5)
    srv.shutdown()
    if "path" not in got or "error=" in got["path"]:
        die(f"الربط ماكملش: {got.get('path', 'انتهى الوقت')[:120]}")
    flow.fetch_token(authorization_response=f"http://localhost:{PORT}" + got["path"])
    c = flow.credentials
    tok.write_text(c.to_json(), encoding="utf-8")
    return c


def services(client: str, interactive: bool = False):
    from googleapiclient.discovery import build
    c = creds(client, interactive)
    return (build("youtubeAnalytics", "v2", credentials=c, cache_discovery=False),
            build("youtube", "v3", credentials=c, cache_discovery=False))


# ---------------------------------------------------------------- queries (same shape as the factory's analytics.py)
def q(svc, start, end, metrics, dims=None, filters=None, sort=None, maxr=None, ids="channel==MINE") -> dict:
    kw = dict(ids=ids, startDate=start, endDate=end, metrics=metrics)
    for k, v in (("dimensions", dims), ("filters", filters), ("sort", sort), ("maxResults", maxr)):
        if v:
            kw[k] = v
    try:
        r = svc.reports().query(**kw).execute()
    except Exception as e:
        return {"error": str(e)[:300], "rows": []}
    cols = [h["name"] for h in r.get("columnHeaders", [])]
    return {"rows": [dict(zip(cols, row)) for row in r.get("rows", [])]}


def ctr_pct(v) -> float:
    v = float(v or 0)
    return round(v * 100 if v <= 1 else v, 2)  # API returns a ratio or a percent depending on version


# Phase 5 thresholds (skill file, ⚙️ FALLBACK — verify via Rule 0)
def judge_ctr(p):
    return "🔴 ضعيف" if p < 2 else "🟡 متوسط" if p < 4 else "🟢 جيد"


def judge_avp(p):
    return "🔴 ضعيف" if p < 30 else "🟡 متوسط" if p < 50 else "🟢 جيد"


def judge_search(p):
    return "🔴 ضعيف" if p < 10 else "🟡 متوسط" if p < 30 else "🟢 جيد"


def pull(ya, yd, days: int) -> dict:
    end = dt.date.today()
    st = (end - dt.timedelta(days=days)).isoformat()
    e = end.isoformat()
    m = "views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,subscribersGained,likes,comments,shares"
    data = {
        "date": today(), "days": days, "start": st, "end": e,
        "channel": q(ya, st, e, m),
        "videos": q(ya, st, e, m, dims="video", sort="-views", maxr=50),
        "ctr": q(ya, st, e, "videoThumbnailImpressions,videoThumbnailImpressionsClickRate", dims="video",
                 sort="-videoThumbnailImpressions", maxr=50),
        "traffic": q(ya, st, e, "views,estimatedMinutesWatched", dims="insightTrafficSourceType", sort="-views"),
        "search_terms": q(ya, st, e, "views,estimatedMinutesWatched", dims="insightTrafficSourceDetail",
                          filters="insightTrafficSourceType==YT_SEARCH", sort="-views", maxr=25),
        "countries": q(ya, st, e, "views,estimatedMinutesWatched", dims="country", sort="-views", maxr=10),
        "devices": q(ya, st, e, "views", dims="deviceType", sort="-views"),
    }
    ids = [r["video"] for r in data["videos"]["rows"]] + [r["video"] for r in data["ctr"]["rows"]]
    titles = {}
    for i in range(0, len(ids), 50):
        chunk = list(dict.fromkeys(ids))[i:i + 50]
        if chunk:
            try:
                for it in yd.videos().list(part="snippet,contentDetails", id=",".join(chunk)).execute().get("items", []):
                    titles[it["id"]] = it["snippet"]["title"]
            except Exception:  # noqa
                pass
    try:
        ch = yd.channels().list(part="snippet,statistics", mine=True).execute()["items"][0]
        data["channel_info"] = {"id": ch["id"], "title": ch["snippet"]["title"], **ch.get("statistics", {})}
    except Exception as ex:  # noqa
        data["channel_info"] = {"error": str(ex)[:120]}
    data["titles"] = titles
    return data


def render(d: dict) -> str:
    t = d.get("titles", {})
    ci = d.get("channel_info", {})
    c = (d["channel"]["rows"] or [{}])[0]
    L = [f"# أرقام القناة «{ci.get('title', '?')}» — آخر {d['days']} يوم ({d['start']} ← {d['end']})", "",
         "> المصدر: 📡 YouTube Analytics API (أرقام صاحب القناة، بصلاحيته). العتبات من المرحلة 5 في المهارة ⚙️ FALLBACK.", "",
         "## 1) الإجمالي",
         f"- مشاهدات: {c.get('views', 0)} · دقايق مشاهدة: {c.get('estimatedMinutesWatched', 0)} · "
         f"متوسط مدة المشاهدة: {fmt_seconds(c.get('averageViewDuration', 0))} · "
         f"متوسط نسبة المشاهدة: {round(c.get('averageViewPercentage', 0), 1)}% ({judge_avp(c.get('averageViewPercentage', 0))})",
         f"- مشتركين جدد: {c.get('subscribersGained', 0)} · إعجاب: {c.get('likes', 0)} · تعليقات: {c.get('comments', 0)} · مشاركة: {c.get('shares', 0)}", ""]

    tr = d["traffic"]["rows"]
    total = sum(r["views"] for r in tr) or 1
    srch = next((r["views"] for r in tr if r["insightTrafficSourceType"] == "YT_SEARCH"), 0)
    L += ["## 2) مصادر الزيارات", f"- نسبة بحث يوتيوب: {round(100 * srch / total, 1)}% ({judge_search(100 * srch / total)})",
          "| المصدر | مشاهدات | % | دقايق |", "|---|---|---|---|",
          *[f"| {r['insightTrafficSourceType']} | {r['views']} | {round(100 * r['views'] / total, 1)} | {r['estimatedMinutesWatched']} |" for r in tr],
          *( [f"> ⚠️ {d['traffic']['error'][:150]}"] if d["traffic"].get("error") else []), ""]

    stt = d["search_terms"]["rows"]
    L += ["## 3) كلمات البحث الحقيقية اللي جابت مشاهدات (بحث يوتيوب) — ✅ بيانات العميل",
          "> دي أقوى مصدر للكلمات: مصدرها في ملف الكلمات يتكتب «analytics_pull — بحث يوتيوب — <التاريخ>».",
          *([f"- {r['insightTrafficSourceDetail']}: {r['views']} مشاهدة · {r['estimatedMinutesWatched']} دقيقة" for r in stt]
            or [f"- مفيش لسه ({(d['search_terms'].get('error') or 'القناة مجابتش مشاهدات من البحث في الفترة دي')[:120]})"]), ""]

    ctr = d["ctr"]["rows"]
    L += ["## 4) نسبة الضغط على الفيديو (CTR) — 🔴 أقل من 2% · 🟡 2–4% · 🟢 4%+"]
    if ctr:
        L += ["| الفيديو | مرات الظهور | الضغط % | الحكم |", "|---|---|---|---|",
              *[f"| {t.get(r['video'], r['video'])[:60]} | {r['videoThumbnailImpressions']} | "
                f"{ctr_pct(r['videoThumbnailImpressionsClickRate'])} | {judge_ctr(ctr_pct(r['videoThumbnailImpressionsClickRate']))} |" for r in ctr]]
    else:
        L.append(f"- الـ API مرجّعش الضغط ({(d['ctr'].get('error') or 'مفيش داتا')[:120]}) — خده من Studio ← Analytics ← Reach.")
    L.append("")

    vids = d["videos"]["rows"]
    L += ["## 5) كل فيديو (مرتب بالمشاهدات)", "| الفيديو | مشاهدات | متوسط المدة | نسبة المشاهدة % | الحكم | مشتركين |", "|---|---|---|---|---|---|",
          *[f"| {t.get(r['video'], r['video'])[:60]} | {r['views']} | {fmt_seconds(r['averageViewDuration'])} | "
            f"{round(r['averageViewPercentage'], 1)} | {judge_avp(r['averageViewPercentage'])} | {r['subscribersGained']} |" for r in vids], ""]
    L += ["## 6) الدول والأجهزة",
          *[f"- {r['country']}: {r['views']} مشاهدة" for r in d["countries"]["rows"]],
          *[f"- {r['deviceType']}: {r['views']} مشاهدة" for r in d["devices"]["rows"]], "",
          "## 7) للإيجنت",
          "- طبّق شجرة القرار في المرحلة 5 (الضغط ← التغليف، نسبة المشاهدة ← المحتوى، البحث ← السيو) على كل فيديو ضعيف.",
          "- كلمات القسم 3 تدخل `03-الكلمات/keywords.csv` بمصدرها، وبكده video_package_gate يقبلها."]
    errs = [f"{k}: {v['error'][:100]}" for k, v in d.items() if isinstance(v, dict) and v.get("error") and k != "channel_info"]
    if errs:
        L += ["", "> ملاحظات API: " + " | ".join(errs)]
    return "\n".join(L)


def video_report(ya, video: str) -> dict:
    return q(ya, "2005-01-01", today(),
             "views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,subscribersGained,likes,comments,shares",
             filters=f"video=={video}")


def main():
    utf8_console()
    ap = argparse.ArgumentParser(description="أرقام YouTube Analytics لقناة عميل (بصلاحيته)")
    ap.add_argument("--client", required=True)
    ap.add_argument("--auth", action="store_true", help="ربط القناة (صاحبها يدوس Allow)")
    ap.add_argument("--days", type=int, default=28)
    ap.add_argument("--video", help="ID فيديو واحد")
    a = ap.parse_args()
    if a.auth:
        creds(a.client, interactive=True)
        print(f"✅ اتربط — الرمز في {secrets_dir(a.client) / 'yt_token.json'}")
        log_client(a.client, "analytics_pull: صلاحية الأرقام اتربطت (--auth)")
        return
    ya, yd = services(a.client)
    out = client_sub(a.client, "analytics")
    if a.video:
        r = video_report(ya, a.video)
        save_json(out / f"video-{a.video}-{today()}.json", r)
        print(r)
        return
    d = pull(ya, yd, a.days)
    save_json(out / f"analytics-{today()}.json", d)
    rows = d["search_terms"]["rows"]
    if rows:
        with (out / f"search_terms-{today()}.csv").open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["keyword", "views", "minutes", "source", "date"])
            for r in rows:
                w.writerow([r["insightTrafficSourceDetail"], r["views"], r["estimatedMinutesWatched"],
                            "analytics_pull — بحث يوتيوب", today()])
    (out / f"analytics-{today()}.md").write_text(render(d), encoding="utf-8")
    print(f"✅ {out / ('analytics-' + today() + '.md')}")
    log_client(a.client, f"analytics_pull: آخر {a.days} يوم ← `analytics-{today()}.md` ({len(rows)} كلمة بحث)")


if __name__ == "__main__":
    main()

# -*- coding: utf-8 -*-
"""video_package_gate.py — فحص ملف الفيديو قبل ما يتسلّم للعميل: PASS أو FAIL (كود الخروج 0 أو 1).

  python scripts/video_package_gate.py --package "clients/المحامية/04-ملفات-الفيديوهات/V001.md" --client "المحامية"
  python scripts/video_package_gate.py --package V001.md --bank keywords.csv      # من غير فولدر عميل

ملف الفيديو بصيغة templates/client/video-package.md (عناوين ##: الكلمة الأساسية، العنوان، الوصف، النقط الأساسية،
التاجز، تقرير الكلمات). بنك الكلمات = كل ملفات CSV في clients/<اسم>/03-الكلمات/ + search_terms من 02-أرقام/
(عمود keyword وعمود source).

بيطلّع FAIL لو:
  1) أي كلمة (في تقرير الكلمات، أو الكلمة الأساسية، أو التاجز، أو الهاشتاج) ملهاش مصدر متسجل في بنك الكلمات.
  2) الكلمة الأساسية مش في أول 40 حرف من العنوان، أو مش في أول 150 حرف من الوصف.
  3) الوصف مفيهوش فصول سليمة (00:00، و 3 على الأقل تصاعدي، وكل فصل 10 ثواني) — إلا لو المنصة شورت.
  4) العنوان مش متسق مع النقط الأساسية: الرقم اللي في العنوان ≠ عدد النقط، أو كلمات العنوان مش موجودة في النقط والفصول.
  5) القناة YMYL (قانون، صحة، فلوس) والوصف مفيهوش تنويه.
والتاجز تحذير بس: يوتيوب بيقول إن دورها ضعيف جداً في الوصول للفيديو.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import CLIENT_DIRS, chapters_problems, client_dir, log_client, norm, parse_chapters, today, utf8_console

SECTIONS = {"main": ("الكلمة الأساسية", "الكلمة الرئيسية", "main keyword"), "title": ("العنوان", "title"),
            "description": ("الوصف", "description"), "points": ("النقط الأساسية", "النقاط الأساسية", "key points"),
            "tags": ("التاجز", "الوسوم", "tags"), "report": ("تقرير الكلمات", "keyword usage report")}
PLACEHOLDER = re.compile(r"^\[.*\]$|^(-|—|؟|\?|tbd|n/a)?$", re.I)
STOP = set(norm(w) for w in """في من على عن الى إلى مع او أو و ثم لو اللي التي الذي هل ازاي إزاي كيف ليه لماذا ايه إيه ما هو هي
انت إنت انتي لازم تعرف كل ده دي دا بعد قبل بين عند مش لا لم لن يا يعني بس كده جدا جداً the a an of to in for and or
with how what why your you is are on at by from vs""".split())
NUM_WORDS = {"اتنين": 2, "اثنين": 2, "تلات": 3, "ثلاث": 3, "تلاته": 3, "ثلاثه": 3, "اربع": 4, "اربعه": 4, "خمس": 5, "خمسه": 5,
             "ست": 6, "سته": 6, "سبع": 7, "سبعه": 7, "تمان": 8, "ثمان": 8, "تمانيه": 8, "ثمانيه": 8, "تسع": 9, "تسعه": 9,
             "عشر": 10, "عشره": 10}
PREFIXES = ("وبال", "وال", "بال", "كال", "فال", "لل", "ال", "و", "ب", "ل", "ف")


# ---------------------------------------------------------------- parsing
def parse_package(text: str) -> dict:
    meta, sec, cur = {}, {}, None
    for line in text.splitlines():
        h = re.match(r"^##\s+(.+?)\s*$", line)
        if h:
            name = norm(h.group(1))
            cur = next((k for k, al in SECTIONS.items() if any(norm(a) in name for a in al)), "_other")
            sec.setdefault(cur, [])
            continue
        if cur is None:
            m = re.match(r"^\s*[-*]\s*([^:：]+)[:：]\s*(.*)$", line)
            if m:
                meta[norm(m.group(1))] = m.group(2).strip()
            continue
        sec[cur].append(line)
    out = {k: "\n".join(v).strip() for k, v in sec.items()}
    out["meta"] = meta
    return out


def report_rows(md: str) -> list[dict]:
    rows = []
    for line in md.splitlines():
        if not line.strip().startswith("|") or re.match(r"^\|\s*-", line.strip()):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 4 or norm(cells[1]) in ("الكلمه", "الكلمه المستخدمه", "keyword"):
            continue
        rows.append({"keyword": cells[1], "placement": cells[2], "source": cells[3]})
    return rows


def list_items(md: str) -> list[str]:
    return [re.sub(r"^\s*(?:[-*•]|\d+[.)-])\s*", "", l).strip() for l in md.splitlines()
            if re.match(r"^\s*(?:[-*•]|\d+[.)-])\s+\S", l)]


def split_tags(md: str) -> list[str]:
    return [t.strip() for t in re.split(r"[,،\n|]", md) if t.strip() and not PLACEHOLDER.match(t.strip())]


def kkey(s: str) -> str:
    """Bank/report key: a hashtag and its words are the same keyword (#قانون_الأسرة = قانون الأسرة)."""
    return norm(s.strip().lstrip("#").replace("_", " "))


def load_bank(paths: list[Path]) -> dict[str, str]:
    bank = {}
    for p in paths:
        with p.open(encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                kw = (r.get("keyword") or r.get("الكلمة") or "").strip()
                src = (r.get("source") or r.get("المصدر") or "").strip()
                if kw:
                    bank[kkey(kw)] = src
    return bank


def bank_files(client: str | None, bank: str | None) -> list[Path]:
    if bank:
        return [Path(bank)]
    if not client:
        return []
    d = client_dir(client)
    files = sorted((d / CLIENT_DIRS["keywords"]).glob("*.csv"))
    files += sorted((d / CLIENT_DIRS["analytics"]).glob("search_terms-*.csv"))
    return files


# ---------------------------------------------------------------- matching
def stem(tok: str) -> str:
    for p in PREFIXES:
        if tok.startswith(p) and len(tok) - len(p) >= 3:
            return tok[len(p):]
    return tok


def tokens(s: str) -> list[str]:
    return [stem(t) for t in norm(s).replace("#", " ").split() if len(t) >= 3 and t not in STOP and not t.isdigit()
            and t not in NUM_WORDS]


def covered(tok: str, pool: set[str]) -> bool:
    return any(tok == p or (len(tok) >= 4 and (p.startswith(tok) or tok.startswith(p)) and len(p) >= 4) for p in pool)


def title_number(title: str) -> int | None:
    n = norm(title)
    m = re.search(r"(?<!\d)(\d{1,2})(?!\d)", n)
    if m and 2 <= int(m.group(1)) <= 20:
        return int(m.group(1))
    for w in n.split():
        w = stem(w)
        if w in NUM_WORDS:
            return NUM_WORDS[w]
    return None


# ---------------------------------------------------------------- gate
def gate(pkg: dict, bank: dict[str, str] | None) -> list[tuple[str, str, str]]:
    """Returns [(status, check, detail)] with status in FAIL/WARN/OK."""
    res = []
    add = lambda s, c, d: res.append((s, c, d))  # noqa
    main = (pkg.get("main") or "").strip().splitlines()[0].strip() if pkg.get("main") else ""
    title = (pkg.get("title") or "").strip().splitlines()[0].strip() if pkg.get("title") else ""
    desc = pkg.get("description") or ""
    points = list_items(pkg.get("points") or "")
    tags = split_tags(pkg.get("tags") or "")
    rows = report_rows(pkg.get("report") or "")
    meta = pkg.get("meta", {})
    platform = norm(meta.get(norm("المنصة"), ""))
    is_short = any(w in platform for w in ("short", "شورت", "tiktok", "reels", "ريلز"))
    ymyl = norm(meta.get("ymyl", "")) in ("نعم", "yes", "اه", "ايوه", "true")

    for k, label in (("main", "الكلمة الأساسية"), ("title", "العنوان"), ("description", "الوصف"), ("points", "النقط الأساسية"),
                     ("report", "تقرير الكلمات")):
        if not (pkg.get(k) or "").strip() or PLACEHOLDER.match((pkg.get(k) or "").strip()):
            add("FAIL", "الأقسام", f"قسم «{label}» فاضي أو مش موجود")

    # 1) every keyword has a recorded source
    if bank is None:
        add("FAIL", "1. مصدر كل كلمة", "مفيش بنك كلمات (03-الكلمات/*.csv) — مفيش طريقة نثبت إن الكلمات مش مخترعة")
    else:
        bad_src = [r["keyword"] for r in rows if PLACEHOLDER.match(r["source"]) or not r["source"].strip()]
        if bad_src:
            add("FAIL", "1. مصدر كل كلمة", "عمود المصدر فاضي لـ: " + "، ".join(bad_src))
        used = {r["keyword"] for r in rows} | ({main} if main else set()) | set(tags)
        used |= set(re.findall(r"#[\w؀-ۿ]+", desc))
        missing = sorted(k for k in used if kkey(k) not in bank)
        if missing:
            add("FAIL", "1. مصدر كل كلمة", "مش موجودة في بنك الكلمات (يعني ملهاش مصدر متسجل): " + "، ".join(missing))
        in_report = {kkey(r["keyword"]) for r in rows}
        not_reported = [k for k in ([main] if main else []) + tags if kkey(k) not in in_report]
        if not_reported:
            add("FAIL", "1. مصدر كل كلمة", "مستخدمة ومش مكتوبة في تقرير الكلمات: " + "، ".join(not_reported))
        if not bad_src and not missing and not not_reported:
            add("OK", "1. مصدر كل كلمة", f"{len(used)} كلمة، كلها في البنك وليها مصدر")

    # 2) main keyword placement
    if main and title:
        if norm(main) in norm(title[:40]):
            add("OK", "2. الكلمة في أول 40 حرف", f"«{title[:40]}»")
        else:
            where = norm(title).find(norm(main))
            add("FAIL", "2. الكلمة في أول 40 حرف",
                f"«{main}» " + ("مش في العنوان خالص" if where < 0 else f"جت بعد الحرف 40") + f" — أول 40: «{title[:40]}»")
        if len(title) > 70 or len(title) < 30:
            add("WARN", "2. طول العنوان", f"{len(title)} حرف (📐 العتبة العامة 40–70)")
        if norm(main) not in norm(desc[:150]):
            add("FAIL", "2. الكلمة في أول 150 حرف من الوصف", "المهارة البند 6: أول 150 حرف لازم فيهم الكلمة الأساسية")

    # 3) chapters
    chs = parse_chapters(desc)
    if is_short:
        add("OK", "3. الفصول", "شورت — الفصول مش مطلوبة")
    else:
        probs = chapters_problems(chs)
        if probs:
            add("FAIL", "3. الفصول", "؛ ".join(probs) + " (📡 YouTube Help answer/9884579)")
        else:
            add("OK", "3. الفصول", f"{len(chs)} فصل سليم")

    # 4) title consistent with key points
    if points and title:
        n = title_number(title)
        if n is not None and n != len(points):
            add("FAIL", "4. العنوان قصاد النقط", f"العنوان بيوعد بـ {n} والنقط الأساسية {len(points)}")
        pool = set()
        for t in points + [c[1] for c in chs]:
            pool |= set(tokens(t))
        title_toks = [t for t in tokens(title) if not covered(t, set(tokens(main)))] if main else tokens(title)
        miss = [t for t in title_toks if not covered(t, pool)]
        main_toks = tokens(main)
        main_miss = [t for t in main_toks if not covered(t, pool)]
        if main_toks and len(main_miss) > len(main_toks) / 2:
            add("FAIL", "4. العنوان قصاد النقط", f"الكلمة الأساسية «{main}» مش متغطية في النقط ولا الفصول")
        if title_toks and len(miss) > len(title_toks) / 2:
            add("FAIL", "4. العنوان قصاد النقط", "العنوان بيوعد بحاجات مش في النقط ولا الفصول: " + "، ".join(miss))
        elif miss:
            add("WARN", "4. العنوان قصاد النقط", "كلمات في العنوان مش ظاهرة في النقط (راجعها بعينك): " + "، ".join(miss))
        if not any(s == "FAIL" and c.startswith("4.") for s, c, _ in res):
            add("OK", "4. العنوان قصاد النقط", f"{len(points)} نقطة" + (f"، والرقم {n} مطابق" if n else ""))

    # 5) YMYL
    if ymyl:
        if re.search(r"تنويه|إخلاء|اخلاء|لا يغني|لا تغني|ميغنيش|استشار|disclaimer|not (legal|medical|financial) advice", desc, re.I):
            add("OK", "5. تنويه YMYL", "موجود")
        else:
            add("FAIL", "5. تنويه YMYL", "القناة YMYL والوصف مفيهوش تنويه (زي: «المعلومات دي عامة ولا تغني عن استشارة محامي»)")

    # tags: warning only
    tag_chars = sum(len(t) for t in tags) + max(len(tags) - 1, 0) * 2
    if tag_chars > 500:
        add("WARN", "التاجز", f"{tag_chars} حرف — يوتيوب بيقبل لحد 500")
    hashtags = re.findall(r"#[\w؀-ۿ]+", desc)
    if len(hashtags) > 15:
        add("FAIL", "الهاشتاج", f"{len(hashtags)} هاشتاج — أكتر من 15 يوتيوب بيتجاهلهم كلهم")
    add("OK", "التاجز (للعلم)", f"{len(tags)} تاج — 📡 يوتيوب: «tags play a minimal role in your video's discovery»؛ متتعبش فيها")
    return res


def render(path: Path, res) -> str:
    verdict = "FAIL" if any(s == "FAIL" for s, _, _ in res) else "PASS"
    icon = {"FAIL": "❌", "WARN": "⚠️", "OK": "✅"}
    L = [f"# بوابة ملف الفيديو: {'❌ FAIL' if verdict == 'FAIL' else '✅ PASS'} — {path.name} — {today()}", "",
         "| الحالة | الفحص | التفاصيل |", "|---|---|---|",
         *[f"| {icon[s]} | {c} | {d.replace('|', '/')} |" for s, c, d in res]]
    if verdict == "FAIL":
        L += ["", "> ممنوع التسليم قبل ما كل ❌ تتصلح وتعيد الفحص."]
    return "\n".join(L)


def main():
    utf8_console()
    ap = argparse.ArgumentParser(description="فحص ملف الفيديو قبل التسليم")
    ap.add_argument("--package", required=True)
    ap.add_argument("--client")
    ap.add_argument("--bank", help="ملف CSV للكلمات (keyword,source) بدل فولدر العميل")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    path = Path(a.package)
    if not path.is_file() and a.client:
        path = client_dir(a.client) / CLIENT_DIRS["videos"] / a.package
    if not path.is_file():
        print(f"❌ الملف مش موجود: {a.package}")
        sys.exit(2)
    files = bank_files(a.client, a.bank)
    bank = load_bank(files) if files else None
    res = gate(parse_package(path.read_text(encoding="utf-8")), bank)
    md = render(path, res)
    path.with_suffix(".gate.md").write_text(md, encoding="utf-8")
    if a.json:
        print(json.dumps([{"status": s, "check": c, "detail": d} for s, c, d in res], ensure_ascii=False, indent=2))
    else:
        print(md)
    fails = sum(s == "FAIL" for s, _, _ in res)
    log_client(a.client, f"video_package_gate: {path.name} ← " + (f"❌ FAIL ({fails})" if fails else "✅ PASS"))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()

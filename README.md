# 🎬 مهاره سيو الفيديو — Video SEO Skill

> مهارة AI شاملة لتحسين محركات البحث لمحتوى الفيديو عبر جميع المنصات

## 📋 ما هي هذه المهارة؟

مهارة AI متكاملة (Skill File) مصممة لتعمل مع نماذج الذكاء الاصطناعي (Gemini, ChatGPT, Claude) لتحسين SEO لمحتوى الفيديو عبر جميع المنصات الرئيسية.

## 🎯 المنصات المدعومة

| المنصة | الدعم |
|---|---|
| YouTube Long-form | ✅ كامل |
| YouTube Shorts | ✅ كامل |
| TikTok | ✅ كامل |
| Instagram Reels | ✅ كامل |
| Facebook Reels | ✅ كامل |
| LinkedIn Video | ✅ كامل |
| X/Twitter Video | ✅ إطار عام |
| Snapchat Spotlight | ✅ إطار عام |

## 🔥 المميزات الرئيسية

- **Rule 0 — بروتوكول البحث الحي:** يبحث الـ AI تلقائياً عن أحدث تحديثات الخوارزميات للسنة الحالية قبل تقديم أي نصيحة
- **6 Phases كاملة:** من البحث → التحسين → النشر → التحليل
- **6 بوابات صارمة (Checkpoints):** تمنع التخطي أو الاختصار
- **مكافحة الهلوسة:** نظام إثبات لكل كلمة مفتاحية مع جدول Keyword Usage Report
- **GEO/AEO Layer:** تحسين ظهور الفيديو في محركات AI (ChatGPT, Gemini, Perplexity, AI Overviews)
- **YMYL E-E-A-T:** طبقة ثقة وخبرة لمحتوى الصحة والمال والقانون
- **Anti-Laziness Protocol:** يمنع الـ AI من الاختصار
- **Required Strings Check:** فحص ميكانيكي للتأكد من اكتمال كل deliverable
- **Uncertainty Labels:** 5 مستويات وضوح لكل معلومة (📡/⚙️/📐/💡/⚠️)
- **Quick Reference Card:** بطاقة مرجع سريعة بالمقاسات والمعايير والصيغ

## 📂 هيكل الملفات

```
مهاره سيو الفيديو Video SEO Skill/
├── مهاره_سيو_الفيديو_SKILL_VIDEO_SEO.md   # ملف المهارة (كل مرحلة بتشاور على سكريبتها — قسم 🧰)
├── 00-ذاكرة-المهارة-اقرأني-أولاً.md       # ذاكرة تطوير المهارة نفسها (قسم 🔴)
├── scripts/                               # doctor, new_client, channel_audit, analytics_pull, video_package_gate
├── templates/client/                      # ذاكرة العميل + قالب ملف الفيديو + بنك كلمات فاضي
├── tests/                                 # python tests/test_video_package_gate.py
├── clients/                               # عميل لكل فولدر (محلي — مش بيترفع)
└── secrets/                               # youtube_api_key.txt (محلي — مش بيترفع)
```

## 🧰 تشغيل سريع

```powershell
python scripts/doctor.py --online
python scripts/new_client.py --name "اسم العميل" --channel "https://www.youtube.com/@..." --ymyl نعم
python scripts/channel_audit.py --channel "https://www.youtube.com/@..." --client "اسم العميل" --comments 10
python scripts/video_package_gate.py --client "اسم العميل" --package V001.md
```

المفتاح: اعمل API key من Google Cloud (YouTube Data API v3) واحفظه في `secrets/youtube_api_key.txt`. التفاصيل بيطبعها `doctor.py` لو ناقص.

## ⚡ مثال طلب

```
اقرأ ملف المهاره مهاره_سيو_الفيديو_SKILL_VIDEO_SEO.md
ثم ساعدني أحسن سيو فيديو يوتيوب عن [موضوعك]
```

## 📊 المقارنة مع النسخة السابقة

| العنصر | v1.0 (القديمة) | v2.0 (الحالية) |
|---|---|---|
| الحجم | 68 KB / 948 سطر | 92 KB / 1400 سطر |
| Rule 0 (بحث حي) | ❌ | ✅ |
| تواريخ ديناميكية | ❌ (2026 ثابتة) | ✅ [CURRENT_YEAR] |
| منصات مدعومة | 4 | 6+ |
| Anti-Laziness | ❌ | ✅ |
| Required Strings | ❌ | ✅ |
| Uncertainty Labels | ❌ | ✅ 5 مستويات |
| Quick Reference | ❌ | ✅ |
| Phase 3 (Repurposing) | 24 سطر | 100+ سطر |
| Phase 4 (Channel) | 28 سطر | 120+ سطر |

## 📝 الإصدار

- **Version:** 2.0.0
- **Last Updated:** October 2026
- **Dynamic Year:** Uses `[CURRENT_YEAR]` — never hardcoded

---

> 🔧 Built with ❤️ by Abu Saleh

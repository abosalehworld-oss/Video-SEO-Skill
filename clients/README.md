# فولدر العملاء

كل عميل ليه فولدر هنا بيتعمل بـ:

    python scripts/new_client.py --name "اسم العميل" --channel "https://www.youtube.com/@..." --ymyl نعم

ومحتوى الفولدرات **مش بيترفع على git** (`.gitignore`): بيانات العملاء وأسرارهم بتفضل على الجهاز بس.
خد نسخة احتياطية من فولدر `clients` بإيدك.

    clients/<الاسم>/
      00-ذاكرة.md               ← اقراه الأول في أي جلسة (التذكيرات والقرارات)
      01-تشخيص/                 ← channel_audit.py
      02-أرقام/                 ← analytics_pull.py
      03-الكلمات/keywords.csv   ← بنك الكلمات (كل كلمة بمصدرها) — video_package_gate بيقرا منه
      04-ملفات-الفيديوهات/      ← ملف لكل فيديو + نتيجة البوابة (.gate.md)
      secrets/                  ← client_secret.json و yt_token.json (لو العميل وافق)

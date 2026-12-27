# فهرس شاهد للأعمال الفنية والبيانات الوصفية

فهرس آلي يتحدث باستمرار لكتالوج **شاهد** (`shahid.mbc.net/ar`): المسلسلات والبرامج والأفلام، مع البيانات الوصفية الثنائية اللغة وروابط الأعمال الفنية الرسمية.

المشروع مستوحى من أسلوب المستودعات التي تبني بيانات مفتوحة عبر GitHub Actions وتعرضها على GitHub Pages، ويجمع بين:

- اكتشاف الكتالوج الكامل من خرائط الموقع العامة لشاهد
- جلب التفاصيل من واجهة `api3.shahid.net/proxy/v2.1/` مع `country=SA` وباللغتين العربية والإنجليزية
- تطبيع روابط البوستر والشعار الشفاف والخلفية دون تنزيل ملفات الصور
- مطابقة اختيارية مع TMDB عند توفر `TMDB_API_KEY`

اللوحة تعمل مباشرة حتى قبل إضافة مفتاح TMDB. بعد إضافة المفتاح تتفعل المطابقة وحقول نقص الملصق أو النبذة العربية على TMDB.

اللوحة: [https://hfip.github.io/Shahid-artwork-index/](https://hfip.github.io/Shahid-artwork-index/)

## المخرجات

| الملف | المحتوى |
| --- | --- |
| `data/catalog.json` | فهرس خفيف للبحث والتصفية في اللوحة |
| `data/recent.json` | العناوين والمواسم والحلقات المضافة حديثاً |
| `data/stats.json` | الأعداد حسب النوع والحلقات وأعمال شاهد الأصلية وتغطية الصور وآخر تحديث |
| `data/state.json` | طابور الزحف المضغوط وبصمة المحتوى حتى لا تُحفظ إلا التغييرات الفعلية |
| `data/shahid.sqlite.gz` | قاعدة علائقية مضغوطة بعد `VACUUM`: `titles`, `seasons`, `episodes`, `artwork`, `genres`, `people`, `tmdb_matches`. فك الضغط: `gunzip -k data/shahid.sqlite.gz` |
| `data/titles/<id>.json` | السجل الكامل للعنوان مع المواسم والحلقات |
| `docs/` | لوحة عربية RTL جاهزة لـ GitHub Pages |
| `llms.txt` | وصف المخطط وطريقة الاستخدام للتطبيقات والنماذج |

اللوحة تقرأ من `docs/data/` الفهرس الخفيف والإحصاءات والتحديثات وملفات العناوين، مع نسخة `shahid.sqlite.gz` بدل تكرار قاعدة SQLite غير المضغوطة.

## مخطط SQLite

فك الضغط أولاً: `gunzip -k data/shahid.sqlite.gz`

```sql
SELECT title_ar, title_en, year, type, shahid_url
FROM titles
WHERE type = 'SERIES' AND available = 1
ORDER BY year DESC;
```

```sql
SELECT t.title_ar, a.kind, a.url
FROM titles t
JOIN artwork a ON a.title_id = t.id
WHERE t.id = 955713;
```

```sql
SELECT season_number, episode_number, title_ar, url
FROM episodes
WHERE title_id = 955713
ORDER BY season_number, episode_number;
```

الجداول: `titles` و`seasons` و`episodes` و`artwork` و`genres` و`people` و`tmdb_matches`.

روابط الصور تُحفظ بعد حذف قوالب `{height}` و`{width}` و`{croppingPoint}`. الشعار الشفاف يُحفظ أيضاً كـ `logo_png` مع `?type=png`.

## التشغيل محلياً

يتطلب Python 3.12 أو أحدث.

```bash
python -m pip install -e ".[dev]"
python -m shahid_index --mode smoke
python -m shahid_index --mode backfill --max-titles 40 --with-episodes
python -m shahid_index --mode backfill --max-titles 0 --workers 6 --with-episodes
python -m http.server 8080 --directory docs
```

ثم افتح `http://localhost:8080`.

الأوضاع:

- `smoke`: يتحقق من `sitemap.xml` ومن طلب `product/id?country=SA`
- `backfill`: يكمل الفهرسة على دفعات محدودة حتى لا تنتهي مهلة GitHub Actions. `--max-titles 0` يكمل الكتالوج كله
- `daily`: بعد اكتمال الاكتشاف يرصد العناوين والمواسم والحلقات الجديدة فقط، ويعيد جلب العناوين المتأثرة، ويعلّم المحذوف بغير متاح دون مسح التاريخ
- `export`: يعيد توليد ملفات JSON وSQLite و`llms.txt` من السجلات الحالية

خيارات إضافية: `--max-titles` و`--with-episodes` و`--no-episodes` و`--tmdb` و`--workers`.

بدون مفتاح TMDB يعمل الفهرس بالكامل من بيانات شاهد:

```bash
python -m shahid_index --mode backfill --max-titles 40
```

مع المفتاح:

```bash
export TMDB_API_KEY=your_key_here
python -m shahid_index --mode backfill --max-titles 40 --tmdb
```

## إضافة `TMDB_API_KEY` إلى GitHub Secrets

لا تضع المفتاح داخل الملفات أو داخل المحادثة العامة. أضفه كسر في المستودع:

1. افتح المستودع على GitHub: `hfip/Shahid-artwork-index`
2. ادخل إلى **Settings → Secrets and variables → Actions**
3. اضغط **New repository secret**
4. الاسم: `TMDB_API_KEY`
5. القيمة: مفتاح TMDB v3 من [إعدادات API في TMDB](https://www.themoviedb.org/settings/api)
6. احفظ السر

بعد ذلك شغّل يدوياً workflow باسم **Update Shahid Artwork Index** من تبويب Actions، أو انتظر التشغيل اليومي.

## تفعيل GitHub Pages

1. من المستودع افتح **Settings → Pages**
2. Source: **Deploy from a branch**
3. Branch: `main` والمجلد `/docs`
4. احفظ وانتظر حتى يظهر رابط اللوحة

اللوحة ثابتة ولا تحتاج خطوة بناء عند الزيارة.

## GitHub Actions

- `update-index.yml`: تشغيل يومي عند `00:30` بتوقيت السعودية (12:30 صباحاً بتوقيت الرياض / `21:30 UTC` / `30 21 * * *`)، أي بعد 30 دقيقة من نزول حلقات شاهد المعتاد عند منتصف الليل بتوقيت المملكة، وتشغيل يدوي مع `mode` و`max_titles`. يبدأ بفحص سريع لخريطة الموقع وطلب `product/id?country=SA` حتى يظهر أي حجب جغرافي بوضوح. بعد `discovery_complete: true` يكفي الوضع اليومي لجلب المحتوى الجديد فقط. يمرر `secrets.TMDB_API_KEY` إن وُجد، ويدفع `data/` و`docs/data/` و`llms.txt` فقط عند تغيّر فعلي في المحتوى.
- `ci.yml`: يشغّل `pytest` عند الدفع وطلبات الدمج.

## الاختبارات

```bash
pytest -q
```

تغطي الاختبارات تحليل خرائط الموقع، وتطبيع روابط الصور، ومصالحة المعرّفات المحذوفة من الدفعات، وتوليد SQLite وJSON و`llms.txt`، وفروقات الحالة التراكمية.

## الاستخدام في تطبيقات الوسائط

راجع [`llms.txt`](llms.txt) لوصف المخطط وطريقة البحث عبر JSON أو SQLite. طابِق المكتبة برقم شاهد أولاً، ثم بـ `tmdb_id` إن وُجد، ثم بالعنوان المطبّع والسنة. استخدم `poster` و`logo_png` و`backdrop` كما هي لأنها روابط مباشرة عالية الدقة.

## تنويه

البيانات الوصفية والصور ملك لأصحابها على شاهد وTMDB. المشروع لا يستضيف ملفات فيديو ولا ينسخ ملفات الصور. هذا المنتج يستخدم واجهة TMDB عند توفر المفتاح، لكنه غير معتمد أو موثّق من TMDB.

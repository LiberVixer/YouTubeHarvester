# YouTube Harvester 1.2.2

> Release candidate 1.2.2: release files are still drafts. The Android 8–9 Downloads permission fix passed emulator checks (36 tests on API 26; 38 on API 35); corrected APKs await signing again. Published stable version: [1.2.1](https://github.com/LiberVixer/YouTubeHarvester/releases/tag/v1.2.1).

<p align="center">
  <img src="assets/yt-harvester.png" alt="شعار YouTube Harvester" width="128">
</p>

<p align="center">
  <a href="README.md">🇺🇸 🇬🇧 English</a> ·
  <a href="README.ru.md">🇷🇺 Русский</a> ·
  <a href="README.uk.md">🇺🇦 Українська</a> ·
  <a href="README.be.md">🇧🇾 Беларуская</a> ·
  <a href="README.fr.md">🇫🇷 Français</a> ·
  <a href="README.es.md">🇪🇸 Español</a> ·
  <a href="README.hi.md">🇮🇳 हिन्दी</a> ·
  <a href="README.zh.md">🇨🇳 中文</a> ·
  <a href="README.ja.md">🇯🇵 日本語</a> ·
  <a href="README.ar.md">🇸🇦 العربية</a>
</p>

<p dir="rtl">
برنامج متعدد اللغات لـ **Linux وWindows وAndroid**: متابعة قنوات YouTube وRutube، تنزيل فيديوهات منفردة من YouTube/Rutube/VK، قائمة انتظار وأرشيف وجدولة، وإرسال اختياري للملفات أو الإشعارات إلى Telegram.
</p>

## الإصدار 1.2.2

2026-12-03. الإصدار **1.2.2**. تستخدم المعاينة **FoxicMP 0.2.3**: Qt على Linux وClassic على Windows. تشمل المصادر التشغيل أثناء التنزيل وأولوية البيانات الوصفية وإعادة الفتح وإضافة قائمة للطابور والإحصاءات الحية وانتظار عودة الشبكة. تبقى الإعدادات ولقطات الشاشة محفوظة.

Android: `versionCode 120200`; internal `-debug` builds are not public release APKs.
TalkBack and device-specific accessibility behavior have not been retested for 1.2.2.
Linux Qt bundle: `YouTubeHarvester_1.2.2_linux_amd64.deb` (Mint 22 / Ubuntu 24.04 x64).
Generic Linux: `YouTubeHarvester_1.2.2_linux_all.deb` (external player/tools).
Windows x64: setup EXE, MSI and portable ZIP. Android: four ABI APKs.

[1.2.2 status and components](docs/releases/1.2.2.md) · [Release 1.2.2](https://github.com/LiberVixer/YouTubeHarvester/releases/tag/v1.2.2).

## ميزات نسخة الحاسوب

- نظرة مباشرة على تقدم القنوات ونوع الوسائط ومرحلة التنزيل والسرعة والوقت
  المتبقي والحجم والأحداث وإجماليات الجلسة واليوم.
- بطاقات قنوات بصورها الأصلية المحفوظة في الذاكرة المؤقتة ومفاتيح منفصلة
  للفيديوهات وShorts والبث المباشر.
- فحص اختياري للمحتوى المدفوع بثلاث حالات: غير معروف، تم العثور على members-only،
  أو لم يُعثر عليه أثناء الفحص.
- حقل URL في صفحة النظرة العامة للتنزيل الفوري أو الإضافة إلى قائمة الانتظار.
- قائمة فيديوهات تعرض العنوان والقناة والصورة المصغرة، وتتحقق من التكرار
  والأرشيف، وتدعم إعادة المحاولة والمعالجة الثانية بعد فحص جميع القنوات.
- نافذة تنزيل سريع تقرأ رابط الحافظة وتعرض البيانات وتختار الدقة وعدة مسارات
  صوت وترجمة، مع تنزيل فوري وإضافة إلى القائمة وخيار Telegram محفوظ.
- اختصار عام قابل للتعديل، والقيمة الافتراضية `Ctrl+Shift+Alt+Y`.
- مراقبة اختيارية للحافظة وفتح التنزيل السريع عند ظهور رابط مدعوم من YouTube
  أو Rutube أو VK.
- مجدول للتشغيل التلقائي في ساعات محددة.
- أرشيف مفصل يضم النوع والقناة والعنوان والتاريخ ورابط المصدر ونسخ الجودة
  والمسارات والملف المحلي والمجلد وحذف السجل.
- سجلات بمرشحات الكل والمهم والأخطاء.
- تحديث موثوق للتطبيق من إصدارات GitHub الرسمية للنسخ المثبتة والمحمولة وحزم Linux.
- فحص `yt-dlp` وتحديثه بأمان من الواجهة، مع تشخيص النظام وX11/Wayland وعلبة النظام والاختصار والأدوات
  والمسارات والذاكرة المؤقتة وإذن الكتابة ومساحة القرص.
- سمات داكنة وفاتحة ومطابقة للنظام.
- بدء التشغيل في علبة النظام فقط، أو شريط المهام فقط، أو كليهما.
- إيقاف آمن وتنظيف محمي للملفات المؤقتة وأسماء آمنة لـWindows ومعالجة UTF-8
  الصحيحة في سجلات وأرشيف Windows.
- الإنجليزية افتراضيًا، مع الروسية والأوكرانية والبيلاروسية والفرنسية
  والإسبانية والهندية والصينية واليابانية والعربية.

## المصادر وتسلسل العمل

- **قنوات YouTube:** فيديوهات وShorts وبث مباشر، مفاتيح وحدود مستقلة؛ روابط handle/channel/user/custom.
- **قنوات Rutube:** `/channel/ID/` و`/u/name/`، ومنها صفحات الفيديوهات/Shorts. تحويل الأسماء إلى ID لمنع التكرار؛ تخزين الاسم والصورة مؤقتًا.
- **برامج Rutube:** `/metainfo/tv/ID/`، عنوان وملصق خاصان، فيديوهات فقط؛ أحدث N عناصر من الجديد إلى القديم.
- **الفيديوهات المنفردة:** YouTube وRutube وVK/VK Video عبر الحقل اليدوي أو القائمة أو التنزيل السريع. لا متابعة لقنوات VK ولا قوائم Rutube عشوائية.

فحص البث والمحتوى المدفوع معطل في Rutube. اكتشاف المدفوع في YouTube يبلغ عن الإتاحة، ولا يتجاوز القيود أو يضمن تنزيل فيديو محجوب. قائمة القناة تتيح تعليم أحدث العناصر كمعالجة دون تنزيل.

الدورة الكاملة: القائمة اليدوية، ثم الأقسام المفعلة وتنزيلها بالتتابع، ثم القائمة مجددًا. تُتخطى العناصر المؤرشفة والمكررة. فحص تبويب القنوات يتحقق من الأقسام؛ الدورة تبدأ من النظرة العامة أو المجدول. الأرشيف يحفظ اختلافات الجودة والمسارات.

إيقاف تنزيل الحاسوب لا يمنع بدء التنزيل التالي. تنظيف مؤقت محمي وإعادة المحاولة محفوظان؛ لا تحذف المؤقتات أثناء التنزيل. عند فشل المصدر/VPN/الوكيل افحص الاتصال والسجلات أولًا. تظل قيود المنطقة والحساب والبروتوكول مطبقة.

## Android

تطبيق أصلي Kotlin/Jetpack Compose لـ **Android 8.0+ (API 26)**؛ ABI: `arm64-v8a` و`armeabi-v7a` و`x86_64` و`x86`.

- النظرة العامة والقنوات والانتظار والأرشيف والإعدادات وفتح مجلد التنزيل؛ عشر لغات، سمات داكنة/فاتحة/نظام، وعربية RTL.
- فئات المصادر نفسها، بما فيها قنوات وبرامج Rutube؛ حدود وتعليم حديث وجدولة وبيانات وصور.
- تنزيل URL المدخل فورًا؛ زر السريع يقرأ الحافظة فقط عند النقر الصريح. المشاركة تفتح الخيارات، والاختصار يفتح النظرة العامة؛ مراقبة الحافظة اختيارية والتطبيق في المقدمة فقط.
- دقة وعدة مسارات صوت وترجمة، مهام محفوظة، إيقاف مؤقت/استئناف/إلغاء/إعادة، إشعارات وforeground-service. الاستئناف يحتفظ بالمهمة والملفات الجزئية؛ استمرار البايتات يتوقف على المصدر.
- تعافي WorkManager وتقارير وإجماليات يومية واستعادة بعد الإقلاع، MediaStore/SAF، ملفات الأرشيف وسجلات وتشخيص. افتح التطبيق بعد إيقاف Android القسري؛ قيود بطارية الشركة قد تؤثر في الخلفية.
- Telegram ببيانات اعتماد محمية بـ Android Keystore. `.ythbackup` مشفر بكلمة مرور ينقل السجلات والإعدادات، **لا الفيديوهات أو المؤقتات**. الاستيراد يتطلب قاعدة فارغة؛ الملفات المنقولة تحتاج إعادة ربط مجلدات مع تحقق.
- تحديث APK يتحقق من SHA-256 والحزمة وversionCode أعلى والشهادة المثبتة قبل مثبت Android. `yt-dlp` يحدث **مع التطبيق** وليس باستبدال منفصل للمحرك.

**VK على Android:** تنزيل الفيديوهات المنفردة VK/VK Video مدعوم؛ تحقق تنزيل VK عام فعليًا على LDPlayer بتاريخ 2026-09-14. لا متابعة لقنوات VK. الفيديوهات الخاصة أو المقيدة قد تكون غير متاحة.

[دليل Android](android/README.md) · [تعليمات نقل البيانات](android/DATA-TRANSFER.ru.md).

## حالة إصدار Android

Four 1.2.2 APKs use the existing release signing identity. The [1.2.2 source delta](android/legal/SOURCE-REVIEW-1.2.2.md) binds their exact hashes: unchanged native/JVM inputs retain the prior substantive source review; updated yt-dlp preferred sources are included and checked. Fresh physical-device/LDPlayer acceptance is not claimed.

**لا تزل تطبيق الاختبار لتغيير الشهادة.** جُرب النقل المشفر في حزمة QA معزولة، وليس بديلًا عن قبول المرشح العام النهائي.

[جاهزية الإصدار](android/RELEASE-READINESS.ru.md).

## لقطات الشاشة

| النظرة العامة | القنوات |
| --- | --- |
| ![النظرة العامة](docs/screenshots/ar/overview.png) | ![القنوات](docs/screenshots/ar/channels.png) |

| قائمة الانتظار والمجدول | الإعدادات والسجلات |
| --- | --- |
| ![قائمة الانتظار](docs/screenshots/ar/queue.png) | ![الإعدادات](docs/screenshots/ar/settings.png) |

### Android

Android 1.2.1، السمة الداكنة. بيانات توضيحية.

| النظرة العامة | القنوات |
| --- | --- |
| <img src="docs/screenshots/android/ar/overview.png" alt="النظرة العامة Android" width="260"> | <img src="docs/screenshots/android/ar/channels.png" alt="القنوات Android" width="260"> |

| قائمة الانتظار | الأرشيف |
| --- | --- |
| <img src="docs/screenshots/android/ar/queue.png" alt="قائمة الانتظار Android" width="260"> | <img src="docs/screenshots/android/ar/archive.png" alt="الأرشيف Android" width="260"> |

**الإعدادات**

<img src="docs/screenshots/android/ar/settings.png" alt="الإعدادات Android" width="260">

[فهرس اللقطات ومصدرها](docs/screenshots/README.md).

## التنزيلات

جميع الصيغ في [1.2.2](https://github.com/LiberVixer/YouTubeHarvester/releases/tag/v1.2.2). المصادر الكاملة لـ runtime في [إصدار Android](https://github.com/LiberVixer/YouTubeHarvester/releases/tag/android-v1.2.2).

| المنصة | الملفات |
| --- | --- |
| Linux | `YouTubeHarvester_1.2.2_linux_amd64.deb`, `YouTubeHarvester_1.2.2_linux_all.deb`, `YouTubeHarvester_1.2.2_source.tar.gz`, `SHA256SUMS-linux.txt` |
| Windows x64 | `YouTubeHarvester_1.2.2_windows_setup.exe`, `YouTubeHarvester_1.2.2_windows_x64.msi`, `YouTubeHarvester_1.2.2_windows_portable.zip`, `SHA256SUMS-windows.txt` |

APK العامة: `YouTubeHarvester-1.2.2-<ABI>-release.apk` لـ `arm64-v8a` و`armeabi-v7a` و`x86` و`x86_64`. تتوفر المصادر والإشعارات الأصلية وBUILD-INFO وSOURCE-REVIEW وSHA256SUMS. APK الاختبار المحلية لا تحل محل ملفات الإصدار.

## التثبيت على Linux

```bash
sudo apt install ./YouTubeHarvester_1.2.2_linux_all.deb
yt-harvester
```

مسارات المستخدم:

- البيانات: `~/.local/share/yt-harvester`
- الإعدادات: `~/.config/yt-harvester`
- الذاكرة المؤقتة: `~/.cache/yt-harvester`
- Telegram: `~/.config/yt-harvester/.env`
- الملفات المؤقتة: `~/temp/YTH`
- التنزيلات: `~/Downloads/YouTubeHarvester`

`.deb` يستخدم حزم التوزيعة Python/Qt/yt-dlp/FFmpeg/curl دون تحديث صامت. الإصدارات قد تختلف عن بيئة التطوير وWindows. Deno مقترح وغير مضمن؛ دعم YouTube الكامل يحتاج runtime JavaScript متوافقًا.

## التثبيت على Windows

استخدم x64 Setup EXE/MSI أو فك portable ZIP وشغل `YouTubeHarvester.exe`. Python وyt-dlp وFFmpeg/FFprobe وDeno مضمنة. البيانات/الكاش: `%LOCALAPPDATA%\YouTubeHarvester`؛ الإعدادات: `%APPDATA%\YouTubeHarvester`؛ المؤقتات: `%TEMP%\YTH`. بدء التشغيل يستخدم مفتاح المستخدم `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`.

## تثبيت Android وتحديثه

للاختبار المصرح اختر ABI الصحيح وحدث بالشهادة نفسها دون إزالة التطبيق أو مسح البيانات. اسمح فقط بمصدر تثبيت موثوق، والإشعارات عند الحاجة، واختر المجلد. الافتراضي `Download/YTH` أو مجلد SAF. APK بتوقيع مختلف لا يستطيع استبدال نسخة الاختبار الحالية.

## التشغيل من المصدر

Linux يستخدم `.venv` إن وجد؛ `YTD_PYTHON` يختار مفسرًا آخر. البيئات المقفلة مختبرة بـ Python 3.12. FFmpeg/FFprobe وruntime JavaScript خارجيان؛ السكربت أدناه يجلب Deno/FFmpeg بعد التحقق من البصمات.

اجلب الأدوات فقط إن كانت غائبة: السكربت يرفض استبدال المجلدات الموجودة. احتفظ بـ `.env` الحالي وأدخل Telegram في التطبيق أو ملفك. لا تنشر الملف.

Linux:

```bash
sudo apt install python3 python3-venv python3-pyqt5 python3-pynput python3-dbus ffmpeg curl
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-linux-lock.txt
.venv/bin/python scripts/fetch_desktop_tools.py --platform linux --output tools/linux
cp -n .env.example .env
./start_tray.sh
```

مصادر Windows تحتاج FFmpeg/FFprobe وDeno أيضًا؛ البناء يستخدم الأدوات المحلية المثبتة الإصدار أو ينزلها ويتحقق منها.

Windows:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements-windows-lock.txt
.\.venv\Scripts\python scripts/fetch_desktop_tools.py --platform windows --output tools/windows
.\start_tray_windows.bat
```

[التشغيل من المصدر Windows (offline)](docs/windows-offline-build.md).

## خيارات التشغيل

```bash
yt-harvester
yt-harvester --quick-download
yt-harvester --show-main
yt-harvester --start-tray
yt-harvester --start-window
yt-harvester --start-both
```

يفتح `--quick-download` نافذة التنزيل السريع ويمرر الطلب إلى النسخة العاملة.
يعرض `--show-main` النافذة الرئيسية لتلك النسخة. تحدد الخيارات الأخرى علبة
النظام أو شريط المهام أو كليهما. الخيارات الداخلية:
`--run-yt-dlp ...` و`--run-script <script.py> ...`.

## التنزيل السريع وX11 وWayland

يستخدم Windows اختصارًا عامًا أصليًا، ويستخدم Linux/X11 مكتبة `pynput`.
يمنع Wayland عادة تسجيل المفاتيح العامة مباشرة، لذلك يستطيع البرنامج إنشاء
اختصار نظام Cinnamon/GNOME لتشغيل `yt-harvester --quick-download`. تُقرأ حافظة
Wayland عبر `wl-paste` عند تثبيت `wl-clipboard`.

## Telegram

يمكن تعطيل Telegram بالكامل. لاستخدامه، املأ الواجهة أو ملف `.env`:

```bash
BOT_TOKEN=your-telegram-bot-token
CHANNEL_ID=your-telegram-channel-id
PROXY_URL=127.0.0.1:9050
```

الوكيل اختياري. لا يؤدي فشل Telegram إلى حذف فيديو حُفظ محليًا بنجاح.

## المكونات المثبتة الإصدار

هذه إصدارات المشروع المراجعة، لا ضمان لكل نسخة مثبتة ولا ادعاء بأحدث upstream. تبعيات الحاسوب: `requirements-linux-lock.txt` و`requirements-windows-lock.txt`. Android: `android/runtime.properties` و`android/gradle/verification-metadata.xml`.

| المكون | تطوير الحاسوب / Windows | Android |
| --- | --- | --- |
| yt-dlp | 2026.11.23 | 2026.11.23 |
| FFmpeg / FFprobe | 9.1 | 7.1.1 |
| Deno / QuickJS | Deno 2.9.8 | QuickJS 2026-06-04 |
| PyQt5 / Compose BOM | PyQt5 5.15.11 | Compose 2026.09.00 |
| Qt runtime | Linux 5.15.19 / Windows 5.15.2 | - |
| Room / WorkManager | - | 2.8.5 / 2.12.0 |
| Coil | - | 3.6.3 |
| PyInstaller / AGP / Gradle | PyInstaller 6.22.3 | AGP 9.4.1 / Gradle 9.8.0 |
| Kotlin Compose compiler / KSP | - | 2.4.20 / 2.3.12 |

Android retains the reviewed controlled Python 3.12.11, OpenSSL 3.5.2, FFmpeg 7.1.1, QuickJS 2026-06-04 and WebP/SharpYUV 1.6.0 runtime. Matching preferred sources and original notices are retained; see the [1.2.2 source delta](android/legal/SOURCE-REVIEW-1.2.2.md). Static 64-bit alignment checks do not replace testing on a 16 KB device.

[سجل تحديث المكونات](docs/component-update-20261003.md) · [إعادة بناء المكونات الأصلية](android/native/README.md).

## بناء الإصدار

وسوم الحاسوب `v*`؛ Android `android-v<versionName>` ومسار مستقل. التوقيع العام يحتاج الشهادة الدائمة المعتمدة ومصادر runtime المطابقة المراجعة. لا تنشر المفاتيح أو كلمات المرور أو الرموز أو APK غير الموقعة/الخاصة.

Linux:

```bash
packaging/build_release.sh 1.2.2 1.2.2
```

Windows:

```powershell
powershell -ExecutionPolicy Bypass -File .\packaging\windows\build_release.ps1 `
  -Version 1.2.2 -MsiVersion 1.2.2
```

Android (JDK 17, Android SDK, Gradle Wrapper):

```bash
cd android
./gradlew testDebugUnitTest assembleDebug
python3 -m unittest discover -s scripts -p 'test_*.py' -v
```

[قواعد نشر Android وتوقيعه](android/RELEASING.md)

## التحقق والحدود

1.2.2 checks: **266 desktop Python tests** (Linux: 12 skips; Windows: 32), **154 Android Python tests** (one skip), **151 JVM tests**, lint and four corrected unsigned APKs awaiting renewed signing. Emulator checks: 36 tests on API 26 and 38 on API 35, no failures. The previous signed R1 candidates remain preserved. Linux Qt: growing H.264/AAC playback, buffering/resume, reopen, final subtitles/chapters/cover. Windows Classic: CLI and visibility-fix tests passed; the clean GUI retest was deferred by the user. Windows Qt was not launched.

تحققت أدوات الحاسوب وتنزيل/remux محلي حقيقي H.264/AAC. أربعة APK اجتازت بيان/شهادة/ZIP ومحاذاة 64 بت المطبقة. لا تثبت هذه الجولات تشغيل ARM أو الخلفية على كل جهاز أو تثبيت/إزالة مثبتات Windows الجديدة. تحديث الوثائق لا يعيد بناء النسخ المثبتة أو ينشرها.

[خطة اختبارات Android](android/TEST-PLAN.ru.md).

## التراخيص والاستخدام المسؤول

**وحدة Android مرخصة GPL-3.0-only** بموافقة المالك: [LICENSE](android/LICENSE) و[NOTICE](android/NOTICE) و[القرار](android/legal/README.md). لا تتغير تراخيص الحاسوب أو الأطراف الثالثة. حزمة مصادر runtime المطابقة الكاملة مطلوبة للنشر العام.

لا ارتباط مع YouTube أو Google أو Rutube أو VK أو Telegram أو yt-dlp. نزّل فقط المحتوى الذي يحق لك الحصول عليه واحترم شروط المصادر والقوانين. احتفظ بالاعتمادات وكلمات مرور النسخ الخاصة بسرية.

## شكر وتقدير

شكر خاص إلى Dmitry **'Minion' Pororiliy** على مساعدته القيّمة في الاختبار
التجريبي لإصدار Windows.

أُضيف Harvester من **Command & Conquer: Red Alert** إلى شعار البرنامج. 🙂

راجع [سجل التغييرات العربي](CHANGELOG.ar.md) للتاريخ الكامل.

# YouTube Harvester 1.2.2

> Release candidate 1.2.2: release files are still drafts. The Android 8–9 Downloads permission fix passed emulator checks (36 tests on API 26; 38 on API 35); corrected APKs await signing again. Published stable version: [1.2.1](https://github.com/LiberVixer/YouTubeHarvester/releases/tag/v1.2.1).

<p align="center">
  <img src="assets/yt-harvester.png" alt="Логотип YouTube Harvester" width="128">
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

Багатомовна програма для **Linux, Windows і Android**: стеження за каналами YouTube та Rutube, завантаження окремих відео YouTube/Rutube/VK, черга, архів, розклад і необов'язкове надсилання файлів або сповіщень у Telegram.

## Версія 1.2.2

2026-12-03. Випуск **1.2.2**. Попередній перегляд використовує **FoxicMP 0.2.3**: Qt у Linux, Classic у Windows. Додано перегляд під час завантаження, пріоритет метаданих, повторне відкриття, пакетне додавання до черги, живу статистику й очікування мережі. Налаштування та знімки екрана збережено.

Android: `versionCode 120200`; internal `-debug` builds are not public release APKs.
TalkBack and device-specific accessibility behavior have not been retested for 1.2.2.
Linux Qt bundle: `YouTubeHarvester_1.2.2_linux_amd64.deb` (Mint 22 / Ubuntu 24.04 x64).
Generic Linux: `YouTubeHarvester_1.2.2_linux_all.deb` (external player/tools).
Windows x64: setup EXE, MSI and portable ZIP. Android: four ABI APKs.

[1.2.2 status and components](docs/releases/1.2.2.md) · [Release 1.2.2](https://github.com/LiberVixer/YouTubeHarvester/releases/tag/v1.2.2).

## Можливості версії для ПК

- Живий огляд прогресу каналів, типу медіа, етапу завантаження, швидкості,
  залишкового часу, розміру, останніх подій та підсумків сеансу й дня.
- Картки каналів з оригінальними кешованими обкладинками та окремими
  перемикачами для Відео, Shorts і Трансляцій.
- Необов'язкова перевірка платного контенту зі станами: невідомо, знайдено
  members-only або під час перевірки members-only не знайдено.
- Ручне поле URL на вкладці «Огляд» із негайним завантаженням і додаванням до
  черги.
- Черга з попереднім переглядом назви, каналу й обкладинки, перевіркою дублів та
  архіву, повтором невдалих посилань і другою обробкою після всіх каналів.
- Вікно швидкого завантаження з URL із буфера, метаданими, вибором роздільності,
  кількох аудіодоріжок і субтитрів, негайним завантаженням, чергою та збереженим
  прапорцем Telegram.
- Налаштовувана глобальна гаряча клавіша, типово `Ctrl+Shift+Alt+Y`.
- Стеження за буфером обміну та відкриття швидкого завантаження для
  підтримуваного URL YouTube, Rutube або VK.
- Планувальник автоматичних запусків за годинами.
- Докладний архів із типом, каналом, назвою, датою, посиланням на джерело,
  варіантами якості й доріжок, локальним файлом, папкою та видаленням записів.
- Журнали з фільтрами «Усе», «Важливе» та «Помилки».
- Перевірене оновлення самої програми з офіційних релізів GitHub для
  встановленої, портативної та Linux-версії.
- Безпечна перевірка й оновлення `yt-dlp` з інтерфейсу, діагностика ОС, X11/Wayland, трея, гарячої
  клавіші, інструментів, шляхів, кешу, доступу до запису та вільного місця.
- Темна, світла й системна теми.
- Запуск лише в системному треї, лише на панелі завдань або в обох місцях.
- М'яка зупинка, захищене очищення тимчасових файлів, безпечні імена Windows і
  коректний UTF-8 у журналах та архіві.
- Англійська мова типово; також доступні російська, українська, білоруська,
  французька, іспанська, гінді, китайська, японська та арабська.

## Джерела та порядок роботи

- **Канали YouTube:** Відео, Shorts і Трансляції з окремими перемикачами та лімітами; адреси handle, channel, user та custom URL.
- **Канали Rutube:** `/channel/ID/` і `/u/name/`, зокрема посилання на Відео/Shorts. Іменні адреси приводяться до ID проти дублів; назви й обкладинки кешуються.
- **Шоу Rutube:** `/metainfo/tv/ID/`, власна назва й постер, лише Відео; останні N записів від нових до старих.
- **Окремі відео:** YouTube, Rutube та VK/VK Video у ручному полі, черзі й швидкому завантаженні. Канали VK та довільні плейлисти Rutube не підтримуються.

Перевірка трансляцій і платного контенту Rutube вимкнена. Виявлення платного контенту стосується YouTube: повідомляє про доступність, не обходить обмеження та не гарантує завантаження закритого відео. Меню каналу дозволяє позначити останні записи обробленими без завантаження.

Повний цикл: ручна черга, увімкнені розділи каналів із послідовним завантаженням, повторна перевірка черги. Архівні записи й дублікати пропускаються. Перевірка у «Каналах» перевіряє розділи; повний цикл запускається з «Огляду» або за розкладом. Архів зберігає варіанти якості й доріжок.

Зупинка завантаження на ПК більше не блокує новий запуск. Збережено захищене очищення temp і повтори; не видаляйте тимчасові файли під час роботи. При збоях джерела, VPN чи проксі спочатку перевірте з'єднання та логи. Обмеження регіону, облікового запису й протоколу залишаються.

## Android

Нативний Kotlin/Jetpack Compose для **Android 8.0+ (API 26)**. ABI: `arm64-v8a`, `armeabi-v7a`, `x86_64`, `x86`.

- Огляд, Канали, Черга, Архів, Налаштування та відкриття папки завантажень; десять мов, темна/світла/системна теми, арабська RTL.
- Ті самі категорії джерел, зокрема канали й шоу Rutube; ліміти, позначення останніх записів, розклад, метадані та обкладинки.
- Негайне завантаження введеного URL; «Швидко» в Огляді читає підтримуване посилання з буфера лише за явним натисканням. «Поділитися» відкриває параметри. Ярлик відкриває Огляд; необов'язкове стеження за буфером працює лише у відкритій програмі.
- Роздільність, кілька аудіодоріжок і субтитрів, збережені завдання, пауза/продовження/скасування/повтор, сповіщення та foreground-service. Продовження зберігає завдання й часткові файли; докачування байтів залежить від джерела.
- WorkManager відновлює цикл; звіти, денні підсумки, відновлення після перезавантаження, MediaStore/SAF, файли архіву, логи та діагностика. Після примусової зупинки Android відкрийте програму; обмеження батареї виробника можуть впливати на фон.
- Telegram із захистом реквізитів Android Keystore. Захищений паролем `.ythbackup` переносить записи/налаштування, **не відео й temp**. Імпорт потребує порожньої бази; файли треба перевірено переприв'язати до папок.
- Оновлення APK перевіряє SHA-256, пакет, більший versionCode і встановлений сертифікат перед системним інсталятором. Вбудований `yt-dlp` оновлюється **разом із програмою**, не окремою заміною.

**VK в Android:** окремі відео VK/VK Video підтримуються; реальне завантаження публічного VK-відео перевірено на LDPlayer 2026-09-14. Стеження за каналами VK немає. Закриті чи обмежені відео можуть бути недоступні.

[Документація Android](android/README.md) · [Інструкція переносу](android/DATA-TRANSFER.ru.md).

## Статус релізу Android

Four 1.2.2 APKs use the existing release signing identity. The [1.2.2 source delta](android/legal/SOURCE-REVIEW-1.2.2.md) binds their exact hashes: unchanged native/JVM inputs retain the prior substantive source review; updated yt-dlp preferred sources are included and checked. Fresh physical-device/LDPlayer acceptance is not claimed.

**Не видаляйте встановлену тестову версію** для зміни сертифіката. Зашифрований перенос перевірений в окремому QA-пакеті, не у фінальному публічному кандидатові.

[Готовність релізу](android/RELEASE-READINESS.ru.md).

## Знімки екрана

| Огляд | Канали |
| --- | --- |
| ![Огляд](docs/screenshots/uk/overview.png) | ![Канали](docs/screenshots/uk/channels.png) |

| Черга і планувальник | Налаштування й журнали |
| --- | --- |
| ![Черга](docs/screenshots/uk/queue.png) | ![Налаштування](docs/screenshots/uk/settings.png) |

### Android

Android 1.2.1, темна тема. Демонстраційні дані.

| Огляд | Канали |
| --- | --- |
| <img src="docs/screenshots/android/uk/overview.png" alt="Огляд Android" width="260"> | <img src="docs/screenshots/android/uk/channels.png" alt="Канали Android" width="260"> |

| Черга | Архів |
| --- | --- |
| <img src="docs/screenshots/android/uk/queue.png" alt="Черга Android" width="260"> | <img src="docs/screenshots/android/uk/archive.png" alt="Архів Android" width="260"> |

**Налаштування**

<img src="docs/screenshots/android/uk/settings.png" alt="Налаштування Android" width="260">

[Каталог і походження знімків](docs/screenshots/README.md).

## Готові збірки

Усі варіанти доступні в [релізі 1.2.2](https://github.com/LiberVixer/YouTubeHarvester/releases/tag/v1.2.2). Повні джерела runtime містить [реліз Android](https://github.com/LiberVixer/YouTubeHarvester/releases/tag/android-v1.2.2).

| Платформа | Файли |
| --- | --- |
| Linux | `YouTubeHarvester_1.2.2_linux_amd64.deb`, `YouTubeHarvester_1.2.2_linux_all.deb`, `YouTubeHarvester_1.2.2_source.tar.gz`, `SHA256SUMS-linux.txt` |
| Windows x64 | `YouTubeHarvester_1.2.2_windows_setup.exe`, `YouTubeHarvester_1.2.2_windows_x64.msi`, `YouTubeHarvester_1.2.2_windows_portable.zip`, `SHA256SUMS-windows.txt` |

Публічні APK: `YouTubeHarvester-1.2.2-<ABI>-release.apk` для `arm64-v8a`, `armeabi-v7a`, `x86`, `x86_64`. Доступні джерела, оригінальні ліцензії, BUILD-INFO, SOURCE-REVIEW і SHA256SUMS. Локальні тестові APK не замінюють релізні файли.

## Встановлення в Linux

```bash
sudo apt install ./YouTubeHarvester_1.2.2_linux_all.deb
yt-harvester
```

Папки користувача:

- дані: `~/.local/share/yt-harvester`
- налаштування: `~/.config/yt-harvester`
- кеш: `~/.cache/yt-harvester`
- Telegram: `~/.config/yt-harvester/.env`
- тимчасові файли: `~/temp/YTH`
- завантаження: `~/Downloads/YouTubeHarvester`

`.deb` використовує Python/Qt/yt-dlp/FFmpeg/curl дистрибутива й не оновлює їх приховано. Версії можуть відрізнятися від середовищ розробки та Windows. Deno рекомендовано, не вбудовано; для повної підтримки YouTube потрібен сумісний JavaScript runtime.

## Встановлення у Windows

Використовуйте x64 Setup EXE або MSI, або розпакуйте portable ZIP і запустіть `YouTubeHarvester.exe`. Python, yt-dlp, FFmpeg/FFprobe та Deno вбудовані. Дані/кеш: `%LOCALAPPDATA%\YouTubeHarvester`; налаштування: `%APPDATA%\YouTubeHarvester`; temp: `%TEMP%\YTH`. Автозапуск: ключ поточного користувача `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`.

## Встановлення й оновлення Android

Для погодженого тестування виберіть APK під ABI пристрою та оновлюйте з тим самим сертифікатом, без видалення чи очищення даних. Дозволяйте встановлення лише довіреному джерелу; за потреби надайте сповіщення й виберіть папку. Типово `Download/YTH` або папка SAF. APK з іншим підписом не перезапише поточну тестову програму.

## Запуск із вихідного коду

Linux використовує наявне `.venv`; `YTD_PYTHON` вибирає інший інтерпретатор. Закріплені середовища перевірені з Python 3.12. FFmpeg/FFprobe та JavaScript runtime є зовнішніми; скрипт нижче отримує підготовлені Deno/FFmpeg із перевіркою хешів.

Отримуйте інструменти лише за їх відсутності: скрипт відмовляється перезаписувати папки. Зберігайте власну `.env`; налаштуйте Telegram у програмі або своєму файлі. Не публікуйте цей файл.

Linux:

```bash
sudo apt install python3 python3-venv python3-pyqt5 python3-pynput python3-dbus ffmpeg curl
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-linux-lock.txt
.venv/bin/python scripts/fetch_desktop_tools.py --platform linux --output tools/linux
cp -n .env.example .env
./start_tray.sh
```

Джерелам Windows також потрібні FFmpeg/FFprobe й Deno; збирач використовує закріплені локальні інструменти або завантажує та перевіряє їх.

Windows:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements-windows-lock.txt
.\.venv\Scripts\python scripts/fetch_desktop_tools.py --platform windows --output tools/windows
.\start_tray_windows.bat
```

[Запуск із вихідного коду Windows (offline)](docs/windows-offline-build.md).

## Параметри запуску

```bash
yt-harvester
yt-harvester --quick-download
yt-harvester --show-main
yt-harvester --start-tray
yt-harvester --start-window
yt-harvester --start-both
```

`--quick-download` відкриває швидке завантаження й передає запит уже запущеному
екземпляру. `--show-main` показує його головне вікно. Інші параметри вибирають
трей, панель завдань або обидва режими.
Службові параметри збірки: `--run-yt-dlp ...` і
`--run-script <script.py> ...`.

## Швидке завантаження, X11 і Wayland

Windows використовує системну глобальну клавішу, Linux/X11 — `pynput`.
Wayland зазвичай блокує пряме перехоплення клавіш, тому програма може створити
системну комбінацію Cinnamon/GNOME для `yt-harvester --quick-download`.
Стеження за буфером у Wayland працює через `wl-paste` з пакета `wl-clipboard`.

## Telegram

Telegram можна вимкнути. Для надсилання заповніть інтерфейс або `.env`:

```bash
BOT_TOKEN=your-telegram-bot-token
CHANNEL_ID=your-telegram-channel-id
PROXY_URL=127.0.0.1:9050
```

Проксі необов'язковий. Помилка Telegram не видаляє збережене локальне відео.

## Закріплені компоненти

Це перевірені версії проєкту, не гарантія для кожної встановленої копії та не твердження про найновіші upstream-релізи. Залежності ПК: `requirements-linux-lock.txt`, `requirements-windows-lock.txt`. Версії/хеші Android: `android/runtime.properties`, `android/gradle/verification-metadata.xml`.

| Компонент | Розробка ПК / Windows | Android |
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

[Оновлення компонентів](docs/component-update-20261003.md) · [Перебудова native](android/native/README.md).

## Збирання релізу

Теги ПК: `v*`; Android: `android-v<versionName>`, окремий workflow. Публічний підпис Android потребує затвердженого постійного сертифіката та перевірених відповідних джерел runtime. Не включайте ключі, паролі, токени та непідписані/приватні тестові APK у публічні файли.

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

[Правила релізу й підпису Android](android/RELEASING.md)

## Перевірки та обмеження

1.2.2 checks: **266 desktop Python tests** (Linux: 12 skips; Windows: 32), **154 Android Python tests** (one skip), **151 JVM tests**, lint and four corrected unsigned APKs awaiting renewed signing. Emulator checks: 36 tests on API 26 and 38 on API 35, no failures. The previous signed R1 candidates remain preserved. Linux Qt: growing H.264/AAC playback, buffering/resume, reopen, final subtitles/chapters/cover. Windows Classic: CLI and visibility-fix tests passed; the clean GUI retest was deferred by the user. Windows Qt was not launched.

Перевірені інструменти ПК та реальне локальне H.264/AAC завантаження/ремультиплексування. Чотири Android APK пройшли перевірки маніфесту/сертифіката/ZIP і відповідного 64-бітного вирівнювання. ARM, фон на всіх пристроях і встановлення/видалення нових Windows-інсталяторів цими прогонами не підтверджені. Оновлення документації не є перебудовою чи публікацією встановлених копій.

[План тестів Android](android/TEST-PLAN.ru.md).

## Ліцензії та відповідальне використання

**Android-модуль: GPL-3.0-only**, затверджено власником: [LICENSE](android/LICENSE), [NOTICE](android/NOTICE), [рішення](android/legal/README.md). Це не змінює ліцензій ПК чи сторонніх компонентів. Повний відповідний вихідний комплект runtime обов'язковий для публічного Android-релізу.

Програма не пов'язана з YouTube, Google, Rutube, VK, Telegram або yt-dlp. Завантажуйте лише дозволений вам контент, дотримуйтеся умов джерела й законів. Не розкривайте реквізити та паролі копій.

## Подяка

Окрема подяка Дмитру **'Minion' Погорілому** за неоціненну допомогу в
бета-тестуванні Windows-версії.

На логотип програми додано Харвестер із **Command & Conquer: Red Alert**. 🙂

Повна історія є в [українському changelog](CHANGELOG.uk.md).

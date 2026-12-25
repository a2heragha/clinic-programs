# «فهو يشفين» في المتصفح

للهواتف التي لا تقبل تطبيقات أندرويد (هواوي HarmonyOS 5 وما بعده، الآيفون …):
**https://a2heragha.github.io/clinic-programs/web/**

البرنامج نفسه (`zak/app`) بلا تغيير، يعمل داخل الصفحة (Pyodide)، وبيانات العيادة محفوظة في متصفح الهاتف ومتبادلة مع خادم العيادة كأي جهاز آخر.

| الملف | عمله |
|---|---|
| `index.html`, `lib.js`, `sw.js` | الصفحة وعامل الخدمة: التنزيل، القرص (IndexedDB)، الإنترنت، طابور الأسئلة. عند تغيير أحدها يُزاد رقم `LOADER` في `sw.js` |
| `run/worker.js`, `run/webmain.py`, `run/shim.js` | ما يشغّل البرنامج داخل الصفحة؛ تُنشر مع البرنامج في الإصدار نفسه |
| `build.py`, `std.mjs`, `pyodide.json` | بناء الإصدار؛ يُنشر على الفرع `dl-web` بواسطة `.github/workflows/web.yml` |

الاختبار: `python zak/tests/test_web.py` (يحتاج PostgreSQL وPlaywright وnode).

# دليل التشغيل على Windows من الصفر

Sentinel AI - Backend (FastAPI + PostgreSQL) + Agent (MCP + LangGraph) + Frontend (React)

مكتوب لحالة: ويندوز 10 أو 11، وعندك أكتر من نسخة بايثون (3.10 و 3.11 و 3.14) وعايز تشتغل بـ **3.11** بالتحديد.
كل أمر مكتوب بالشكل اللي تكتبه فعلاً. تحت كل خطوة: اللي المفروض تشوفه، وأشهر غلطة في الخطوة دي وحلها.

المسار اللي هنشتغل فيه: `C:\sentinel-ai` (غيّره لو حبيت، بس خلّيه من غير مسافات ولا حروف عربية).

---

## 0) المتطلبات

| البرنامج | النسخة | ليه |
|---|---|---|
| Python | **3.11** | الباك اند والـ Agent |
| PostgreSQL | 16 | قاعدة البيانات |
| Node.js | 20 أو أحدث | الفرونت اند |
| gitleaks | 8.30.1 | أداة كشف الأسرار (اختياري لكن مستحسن) |
| Docker Desktop | أي نسخة حديثة | بس لو هتستخدم مسار Docker في الآخر |

---

## 1) تثبيت Python 3.11 وتثبيته هو الافتراضي للمشروع

ثبّت 3.11 جانب النسخ التانية (مش لازم تشيلها):

```powershell
winget install -e --id Python.Python.3.11
```

أو من الموقع: https://www.python.org/downloads/release/python-3119/ (اختار Windows installer 64-bit، وعلّم على "Add python.exe to PATH").

اتأكد إن الـ launcher شايف النسخ كلها:

```powershell
py -0p
```

المفروض تشوف سطر فيه `-V:3.11` وجمبه مسار `python.exe`. بعدها:

```powershell
py -3.11 --version
```

المفروض: `Python 3.11.x`

> **مهم:** من هنا ورايح، أي أمر بايثون في المشروع ناديه بـ `py -3.11` أو من جوه الـ venv. ما تعتمدش على `python` لوحدها، لأنها ممكن تفتح 3.14.

**أشهر غلطة:** `py` مش موجود. الحل: ثبّت من python.org وعلّم على "py launcher"، أو استخدم المسار الكامل `C:\Users\<اسمك>\AppData\Local\Programs\Python\Python311\python.exe`.

---

## 2) PostgreSQL

```powershell
winget install -e --id PostgreSQL.PostgreSQL.16
```

أو من https://www.postgresql.org/download/windows/ (EDB installer). في التنصيب هيسألك على باسورد للمستخدم `postgres` - احفظه.

اتأكد إن الخدمة شغالة:

```powershell
Get-Service *postgres*
```

المفروض: `Running` جنب `postgresql-x64-16`.

لو `psql` مش معروف في الـ PowerShell، ضيف المسار (غيّر رقم النسخة لو مختلف):

```powershell
$env:Path += ";C:\Program Files\PostgreSQL\16\bin"
```

اعمل مستخدم وقاعدة بيانات للمشروع:

```powershell
psql -U postgres -c "CREATE USER sentinel WITH PASSWORD 'sentinel';"
psql -U postgres -c "CREATE DATABASE sentinel OWNER sentinel;"
```

المفروض: `CREATE ROLE` ثم `CREATE DATABASE`.

اتأكد إن الدخول شغال:

```powershell
psql -U sentinel -h localhost -d sentinel -c "select version();"
```

هيسألك الباسورد: `sentinel`. المفروض يطبع سطر فيه `PostgreSQL 16.x`.

**أشهر غلطة:** `password authentication failed for user "sentinel"` → الباسورد غلط أو المستخدم ما اتعملش. أعد أمر `CREATE USER`.
**تانية:** `connection refused` → الخدمة واقفة. `Start-Service postgresql-x64-16`.

---

## 3) gitleaks (اختياري لكن مستحسن)

نزّل نسخة ويندوز من صفحة الإصدارات:

```powershell
mkdir C:\tools\gitleaks -Force
Invoke-WebRequest -Uri "https://github.com/gitleaks/gitleaks/releases/download/v8.30.1/gitleaks_8.30.1_windows_x64.zip" -OutFile "$env:TEMP\gitleaks.zip"
Expand-Archive "$env:TEMP\gitleaks.zip" -DestinationPath C:\tools\gitleaks -Force
C:\tools\gitleaks\gitleaks.exe version
```

المفروض: `8.30.1`

لو مش عايز تنزّله: المشروع يشتغل عادي، بس أداة الأسرار هتظهر `failed` في نتيجة الفحص. لو نزّلته في مكان تاني، هتحتاج تحدد `GITLEAKS_BIN` في الخطوة الجاية.

---

## 4) فك ضغط المشروع

فك الـ zip في `C:\sentinel-ai`، والمفروض تشوف:

```
C:\sentinel-ai\
  backend\        security-tools\    agent-mcp\
  frontend\       docker-compose.yml README.md
  RUN-GUIDE-WINDOWS.md
```

اتأكد:

```powershell
cd C:\sentinel-ai
dir
```

---

## 5) الباك اند: بيئة بايثون 3.11

```powershell
cd C:\sentinel-ai\backend
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python --version
```

المفروض: `Python 3.11.x` (لو ظهر رقم تاني، الـ venv اتعمل بنسخة غلط: امسح فولدر `.venv` وأعد بـ `py -3.11 -m venv .venv`).

لو PowerShell رفض تشغيل الـ Activate:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

(أو استخدم `cmd` وشغّل `.venv\Scripts\activate.bat`.)

بعد كده نصّب المكتبات:

```powershell
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install -r ..\security-tools\requirements.txt
```

المفروض في الآخر: `Successfully installed ...` وسطر بيقول `semgrep` اتنصّب.

اتأكد:

```powershell
python -c "import fastapi, sqlalchemy, alembic, jwt, bcrypt, reportlab, cryptography, semgrep; print('deps ok')"
```

المفروض: `deps ok`

**أشهر غلطة:** `error: Microsoft Visual C++ 14.0 is required` → ثبّت "Build Tools for Visual Studio" (workload: Desktop development with C++).
**تانية:** `No module named psycopg2` → أعد `python -m pip install psycopg2-binary`.

---

## 6) إعدادات الباك اند (.env)

```powershell
cd C:\sentinel-ai\backend
copy .env.example .env
notepad .env
```

خلّي القيم كده (من غير علامات تنصيص ومن غير مسافات حوالين `=`):

```
DATABASE_URL=postgresql+psycopg2://sentinel:sentinel@localhost:5432/sentinel
JWT_SECRET=<سطر طويل عشوائي - شوف تحت>
ACCESS_TOKEN_EXPIRE_MINUTES=60
AGENT_URL=http://127.0.0.1:9000
AGENT_API_KEY=dev-agent-key
AGENT_TIMEOUT_SECONDS=300
STORAGE_DIR=..\storage
SECURITY_TOOLS_DIR=..\security-tools
GITLEAKS_BIN=C:\tools\gitleaks\gitleaks.exe
MAX_UPLOAD_MB=50
MAX_UNZIPPED_MB=200
MAX_ZIP_FILES=5000
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
```

اعمل `JWT_SECRET` بأمر واحد:

```powershell
py -3.11 -c "import secrets; print(secrets.token_hex(32))"
```

خد الناتج وحطه مكان `<سطر طويل عشوائي>`.

**مهم:** لو غيّرت `JWT_SECRET` بعد ما حد حفظ مفتاح LLM بتاعه، المفتاح المحفوظ مش هيتقرأ تاني (المستخدم يحفظه من جديد). عادي، بس اعرفها.

**أشهر غلطة:** `extra_forbidden` أو إعدادات مش مقروءة → الملف اسمه `.env` بالظبط (مش `.env.txt`) ومكانه جوه `backend`. اتأكد بـ `dir .env`.

---

## 7) بناء جداول قاعدة البيانات

```powershell
cd C:\sentinel-ai\backend
.\.venv\Scripts\Activate.ps1
python -m alembic upgrade head
```

المفروض:

```
INFO  [alembic.runtime.migration] Running upgrade  -> 0001, initial schema
INFO  [alembic.runtime.migration] Running upgrade 0001 -> 0002, user llm keys + finding triage status
```

اتأكد من الجداول:

```powershell
psql -U sentinel -h localhost -d sentinel -c "\dt"
```

المفروض 9 جداول: `users, projects, project_sources, scans, findings, tool_executions, reports, user_llm_keys, alembic_version`.

**أشهر غلطة:** `psycopg2.OperationalError: connection ... refused` → PostgreSQL واقف أو `DATABASE_URL` غلط.
**تانية:** `Can't locate revision identified by '0002'` → بتشغّل alembic من فولدر غلط. لازم تكون جوه `backend` (فيها `alembic.ini`).

---

## 8) تشغيل الباك اند

```powershell
cd C:\sentinel-ai\backend
.\.venv\Scripts\Activate.ps1
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

المفروض:

```
INFO:     Uvicorn running on http://127.0.0.1:8000 (Press CTRL+C to quit)
INFO:     Application startup complete.
```

افتح المتصفح على http://127.0.0.1:8000/docs → Swagger فيه **19 endpoint**.
و http://127.0.0.1:8000/health → `{"status":"ok"}`

سيب الترمنال ده مفتوح.

**أشهر غلطة:** `[Errno 10048] address already in use` → في حاجة واخدة البورت 8000. `netstat -ano | findstr :8000` وبعدين غيّر البورت أو اقفل العملية.

---

## 9) تشغيل الـ Agent (ترمنال تاني)

افتح PowerShell جديد:

```powershell
cd C:\sentinel-ai\agent-mcp
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python --version
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

المفروض: `Successfully installed ... fastmcp ... langgraph ...`

```powershell
copy .env.example .env
notepad .env
```

خلّي القيم دي (نفس `AGENT_API_KEY` اللي في الباك اند بالظبط):

```
AGENT_API_KEY=dev-agent-key
AGENT_ALLOWED_ROOT=C:\sentinel-ai\storage
SECURITY_TOOLS_DIR=C:\sentinel-ai\security-tools
GITLEAKS_BIN=C:\tools\gitleaks\gitleaks.exe
LLM_PROVIDER=
ZAP_API_URL=http://127.0.0.1:8090
```

بعدها شغّله:

```powershell
python -m uvicorn api.main:app --host 127.0.0.1 --port 9000
```

المفروض: `Uvicorn running on http://127.0.0.1:9000`

اتأكد: http://127.0.0.1:9000/health → `{"status":"ok"}`

> **ملاحظة إصدارات:** المشروع مثبّت على `fastmcp` 2.x مع `mcp` 1.29. لو حد عمل upgrade لـ fastmcp 4 هيكسر `semgrep`. ما تعملش upgrade من نفسك.

**أشهر غلطة:** `AGENT_ALLOWED_ROOT` غلط → الفحص يفشل برسالة "project_path is not an allowed directory". لازم يكون نفس `STORAGE_DIR` بتاع الباك اند.

---

## 10) تشغيل الفرونت اند (ترمنال تالت)

```powershell
cd C:\sentinel-ai\frontend
node --version
npm install
npm run dev
```

المفروض: `VITE v6.x ready` و `Local: http://127.0.0.1:5173/`

افتح http://127.0.0.1:5173

**أشهر غلطة:** `vite is not recognized` → `npm install` ما كملش. امسح `node_modules` وأعد.
**تانية:** الصفحة تفتح بس كل الطلبات تفشل → الباك اند مش شغال على 8000، أو عايز بروكسي لمكان تاني: `$env:VITE_API_PROXY="http://127.0.0.1:8000"; npm run dev`.

---

## 11) تجربة الفحص من الأول للآخر

1. من صفحة **Register** اعمل حساب (إيميل وباسورد 8 حروف على الأقل).
2. جهّز مشروع تجريبي فيه مشاكل (موجود في الريبو):

```powershell
cd C:\sentinel-ai
Compress-Archive -Path security-tools\tests\fixtures\demo\* -DestinationPath $env:USERPROFILE\Desktop\demo.zip -Force
```

3. من صفحة **Projects** اعمل Upload للـ `demo.zip`.
4. اضغط **New scan** واختار `quick` (Semgrep + OSV + Gitleaks).
5. صفحة الفحص هتتحرك لوحدها: `queued` ثم `running` (profiler → planner → running semgrep → running osv → normalizer → recommender) ثم `completed` بنسبة 100%.
6. صفحة **Findings**: المتوقع **19 نتيجة**: 2 Critical و9 High و7 Medium و1 Low.
   - أعلى واحدة: `PyYAML 5.3` بـ `CVE-2020-1747` و CVSS `9.8`، والإصلاح: ترقية لـ `5.3.1`.
   - نتيجة أسرار من gitleaks: القيمة ظاهرة مقنّعة `RE******` - القيمة الكاملة مش بتتخزن ولا بتتعرض أبداً.
   - نتيجة كود: `eval()` في `app.py` سطر 5.
7. صفحة **Report**: ملخص تنفيذي + تصدير JSON و PDF.
8. صفحة **Status**: بتوريك API و Database و Agent وأدوات الفحص، كل واحدة شغالة ولا لأ.

**لو الفحص رجع `failed`:** بص على ترمنال الـ Agent. أشهر سبب: `gitleaks` مش موجود → حط `GITLEAKS_BIN` صح، أو شيل الأداة من الحساب.

---

## 12) مفتاح LLM (اختياري)

النظام شغال بالكامل من غيره: الشرح والتوصيات بيجيلوا بقواعد ثابتة (deterministic). لو عايز شرح بالـ AI:

- **لكل مستخدم لوحده:** من صفحة **Settings** جوه التطبيق، الصق مفتاحك واختار المزوّد (`openai` / `anthropic` / `deepseek` / `gemini`) واضغط Test. المفتاح بيتخزن مشفّر، وما بيرجعش للواجهة أبداً (بس صيغة مقنّعة زي `sk-…abcd`).
- **لكل السيرفر:** في `agent-mcp\.env` حط `LLM_PROVIDER=openai` و `OPENAI_API_KEY=...` وأعد تشغيل الـ Agent.

اللي بيتبعت للـ LLM بيانات وصفية بس (العنوان، الخطورة، اسم الأداة، الملف، السطر، CWE). **مش** بيتبعت كود المشروع ولا أي سر.

---

## 13) مسار Docker (الطريق القصير)

لو عندك Docker Desktop (بـ WSL2) تقدر تشغل كل حاجة بأمرين:

```powershell
cd C:\sentinel-ai
copy .env.example .env
notepad .env
```

حط `JWT_SECRET` (نفس أمر `secrets.token_hex(32)`) و `AGENT_API_KEY=dev-agent-key`، وبعدها:

```powershell
docker compose up --build
```

المفروض تشوف 4 خدمات بتقوم: `db` و `agent` و `backend` و `frontend`.
افتح http://localhost:3000 (الفرونت) و http://localhost:8000/docs (Swagger).

- أول build بياخد وقت (بينزّل semgrep و gitleaks جوه الصور).
- الصور اتبنت في بيئة من غير Docker، فلو الـ build وقف عند خطوة معينة ابعت رسالة الخطأ زي ما هي.
- **أشهر غلطة:** `port is already allocated` → في PostgreSQL أو خدمة تانية واخدة 5432. غيّرها في `docker-compose.yml` أو اقفل الخدمة المحلية.
- **تانية:** `docker: command not found` → Docker Desktop مش مفتوح.

لإيقاف كل حاجة: `docker compose down` (وبتحتفظ بالبيانات في volumes). لمسح البيانات كمان: `docker compose down -v`.

---

## 14) أوامر مفيدة

| الغرض | الأمر |
|---|---|
| اختبارات الباك اند (SQLite، مش محتاج قاعدة) | `cd backend; .\.venv\Scripts\Activate.ps1; python -m pytest -q` |
| اختبارات أدوات الفحص (بتنادي Semgrep/OSV/Gitleaks الحقيقية) | `cd security-tools; python -m pytest -q` |
| اختبارات الـ Agent | `cd agent-mcp; python -m pytest -q` |
| فحص نوعية الفرونت | `cd frontend; npm run typecheck` |
| بناء الفرونت للإنتاج | `cd frontend; npm run build` |
| عرض ترحيلات قاعدة البيانات | `cd backend; python -m alembic current` |

---

## 15) جدول الأعطال السريع

| اللي شوفته | السبب | الحل |
|---|---|---|
| `No module named app` | مشغّل من فولدر غلط | `cd C:\sentinel-ai\backend` الأول |
| `401 Not authenticated` في الواجهة | التوكن انتهى | اخرج وادخل تاني |
| الفحص `failed` فوراً | الـ Agent مش شغال أو `AGENT_API_KEY` مختلف بين الطرفين | شوف `/health` على 9000، وطابق المفتاح في الملفين |
| `gitleaks ... not installed` | المسار مش مضبوط | `GITLEAKS_BIN` في `.env` |
| نتائج OSV صفر | مفيش إنترنت أو مفيش `requirements.txt` بـ إصدارات مثبتة بـ `==` | اتأكد من الشبكة ومن الملف |
| `alembic` بيقول مفيش migrations | مش جوه `backend` | `cd backend` |
| الواجهة فاضية بعد `npm run dev` | نسخة Node قديمة | Node 20+ |

## تسجيل الدخول عبر Google (اختياري)

1. أنشئ OAuth client من نوع Web application في Google Cloud console.
2. أضف redirect URI بالتحديد: `http://localhost:8000/api/v1/auth/google/callback`
3. ضع القيمتين في `backend/.env`:

```
GOOGLE_CLIENT_ID=547702557666-lqgsiadk92l61i3uo89bdcim8eukegl7.apps.googleusercontent.com
GOOGLE_CLIENT_SECRET=....
GOOGLE_REDIRECT_URI=http://localhost:8000/api/v1/auth/google/callback
FRONTEND_URL=http://localhost:5173
```

4. أعد تشغيل الـ backend. صفحة الدخول تقرأ `GET /api/v1/auth/google/status`:
   - إذا القيمتان موجودتان: زر Google يعمل ويحوّلك إلى شاشة موافقة Google.
   - إذا ناقصة: الزر معطّل ويظهر تحته نص يقول بالحرف أي متغير ناقص.
5. بعد الموافقة يعود المتصفح إلى `/auth/callback?token=...` في الواجهة، ويُخزَّن نفس JWT الذي يمنحه تسجيل الدخول بالبريد.

لا تضع الـ client secret في git ولا في الواجهة؛ مكانه `backend/.env` فقط.

## حساب الإدارة الأول (اختياري)

ضع في `backend/.env` بريداً وكلمة مرور تختارها أنت، وعند أول تشغيل يُنشأ الحساب تلقائياً بدور **مالك** (owner)
فتستطيع الدخول فوراً وترقية من تريد إلى مشرف:

```
ADMIN_EMAIL=
ADMIN_PASSWORD=
```

- إذا كان الحساب موجوداً مسبقاً فلن يُعاد إنشاؤه ولن تُغيَّر كلمة مروره.
- إذا تركت أياً من القيمتين فارغة لن يُنشأ شيء.
- لا تضع كلمة المرور في أي ملف داخل المستودع ولا في `.env.example`؛ مكانها `backend/.env` فقط.

**الحساب يُحفظ في قاعدة البيانات** كأي حساب آخر: صف في جدول `users` بكلمة مرور مشفّرة (hash)، وليس اختصاراً
من متغيرات البيئة. لذلك يبقى صالحاً بعد إعادة التشغيل وبعد النشر.

**عند النشر على سيرفر:** أمامك طريقان:
1. انقل قاعدة البيانات معك (نسخة `pg_dump` واستعادتها على السيرفر) فيبقى الحساب وكل البيانات كما هي.
2. أو ضع نفس `ADMIN_EMAIL` و`ADMIN_PASSWORD` في `.env` على السيرفر: عند أول تشغيل يُنشأ الحساب هناك بنفس البريد.
   إذا كان الحساب موجوداً بالفعل فلن يُعاد إنشاؤه ولن تُستبدل كلمة المرور التي غيّرتها لاحقاً.

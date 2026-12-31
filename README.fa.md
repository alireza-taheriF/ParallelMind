> **نسخهٔ آزمایشی ۰٫۴** · [نتایج واقعی](reports/v04/README.md) · [راهنمای نصب و مهاجرت](docs/v04.md) · [آزمون‌های Dot](docs/dot04.md)

برای دیدن اجرای هم‌زمان دو مأموریت، پس از نصب Git و uv این دستورها را اجرا کنید.

~~~sh
git clone -b v0.4/universal-execution-engine https://github.com/alireza-taheriF/ParallelMind.git
cd ParallelMind
uv sync --locked
uv run parallelmind demo --live
uv run parallelmind run examples/range.json
uv run parallelmind benchmark --tokens
~~~

در خروجی، تعداد کارهای فعال و مجموع موقت هر مأموریت را ببینید. آزمایش داده‌های مصنوعی حجم ورودی را با شمارش توکن سنجید. هیچ مدلی فراخوانی نشد و صرفه‌جویی در سهمیهٔ حساب قابل اثبات نیست. اگر میزبان به اسکریپت‌ها دسترسی ندارد، بستهٔ parallelmind-native را امتحان کنید. لینک‌های انتشار قدیمی مربوط به نسخهٔ ۰٫۱ هستند.

<p align="center"><a href="README.md">English</a>　·　<a href="README.fa.md">فارسی</a>　·　<a href="README.zh-CN.md">简体中文</a></p>

![ParallelMind](docs/parallelmind.svg)

<p align="center">
<a href="https://github.com/alireza-taheriF/ParallelMind/actions/workflows/test.yml"><img src="https://github.com/alireza-taheriF/ParallelMind/actions/workflows/test.yml/badge.svg?branch=main" alt="CI"></a>
<a href="https://github.com/alireza-taheriF/ParallelMind/releases/latest"><img src="https://img.shields.io/github/v/release/alireza-taheriF/ParallelMind?color=755ce0" alt="Release"></a>
<a href="pyproject.toml"><img src="https://img.shields.io/badge/Python-3.11%2B-3776ab" alt="Python 3.11+"></a>
<a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-1b907c" alt="MIT"></a>
</p>

<div dir="rtl">

# چرا با کند شدن یک کار، یازده کار دیگر معطل بمانند؟

عامل هوش مصنوعی شما تصمیم می‌گیرد چه کاری انجام شود. **ParallelMind کارهای مستقل را هم‌زمان اجرا می‌کند** و هر مرحله را به‌محض آماده‌شدن ورودی‌هایش شروع می‌کند. برای اجرای نمونهٔ محلی به کلید API یا حساب مدل نیاز ندارید.

> **۱۲ زمان‌سنج در یک اجرای ثبت‌شده** با یک جایگاه اجرا در **۱٫۷۸ ثانیه** و با حداکثر هشت جایگاه در **۰٫۳۶ ثانیه** تمام شدند. [گزارش ترمینال](reports/live.txt) را ببینید یا آزمایش را خودتان تکرار کنید.

## اجرای زنده را ببینید

ابتدا [uv](https://docs.astral.sh/uv/getting-started/installation/) و Git را نصب کنید و این چهار دستور را اجرا کنید.

<div dir="ltr">

```sh
git clone -b v0.4/universal-execution-engine https://github.com/alireza-taheriF/ParallelMind.git
cd ParallelMind
uv sync --locked
uv run parallelmind demo
```

</div>

به شناسه‌های فعال دقت کنید. در اجرای موازی ثبت‌شده، بعد از ۰٫۲۰ ثانیه چهار کار تمام شده بود و هشت کار هم‌زمان در حال اجرا بود.

<div dir="ltr">

```text
8 slots 0.20s active ['2', '3', '4', '5', '6', '7', '8', '9'] completed 4
8 slots 0.36s active [] completed 12
```

</div>

## اتصال به عامل هوش مصنوعی

| مسیر شروع | امکانات |
|---|---|
| [MCP](docs/integration.md) | ۱۳ ابزار از طریق stdio برای ثبت کارها، پیگیری، دریافت صفحه‌ای نتایج و لغو اجرا. با کلاینت رسمی پایتون آزمایش شده است. |
| [اسکیل کامل](https://github.com/alireza-taheriF/ParallelMind/releases/download/v0.1.0/parallelmind.zip) · [سبک](https://github.com/alireza-taheriF/ParallelMind/releases/download/v0.1.0/parallelmind-lite.zip) | نسخهٔ کامل همراه با موتور پایتون است و نسخهٔ سبک فقط دستورالعمل دارد. [راهنمای اتصال](docs/integration.md) برای ChatGPT، Codex، Claude Code و Gemini CLI را بخوانید. |
| [خط فرمان](skills/parallelmind/references/tasks.md) · [HTTP](docs/integration.md) | مأموریت JSON را محلی اجرا کنید یا با توکن دسترسی به سرویس محلی وصل شوید. |

اگر کلاینت MCP شما از این قالب پشتیبانی می‌کند، مسیر کامل پوشهٔ پروژه را جایگزین کنید. ابتدا `parallelmind_capabilities` را فراخوانی کنید. نصب اسکیل در هر میزبان و سازگاری با ChatGPT Dot هنوز تأیید نشده است.

<div dir="ltr">

```json
{
  "mcpServers": {
    "parallelmind": {
      "command": "uv",
      "args": ["--directory", "/absolute/path/to/ParallelMind", "run", "parallelmind", "mcp"]
    }
  }
}
```

</div>

## اولین گراف کارها را بسازید

کد زیر را با نام `example.py` در پوشهٔ اصلی پروژه ذخیره کنید و با `uv run python example.py` اجرا کنید. خواندن فایل و محاسبات پردازنده می‌توانند هم‌زمان شروع شوند. کار آخر موفقیت هر دو را بررسی می‌کند.

<div dir="ltr">

```mermaid
flowchart LR
  A[README.md] --> B[document]
  C[500000] --> D[cpu]
  B --> E[count = 2]
  D --> E
```

</div>

<div dir="ltr">

```python
import asyncio
from parallelmind import Engine, Mission, Task

async def main():
    engine = Engine(files={"paper": "README.md"})
    tasks = [Task(id="words", type="document", input={"file": "paper"}),
             Task(id="calc", type="cpu", input={"n": 500000}),
             Task(id="done", type="count", deps=["words", "calc"], equals={"count": 2})]
    run = engine.create(Mission(tasks=tasks))
    print(await run.run())

if __name__ == "__main__":
    asyncio.run(main())
```

</div>

## یک نمونهٔ کاربردی را امتحان کنید

- [نمونه‌های محلی](examples/demos.py) شامل شمارش کلمات ۱٬۰۰۰ سند، بررسی فایل‌های CSV و اکسل، تکمیل چهار فرم مستقل در سایت آزمایشی محلی و ادامهٔ کار متوقف‌شده است. [نتایج ثبت‌شده](reports/final-demos.txt)
- [جست‌وجوی شغل](examples/jobs/discover.py) با [کلیدواژه‌های دلخواه](examples/jobs/profile.json) دو صفحهٔ عمومی استخدام در Greenhouse را بررسی می‌کند، موارد تکراری را کنار می‌گذارد و خروجی JSON، CSV و اکسل می‌سازد. ابتدا شرایط استفادهٔ منابع را بخوانید. دورکاری و بازبودن موقعیت را جداگانه تأیید کنید. هیچ درخواستی ارسال نمی‌شود.

<div dir="ltr">

```sh
uv run playwright install chromium
uv run python examples/demos.py
uv run python examples/jobs/discover.py
```

</div>

## اجرای موازی کجا مفید است؟

هر کار پس از یک میلی‌ثانیه انتظار، شمارهٔ خودش را برگرداند. جدول، میانهٔ زمان سه اجرا روی لینوکس x86-64 با پایتون ۳٫۱۲٫۱۴ را نشان می‌دهد. در این آزمایش با زمان انتظار یکسان، اجرای هم‌زمان با ظرفیت ثابت سریع‌تر تمام شد. در حالت جریانی، اولین نتیجه زودتر به مصرف‌کننده رسید.

| روش | ۱٬۰۰۰ کار | ۱۰٬۰۰۰ کار |
|---|---:|---:|
| ترتیبی | 1.2767 s | 13.5031 s |
| ثابت (۱۶ جایگاه) | **0.1240 s** | **1.3175 s** |
| تطبیقی | 0.1969 s | 1.5678 s |
| تطبیقی و جریانی | 0.1964 s | 1.7975 s |

در آزمایش ۱٬۰۰۰ کار، پردازش جریانی زمان دریافت اولین نتیجه را از **۱۹۶٫۴۸ به ۷٫۰۱ میلی‌ثانیه** رساند. این اعداد مربوط به زمان‌سنج‌های محلی‌اند. تأخیر و محدودیت درخواست در سایت‌های واقعی متفاوت است. [۷۲ آزمایش](reports/raw.jsonl) · [نمودار و نتایج کش](reports/results.md) · [روش آزمایش](docs/evaluation.md)

## سازوکار اجرا

<div dir="ltr">

```mermaid
flowchart TD
  A[SDK · CLI · MCP · HTTP] --> B[Engine]
  B --> C[Graph validation]
  C --> D[Priority queue]
  D --> E[Async I/O · Playwright]
  D --> F[Threads · Processes]
  E --> G[Output validation]
  F --> G
  G --> H[(SQLite)]
  G --> I[Results]
  G -->|Ready dependencies| D
```

</div>

**نسخهٔ آزمایشی برای استفادهٔ تک‌کاربره است.** نام‌های مجاز فایل‌ها و نشانی‌ها را هنگام راه‌اندازی تعریف کنید. اطلاعات محرمانه را وارد مأموریت نکنید. فقط برخی نتایج عددی پس از راه‌اندازی مجدد بازیابی می‌شوند و ممکن است خواندن داده‌ها تکرار شود. با لغو کار، عملیات در حال اجرا ممکن است تا پایان ادامه یابد. دموی مرورگر روی سایت آزمایشی اجرا می‌شود. ویندوز و اپل سیلیکون هنوز آزمایش نشده‌اند. [معماری و امنیت](docs/architecture.md)

<details>
<summary>اجرای تست‌ها و تکرار آزمایش سرعت</summary>

<div dir="ltr">

```sh
uv run parallelmind doctor
uv run parallelmind plan mission.json
uv run parallelmind run mission.json
uv run parallelmind status
uv run pytest -q
uv run parallelmind benchmark --tasks 1000
uv run python -m parallelmind.bench > reports/raw.jsonl
uv run python benchmarks/report.py
```

</div>

</details>

---

**شما چه کارهایی را هم‌زمان اجرا می‌کنید؟** [تجربه‌تان را بنویسید](https://github.com/alireza-taheriF/ParallelMind/issues/new) و تعداد کارها، علت کندی و مراحل تکرار آزمایش را توضیح دهید. ابتدا اطلاعات خصوصی را حذف کنید. [مجوز MIT](LICENSE) · [تغییرات](CHANGELOG.md)

</div>

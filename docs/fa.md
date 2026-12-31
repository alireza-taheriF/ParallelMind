# شروع سریع ParallelMind

این ابزار یک لایهٔ اجرای کار برای عامل موجود شماست. برای اجرای محلی به پایتون ۳٫۱۱ یا جدیدتر و uv نیاز دارید. پس از استخراج بستهٔ کد، در پوشهٔ پروژه اجرا کنید.

```sh
uv sync
uv run parallelmind doctor
uv run parallelmind demo
uv run parallelmind run mission.json
uv run parallelmind benchmark --tasks 1000
```

در نمایش زنده، ابتدا کارها یکی‌یکی و سپس هم‌زمان اجرا می‌شوند. ستون active شناسهٔ کارهای در حال اجرا را نشان می‌دهد. برای اتصال از طریق MCP فرمان زیر را در تنظیمات میزبان به‌عنوان فرایند محلی ثبت کنید.

```sh
uv run parallelmind mcp
```

برای دیدن سابقه از دستور status استفاده کنید. برای ادامهٔ کار قطع‌شده، شناسه و همان فایل اولیه را بدهید.

```sh
uv run parallelmind resume MISSION_ID --mission mission.json
```

فقط برخی نتایج عددی بازیابی می‌شوند. خواندن فایل‌ها ممکن است تکرار شود. هرگز گذرواژه یا توکن را در فایل مأموریت نگذارید. پشتیبانی از نصب در Dot تأیید نشده است.

## نسخهٔ آزمایشی ۰٫۳

پس از نصب مجاز وابستگی‌ها، این فرمان‌ها را در شاخهٔ توسعه اجرا کنید.

```sh
uv sync --locked
uv run parallelmind doctor
uv run parallelmind explain examples/products.json
uv run parallelmind profile examples/products.json --trace products.json
uv run parallelmind benchmark --end-to-end --tasks 100
```

گزارش زمان‌بندی را می‌توانید در نمایشگر Chrome Trace بررسی کنید. زمان اجرای محلی با زمان کامل پاسخ در Dot فرق دارد. برای فراخوانی در یک مرحله، فایل نمونه را به‌عنوان مقدار mission به ابزار parallelmind_run_mission بدهید. خروجی نمونه دو محصول C و A است.

اگر میزبان به اسکریپت‌های بسته دسترسی ندارد، اجرای بسته را تأییدشده فرض نکنید. دستور doctor در بستهٔ کامل اجرا را با یک مرتب‌سازی محلی می‌سنجد. بستهٔ حداقلی با فرمان زیر بدون نصب وابستگی آزمایش می‌شود.

```sh
python -S scripts/minimal.py doctor
```

خواندن منابع وب نیازمند مجوز است. برای دور زدن محدودیت‌ها از شبکهٔ دیگری استفاده نکنید. شرط اجرای کامل در کمتر از ۳۰ ثانیه در Dot هنوز تأیید نشده است.

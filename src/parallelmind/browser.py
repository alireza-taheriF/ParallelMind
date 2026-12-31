import asyncio
import shutil
import uuid

from playwright.async_api import async_playwright


class Browsers:
    """Only point at a developer-controlled local form fixture."""

    def __init__(
        self, url, directory, size=1, slots=4, *, memory_mb=None, timeout_ms=8000
    ):
        self.memory_mb = memory_mb
        self.timeout_ms = timeout_ms
        if min(size, slots) < 1 or max(size, slots) > 64:
            raise ValueError("invalid browser capacity")
        self.url = url
        self.directory = directory
        self.size = size
        self.slots = asyncio.Semaphore(slots)
        self.guard = asyncio.Lock()
        self.index = 0
        self.pool = []

    async def __aenter__(self):
        self.driver = await async_playwright().start()
        try:
            for _ in range(self.size):
                self.pool.append(
                    await self.driver.chromium.launch(
                        executable_path=shutil.which("chromium")
                    )
                )
            return self
        except BaseException:
            await self.__aexit__()
            raise

    async def __aexit__(self, *args):
        await asyncio.gather(*(b.close() for b in self.pool), return_exceptions=True)
        await self.driver.stop()

    async def acquire(self):
        async with self.guard:
            index = self.index % self.size
            self.index += 1
            if not self.pool[index].is_connected():
                self.pool[index] = await self.driver.chromium.launch(
                    executable_path=shutil.which("chromium")
                )
            return self.pool[index]

    async def form(self, value):
        async with self.slots:
            if self.memory_mb is not None:
                from .policy import sample

                if (await asyncio.to_thread(sample))[
                    "browser_rss"
                ] >= self.memory_mb * 1048576:
                    raise MemoryError("browser RSS ceiling")
            b = await self.acquire()
            ctx = await b.new_context(service_workers="block")
            try:

                async def restrict(route):
                    if route.request.url == self.url:
                        await route.continue_()
                    else:
                        await route.abort()

                await ctx.route("**/*", restrict)
                page = await ctx.new_page()
                page.set_default_timeout(self.timeout_ms)
                await page.goto(self.url)
                await page.get_by_role("textbox").click()
                await page.keyboard.insert_text(value)
                button = page.get_by_role("button")
                box = await button.bounding_box()
                await page.mouse.click(box["x"] + 5, box["y"] + 5)
                result = await page.locator("output").inner_text()
                async with page.expect_download() as event:
                    await page.locator("a").click()
                await (await event.value).save_as(
                    self.directory / (uuid.uuid4().hex + ".txt")
                )
                return {"value": result}
            except Exception:
                if ctx.pages:
                    await ctx.pages[0].screenshot(
                        path=self.directory / (uuid.uuid4().hex + ".png")
                    )
                raise
            finally:
                await ctx.close()

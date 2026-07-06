import asyncio
from pathlib import Path

from playwright.async_api import async_playwright


async def main() -> None:
    user_data_dir = Path("browser-profile")

    async with async_playwright() as p:
        context = await p.chromium.launch_persistent_context(
            user_data_dir=str(user_data_dir),
            headless=False,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--disable-dev-shm-usage",
                "--no-sandbox",
            ],
            user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/126.0.0.0 Safari/537.36"
            ),
            locale="zh-CN",
            timezone_id="Asia/Shanghai",
            viewport={"width": 1440, "height": 900},
        )

        page = await context.new_page()
        await page.goto(
            "https://www.bing.com/search?q=OpenAI&first=1&setlang=zh-CN&cc=CN",
            wait_until="domcontentloaded",
            timeout=60_000,
        )
        await page.wait_for_selector("li.b_algo", state="attached", timeout=15_000)

        print("title:", await page.title())
        print("url:", page.url)
        print("result count:", await page.locator("li.b_algo").count())

        await page.wait_for_timeout(5000)
        await context.close()


asyncio.run(main())
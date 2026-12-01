import os
from urllib.parse import urlencode

from playwright.sync_api import ConsoleMessage, sync_playwright

TEST_NAME = "renaming a link keeps its SVG icon and screen-reader hint"


def is_result(message: ConsoleMessage) -> bool:
    return "Test suite succeeded" in message.text or "Some tests failed" in message.text


def main() -> None:
    origin = "http://fixture.invalid:8069"
    params = urlencode({"headless": "", "loglevel": 2, "preset": "desktop", "filter": f'"{TEST_NAME}"'})
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.environ["CHROME_BIN"], args=["--no-sandbox"])
        page = browser.new_page()
        page.goto(f"{origin}/web/login")
        page.locator('input[name="login"]').fill("admin")
        page.locator('input[name="password"]').fill("admin")
        page.get_by_role("button", name="Log in", exact=True).click()
        page.wait_for_url(lambda url: "/web/login" not in url)
        messages: list[str] = []
        page.on("console", lambda message: messages.append(message.text))
        with page.expect_console_message(predicate=is_result, timeout=120_000) as result:
            page.goto(f"{origin}/web/tests?{params}", wait_until="domcontentloaded")
        assert "Test suite succeeded" in result.value.text, "\n".join(messages)
        assert any("Passed 1 tests (" in message for message in messages), "\n".join(messages)
        print("Website link rename preserved the SVG icon and screen-reader hint")


if __name__ == "__main__":
    main()

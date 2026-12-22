import os
from urllib.parse import urlencode

from playwright.sync_api import ConsoleMessage, TimeoutError, sync_playwright


def is_result(message: ConsoleMessage) -> bool:
    return "Test suite succeeded" in message.text or "Some tests failed" in message.text


def run_hoot_test(test_name: str) -> None:
    origin = "http://fixture.invalid:8069"
    params = urlencode({"headless": "true", "loglevel": 2, "preset": "desktop", "filter": f'"{test_name}"'})
    login_query = urlencode({"redirect": f"/web/tests?{params}"})
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            executable_path=os.environ["CHROME_BIN"],
            args=["--no-sandbox", f"--unsafely-treat-insecure-origin-as-secure={origin}"],
        )
        page = browser.new_page(viewport={"width": 1366, "height": 768})
        page.goto(f"{origin}/web/login?{login_query}")
        page.locator('input[name="login"]').fill("admin")
        page.locator('input[name="password"]').fill("admin")
        messages: list[str] = []
        page.on("console", lambda message: messages.append(message.text))
        page.on("pageerror", lambda browser_error: messages.append(str(browser_error)))
        try:
            with page.expect_console_message(predicate=is_result, timeout=120_000) as result:
                page.get_by_role("button", name="Log in", exact=True).click()
        except TimeoutError as error:
            raise AssertionError(f"Hoot produced no result at {page.url}\n" + "\n".join(messages)) from error
        assert "Test suite succeeded" in result.value.text, "\n".join(messages)
        assert any("Passed 1 tests (" in message for message in messages), "\n".join(messages)
        print(f"Hoot passed: {test_name}")


if __name__ == "__main__":
    run_hoot_test("renaming a link keeps its SVG icon and screen-reader hint")
    run_hoot_test("link popover should hide the url input of a link with a t-attf-href")

import os
import re

from chatter import open_record
from playwright.sync_api import (
    Locator,
    Page,
    Route,
    ViewportSize,
    expect,
    sync_playwright,
)

ORIGIN = "http://fixture.invalid:8069"


def check_footer(page: Page, reference_path: str) -> None:
    footer = page.locator(".mk_apps_sidebar_logo img")
    expect(footer).to_be_visible()
    rendered = page.request.get(footer.evaluate("img => img.src"))
    expected = page.request.get(f"{ORIGIN}{reference_path}")
    assert rendered.ok and expected.ok and rendered.body() == expected.body()


def bar_controls(page: Page) -> tuple[Locator, Locator, Locator]:
    navbar = page.locator(".o_navbar")
    return (
        navbar.get_by_role("button", name="Make the app bar small", exact=True),
        navbar.get_by_role("button", name="Hide the app bar", exact=True),
        navbar.get_by_role("button", name="Show the app bar", exact=True),
    )


def luminance(color: str, background: str | None = None) -> float:
    values = [float(value) for value in re.findall(r"\d+(?:\.\d+)?", color)]
    rgb, alpha = values[:3], values[3] if len(values) > 3 else 1.0
    if background is not None and alpha < 1:
        under = [float(value) for value in re.findall(r"\d+(?:\.\d+)?", background)[:3]]
        rgb = [alpha * top + (1 - alpha) * bottom for top, bottom in zip(rgb, under)]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in (value / 255 for value in rgb)]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(color: str, background: str) -> float:
    lighter, darker = sorted((luminance(color, background), luminance(background)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


def check_icon_drawn(button: Locator, *, collapses: bool) -> None:
    expect(button).to_be_visible()
    paths = button.locator("svg path").evaluate_all(
        """paths => paths.map(path => {
            const box = path.getBoundingClientRect();
            const style = getComputedStyle(path);
            return [box.x, box.width, box.height, style.stroke, parseFloat(style.strokeWidth)];
        })""",
    )
    page = button.page
    grid = page.get_by_title("Home Menu", exact=True)
    bar_color = page.locator(".o_main_navbar").evaluate("bar => getComputedStyle(bar).backgroundColor")
    assert len(paths) == 2, paths
    for _x, width, height, stroke, stroke_width in paths:
        assert width < 40 and 4 < height < 40, (width, height)
        assert stroke_width > 0 and contrast(stroke, bar_color) >= 3, ("icon should stand out on the top bar", stroke, bar_color)
    (bar_x, bar_width, *_), (arrow_x, arrow_width, *_) = paths
    assert arrow_width > 4, paths
    bar_center, arrow_center = bar_x + bar_width / 2, arrow_x + arrow_width / 2
    assert (bar_center < arrow_center) == collapses, ("collapse icon expected" if collapses else "expand icon expected", paths)
    grid_icon = grid.locator(".oi").bounding_box()
    grid_box = grid.bounding_box()
    icon = button.locator("svg").bounding_box()
    brand = page.locator(".o_menu_brand").bounding_box()
    assert grid_box and grid_icon and icon and brand, (grid_box, grid_icon, icon, brand)
    gap_to_grid = icon["x"] - (grid_icon["x"] + grid_icon["width"])
    gap_to_name = brand["x"] - (icon["x"] + icon["width"])
    assert 0 <= gap_to_grid < gap_to_name, ("button should group with the grid button", gap_to_grid, gap_to_name)
    assert abs((icon["y"] + icon["height"] / 2) - (grid_box["y"] + grid_box["height"] / 2)) < 4, (grid_box, icon)


def check_toggle(page: Page) -> None:
    panel = page.locator(".mk_apps_sidebar_panel")
    contacts = panel.get_by_role("menuitem", name="Contacts", exact=True)
    contacts_label = contacts.locator(".mk_apps_sidebar_name")
    make_small, hide, show = bar_controls(page)
    open_record(page, ORIGIN, "bottom")
    record = page.locator(".o_form_view")
    expect(record).to_be_visible()
    record_url = page.url
    check_footer(page, "/web/binary/company_logo")
    expect(contacts_label).to_be_visible()
    large_width = panel.evaluate("panel => panel.offsetWidth")
    check_icon_drawn(make_small, collapses=True)
    expect(show).to_have_count(0)
    expect(panel.get_by_role("button")).to_have_count(0)
    first_app = panel.get_by_role("menuitem").first.bounding_box()
    panel_box = panel.bounding_box()
    assert first_app and panel_box and first_app["y"] - panel_box["y"] < 12, (panel_box, first_app)

    make_small.click()
    check_icon_drawn(hide, collapses=True)
    expect(hide).to_be_focused()
    expect(contacts).to_be_visible()
    expect(contacts_label).to_be_hidden()
    assert 0 < panel.evaluate("panel => panel.offsetWidth") < large_width
    expect(contacts.locator("xpath=..")).to_have_class(re.compile(r"\bactive\b"))
    expect(record).to_be_visible()
    expect(page).to_have_url(record_url)

    expect(hide).to_have_attribute("aria-disabled", "false")
    page.reload()
    expect(hide).to_be_visible()
    expect(contacts_label).to_be_hidden()
    expect(record).to_be_visible()

    hide.focus()
    page.keyboard.press("Space")
    expect(panel).to_have_css("width", "0px")
    check_icon_drawn(show, collapses=False)
    expect(show).to_be_focused()
    page.keyboard.press("Tab")
    assert page.evaluate("!document.activeElement.closest('.mk_apps_sidebar_panel')")
    show.focus()
    expect(hide).to_have_count(0)
    expect(record).to_be_visible()
    expect(page).to_have_url(record_url)

    expect(show).to_have_attribute("aria-disabled", "false")
    page.reload()
    expect(show).to_be_visible()
    expect(panel).to_have_css("width", "0px")

    show.click()
    expect(make_small).to_be_focused()
    expect(contacts_label).to_be_visible()
    expect(show).to_have_count(0)
    expect(record).to_be_visible()
    expect(page).to_have_url(record_url)
    expect(make_small).to_have_attribute("aria-disabled", "false")

    page.set_viewport_size({"width": 991, "height": 1000})
    expect(make_small).to_be_hidden()
    expect(contacts).to_be_visible()
    expect(contacts_label).to_be_hidden()
    assert 0 < panel.evaluate("panel => panel.offsetWidth") < large_width
    page.set_viewport_size({"width": 992, "height": 1000})
    expect(make_small).to_be_visible()
    expect(contacts_label).to_be_visible()
    page.get_by_title("Home Menu", exact=True).click()
    expect(page.locator(".o_app").filter(has_text="Contacts")).to_be_visible()
    page.keyboard.press("Escape")

    make_small.click()
    expect(hide).to_have_attribute("aria-disabled", "false")
    panel.get_by_role("menuitem", name="Discuss", exact=True).click()
    expect(panel.get_by_role("menuitem", name="Discuss", exact=True).locator("xpath=..")).to_have_class(re.compile(r"\bactive\b"))
    hide.click()
    expect(show).to_have_attribute("aria-disabled", "false")
    page.set_viewport_size({"width": 768, "height": 1000})
    show.focus()
    page.keyboard.press("Space")
    expect(contacts).to_be_visible()
    expect(make_small).to_be_hidden()
    # Chromium moves focus off a newly hidden button on a later frame.
    page.wait_for_function("document.activeElement === document.body || document.activeElement.checkVisibility()")
    page.set_viewport_size({"width": 1280, "height": 1000})
    expect(make_small).to_have_attribute("aria-disabled", "false")
    make_small.click()
    expect(hide).to_have_attribute("aria-disabled", "false")
    hide.click()
    expect(show).to_have_attribute("aria-disabled", "false")
    page.set_viewport_size({"width": 767, "height": 1000})
    expect(show).to_be_hidden()
    expect(panel).to_have_css("width", "0px")
    page.locator(".o_menu_toggle").click()
    expect(page.get_by_text("All Apps", exact=True)).to_be_visible()


def check_rejected_write(page: Page) -> None:
    open_record(page, ORIGIN, "rejected-write")
    make_small, hide, show = bar_controls(page)
    notice = page.locator(".o_notification")
    error_dialog = page.get_by_role("dialog")
    writes: list[Route] = []
    write_url = "**/web/dataset/call_kw/res.users/write"
    page.route(write_url, lambda intercepted: writes.append(intercepted))
    hide.click()
    expect(show).to_have_attribute("aria-disabled", "true")
    expect(show).to_be_focused()
    page.keyboard.press("Space")
    assert len(writes) == 1, writes
    route = writes[0]
    request = route.request.post_data_json
    assert isinstance(request, dict), request
    route.fulfill(
        json={
            "jsonrpc": "2.0",
            "id": request["id"],
            "error": {
                "code": 200,
                "message": "Odoo Server Error",
                "data": {
                    "name": "odoo.exceptions.AccessError",
                    "message": "Fixture denies this write",
                },
            },
        },
    )
    expect(hide).to_have_attribute("aria-disabled", "false")
    expect(hide).to_be_focused()
    expect(show).to_have_count(0)
    expect(notice).to_have_count(1)
    expect(notice).to_be_visible()
    expect(error_dialog).to_have_count(0)
    assert len(writes) == 1, writes

    page.unroute(write_url)
    hide.click()
    expect(show).to_have_attribute("aria-disabled", "false")
    page.reload()
    show.click()
    expect(make_small).to_have_attribute("aria-disabled", "false")


def check_other_company_footer(page: Page) -> None:
    session = page.request.post(
        f"{ORIGIN}/web/session/get_session_info",
        data={"jsonrpc": "2.0", "method": "call", "params": {}},
    ).json()["result"]
    companies = session["user_companies"]
    other_company, = set(companies["allowed_companies"]) - {str(companies["current_company"])}
    page.evaluate("id => { document.cookie = `cids=${id}; path=/`; }", other_company)
    page.reload()
    check_footer(page, f"/web/image/res.company/{other_company}/appbar_image")


def check_invisible(page: Page) -> None:
    open_record(page, ORIGIN, "invisible")
    expect(page.locator(".o_form_view")).to_be_visible()
    expect(page.locator(".mk_apps_sidebar_panel")).to_have_css("width", "0px")
    make_small, hide, show = bar_controls(page)
    expect(make_small).to_have_count(0)
    expect(hide).to_have_count(0)
    check_icon_drawn(show, collapses=False)
    expect(page.locator(".mk_apps_sidebar_panel")).to_have_css("width", "0px")
    page.get_by_title("Home Menu", exact=True).click()
    expect(page.locator(".o_app").filter(has_text="Contacts")).to_be_visible()


def main() -> None:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            executable_path=os.environ["CHROME_BIN"],
            args=["--no-sandbox", "--disable-dev-shm-usage"],
        )
        viewport: ViewportSize = {"width": 1280, "height": 1000}
        with browser.new_context(viewport=viewport) as context:
            check_toggle(context.new_page())
        with browser.new_context(viewport=viewport) as context:
            page = context.new_page()
            check_rejected_write(page)
            check_other_company_footer(page)
        with browser.new_context(viewport=viewport) as context:
            check_invisible(context.new_page())
        browser.close()
    print("AppsBar Large, Small and Hidden cycle, drawn icons, persistence, navigation, responsive and footer checks passed")


if __name__ == "__main__":
    main()

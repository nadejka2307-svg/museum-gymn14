"""Проверка записи на экскурсию без запуска сервера и отправки реальных писем.

python -m pip install "playwright>=1.45"
python -m playwright install chromium  # если Chromium не установлен в системе
python -B .github/tests/booking.py .
"""

import argparse
import shutil
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from playwright.sync_api import expect, sync_playwright


ORIGIN = "https://museum.test"
EMAIL = "gymn14@minskedu.gov.by"
ENDPOINT = "https://formsubmit.co/ajax/" + EMAIL
OLD_KEY = "gymn14_museum_bookings"
NAME = "Тест & Пример"
PHONE = "+375 (29) 123-45-67"


class LocalSite:
    """Перехватывает каждый запрос. Ни один запрос не уходит во внешнюю сеть."""

    def __init__(self, site):
        self.site = site.resolve()
        self.posts = []
        self.pending = []
        self.unexpected = []
        self.mode = "reject"

    def __call__(self, route):
        req = route.request
        if req.url.startswith(ORIGIN + "/") and req.method == "GET":
            path = unquote(urlsplit(req.url).path).lstrip("/") or "index.html"
            file = (self.site / path).resolve()
            if self.site in file.parents and file.is_file():
                route.fulfill(path=file)
                return

        if req.url == ENDPOINT:
            cors = {
                "Access-Control-Allow-Origin": ORIGIN,
                "Access-Control-Allow-Methods": "POST",
                "Access-Control-Allow-Headers": "Content-Type, Accept",
            }
            if req.method == "OPTIONS":
                route.fulfill(status=204, headers=cors)
                return
            if req.method == "POST":
                self.posts.append(req.post_data_json)
                if self.mode == "pending":
                    self.pending.append(route)
                    # Заявка зависает до срабатывания AbortController в самом приложении.
                    return
                if self.mode == "offline":
                    route.abort("internetdisconnected")
                    return
                status, body = {
                    "ok": (200, '{"success":true}'),
                    "ok_string": (200, '{"success":"true"}'),
                    "reject": (200, '{"success":false}'),
                    "empty": (200, "{}"),
                    "bad": (200, "<html>error</html>"),
                    "unavailable": (503, '{"success":true}'),
                }[self.mode]
                route.fulfill(status=status, headers=cors, content_type="application/json", body=body)
                return

        self.unexpected.append((req.method, req.url))
        route.abort("blockedbyclient")


def check_booking(page, site):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_default_timeout(15000)
    # В Минске уже суббота. Ближайший день для записи после воскресенья — 10 марта.
    page.clock.set_fixed_time(datetime(2025, 3, 7, 23, 50, tzinfo=timezone.utc))
    page.add_init_script(f"localStorage.setItem('{OLD_KEY}', 'invalid JSON');")
    page.goto(ORIGIN + "/")

    find = page.locator
    modal = find("#booking-modal")
    consent = find("#book-consent")
    submit = find("#book-submit-btn")
    draft = find("#book-draft")
    status = find("#book-status")
    name = find("#book-name")
    phone = find("#book-phone")
    mail = find("#book-open-email")
    text = find("#book-message")

    def fill():
        name.fill(NAME)
        phone.fill(PHONE)

    def expect_cleared():
        expect(name).to_have_value("")
        expect(phone).to_have_value("")
        expect(text).to_have_value("")
        expect(draft).to_be_hidden()
        assert mail.get_attribute("href") is None
        expect(consent).not_to_be_checked()
        expect(submit).to_be_enabled()

    find("#open-booking-hero").click()
    expect(modal).to_be_visible()
    expect(find("#book-date")).to_have_value("2025-03-10")
    for i in [1,2,3,0]:
        find("#book-program").select_option(index=i)
        expect(find("#program-caption")).to_have_text(find("#book-program").input_value())
    expect(consent).not_to_be_checked()
    privacy = find("#booking-privacy")
    privacy.locator("summary").click()
    expect(privacy).to_contain_text("FormSubmit")
    expect(find("#booking-email")).to_have_attribute("href", "mailto:" + EMAIL)
    privacy.locator("summary").click()
    fill()
    for value in ("37529123456", "3752912345678", "000-00-00", "+375 (29) 000-00-00"):
        phone.fill(value)
        submit.click()
        expect(draft).to_be_hidden()
        assert phone.evaluate("el => el.validity.customError && !!el.validationMessage")
        assert not site.posts
    for value in ("+ 375 29 123 45 67", "375291234567", "375 (17) 123-45-67",
                  "8 (029) 123-45-67", "+48 123 456 789", "123-45-67"):
        phone.fill(value)
        submit.click()
        expect(draft).to_be_visible()
        assert not site.posts
    fill()
    submit.click()
    expect(draft).to_be_visible()
    expect(status).to_contain_text("Ліст")
    uri = urlsplit(mail.get_attribute("href"))
    assert (uri.scheme, uri.path) == ("mailto", EMAIL)
    body = parse_qs(uri.query)["body"][0]
    for item in (NAME, PHONE, "10.03.2025", "Аглядная"):
        assert item in body, item
    assert not site.posts
    assert page.evaluate("key => localStorage.getItem(key)", OLD_KEY) == "invalid JSON"
    for width in (320, 360, 390, 640, 768, 1024, 1440):
        page.set_viewport_size({"width": width, "height": 850})
        assert find("#booking-modal > div").first.evaluate(
            "el => el.scrollWidth <= el.clientWidth + 1"
        ), f"Переполнение при ширине {width}px"
    phone.fill("123")
    expect(draft).to_be_hidden()
    page.keyboard.press("Escape")
    expect(modal).to_be_hidden()
    expect_cleared()
    print("OK  BE, черновик письма, размеры окна, очистка при закрытии")

    find("#lang-ru").click()
    find('#header-nav-items [data-nav-page="visit"]').click()
    expect(find("#legacy-bookings")).to_be_visible()
    page.once("dialog", lambda dialog: dialog.accept())
    find("#clear-legacy-bookings").click()
    assert page.evaluate("key => localStorage.getItem(key)", OLD_KEY) is None
    find("#open-booking-visit").click()
    fill()
    consent.check()
    for field, invalid, valid in (
        ("date", "2025-03-07", "2025-03-10"),
        ("date", "2025-03-16", "2025-03-10"),
        ("guests", "0", "1"),
        ("guests", "2.5", "20"),
        ("guests", "46", "45"),
        ("name", "     ", NAME),
        ("phone", "абвгд", PHONE),
        ("phone", "+375123456", PHONE),
        ("phone", "37529123456", PHONE),
        ("phone", "375 (29) 123-45-678", PHONE),
        ("phone", "0000000", PHONE),
        ("phone", "375000000000", PHONE),
        ("phone", "+375 29 000 00 00", PHONE),
        ("phone", "+ 375 29 123 45 6", PHONE),
        ("phone", "+ 375 29 123 45 678", PHONE),
        ("phone", "+(375) 29 123 45 6", PHONE),
        ("phone", "+ 375\u00a029 123-45-6", PHONE),
        ("phone", "+ 0 1234567890", PHONE),
    ):
        control = find("#book-" + field)
        control.fill(invalid)
        submit.click()
        assert control.evaluate("el => !el.validity.valid && !!el.validationMessage"), field
        assert not site.posts, field
        control.fill(valid)
    print("OK  RU, старые записи, дата, воскресенье, размер группы, имя и телефон")

    for index, mode in enumerate(("ok", "reject", "empty", "bad", "unavailable",
                                  "offline", "pending", "ok_string"), 1):
        site.mode = mode
        fill()
        consent.check()
        submit.click()
        if mode in {"ok", "ok_string"}:
            expect(status).to_contain_text("принял заявку")
            expect_cleared()
        else:
            expect(status).to_contain_text("не подтвердил", timeout=16000)
            expect(draft).to_be_visible()
            assert PHONE in text.input_value() and NAME in text.input_value()
            expect(consent).not_to_be_checked()
            expect(submit).to_be_enabled()
        assert len(site.posts) == index
        values = site.posts[-1].values()
        assert NAME in values and PHONE in values
        assert page.evaluate("key => localStorage.getItem(key)", OLD_KEY) is None
        print("OK  FormSubmit", mode)

    site.mode = "pending"
    fill()
    consent.check()
    with page.expect_request(ENDPOINT):
        submit.click()
    expect(submit).to_be_disabled()
    find("#close-booking-modal").click()
    find("#open-booking-header").click()
    expect_cleared()
    expect(status).to_be_empty()
    find("#close-booking-modal").click()
    print("OK  Отмена зависшего запроса и повторное открытие формы")

    before = len(site.posts)
    page.context.set_offline(True)
    find("#open-booking-header").click()
    expect(consent).to_be_hidden()
    fill()
    submit.click()
    expect(draft).to_be_visible()
    assert len(site.posts) == before
    assert not site.unexpected, site.unexpected
    assert not errors, errors
    print("OK  Автономный режим. Все запросы перехвачены локально.")


def main():
    parser = argparse.ArgumentParser(description="Проверка формы записи на экскурсию")
    parser.add_argument("site", type=Path, help="Папка сайта с index.html")
    args = parser.parse_args()
    if not (args.site / "index.html").is_file():
        parser.error("В указанной папке нет index.html")
    site = LocalSite(args.site)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=None if Path(playwright.chromium.executable_path).exists() else shutil.which("chromium"))
        try:
            context = browser.new_context(
                viewport={"width": 360, "height": 760},
                reduced_motion="reduce",
                timezone_id="America/Los_Angeles",
                service_workers="block",
            )
            context.route("**/*", site)
            check_booking(context.new_page(), site)
            for route in site.pending:
                route.abort()
            context.close()
        finally:
            browser.close()


if __name__ == "__main__":
    main()

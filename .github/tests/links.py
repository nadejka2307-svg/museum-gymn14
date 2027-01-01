"""Проверки прямых ссылок и переходов между документами и биографиями."""
import re

from playwright.sync_api import expect


def check_no_copy_controls(page):
    expect(page.locator('[data-copy-hash], .copy-control')).to_have_count(0)


def check_extra_links(page, base, lang):
    base += "?lang=" + lang
    find = page.locator
    events = "1941 1942-04 1942-05 1942-06 1942-11 1943-05 1943-10 1944-05 1944-06 1944 1983 2005".split()
    for view, attr, ids in [
        ("chronicle", "data-tl-idx", events),
        ("dugout", "data-hotspot", "roof lantern table bunks".split()),
        ("section", "data-quick-sec", "1 2 3 4".split()),
    ]:
        active = '[aria-current="page"]' if view == "section" else '[aria-pressed="true"]'

        def verify(index):
            path = f"#/{view}/{ids[index]}"
            expect(page).to_have_url(base + path)
            expect(find(f'[{attr}]{active}:visible')).to_have_attribute(attr, str(index))
            if view == "chronicle":
                expect(find("#timeline-years [data-tl-idx]")).to_have_count(len(events))
                expect(find("#chron-story")).to_have_attribute("data-event", ids[index])
            check_no_copy_controls(page)

        for index, slug in enumerate(ids):
            page.goto(f"{base}#/{view}/{slug}")
            verify(index)
            if view in ("section", "dugout"):
                button = find(f'[{attr}]{active}:visible')
                number = f"{index + 1:02d}" if view == "section" else str(index + 1)
                expect(button).to_have_text(number)
                assert number in (button.get_attribute("aria-label") or "")
            if view == "section":
                expect(find("#sec-1941-badge")).to_contain_text(number)
                expect(find(".museum-symbol")).to_have_count(3)
                rows = find("#sec-keyfacts li")
                expect(rows).to_have_count(3)
                symbols = set()
                for row in rows.all():
                    icon = row.locator('svg[aria-hidden="true"]')
                    expect(icon).to_be_visible()
                    symbols.add(icon.inner_html())
                    text = row.inner_text().strip()
                    assert text and not text.startswith(("01", "02", "03")), (lang, slug, text)
                assert len(symbols) == 3, (lang, slug)
                if slug == "2":
                    expect(rows.first).to_contain_text("70 000")
                for i, col in enumerate(("col-2", "col-3", "col-4"), 1):
                    expect(find(f'[data-sec-col-id="{col}"]')).to_contain_text(f"ФОНД-{i:02d}")
        page.keyboard.press("ArrowLeft")
        verify(len(ids) - 2)
        page.reload()
        verify(len(ids) - 2)
        expect(find("html")).to_have_attribute("lang", lang)
        if view == "dugout":
            page.goto(base + "#/dugout")
            expect(page).to_have_url(base + "#/dugout")
            expect(find("#dugout")).to_be_visible()
            expect(find('[data-hotspot][aria-pressed="true"]')).to_have_count(0)
            check_no_copy_controls(page)
    print(f"OK {lang} — ссылки на {len(events)} событий, 4 элемента землянки и 4 зала", flush=True)


def check_catalog(page, base, lang):
    """Обходим опубликованные карточки, включая обе стороны сканов."""
    base += "?lang=" + lang
    total = 0
    for view, key, minimum in [("vitrine", "vit", 15), ("archive", "arc", 12), ("memorial", "hero", 23)]:
        page.goto(base + "#/" + view)
        attr = f"data-{key}-id"
        cards = page.locator(f"[{attr}]")
        expect(cards.first).to_be_visible()
        records = cards.evaluate_all("""(els, attr) => els.map(el =>
            [el.getAttribute(attr), el.querySelector('[data-card-title]').textContent.trim()])""", attr)
        assert len(records) >= minimum and len(dict(records)) == len(records), (lang, view, records)
        full_titles = cards.evaluate_all("""els => els.map(el => el.querySelector('[data-card-title]').title)""")
        for i, (_, label) in enumerate(records):
            assert label
            words = r"\s+".join(map(re.escape, label.split()))
            expect(cards.nth(i)).to_have_accessible_name(re.compile(words, re.I))
            if view != "memorial":
                assert full_titles[i] and cards.nth(i).locator('[data-card-title]').evaluate(
                    "el => el.scrollHeight <= el.clientHeight + 1 && el.scrollWidth <= el.clientWidth + 1")
        for i, (record, label) in enumerate(records):
            path = f"#/{view}/{record}"
            page.goto(base + path)
            expect(page).to_have_url(base + path)
            total += 1
            if view == "memorial":
                expect(page.locator("#hero-modal-name")).to_have_text(label)
                check_no_copy_controls(page)
                continue
            expect(page.locator(f"#{view}-item-title")).to_have_text(full_titles[i])
            check_no_copy_controls(page)
            image = page.locator(f"#{view}-main-img")
            expect(image).to_have_attribute("data-cur-id", record)
            image.evaluate("img => img.decode()")
            if view != "archive":
                continue
            expect(image).to_have_attribute("data-cur-side", "front")
            back = page.locator("#archive-side-back")
            if record in ("arc-plakat-13", "arc-plakat-58"):
                expect(back).to_be_visible()
            if back.is_visible():
                front = image.get_attribute("src")
                page.goto(base + path + "/back")
                expect(page).to_have_url(base + path + "/back")
                expect(image).to_have_attribute("data-cur-id", record)
                expect(image).to_have_attribute("data-cur-side", "back")
                check_no_copy_controls(page)
                expect(image).not_to_have_attribute("src", front)
                image.evaluate("img => img.decode()")
                total += 1
    print(f"OK {lang} — проверено прямых ссылок на материалы и обороты сканов: {total}", flush=True)


def check_scan_size(page, percent):
    """Масштаб скана задаётся от исходного файла, без повторного растяжения слоя."""
    image = page.locator("#lightbox-img")
    expect(page.locator("#lb-zoom-level")).to_have_text(f"{percent}%")
    image.evaluate("el => el.decode()")
    expect(image).to_have_css("transform", "none")
    expect(image).to_have_css("will-change", "auto")
    page.wait_for_function("""percent => {
        const img = document.getElementById('lightbox-img');
        const stage = document.getElementById('lightbox-stage').getBoundingClientRect();
        const fit = Math.min(1, stage.width / img.naturalWidth, stage.height / img.naturalHeight);
        const size = img.getBoundingClientRect();
        return Math.abs(size.width - img.naturalWidth * fit * percent / 100) < 1 &&
               Math.abs(size.height - img.naturalHeight * fit * percent / 100) < 1;
    }""", arg=percent)


def check_related_filters(page, base, lang):
    """Пройти отбор и вернуться к ссылке в документе и в биографии с клавиатуры."""
    find = page.locator
    page.goto(base + "#/archive")
    find('[data-arc-filter="linked"]').press("Enter")
    expect(find("[data-arc-id]")).to_have_count(3)
    find('[data-arc-id="arc-cert-bobrov"]').press("Enter")
    person = find('#archive-people a[href="#/memorial/hero-bobrov"]')
    document = find('#hero-modal-body a[href="#/archive/arc-cert-bobrov"]')
    person.press("Enter")
    document.press("Enter")
    expect(find("#archive-main-img")).to_be_visible()
    zoom = find("#archive-zoom-btn")
    zoom.press("Enter")
    check_scan_size(page, 100)
    for _ in range(10):
        page.keyboard.press("=")
    check_scan_size(page, 400)
    page.go_back()
    expect(find("#lightbox-modal")).to_be_hidden()
    expect(zoom).to_be_focused()
    page.go_forward()
    expect(find("#lightbox-modal")).to_be_visible()
    check_scan_size(page, 100)
    page.keyboard.press("Escape")
    expect(zoom).to_be_focused()
    for link in (document, person):
        page.go_back()
        expect(link).to_be_focused()
        expect(link).to_be_in_viewport()
    expect(find('[data-arc-filter="linked"]')).to_have_attribute("aria-pressed", "true")
    page.goto(base + "#/memorial")
    toggle = find("#memorial-linked")
    toggle.check()
    people = find("[data-hero-id]")
    expect(people).to_have_count(7)
    query = find("#memorial-search-input")
    query.fill("Бобров" if lang == "ru" else "Баброў")
    expect(people).to_have_count(1)
    query.fill("")
    find('[data-hero-id="hero-bobrov"]').press("Enter")
    page.reload()
    expect(find("#hero-modal-counter")).to_contain_text("/ 7")
    page.keyboard.press("Escape")
    expect(find('[data-hero-id="hero-bobrov"]')).to_be_focused()
    toggle.uncheck()
    expect(people).to_have_count(23)
    print("OK Фильтры архива и биографий, возврат к месту чтения", flush=True)


def check_links(page, base, lang):
    base += "?lang=" + lang
    find = page.locator

    def direct(path):
        page.goto(base + "#/" + path)
        expect(page).to_have_url(base + "#/" + path)
        check_no_copy_controls(page)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

    check_related_filters(page, base, lang)
    for path in ("chronicle/1983", "dugout/lantern", "section/2"):
        direct(path)
    direct("vitrine/vit-radio")
    page.reload()
    expect(find("#vitrine-main-img")).to_have_attribute("data-cur-id", "vit-radio")
    check_no_copy_controls(page)
    find("#vitrine-next-btn").click()
    new_id = find("#vitrine-main-img").get_attribute("data-cur-id")
    assert new_id and new_id != "vit-radio"
    expect(page).to_have_url(base + "#/vitrine/" + new_id)
    direct("archive/arc-plakat-58/back")
    expect(find("#archive-side-back")).to_have_attribute("aria-pressed", "true")
    find("#archive-zoom-btn").click()
    check_scan_size(page, 100)
    find("#lb-zoom-in").click()
    check_scan_size(page, 140)
    find("#lb-side-front").click()
    check_scan_size(page, 100)
    page.keyboard.press("Escape")
    expect(page).to_have_url(base + "#/archive/arc-plakat-58")
    find("#archive-side-back").click()
    page.reload()
    expect(find("#archive-main-img")).to_have_attribute("data-cur-side", "back")

    # Проверяем ссылки в обе стороны и исключаем догадки о личности комиссара.
    for doc, people in [
        ("arc-resolution-1943", ["mikhailichenko", "ryzhak"]),
        ("arc-cert-gaspanov", ["makeev", "khmelevsky"]),
        ("arc-cert-bobrov", ["bobrov", "gulevich", "karpov"]),
    ]:
        direct("archive/" + doc)
        hrefs = find("#archive-people a").evaluate_all("els => els.map(a=>a.hash)")
        assert sorted(hrefs) == sorted("#/memorial/hero-" + h for h in people), hrefs
        for name in people:
            target = "memorial/hero-" + name
            find(f'#archive-people a[href="#/{target}"]').click()
            expect(find("#hero-detail-modal")).to_be_visible()
            expect(page).to_have_url(base + "#/" + target)
            back = find(f'#hero-modal-body a[href="#/archive/{doc}"]')
            expect(back).to_be_visible()
            if name == "bobrov":
                check_no_copy_controls(page)
                page.reload()
                expect(find("#hero-modal-name")).to_contain_text("Бобров" if lang == "ru" else "Баброў")
            back.click()
            scan = find("#archive-main-img")
            expect(scan).to_have_attribute("data-cur-id", doc)
            scan.evaluate("img => img.decode()")
            expect(scan).to_be_in_viewport(ratio=.99)
            expect(find("#archive-zoom-btn")).to_be_in_viewport(ratio=.99)
            find("#archive-zoom-btn").click()
            expect(find("#lightbox-img")).to_have_attribute("src", scan.get_attribute("src"))
            check_scan_size(page, 100)
            find("#lb-zoom-in").click()
            check_scan_size(page, 140)
            find("#lb-zoom-reset").click()
            check_scan_size(page, 100)
            find("#close-lightbox").click()
            expect(find("#archive-zoom-btn")).to_be_focused()
            find("#archive-back-btn").click()
            expect(page).to_have_url(base + "#/" + target)
            expect(back).to_be_focused()
            expect(back).to_be_in_viewport()
            page.go_back()
            expect(find("#hero-detail-modal")).to_be_hidden()
            expect(find("#archive-main-img")).to_have_attribute("data-cur-id", doc)

    # Старая выдача поиска не должна прятать человека, открытого из архива.
    direct("memorial")
    query = find("#memorial-search-input")
    query.fill("Бобров" if lang == "ru" else "Баброў")
    find('[data-hero-id="hero-bobrov"]').click()
    expect(find("#hero-modal-next")).to_be_disabled()
    find('#hero-modal-body a[href="#/archive/arc-cert-bobrov"]').click()
    find('#archive-people a[href="#/memorial/hero-gulevich"]').click()
    expect(find("#hero-modal-name")).to_contain_text("Гулевич" if lang == "ru" else "Гулевіч")
    expect(find("#hero-modal-next")).to_be_enabled()
    page.keyboard.press("Escape")
    expect(query).to_have_value("")
    expect(find('[data-hero-id="hero-gulevich"]')).to_be_visible()

    # Незнакомый идентификатор не должен открывать биографию другого человека.
    direct("memorial/hero-ryzhak")
    find("#hero-modal-next").click()
    assert "memorial/hero-ryzhak" not in page.url
    page.keyboard.press("Escape")
    expect(page).to_have_url(base + "#/memorial")
    page.goto(base + "#/memorial/no-such-record")
    expect(find("#hero-detail-modal")).to_be_hidden()
    expect(find("#collections")).to_be_visible()
    print("OK Прямые ссылки без кнопок копирования, оборот документа и семь связей с биографиями", flush=True)

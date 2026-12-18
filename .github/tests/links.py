"""Проверки четырёх видов ссылок и переходов между документами и биографиями."""
from playwright.sync_api import expect


def check_catalog(page, base, lang):
    """Обходим опубликованные карточки, включая обе стороны сканов."""
    total = 0
    for view, key, minimum in [("vitrine", "vit", 15), ("archive", "arc", 12), ("memorial", "hero", 23)]:
        page.goto(base + "#/" + view)
        attr = f"data-{key}-id"
        cards = page.locator(f"[{attr}]")
        expect(cards.first).to_be_visible()
        records = cards.evaluate_all("""(els, attr) => els.map(el =>
            [el.getAttribute(attr), el.getAttribute('aria-label')])""", attr)
        assert len(records) >= minimum and len(dict(records)) == len(records), (lang, view, records)
        for record, label in records:
            path = f"#/{view}/{record}"
            page.goto(base + path)
            copy = page.locator("[data-copy-hash]:visible")
            expect(copy).to_have_attribute("data-copy-hash", path)
            total += 1
            if view == "memorial":
                expect(page.locator("#hero-modal-name")).to_have_text(label.split(" · ", 1)[0])
                continue
            expect(page.locator(f"#{view}-item-title")).to_have_text(label)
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
                expect(copy).to_have_attribute("data-copy-hash", path + "/back")
                expect(image).to_have_attribute("data-cur-id", record)
                expect(image).to_have_attribute("data-cur-side", "back")
                expect(image).not_to_have_attribute("src", front)
                image.evaluate("img => img.decode()")
                total += 1
    print(f"OK {lang} — проверено прямых ссылок на материалы и обороты сканов: {total}", flush=True)


def check_links(page, base, lang):
    find = page.locator
    # Никогда не затрагиваем системный буфер обмена.
    page.add_init_script("""Object.defineProperty(navigator, 'clipboard', {
        configurable: true, value: {writeText: async text => { window.copiedUrl = text; }}
    });""")

    def direct(path):
        page.goto(base + "#/" + path)
        expect(page).to_have_url(base + "#/" + path)

    def copied(path):
        button = find('[data-copy-hash]:visible')
        expect(button).to_have_count(1)
        button.click()
        expected = base + "#/" + path
        page.wait_for_function("url => window.copiedUrl === url", arg=expected)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

    direct("vitrine/vit-radio")
    page.reload()
    expect(find("#vitrine-main-img")).to_have_attribute("data-cur-id", "vit-radio")
    copied("vitrine/vit-radio")
    find("#vitrine-next-btn").click()
    new_id = find("#vitrine-main-img").get_attribute("data-cur-id")
    assert new_id and new_id != "vit-radio"
    expect(page).to_have_url(base + "#/vitrine/" + new_id)
    direct("archive/arc-plakat-58/back")
    expect(find("#archive-side-back")).to_have_attribute("aria-pressed", "true")
    copied("archive/arc-plakat-58/back")
    find("#archive-zoom-btn").click()
    find("#lb-side-front").click()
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
                copied(target)
                page.reload()
                expect(find("#hero-modal-name")).to_contain_text("Бобров" if lang == "ru" else "Баброў")
                back.click()
                expect(find("#archive-main-img")).to_have_attribute("data-cur-id", doc)
                page.go_back()
                expect(find("#hero-detail-modal")).to_be_visible()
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
    direct("archive/arc-cert-bobrov")
    page.evaluate("delete navigator.clipboard; Object.defineProperty(navigator,'clipboard',{value:null})")
    find('#archive-copy button').click()
    expect(find('#archive-copy input')).to_have_value(base + "#/archive/arc-cert-bobrov")
    print("OK Прямые ссылки, оборот документа, копирование и семь связей с биографиями", flush=True)

"""Проверки четырёх видов ссылок и переходов между документами и биографиями."""
from playwright.sync_api import expect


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

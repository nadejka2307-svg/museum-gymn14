"""Проверки исправлений аудита на локальном сайте без внешних запросов."""
from pathlib import Path
import shutil
from urllib.parse import urlsplit
from xml.etree import ElementTree

from playwright.sync_api import expect, sync_playwright
from links import check_scan_size
from preflight import serve


def check_search(page, base):
    field = page.locator("#museum-search-input")
    for lang in ("be", "ru"):
        page.goto(base + "?lang=" + lang + "#/chronicle")
        expect(page.locator("html")).to_have_attribute("lang", lang)
        page.locator("#open-museum-search").click()
        for term, route, selector in [
            ("Живая историческая карта", "chronicle", "#chronicle"),
            ("Сцяна памяці", "memorial", "#memorial-page-view"),
            ("Коллекции", "collections", "#collections"),
            ("Жывая гістарычная карта", "chronicle", "#chronicle"),
            ("Стена памяти", "memorial", "#memorial-page-view"),
            ("Калекцыі", "collections", "#collections"),
        ]:
            field.fill(term)
            first = page.locator("#search-option-0")
            expect(first).to_have_attribute("data-search-type", "page")
            expect(first).to_have_attribute("data-search-id", route)
            if lang == "ru":
                field.press("Enter")
            else:
                first.tap()
            expect(page).to_have_url(base + "?lang=" + lang + "#/" + route)
            expect(page.locator(selector)).to_be_visible()
            expect(page.locator("html")).to_have_attribute("lang", lang)
            page.locator("#open-museum-search").click()
        field.fill("карта")
        expect(page.locator("#search-option-0")).to_have_attribute("data-search-id", "chronicle")
        expect(page.locator('[data-search-type="dugout"][data-search-id="table"]')).to_have_count(1)
        event = page.locator('[data-search-type="chronicle"][data-search-id="1942-06"]')
        visit = page.locator('[data-search-type="visit"]')
        for word in ("Васнецова", "Васняцова", "контакты", "экскурсия", "запіс"):
            field.fill(word)
            expect(visit).to_have_count(1)
        for word in ("С. А. Рыжак", "С.А.Рыжак", "Рыжак С.А."):
            field.fill(word)
            expect(page.locator("#search-option-0")).to_have_attribute("data-search-id", "hero-ryzhak")
        for word in ("Будай", "Свинцом и словом", "19.06.1942", "1942-06-19", "Ребрин", "Будник Ребрин"):
            field.fill(word)
            expect(event).to_have_count(1)
        event.click()
        expect(page.locator("#chron-reading blockquote")).to_be_visible()
        expect(page.locator("#chron-reading blockquote")).to_contain_text("Ребрин")
        page.locator("#open-museum-search").click()
        field.fill("Васняцова")
        visit.click()
        expect(page.locator("#visit")).to_be_visible()
    print("OK Поиск разделов на обоих языках, воспоминаний, библиографии, дат и адресов")


def check_map(page, base):
    page.goto(base + "?lang=ru#/chronicle/1944-06")
    select = page.locator("#bmap-point-select")
    expect(select).to_have_value("kolosovo")
    select.select_option("negoreloe")
    point = "#/chronicle/1944-06/negoreloe"
    expect(page).to_have_url(base + "?lang=ru" + point)
    page.locator("#lang-be").click()
    link = base + "?lang=be" + point
    expect(select).to_have_value("negoreloe")
    expect(page).to_have_url(link)
    page.goto(base + "#/visit")
    page.go_back()
    expect(select).to_have_value("negoreloe")
    tab = page.context.new_page()
    try:
        tab.goto(link)
        expect(tab.locator("#bmap-point-select")).to_have_value("negoreloe")
        tab.goto(base + "#/chronicle/1944-06/minsk")
        expect(tab.locator("#bmap-point-select")).to_have_value("kolosovo")
        expect(tab).to_have_url(base + "?lang=be#/chronicle/1944-06")
        tab.goto(base + "#/chronicle")
        tab.locator("#bmap-point-select").select_option("dzerzhinsk")
        expect(tab).to_have_url(base + "?lang=be#/chronicle/1941/dzerzhinsk")
    finally:
        tab.close()

    tools = page.locator(".atlas-tools")
    modes = tools.locator("[data-atlas-mode]")
    districts = page.locator("#districts .district-line")
    expect(tools.locator("#atlas-districts")).to_have_count(0)
    expect(modes).to_have_count(3)
    for lang in ("be", "ru"):
        page.locator("#lang-" + lang).click()
        expect(districts).to_have_count(5)
        expect(page.locator("#districts")).to_be_visible()
        for place, pair in (("naliboki", "bolshevik suvorov"), ("dzerzhinsk", "stalin ryzhak")):
            area = page.locator(f'[data-shared="{pair}"]')
            assert area.evaluate("""(area, id) => {
                const marker = document.querySelector('[data-map-id="'+id+'"] .map-symbol');
                const m = marker.transform.baseVal[0].matrix;
                const point = new DOMPoint(m.e, m.f);
                const box = area.getBBox();
                return Math.hypot(box.x + box.width/2 - point.x, box.y + box.height/2 - point.y) < .01
                    && area.isPointInFill(point) && area.dataset.shared.split(' ').every(unit =>
                        document.querySelector('[data-unit="'+unit+'"] .district-line').isPointInFill(point));
            }""", place), (lang, place, pair)
        for w in (320, 390, 768, 1366):
            page.set_viewport_size(dict(width=w, height=844))
            for zoom in (100, 125, 150, 175, 200):
                page.evaluate("z => document.documentElement.style.fontSize=z+'%'", zoom)
                tools.evaluate("el => el.scrollIntoView({block:'center',behavior:'instant'})")
                failed = tools.evaluate("""el => [...el.querySelectorAll('button')].filter(b=>{
                    const r=b.getBoundingClientRect();
                    const hit=document.elementFromPoint(r.left+r.width/2,r.top+r.height/2);
                    return !b.contains(hit) || r.left<0 || r.right>innerWidth ||
                        b.scrollWidth>b.clientWidth+1;
                }).map(b=>b.id)""")
                assert not failed, (lang,w,zoom,failed)
                assert modes.evaluate_all("""buttons => {
                    const boxes = buttons.map(b => b.getBoundingClientRect());
                    return boxes.every((a,i) => boxes.slice(i+1).every(b =>
                        Math.max(b.left-a.right,a.left-b.right,b.top-a.bottom,a.top-b.bottom) >= 4));
                }"""), (lang, w, zoom)
        page.evaluate("document.documentElement.style.fontSize=''")
        page.set_viewport_size(dict(width=844, height=320))
        page.locator("#atlas-expand").tap()
        expect(page.locator("#atlas-dialog")).to_be_visible()
        assert page.locator("#atlas-sat span").evaluate("""el => {
            const text = document.createRange();
            text.selectNodeContents(el);
            return text.getClientRects().length === 1 && el.scrollWidth <= el.clientWidth + 1;
        }"""), lang
        for mode in ("sat", "archive", "geo"):
            page.locator("#atlas-" + mode).tap()
            expect(page.locator("#atlas-sheet")).to_have_attribute("data-mode", mode)
            expect(tools.locator('[data-atlas-mode][aria-pressed="true"]')).to_have_id("atlas-" + mode)
            expect(districts).to_have_count(5 if mode == "geo" else 0)
        expect(page.locator("#districts")).to_be_visible()
        page.locator("#atlas-expand").tap()
        expect(page.locator("#atlas-dialog")).to_be_hidden()
    page.set_viewport_size(dict(width=390,height=844))
    page.locator("#atlas-expand").click()
    expect(page.locator("#atlas-dialog")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator("#atlas-dialog")).to_be_hidden()
    print("OK Ссылки на точки карты, возврат, язык, размер текста от 100 до 200%")


def check_recovery(page, base):
    # Оборвать только первую загрузку слоя. Второй вход должен восстановить карту.
    page.goto("about:blank")  # При том же языке смена фрагмента не перезагружает карту.
    page.route("**/chronicle-utm-data.js*", lambda route: route.abort(), times=1)
    page.goto(base + "?lang=ru#/chronicle/1944-06")
    error = page.locator("#atlas-error")
    expect(error).to_be_visible()
    page.goto(base + "?lang=ru#/about")
    expect(page.locator("#about")).to_be_visible()
    page.go_back()
    expect(page.locator("#geo-vectors")).to_have_attribute("data-ready", "yes")
    expect(error).to_be_hidden()
    expect(page.locator("#atlas-height")).to_contain_text("≈")
    rail = page.locator("#geo-styles .geo-rail")
    expect(rail).to_have_css("stroke-width", "1.4px")
    page.locator("#bmap-zoom-in").click()
    expect(rail).to_have_css("stroke-width", "2.8px")
    page.locator("#bmap-zoom-reset").click()
    expect(rail).to_have_css("stroke-width", "1.4px")
    print("OK Повторная загрузка карты и толщина железной дороги")


def check_map_view(page, base):
    page.goto(base + "?lang=ru#/chronicle/1941")
    svg = page.locator("#brigade-svg-map")
    expect(page.locator("#geo-vectors")).to_have_attribute("data-ready", "yes")
    page.evaluate("document.fonts.ready")
    # Увеличить участок вдали от выбранного Минска до среднего уровня карты РККА.
    svg.evaluate("""el => {
        const r = el.getBoundingClientRect();
        const factor = 3.7 * el.viewBox.baseVal.width / r.width;
        el.dispatchEvent(new WheelEvent('wheel', {bubbles:true, cancelable:true, ctrlKey:true,
            deltaY:-100 * Math.log(factor), clientX:r.left+r.width*.32, clientY:r.top+r.height*.4}));
    }""")
    view = svg.get_attribute("viewBox")
    expect(svg).to_have_attribute("data-zoomed", "true")
    for lang in ("be", "ru"):
        page.locator("#lang-" + lang).click()
        expect(page).to_have_url(base + "?lang=" + lang + "#/chronicle/1941")
        expect(svg).to_have_attribute("viewBox", view)
    page.locator("#bmap-legend > summary").click()
    for _ in range(2):
        page.locator("#atlas-relief").click()
        expect(svg).to_have_attribute("viewBox", view)
    page.locator("#bmap-legend > summary").click()
    announce = page.locator("#chron-announce").evaluate_handle("el => el.firstChild")
    tiles = page.locator("#geo-tiles image")
    for mode, source in (("sat", "sentinel/"), ("archive", "rkka/mid-"), ("geo", "land/")):
        page.locator("#atlas-" + mode).click()
        expect(svg).to_have_attribute("viewBox", view)
        expect(svg.locator('[data-map-id][aria-pressed="true"]')).to_have_attribute("data-map-id", "minsk")
        expect(page.locator(f'#geo-tiles image[href^="assets/chronicle-{source}"]').first).to_be_attached()
        assert announce.evaluate("node => node.isConnected"), "Повторное объявление того же события"
    announce.dispose()
    link = page.locator('#chron-gallery a[href="#/archive/arc-plakat-13"]')
    link.click()
    for revisit in (False, True):
        if revisit:
            page.go_forward()
        expect(page.locator("#archive-main-img")).to_be_visible()
        page.go_back()
        expect(link).to_be_focused()
        expect(svg).to_have_attribute("viewBox", view)
        expect(page).to_have_url(base + "?lang=ru#/chronicle/1941")
    page.locator("#bmap-point-select").select_option("dzerzhinsk")
    expect(svg).not_to_have_attribute("viewBox", view)
    expect(page).to_have_url(base + "?lang=ru#/chronicle/1941/dzerzhinsk")
    page.locator("#bmap-zoom-reset").click()
    expect(tiles).to_have_count(0)
    print("OK Масштаб, центр карты и фрагменты трёх слоёв при смене языка и возврате из архива")


def check_chronicle_links(page, base):
    gallery = page.locator("#chron-gallery")
    modal = page.locator("#lightbox-modal")
    for lang in ("be", "ru"):
        start = "#/chronicle/1941/dzerzhinsk"
        localized = base + "?lang=" + lang
        page.goto(localized + start)
        expect(page.locator("html")).to_have_attribute("lang", lang)
        expect(gallery.locator(".chron-portraits a")).to_have_count(2)
        expect(gallery.locator(".chron-materials a")).to_have_count(3)
        expect(gallery.locator("button, [aria-haspopup]")).to_have_count(0)
        expect(page.locator("#chron-sources, #chron-evidence, #chron-references")).to_have_count(0)
        for person in ("zhukovets", "khmelevsky"):
            href = f"#/memorial/hero-{person}"
            link = gallery.locator(f'a[href="{href}"]')
            expect(link).to_have_count(1)
            link.locator("img").tap()
            expect(page).to_have_url(localized + href)
            expect(page.locator("#hero-modal-name")).to_be_visible()
            expect(page.locator(".hero-fs-portrait img")).to_have_attribute("src", f"assets/hero_{person}.jpg")
            expect(modal).to_be_hidden()
            page.go_back()
            expect(page).to_have_url(localized + start)
            expect(page.locator("#bmap-point-title")).to_have_attribute("data-event-place", "dzerzhinsk")
            expect(link).to_be_focused()
            expect(link).to_be_in_viewport()
        for href, target in [("#/archive/arc-minsk-gov1", "#archive-main-img"),
                             ("#/section/1", "#sec-1941-img"), ("#/about", "#about-panorama")]:
            if href == "#/about":
                page.goto(base + "#/chronicle/1983")
            link = gallery.locator(f'a[href="{href}"]')
            src = link.locator("img").get_attribute("src")
            link.press("Enter")
            expect(page).to_have_url(localized + href)
            expect(page.locator(target)).to_be_visible()
            expect(page.locator(target)).to_have_attribute("src", src)
            if href == "#/about":
                expect(page.locator(target)).to_be_in_viewport()
            expect(modal).to_be_hidden()
            page.go_back()
            expect(link).to_be_focused()
    print("OK Портреты, фотографии, стенды и панорама открывают объекты с возвратом к карте")


def check_poster_layout(page, percent):
    """Ни одна кнопка не заслоняет область чтения, в том числе после поворота."""
    check_scan_size(page, percent)
    problems = page.locator("#lightbox-stage").evaluate("""stage => {
        const area = stage.getBoundingClientRect();
        const issues = [];
        if (area.width < 125 || area.height < 125) issues.push('viewport');
        if (!['hidden', 'clip'].includes(getComputedStyle(stage).overflow)) issues.push('overflow');
        for (const el of document.querySelectorAll('#lightbox-modal .lb-overlay-ctrl, #close-lightbox')) {
            if (!el.getClientRects().length) continue;
            const r = el.getBoundingClientRect();
            if (el.scrollWidth > el.clientWidth + 1) issues.push(el.id);
            if (r.left < area.right && r.right > area.left && r.top < area.bottom && r.bottom > area.top)
                issues.push(el.id);
        }
        for (const button of document.querySelectorAll('#lightbox-modal button')) {
            if (!button.getClientRects().length) continue;
            const r = button.getBoundingClientRect();
            if (!button.contains(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2)))
                issues.push(button.id);
        }
        return issues;
    }""")
    assert not problems, (page.viewport_size, percent, problems)


def check_linked_scan(page, base):
    page.goto(base + "#/chronicle/1941")
    link = page.locator('#chron-gallery a[href="#/archive/arc-plakat-13"]')
    link.locator("img").click()
    modal = page.locator("#lightbox-modal")
    scan = page.locator("#lightbox-img")
    expect(page.locator("#archive-main-img")).to_have_attribute("src", "assets/archive_plakat13_front.jpg")
    expect(modal).to_be_hidden()
    page.locator("#archive-zoom-btn").click()
    initial = page.viewport_size
    for w, h in [(1366, 768), (834, 1194), (390, 664), (320, 568), (844, 320)]:
        page.set_viewport_size(dict(width=w, height=h))
        check_poster_layout(page, 100)
    page.evaluate("document.documentElement.style.fontSize = '200%'")
    for w, h in [(520, 320), (768, 1024)]:
        page.set_viewport_size(dict(width=w, height=h))
        check_poster_layout(page, 100)
    page.evaluate("document.documentElement.style.removeProperty('font-size')")
    page.set_viewport_size(initial)
    page.locator("#lb-side-back").click()
    expect(scan).to_have_attribute("src", "assets/archive_plakat13_back.jpg")
    page.locator("#lb-zoom-in").click()
    level = page.locator("#lb-zoom-level")
    expect(level).to_have_text("140%")
    check_poster_layout(page, 140)
    toolbar = page.locator("#lb-zoom-toolbar")
    box = page.locator("#lightbox-stage").bounding_box()
    x, y = box["x"] + box["width"]/2, box["y"] + box["height"]/2
    # Разные точки исключают двойное нажатие, которое меняет масштаб.
    for press in (page.touchscreen.tap, page.mouse.click):
        press(x - 36, y)
        expect(toolbar).to_have_css("pointer-events", "none")
        press(x + 36, y)
        expect(toolbar).not_to_have_css("pointer-events", "none")
        expect(level).to_have_text("140%")
    page.locator("#lightbox-stage").dispatch_event("wheel", {"deltaX": 60, "deltaY": 0})
    expect(level).to_have_text("140%")
    scan.dblclick()
    expect(level).to_have_text("100%")
    # Сначала возвращаемся к выбранной стороне документа, затем к событию.
    page.go_back()
    expect(modal).to_be_hidden()
    expect(page.locator("#archive-zoom-btn")).to_be_focused()
    expect(page.locator("#archive-main-img")).to_have_attribute("src", "assets/archive_plakat13_back.jpg")
    page.go_forward()
    expect(modal).to_be_visible()
    expect(scan).to_have_attribute("src", "assets/archive_plakat13_back.jpg")
    page.keyboard.press("Escape")
    expect(modal).to_be_hidden()
    page.go_back()
    expect(page.locator("#chron-story")).to_have_attribute("data-event", "1941")
    expect(link).to_be_focused()
    page.go_forward()
    expect(page.locator("#archive-main-img")).to_have_attribute("src", "assets/archive_plakat13_back.jpg")
    expect(modal).to_be_hidden()
    print("OK Горизонтальная прокрутка, возврат и повторное открытие оборота скана")


def check_shelves(page, base):
    requests = []
    page.on("request", lambda req: requests.append(urlsplit(req.url).path.rsplit("/",1)[-1]))
    for view, route in [("vitrine", "vitrine"), ("archive", "archive/arc-plakat-13/back")]:
        page.goto("about:blank")
        requests.clear()
        page.goto(base + "?lang=ru#/" + route)
        image = page.locator(f"#{view}-main-img")
        image.evaluate("el=>el.decode()")
        page.wait_for_load_state("networkidle")
        assert "hero_bg_dugout.jpg" not in requests
        assert "chronicle-utm-data.js" not in requests
        first = image.get_attribute("src").split("/")[-1]
        assert {f for f in requests if f.startswith(view + "_")} == {first}, requests
        cards = page.locator(f"#{view}-shelf-grid button")
        for idx in [0, 1, -1]:
            cards.nth(idx).scroll_into_view_if_needed()
            target = cards.nth(idx).locator("img")
            expect(target).to_have_attribute("src")
            target.evaluate("el=>el.decode()")
        cards.last.click()
        expect(cards.last).to_have_attribute("aria-current", "true")
        assert image.get_attribute("src") != "assets/" + first
    page.goto(base + "#/")
    expect(page.locator("#hero-bg-img")).to_have_attribute("src","assets/hero_bg_dugout.jpg")
    print("OK Выбранный оригинал, загрузка при прокрутке и возврат на главную")


def check_delayed_scan(page, base):
    size = page.viewport_size
    page.set_viewport_size(dict(width=412, height=839))
    page.goto("about:blank")
    pending = []
    page.route("**/archive_plakat13_front.jpg", lambda route: pending.append(route), times=1)
    page.goto(base + "?lang=ru#/archive/arc-plakat-13", wait_until="domcontentloaded")
    scan = page.locator("#archive-main-img")
    zoom = page.locator("#archive-zoom-btn")
    try:
        expect(zoom).to_be_in_viewport(ratio=1)
        # В WebKit fonts.ready может ждать и загрузку намеренно задержанного скана.
        page.evaluate("""async () => {
            await new Promise(requestAnimationFrame);
            await Promise.all([...document.fonts].filter(f => f.status === 'loading').map(f => f.loaded));
        }""")
        assert pending
        page.evaluate("window.dispatchEvent(new Event('online'))")
        assert scan.evaluate("img => !img.complete")
        before = zoom.bounding_box(), scan.bounding_box()
    finally:
        for request in pending:
            request.continue_()
    scan.evaluate("img => img.decode()")
    expect(zoom).to_be_in_viewport(ratio=1)
    for original, loaded in zip(before, (zoom.bounding_box(), scan.bounding_box())):
        assert all(abs(original[k] - loaded[k]) < 1 for k in ("y", "width", "height")), (original, loaded)
    page.set_viewport_size(size)
    print("OK При задержке скана кнопка и размеры изображения остаются на месте")


def check_failed_image(page, base):
    for section, item, filename in (("archive", "arc-plakat-13/back", "archive_plakat13_back.jpg"),
                                    ("vitrine", "vit-bayonet", "vitrine_bayonet.jpg")):
        page.goto("about:blank")
        pattern = "**/" + filename
        page.route(pattern, lambda route: route.abort())
        page.goto(base + f"?lang=ru#/{section}/{item}")
        image = page.locator(f"#{section}-main-img")
        expect(image).to_have_attribute("src", "assets/" + filename)
        assert image.evaluate("img => img.complete && !img.naturalWidth")
        if section == "archive":
            page.locator("#archive-zoom-btn").click()
            viewer = page.locator("#lightbox-img")
            expect(viewer).to_have_js_property("complete", True)
            assert viewer.evaluate("img => !img.naturalWidth")
            page.unroute(pattern)
            page.evaluate("window.dispatchEvent(new Event('online'))")
            viewer.evaluate("img => img.decode()")
            expect(viewer).to_have_attribute("src", "assets/" + filename)
            page.go_back()
        else:
            page.unroute(pattern)
            page.goto(base + "?lang=ru#/visit")
            page.go_back()
        expect(image).to_be_visible()
        image.evaluate("img => img.decode()")
        expect(image).to_have_attribute("src", "assets/" + filename)
    print("OK Повторная загрузка оборота скана, увеличенного изображения и экспоната после сбоя")


def check_shared_language(page, base):
    for lang, other in [("ru", "be"), ("be", "ru")]:
        page.goto(base + "?lang=" + other + "&card=archive/arc-plakat-13")
        page.locator("#archive-side-back").click()
        page.locator("#lang-" + lang).click()
        copied = page.url
        assert copied == base + "?lang=" + lang + "#/archive/arc-plakat-13/back", copied
        # Ссылка важнее ранее выбранного языка получателя.
        page.evaluate("other => localStorage.setItem('gymn14_museum_lang', other)", other)
        tab = page.context.new_page()
        try:
            tab.goto(copied)
            expect(tab.locator("html")).to_have_attribute("lang", lang)
            expect(tab.locator("#archive-main-img")).to_have_attribute("src", "assets/archive_plakat13_back.jpg")
        finally:
            tab.close()
        page.goto(base + "#/memorial/hero-bobrov")
        expect(page).to_have_url(base + "?lang=" + lang + "#/memorial/hero-bobrov")
        expect(page.locator("#hero-modal-name")).to_be_visible()
    print("OK Пересылка карточки сохраняет выбранный язык, документ и сторону скана")


def check_material_routes(page, base):
    urls = [e.text for e in ElementTree.parse("sitemap.xml").iterfind(".//{*}loc")]
    assert len(set(urls)) == len(urls) == 1 + len(list(Path("materials").glob("*/*.html")))
    assert all("/materials/" not in url and "#" not in url for url in urls)
    headings = {"archive": "#archive-item-title", "memorial": "#hero-modal-name",
                "chronicle": "#timeline-title", "vitrine": "#vitrine-item-title"}
    for lang, route, slug in [("ru","archive","arc-plakat-13"), ("be","archive","arc-plakat-13"),
                              ("ru","vitrine","vit-nagrady"),
                              ("ru","memorial","hero-ryzhak"), ("be","chronicle","1942-06")]:
        part = route + "/" + slug
        path = "materials/" + lang + "/" + ("chronicle-" if route=="chronicle" else "") + slug + ".html"
        query = "?lang=" + lang + "&card=" + part
        canonical = urls[0] + query
        assert canonical in urls
        for address in (path, query):
            page.goto(base + address, wait_until="commit")
            expect(page).to_have_url(base + "?lang=" + lang + "#/" + part)
            expect(page.locator("html")).to_have_attribute("lang", lang)
            expect(page.locator(headings[route])).to_be_visible()
            assert page.evaluate("history.state.id") == slug
            expect(page.locator("link[rel=canonical]")).to_have_attribute("href", canonical)
            expect(page.locator(".material-link, a[href*='materials/']")).to_have_count(0)
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    print("OK Старые ссылки и карта сайта открывают карточки на нужном языке")


def run(browser,base):
    errors = []
    context = browser.new_context(viewport=dict(width=390,height=844), has_touch=True,
                                  reduced_motion="reduce",service_workers="block")
    def local(req):
        if req.request.url.startswith(base):
            req.continue_()
        else:
            errors.append(req.request.url)
            req.abort()
    context.route("**/*", local)
    context.on("page",lambda p: p.on("pageerror",lambda e:errors.append(str(e))))
    context.on("response",lambda r:errors.append(r.url) if r.status>=400 else None)
    p = context.new_page()
    p.set_default_timeout(10000)
    try:
        check_delayed_scan(p,base)
        check_failed_image(p,base)
        check_shared_language(p,base)
        check_search(p,base)
        links = p.locator("footer a")
        expect(links).to_have_count(3)
        assert links.evaluate_all("els => els.every(el => el.getBoundingClientRect().height >= 44)")
        check_map(p,base)
        check_recovery(p,base)
        check_map_view(p,base)
        check_chronicle_links(p,base)
        check_linked_scan(p,base)
        check_shelves(p,base)
        check_material_routes(p,base)
    finally:
        context.close()
    assert not errors, errors


if __name__ == "__main__":
    with serve(Path.cwd()) as base, sync_playwright() as pw:
        executable = None if Path(pw.chromium.executable_path).exists() else shutil.which("chromium")
        browser = pw.chromium.launch(executable_path=executable)
        try:
            run(browser, base)
        finally:
            browser.close()

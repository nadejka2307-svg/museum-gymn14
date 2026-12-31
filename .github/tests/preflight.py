"""Локальная проверка сайта перед публикацией: python .github/tests/preflight.py [каталог].

Нужны Python, Playwright и Chromium. Доступ к сети и отправка форм не требуются.
"""
import argparse
import hashlib
import re
import shutil
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright
from links import check_catalog, check_extra_links, check_links


PREFIX = "/museum-gymn14/"
COUNTERS = "#about [data-count]"


class LocalSite(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        # Проверяем те же относительные пути, что и на GitHub Pages.
        if not self.path.startswith(PREFIX):
            return self.send_error(404)
        self.path = "/" + self.path[len(PREFIX):]
        try:
            super().do_GET()
        except (BrokenPipeError, ConnectionResetError):
            # При перезагрузке браузер отменяет загрузку предыдущего изображения.
            pass


@contextmanager
def serve(root):
    handler = partial(LocalSite, directory=str(root))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}{PREFIX}"
        finally:
            server.shutdown()
            thread.join()


def check_startup(browser, base):
    """Контакты доступны при сбое, но не мелькают во время загрузки."""
    page = browser.new_page()
    pending = []
    try:
        page.route(base + "museum.js*", lambda route: pending.append(route), times=1)
        page.goto(base, wait_until="commit")
        page.wait_for_function("""() => document.querySelector('script[src*="museum.js"]')
            && document.querySelector('#main-header') && document.styleSheets.length >= 3""")
        info = page.locator("#static-info")
        expect(info).to_be_hidden()
        pending.pop().abort()
        expect(info.locator("a[href^='tel:']")).to_be_visible()
        expect(info).not_to_contain_text("JavaScript")
        print("OK Загрузка без предупреждений и контакты при сбое скрипта", flush=True)
    finally:
        page.close()


def check_motion(page, base):
    """Смена системного режима без перезагрузки и без отмены ручной паузы."""
    page.goto(base, wait_until="domcontentloaded")
    curtain = page.locator("#museum-curtain")
    calendar = page.locator("#calendar-card-content")
    expect(curtain).to_be_visible()
    page.emulate_media(reduced_motion="reduce")
    expect(curtain).to_be_hidden()
    expect(calendar).to_have_attribute("aria-live", "polite")
    page.emulate_media(reduced_motion="no-preference")
    expect(calendar).to_have_attribute("aria-live", "off")
    expect(curtain).to_be_hidden()
    page.wait_for_function("() => document.getElementById('cal-auto-bar').getBoundingClientRect().width > 0")
    page.locator("#date-pause").click()
    page.emulate_media(reduced_motion="reduce")
    expect(page.locator("#hero-canvas")).to_be_hidden()
    page.emulate_media(reduced_motion="no-preference")
    expect(page.locator("#hero-canvas")).to_be_visible()
    expect(calendar).to_have_attribute("aria-live", "polite")

    page.goto(base + "#/about")
    numbers = page.locator("#about [data-count]")
    numbers.first.evaluate("el => el.scrollIntoView({block:'center',behavior:'instant'})")
    page.wait_for_function(r"""() => [...document.querySelectorAll('#about [data-count]')].some(el => {
        const n = Number(el.textContent.replace(/\s/g, ''));
        return n > 0 && n < Number(el.dataset.count);
    })""")
    page.emulate_media(reduced_motion="reduce")
    page.wait_for_function(r"""() => [...document.querySelectorAll('#about [data-count]')].every(
        el => Number(el.textContent.replace(/\s/g, '')) === Number(el.dataset.count))""")
    page.emulate_media(reduced_motion="no-preference")
    # The flight is tested independently as the first visit in a fresh session.
    page.evaluate("sessionStorage.removeItem('gymn14_museum_intro')")
    page.goto("about:blank")
    print("OK Смена режима движения во время заставки, показа дат и подсчёта", flush=True)


def verify_opening(page, base):
    curtain = page.locator("#museum-curtain")
    page.goto(base, wait_until="domcontentloaded")
    expect(curtain).to_be_visible()
    expect(page.locator("#hero-bg-img")).to_have_attribute("src", "assets/hero_bg_dugout.jpg")
    expect(page.locator(".curtain-star-path")).to_have_css("animation-duration", "1.25s")
    expect(page.locator(".curtain-bar")).to_have_css("animation-duration", "1.85s")
    # Следим за одной и той же эмблемой от заставки до её места в шапке.
    crest = page.locator("#curtain-brand #header-brand .curtain-crest").element_handle()
    start = crest.bounding_box()
    page.wait_for_function("""([crest, start]) => {
        const r = crest.getBoundingClientRect();
        return r.y < start.y - 5 && r.y > 60 && r.width < start.width &&
            getComputedStyle(crest.parentElement).opacity === '1';
    }""", arg=[crest, start])
    expect(curtain).to_be_hidden(timeout=8000)
    expect(page.locator("body")).not_to_have_class(re.compile(".*intro-skipped.*"))
    assert crest.evaluate("""el => {
        const brand = document.querySelector('#header-brand');
        const r = el.getBoundingClientRect();
        const header = document.querySelector('#main-header').getBoundingClientRect();
        return brand.contains(el) && !brand.inert && r.width > 0 &&
            Math.abs(r.y + r.height / 2 - header.height / 2) <= 1 &&
            getComputedStyle(brand).transform === 'none';
    }"""), "Эмблема не заняла своё место в шапке"
    page.reload(wait_until="domcontentloaded")
    expect(curtain).to_be_hidden()
    expect(page.locator("body")).to_have_class(re.compile(".*intro-skipped.*"))
    page.evaluate("sessionStorage.removeItem('gymn14_museum_intro')")
    page.reload(wait_until="domcontentloaded")
    expect(curtain).to_be_visible()
    page.keyboard.press("Escape")
    expect(curtain).to_be_hidden()
    expect(page.locator("#main-header .fullbleed-container #header-brand")).to_be_visible()
    print("OK Перелёт эмблемы в шапку, повторная загрузка и пропуск заставки", flush=True)


def verify_images(page, root):
    # SHA-256 исходников из c7e41d7. Новые материалы можно добавлять без замены оригиналов.
    checksums = Path(__file__).with_name("originals.sha256").read_text("utf-8").splitlines()
    assert checksums, "Нет контрольных сумм исходных файлов"
    for line in checksums:
        expected, name = line.split("  ", 1)
        actual = hashlib.sha256((root / name).read_bytes()).hexdigest()
        assert actual == expected, f"Изменился исходный файл {name}"
    sources = "".join((root / file).read_text("utf-8") for file in
                      ("index.html", "museum-data.js", "museum.js"))
    images = set(re.findall(r"assets/[\w./-]+\.(?:webp|jpe?g|png)", sources))
    assert "assets/thumbs/" not in sources, "Для превью используйте оригиналы"
    assert all(line.split("  ", 1)[1] in images for line in checksums), "Пропала ссылка на оригинал"
    images.update(p.relative_to(root).as_posix() for p in (root / "assets").rglob("*")
                  if p.suffix.lower() in {".jpg", ".jpeg", ".webp", ".png"})
    assert images, "Нет изображений для проверки"
    broken = page.evaluate("""async paths => {
        const bad = [];
        while (paths.length) {
            await Promise.all(paths.splice(0, 4).map(async path => {
                const img = new Image();
                img.src = path;
                try { await img.decode(); } catch { bad.push(path); }
            }));
        }
        return bad;
    }""", sorted(images))
    assert not broken, f"Не открываются изображения: {broken}"
    print(f"OK Проверено изображений — {len(images)}", flush=True)


def navigation(page, target):
    menu = page.locator("#mobile-menu-btn")
    mobile = menu.is_visible()
    if mobile:
        menu.click()
    container = "#mobile-menu" if mobile else "#header-nav-items"
    page.locator(f'{container} [data-nav-page="{target}"]').click()
    expect(page.locator("#" + target)).to_be_visible()
    expect(page.locator("#mobile-menu")).to_be_hidden()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), target


def counters(page, reduced=False):
    expect(page.locator("#about")).to_be_visible()
    page.evaluate("document.fonts.ready")
    numbers = page.locator(COUNTERS)
    targets = numbers.evaluate_all("els => els.map(el => Number(el.dataset.count))")
    assert targets and min(targets) > 0, targets

    def values():
        return numbers.evaluate_all(r"els => els.map(el => Number(el.innerText.replace(/\s/g,'')))")

    if reduced:
        assert values() == targets, "При сокращённом движении сразу должны быть видны итоги"
        return

    expect(numbers.first).not_to_be_in_viewport()
    # Пропускаем полную длительность анимации, пока карточки ниже экрана.
    # Закончить подсчёт до прокрутки было исходной регрессией.
    page.wait_for_function("t => performance.now() - t >= 1600", arg=page.evaluate("performance.now()"))
    assert values() == [0] * len(targets), "Счётчики стартовали вне экрана"
    # Наблюдаем изменения непосредственно в браузере, чтобы не ловить один
    # фиксированный момент с машины, на которой запущен тест.
    numbers.evaluate_all(r"""els => {
        window.countedOnScreen = els.map(() => false);
        const cards = els.map(el => el.closest('.stat-plaque-dark'));
        const grid = cards[0].parentElement;
        const geometry = () => {
            const top = grid.getBoundingClientRect().top;
            return cards.map((card, i) => {
                const box = card.getBoundingClientRect();
                return [box.top - top, box.height, els[i].offsetHeight, els[i].scrollHeight];
            });
        };
        const initial = JSON.stringify(geometry());
        window.statsStable = true;
        const observer = new MutationObserver(() => {
            if (JSON.stringify(geometry()) !== initial) window.statsStable = false;
            els.forEach((el,i) => {
                const rect = el.getBoundingClientRect();
                if (el.scrollWidth > el.clientWidth) window.statsStable = false;
                const n = Number(el.innerText.replace(/\s/g,''));
                if (rect.bottom > 0 && rect.top < innerHeight && n > 0 && n < Number(el.dataset.count)) {
                    window.countedOnScreen[i] = true;
                }
            });
        });
        els.forEach(el => observer.observe(el, {childList:true, characterData:true, subtree:true}));
        window.countObserverForTest = observer;
        grid.scrollIntoView({block:'center', behavior:'instant'});
    }""")
    if page.evaluate("matchMedia('(hover: hover)').matches"):
        numbers.first.hover()
    page.wait_for_function(r"""selector => [...document.querySelectorAll(selector)].every(
        el => Number(el.innerText.replace(/\s/g,'')) === Number(el.dataset.count))""", arg=COUNTERS)
    observed = page.evaluate("() => { countObserverForTest.disconnect(); return countedOnScreen; }")
    assert page.evaluate("statsStable"), "Карточки сдвинулись или число не помещается во время подсчёта"
    assert all(observed), f"Нет промежуточных значений в видимой области: {observed}"
    assert values() == targets


def reveal(page):
    # На первом экране действует переход страницы. Детали ниже анимируются по прокрутке.
    navigation(page, "exposition")
    page.locator('[data-hall-idx="2"]').click()
    expect(page.locator("#section-page-view")).to_be_visible()
    fact = page.locator("#sec-keyfacts li").first
    expect(fact).not_to_be_in_viewport()
    page.evaluate("""() => {
        window.museumReveals = [];
        document.addEventListener('animationstart', e => {
            if (e.animationName === 'museumDetailIn') window.museumReveals.push(e.target);
        });
        return new Promise(done => requestAnimationFrame(() => requestAnimationFrame(() => done(true))));
    }""")
    fact.evaluate("el => el.scrollIntoView({block:'center',behavior:'instant'})")
    page.wait_for_function("() => museumReveals.includes(document.querySelector('#sec-keyfacts li'))")
    expect(fact).to_have_css("opacity", "1")
    print("OK Появление исторических фактов при прокрутке", flush=True)



def check_motion_controls(page, mobile):
    """Повторная навигация не должна обрывать фокус или блокировать наведение."""
    navigation(page, "chronicle")
    selected = page.locator('#timeline-years [aria-pressed="true"]')
    selected.focus()
    original = selected.element_handle()
    page.keyboard.press("ArrowRight")
    expect(selected).to_be_focused()
    expect(selected).not_to_have_attribute("data-tl-idx", original.get_attribute("data-tl-idx"))
    page.keyboard.press("ArrowLeft")
    assert original.evaluate("button => button === document.activeElement")
    navigation(page, "collections")
    if not mobile:
        card = page.locator("#collection-grid .museum-card").first
        card.evaluate("el => Promise.all(el.getAnimations().map(a => a.finished.catch(() => {})))")
        card.hover(position={"x": 50, "y": 60})
        expect(card).to_have_css("transform", re.compile(r"^matrix3d\("))
        page.mouse.move(4, 4)
        expect(card).to_have_css("transform", "none")
    page.emulate_media(reduced_motion="reduce")
    expect(page.locator("#collection-grid .museum-card").first).to_have_css("opacity", "1")
    print("OK Фокус при смене дат и поведение карточек после анимации", flush=True)


def search(page, lang):
    field = page.locator("#museum-search-input")
    page.keyboard.press("Control+k")
    expect(field).to_be_focused()
    options = page.locator("[data-search-type]")
    field.fill("неттакогоэкспоната9999999")
    expect(options).to_have_count(0)
    field.fill("1942")
    assert options.count() > 1
    field.press("ArrowUp")
    expect(options.last).to_have_attribute("aria-selected", "true")
    field.press("ArrowDown")
    expect(options.first).to_have_attribute("aria-selected", "true")
    # Запрос на другом языке должен открывать карточку на языке интерфейса.
    field.fill("Гулевіч" if lang == "ru" else "Гулевич")
    page.locator('[data-search-type="memorial"][data-search-id="hero-gulevich"]').click()
    expect(page.locator("#hero-modal-name")).to_contain_text("Гулевич" if lang == "ru" else "Гулевіч")
    page.keyboard.press("Escape")
    expect(page.locator("#hero-detail-modal")).to_be_hidden()


def gallery(page, lang):
    find = page.locator
    zoom, fit = ("Крупным планом", "Вписать в окно") if lang == "ru" else ("Буйным планам", "Упісаць у акно")
    navigation(page, "exposition")
    find("[data-hall-idx]").first.click()
    expect(find("#section-page-view")).to_be_visible()
    initial = find("#sec-1941-title").inner_text()
    find("#sec-next-btn").click()
    expect(find("#sec-1941-title")).not_to_have_text(initial)
    page.go_back()
    expect(find("#sec-1941-title")).to_have_text(initial)
    for view, short, collection in [("archive", "arc", "col-2"), ("vitrine", "vit", "col-4")]:
        find(f'[data-sec-col-id="{collection}"]').click()
        expect(find("#" + view + "-page-view")).to_be_visible()
        tabs = find(f"[data-{short}-filter]")
        cards = find(f"[data-{short}-id]")
        total = cards.count()
        tabs.nth(1).click()
        expect(tabs.nth(1)).to_have_attribute("aria-pressed", "true")
        assert 0 < cards.count() < total, f"Не работает фильтр {view}"
        tabs.first.click()
        expect(cards).to_have_count(total)
        cards.first.click()
        main = find(f"#{view}-main-img")
        if view == "archive":
            front = main.get_attribute("src")
            find("#archive-side-back").click()
            expect(main).not_to_have_attribute("src", front)
        src = main.get_attribute("src")
        show = find(f"#{view}-zoom-btn")
        expect(show).to_have_text(zoom)
        expect(show).to_have_accessible_name(re.compile(zoom, re.I))
        show.click()
        img = find("#lightbox-img")
        expect(img).to_be_visible()
        expect(img).to_have_attribute("src", src)
        img.evaluate("el => el.decode()")
        reset = find("#lb-zoom-reset")
        expect(reset).to_have_text(fit)
        expect(reset).to_have_accessible_name(fit)
        if page.evaluate("matchMedia('(any-pointer: fine) and (min-width: 640px)').matches"):
            expect(find('[data-i18n="lbClickHint"]')).to_be_visible()
            img.dblclick()
            expect(find("#lb-zoom-level")).to_have_text("250%")
            expect(find('[data-i18n="lbPanHint"]')).to_be_visible()
            reset.click()
            expect(find("#lb-zoom-level")).to_have_text("100%")
        find("#lb-zoom-in").click()
        expect(find("#lb-zoom-level")).not_to_have_text("100%")
        page.keyboard.press("0")
        expect(find("#lb-zoom-level")).to_have_text("100%")
        find("#lb-next-btn").click()
        expect(img).not_to_have_attribute("src", src)
        page.keyboard.press("Escape")
        expect(show).to_be_focused()
        find(f"#{view}-back-btn").click()
        expect(find("#sec-1941-title")).to_have_text(initial)
        expect(find("#section-page-view")).to_be_visible()


def typography(page, base, lang):
    """Проверка наборных правил и смены подписей при увеличении карты."""
    previous = page.viewport_size
    try:
        page.set_viewport_size({"width": 390, "height": 844})
        page.goto(base + "#/about")
        text = page.locator('[data-i18n-html="aboutP1"]')
        expect(text).to_be_visible()
        page.evaluate("document.fonts.ready")
        date, founder = ("28\u00a0октября", "К.\u00a0А.\u00a0Писарика") if lang == "ru" else (
            "28\u00a0кастрычніка", "К.\u00a0А.\u00a0Пісарыка")
        assert date in text.text_content() and founder in text.text_content()
        assert text.evaluate("p => parseFloat(getComputedStyle(p).fontSize) >= 17")
        assert page.locator('#open-booking-visit').evaluate("b => getComputedStyle(b).textTransform === 'none'")
        page.goto(base + "#/chronicle/1941")
        svg = page.locator("#brigade-svg-map")
        sheet = page.locator("#atlas-sheet")
        expect(page.locator("#geo-vectors")).to_have_attribute("data-ready", "yes")
        expect(svg.locator("[data-map-id]")).to_have_count(14)
        expect(svg.locator("#districts .district-line")).to_have_count(5)
        expect(svg.locator("#districts [data-shared]")).to_have_count(3)
        expect(svg).to_have_attribute("data-labels", "overview")
        expect(sheet).to_have_attribute("data-whole", "true")
        capital = svg.locator(".place-minsk")
        assert capital.evaluate("""el => {
            const m = el.getScreenCTM();
            return parseFloat(getComputedStyle(el).fontSize) * Math.hypot(m.a, m.b) >= 11.5;
        }""")
        expect(svg.locator("#geo-names .historic-name").first).to_be_visible()
        for _ in range(2):
            page.locator("#bmap-zoom-in").click()
        expect(svg).to_have_attribute("data-labels", "towns")
        expect(sheet).to_have_attribute("data-whole", "false")
        expect(capital).to_be_visible()
        for _ in range(2):
            page.locator("#bmap-zoom-in").click()
        expect(svg).to_have_attribute("data-labels", "detail")
        expect(sheet).to_have_attribute("data-synoptic", "false")
        page.locator("#bmap-zoom-in").click()
        expect(page.locator("#geo-tiles [data-tile]").first).to_be_visible()
        page.locator("#bmap-zoom-reset").click()
        expect(svg).to_have_attribute("data-labels", "overview")
        expect(sheet).to_have_attribute("data-whole", "true")
        expect(page.locator("#atlas-error")).to_be_hidden()
    finally:
        page.set_viewport_size(previous)
    print("OK Переносы, размеры текста и адаптивные подписи карты", flush=True)


def reading_layout(page, base):
    """Проверяем реальный размер текста и границы элементов после загрузки шрифтов."""
    original = page.viewport_size
    for width, height, scale in [(320, 640, 100), (320, 640, 150), (320, 640, 200), (568, 268, 100),
                                 (1024, 768, 100), (1366, 768, 100)]:
        page.set_viewport_size({"width": width, "height": height})
        page.evaluate("scale => document.documentElement.style.fontSize = scale + '%'", scale)
        for route, selector in [
            ("", "#hero-description"),
            ("section/1", "#sec-paragraphs p"),
            ("archive/arc-cert-bobrov", "#archive-item-desc"),
            ("vitrine/vit-radio", "#vitrine-item-desc"),
            ("memorial/hero-bobrov", ".hero-fs-bio"),
        ]:
            page.goto(base + "#/" + route)
            expect(page.locator(selector).first).to_be_visible()
            page.evaluate("document.fonts.ready")
            problems = page.evaluate("""selector => {
                const errors = [];
                if (document.documentElement.scrollWidth > innerWidth) errors.push('горизонтальная прокрутка');
                for (const el of document.querySelectorAll(selector)) {
                    const css = getComputedStyle(el);
                    const size = parseFloat(css.fontSize);
                    if (size < 16 || parseFloat(css.lineHeight) < size * 1.45)
                        errors.push([selector, css.fontSize, css.lineHeight]);
                }
                for (const el of document.querySelectorAll(selector + ', .record-link')) {
                    if (!el.getClientRects().length) continue;
                    const box = el.getBoundingClientRect();
                    if (box.left < -1 || box.right > innerWidth + 1 || el.scrollWidth > el.clientWidth + 1)
                        errors.push(['обрезан элемент', el.textContent.trim().slice(0, 40)]);
                }
                return errors;
            }""", selector)
            assert not problems, (page.url, width, height, scale, problems)
            if route.startswith("memorial/"):
                # У ссылки в конце биографии нижняя панель не должна перехватывать касание.
                source = page.locator('#hero-modal-body a[target="_blank"]')
                page.locator(".hero-fs-content, .hero-fs-main").evaluate_all("""els => {
                    for (const el of els) {
                        if (getComputedStyle(el).overflowY === 'auto') el.scrollTop = el.scrollHeight;
                    }
                }""")
                expect(source).to_be_in_viewport(ratio=0.95)
                assert source.evaluate("""el => el.getBoundingClientRect().bottom <=
                    el.closest('.hero-fs-main').getBoundingClientRect().bottom + 1"""), (width, height)
                source.click(trial=True)
    page.evaluate("document.documentElement.style.removeProperty('font-size')")
    page.set_viewport_size(original)
    print("OK Текст и ссылки на узком экране, в альбомной ориентации, на планшете и компьютере", flush=True)


def exercise(browser, root, base, width, height, lang):
    errors = []

    def local_only(route):
        req = route.request
        if req.url.startswith(base) and req.method == "GET":
            return route.continue_()
        errors.append(f"Запрещён запрос {req.method} {req.url}")
        route.abort()

    mobile = width < 600
    ctx = browser.new_context(viewport={"width": width, "height": height}, is_mobile=mobile,
                              has_touch=mobile, reduced_motion="no-preference", service_workers="block")
    ctx.route("**/*", local_only)
    page = ctx.new_page()
    page.set_default_timeout(10000)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
    page.on("response", lambda r: errors.append(f"{r.status} {r.url}") if r.status >= 400 else None)
    find = page.locator
    try:
        print(f"Проверяется {lang}, {width}×{height}", flush=True)
        check_motion(page, base)
        verify_opening(page, base)
        page.goto(base + "#/about")
        expect(find("body.app-ready")).to_be_visible()
        expect(find("html")).to_have_attribute("lang", "be")
        find("#lang-ru").click()
        expect(find("html")).to_have_attribute("lang", "ru")
        if lang == "be":
            find("#lang-be").click()
        page.reload()
        expect(find("html")).to_have_attribute("lang", lang)
        counters(page)
        expect(find("#about .stat-kicker")).to_contain_text(["01 /", "02 /", "03 /", "04 /"])
        expect(find("#search-guide-modal ol li > span")).to_have_text(["01", "02", "03"])
        navigation(page, "exposition")
        expect(find('[data-i18n="expoLabel"]')).to_contain_text("03 /")
        page.go_back()
        if not mobile:
            # Раньше шестизначное число занимало вторую строку при увеличении шрифта.
            page.evaluate("document.documentElement.style.fontSize = '125%'")
        counters(page)
        if not mobile:
            page.evaluate("document.documentElement.style.removeProperty('font-size')")
        reveal(page)
        check_motion_controls(page, mobile)
        expect(find("#collection-grid [data-col-id]")).to_contain_text(["ФОНД-01", "ФОНД-02", "ФОНД-03"])
        navigation(page, "about")
        counters(page, reduced=True)
        print("OK Счётчики при прокрутке, возврате и сокращённом движении", flush=True)
        if not mobile:
            verify_images(page, root)
        search(page, lang)
        gallery(page, lang)
        check_extra_links(page, base, lang)
        check_catalog(page, base, lang)
        typography(page, base, lang)
        reading_layout(page, base)
        check_links(page, base, lang)
        navigation(page, "chronicle")
        title = find("#timeline-title").inner_text()
        find("#tl-next-btn").click()
        expect(find("#timeline-title")).not_to_have_text(title)
        select = find("#bmap-point-select")
        select.select_option(index=1)
        expect(find("#bmap-point-title")).to_be_visible()
        navigation(page, "dugout")
        point = find("[data-hotspot]").first
        point.click()
        expect(point).to_have_attribute("aria-pressed", "true")
        navigation(page, "visit")
        find("#open-booking-visit").click()
        expect(find("#booking-modal")).to_be_visible()
        page.keyboard.press("Escape")
        expect(find("#booking-modal")).to_be_hidden()
        expect(find("#open-booking-visit")).to_be_focused()
    finally:
        ctx.close()
        if errors:
            print("\n".join(errors), flush=True)
    assert not errors, errors
    print("OK Навигация, поиск, просмотр экспозиции, карта и контакты", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, nargs="?", default=Path("."))
    root = parser.parse_args().root.resolve()
    if not (root / "index.html").is_file():
        parser.error(f"Не найден {root / 'index.html'}")
    with serve(root) as base, sync_playwright() as pw:
        binary = None if Path(pw.chromium.executable_path).exists() else shutil.which("chromium")
        browser = pw.chromium.launch(executable_path=binary)
        try:
            check_startup(browser, base)
            exercise(browser, root, base, 1366, 768, "ru")
            exercise(browser, root, base, 390, 844, "be")
        finally:
            browser.close()


if __name__ == "__main__":
    main()

"""Проверки исправлений аудита на локальном сайте без внешних запросов."""
from pathlib import Path
import shutil
from urllib.parse import urlsplit
from xml.etree import ElementTree

from playwright.sync_api import expect, sync_playwright
from preflight import serve


def check_search(page, base):
    field = page.locator("#museum-search-input")
    for lang in ("be", "ru"):
        page.goto(base + "?lang=" + lang + "#/chronicle")
        expect(page.locator("html")).to_have_attribute("lang", lang)
        page.locator("#open-museum-search").click()
        event = page.locator('[data-search-type="chronicle"][data-search-id="1942-06"]')
        visit = page.locator('[data-search-type="visit"]')
        for word in ("Васнецова", "Васняцова", "контакты", "экскурсия", "запіс"):
            field.fill(word)
            expect(visit).to_have_count(1)
        for word in ("Будай", "Свинцом и словом", "19.06.1942", "1942-06-19", "Ребрин"):
            field.fill(word)
            expect(event).to_have_count(1)
        event.click()
        expect(page.locator("#chron-reading blockquote")).to_be_visible()
        expect(page.locator("#chron-reading blockquote")).to_contain_text("Ребрин")
        page.locator("#open-museum-search").click()
        field.fill("Васняцова")
        visit.click()
        expect(page.locator("#visit")).to_be_visible()
    print("OK Поиск по воспоминаниям, библиографии, датам и адресам")


def check_map(page, base):
    page.goto(base + "#/chronicle/1944-06")
    select = page.locator("#bmap-point-select")
    expect(select).to_have_value("kolosovo")
    select.select_option("negoreloe")
    link = base + "#/chronicle/1944-06/negoreloe"
    expect(page).to_have_url(link)
    page.locator("#lang-be").click()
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
        expect(tab).to_have_url(base + "#/chronicle/1944-06")
        tab.goto(base + "#/chronicle")
        tab.locator("#bmap-point-select").select_option("dzerzhinsk")
        expect(tab).to_have_url(base + "#/chronicle/1941/dzerzhinsk")
    finally:
        tab.close()

    tools = page.locator(".atlas-tools")
    for lang in ("be", "ru"):
        page.locator("#lang-" + lang).click()
        for w in (320, 390, 768):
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
                expect(page.locator("#atlas-districts")).to_have_accessible_name(
                    "Отряды" if lang == "ru" else "Атрады")
        page.evaluate("document.documentElement.style.fontSize=''")
    page.set_viewport_size(dict(width=390,height=844))
    page.locator("#atlas-expand").click()
    expect(page.locator("#atlas-dialog")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator("#atlas-dialog")).to_be_hidden()
    print("OK Ссылки на точки карты, возврат, язык, размер текста от 100 до 200%")


def check_vitrine(page, base):
    requests = []
    page.on("request", lambda req: requests.append(urlsplit(req.url).path.rsplit("/",1)[-1]))
    page.goto(base + "?lang=ru#/vitrine")
    image = page.locator("#vitrine-main-img")
    image.evaluate("el=>el.decode()")
    page.wait_for_load_state("networkidle")
    assert "hero_bg_dugout.jpg" not in requests
    first = image.get_attribute("src").split("/")[-1]
    assert set(f for f in requests if f.startswith("vitrine_")) == {first}, requests
    for idx in [0, 1, -1]:
        target = page.locator("#vitrine-shelf-grid img").nth(idx)
        target.scroll_into_view_if_needed()
        expect(target).to_have_attribute("src")
        target.evaluate("el=>el.decode()")
    page.locator("[data-vit-id]").last.click()
    assert image.get_attribute("src") != "assets/" + first
    page.goto(base + "#/")
    expect(page.locator("#hero-bg-img")).to_have_attribute("src","assets/hero_bg_dugout.jpg")
    print("OK Выбранный оригинал, загрузка при прокрутке и возврат на главную")


def check_reading(page, base):
    urls = [e.text for e in ElementTree.parse("sitemap.xml").iterfind(".//{*}loc")]
    assert len(set(urls)) == len(urls) == 1 + len(list(Path("materials").glob("*/*.html")))
    for lang, route, slug in [("ru","vitrine","vit-nagrady"), ("be","archive","arc-plakat-13"),
                              ("ru","memorial","hero-ryzhak"), ("be","chronicle","1942-06")]:
        part = route + "/" + slug
        path = "materials/" + lang + "/" + ("chronicle-" if route=="chronicle" else "") + slug + ".html"
        page.goto(base + "?lang=" + lang + "#/" + part)
        expect(page.locator("#"+route+"-material")).to_have_attribute("href",path)
        page.goto(base+path)
        expect(page.locator("h1")).to_be_visible()
        assert page.locator("link[rel=canonical]").get_attribute("href") in urls
        assert page.locator("h1").inner_text() in page.title()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert page.locator("main p").first.evaluate("el => el.offsetWidth > innerWidth * .75")
        page.locator("main .view").click()
        expect(page).to_have_url(base + "#/" + part)
        expect(page.locator("html")).to_have_attribute("lang",lang)
    print("OK Постоянные страницы, языковые версии, карта сайта и старые адреса")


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
        check_search(p,base)
        check_map(p,base)
        check_vitrine(p,base)
        check_reading(p,base)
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

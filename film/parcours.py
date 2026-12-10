"""Film de la démo Educate : une question et sa réponse avec ses pages, la relance après une question vague,
« not in the data », le registre des 72 questions et le tableau, la mémoire estimée, puis les sources."""
import os
LIEN = os.environ.get("FILM_LIEN", "http://127.0.0.1:8791/index.html")
NAVIGATEUR = {"channel": None, "args": ["--lang=en-US"]}
LARGEUR, HAUTEUR = 1280, 720


async def attend(pg, sel, mot, n=60):
    loc = pg.locator(sel)
    for _ in range(n):
        if await loc.count() and mot in await loc.first.inner_text():
            return
        await pg.wait_for_timeout(100)
    raise RuntimeError(f"« {mot} » ne s'affiche pas dans {sel}")


async def parcours(f):
    pg = f.pg
    await f.pause(.8)
    f.marque("intro")
    await f.vers(pg.locator("h1"), 1100, fx=.3, fy=.3)
    await f.pause(.5)
    await f.vers(pg.locator(".lede"), 1300, fx=.6, fy=.5)
    await f.fin_replique("intro", marge=.4)

    f.marque("enregistre")
    await f.amene(pg.locator("#ask-title"), 40, 1400)
    await f.vers(pg.locator(".recorded"), 1000, fx=.35, fy=.3)
    await f.pause(.3)
    await f.vers(pg.locator(".recorded"), 1800, fx=.6, fy=.85)
    await f.fin_replique("enregistre", marge=.4)

    f.marque("question")
    await f.vers(pg.locator("#tab-answer .case-q"), 900, fx=.5, fy=.4)
    await f.fin_replique("question", marge=.3)

    f.marque("reponse")
    await f.amene(pg.locator("#slip .slip-q"), 40, 1300)
    await f.vers(pg.locator("#slip .big"), 700, fx=.6)
    await f.pause(.4)
    await f.vers(pg.locator("#slip .names li").nth(5), 900, fx=.4)
    await f.pause(.3)
    await f.vers(pg.locator("#map"), 1000, fx=.45, fy=.25)
    await f.vers(pg.locator("#map"), 1600, fx=.62, fy=.3)
    await f.fin_replique("reponse", marge=.4)

    f.marque("source")
    await f.vers(pg.locator("#slip .fields dd").nth(1), 900, fx=.3, fy=.3)
    await f.pause(.5)
    await f.vers(pg.locator("#slip .fields dd").nth(3).locator("a").nth(2), 1000, fx=.5, fy=.6)
    await f.fin_replique("source", marge=.4)

    f.marque("vague")
    await f.amene(pg.locator(".cases"), 60, 1300)
    await f.clique(pg.locator("#tab-clarify"), 900, fx=.3)
    await attend(pg, "#slip", "The code asks back")
    await f.vers(pg.locator("#slip .ask-back"), 900, fx=.6)
    await f.fin_replique("vague", marge=.3)

    f.marque("relance")
    await f.clique(pg.locator("#slip .opt").first, 900, fx=.4)
    await attend(pg, "#slip", "Answered after asking back")
    await f.amene(pg.locator("#slip .slip-q"), 60, 1000)
    await f.vers(pg.locator("#slip .big"), 600, fx=.6)
    await f.pause(.3)
    await f.vers(pg.locator("#slip .fields dd").nth(3), 900, fx=.6, fy=.4)
    await f.fin_replique("relance", marge=.4)

    f.marque("limite")
    await f.amene(pg.locator(".cases"), 60, 1100)
    await f.clique(pg.locator("#tab-limit"), 800, fx=.3)
    await attend(pg, "#slip", "Not in the data")
    await f.vers(pg.locator("#slip .stamp"), 700, fx=.5)
    await f.pause(.3)
    await f.vers(pg.locator("#slip .alt"), 900, fx=.4)
    await f.fin_replique("limite", marge=.4)

    f.marque("registre")
    await f.amene(pg.locator("#bench-title"), 30, 1600)
    await f.pause(.2)
    await f.amene(pg.locator("#register"), 40, 1200)
    await f.vers(pg.locator(".reg-row .cells").first, 1000, fx=.3, fy=.5)
    await f.pause(.2)
    await f.vers(pg.locator(".reg-row .cells").nth(3), 900, fx=.7, fy=.5)
    await f.fin_replique("registre", marge=.3)

    f.marque("detail")
    await f.clique(pg.locator(".reg-row").first.locator(".cell.wrong").first, 900)
    await attend(pg, "#detail", "Expected")
    await f.amene(pg.locator("#detail"), 110, 1100)
    await f.vers(pg.locator("#detail p").nth(1), 700, fx=.3)
    await f.pause(.3)
    await f.vers(pg.locator("#detail summary"), 800, fx=.1)
    await f.fin_replique("detail", marge=.3)

    f.marque("tableau")
    await f.amene(pg.locator("#tally"), 40, 1400)
    await f.vers(pg.locator("#tally tbody tr").first.locator("td").nth(1), 900, fx=.8)
    await f.pause(.3)
    await f.vers(pg.locator("#tally tbody tr").nth(3).locator("td").nth(1), 900, fx=.8)
    await f.fin_replique("tableau", marge=.4)

    f.marque("memoire")
    await f.amene(pg.locator("#fit-title"), 40, 1600)
    await f.vers(pg.locator("#bars .bar").first, 900, fx=.4)
    await f.pause(.3)
    await f.vers(pg.locator("#bars .bar").nth(1), 800, fx=.5)
    await f.fin_replique("memoire", marge=.4)

    f.marque("fin")
    await f.amene(pg.locator(".foot"), 480, 1400)
    await f.vers(pg.locator(".foot .sources"), 900, fx=.4, fy=.3)
    await f.pause(.3)
    await f.vers(pg.locator(".foot .sources"), 700, fx=.6, fy=.75)
    await f.fin_replique("fin", marge=.9)
    await f.pause(.6)


def plan(M, V):
    return [(0, M["stop"], None)]

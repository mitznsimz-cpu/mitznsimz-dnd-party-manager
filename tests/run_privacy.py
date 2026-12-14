#!/usr/bin/env python3
"""Privacy checks: nothing leaves the computer until the person agrees.

Ported from the Encounter Tracker's tests/run-privacy.js (v1.124). Every request a
page makes is recorded, and anything that isn't the file itself (or data built into
it) counts as going online. Open5e and jsDelivr are stood in for (answered locally),
so the test needs no network and proves only what the app tries to reach.

  * Built in: no font service in the file, the font licence travels with it, and
    shop links go to mitznsimz.co.uk.
  * First visit: the notice is shown and nothing at all is fetched.
  * Escape leaves it undecided: asked again next time.
  * "Not now" is remembered: pop-ups and Reference searches fetch nothing, and
    offer a one-off lookup that fetches only when clicked.
  * "I understand and agree" lets lookups run; 🌐 shows the answer and turns it off.
  * Picking a PDF asks before the pdf.js reader is downloaded; Cancel fetches nothing.
  * The journal floater stays wholly on screen, minimised or not.

    python3 tests/run_privacy.py
"""
import json, os, pathlib, subprocess, sys, tempfile
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
TMP = pathlib.Path(tempfile.mkdtemp(prefix='pm-privacy-'))
SEEDED = TMP / 'seeded.html'
subprocess.run([sys.executable, str(ROOT / 'tools' / 'build.py'), '--seed', str(ROOT / 'tests' / 'fixtures' / 'party.json'), '--out', str(SEEDED)], check=True, capture_output=True)
subprocess.run([sys.executable, str(ROOT / 'tools' / 'build.py')], check=True, capture_output=True)
PROD = ROOT / 'index.html'
FAKE_PDF = TMP / 'sheet.pdf'; FAKE_PDF.write_bytes(b'%PDF-1.4\n%%EOF\n')

results = []
def check(name, ok, detail=''):
    results.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + name + (f'  [{str(detail)[:300]}]' if detail and not ok else ''))

SPELL = {"count": 1, "results": [{"name": "Healing Word", "level": 1, "desc": "A creature regains hit points equal to 1d4 + your spellcasting ability modifier.", "document": {"key": "srd-2014"}}]}
EMPTY = {"count": 0, "results": []}
FIGHTER, BARD = 'brand-ashcroft', 'tilly-merrowbuck'

with sync_playwright() as pw:
    b = pw.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox'])

    def fresh(consent=None, width=1400, height=900):
        ctx = b.new_context(viewport={'width': width, 'height': height})
        outside = []
        ctx.on('request', lambda r: outside.append(r.url) if not r.url.split(':')[0] in ('file', 'data', 'blob', 'about') else None)
        ctx.route('https://api.open5e.com/**', lambda r: r.fulfill(json=SPELL if 'Healing' in r.request.url else EMPTY))
        ctx.route('https://cdn.jsdelivr.net/**', lambda r: r.fulfill(status=404, body=''))
        if consent is not None:
            ctx.add_init_script(f"for (const ns of ['partymgr_', 'partymgr_dev_']) localStorage.setItem(ns + 'online_v1', JSON.stringify({{ok: {str(consent).lower()}, at: '2026-01-01T00:00:00Z'}}))")
        pg = ctx.new_page(); errs = []
        pg.on('pageerror', lambda e: errs.append(str(e)))
        return ctx, pg, outside, errs
    o5 = lambda urls: [u for u in urls if 'open5e' in u]
    notice = lambda pg: pg.locator('#modal [data-act="onlineyes"]').count() == 1 and pg.is_visible('#scrim.open')
    consent = lambda pg: pg.evaluate("(() => { const v = onlineConsent(); return v ? v.ok : null; })()")

    print('Built in')
    html = PROD.read_text()
    check('no font service in the file (fonts are built in)', 'fonts.googleapis.com' not in html and 'fonts.gstatic.com' not in html and "@font-face{font-family:'Cinzel'" in html)
    check('font licence travels with the fonts', 'SIL Open Font License, Version 1.1' in html and 'The Cinzel Project Authors' in html and 'The Crimson Pro Project Authors' in html and (ROOT / 'LICENSE-FONTS.txt').exists())
    check('shop links go to mitznsimz.co.uk', 'https://mitznsimz.co.uk' in html and 'https://mitznsimz.com' not in html)

    print('First visit')
    ctx, pg, out, errs = fresh()
    pg.goto(PROD.as_uri()); pg.wait_for_timeout(800)
    check('the notice is shown, as a welcome on an empty device', notice(pg) and 'Welcome to the Party Manager' in pg.inner_text('#modal'))
    check('nothing at all is fetched', out == [], out)
    check('the fonts are the built-in ones', pg.evaluate("document.fonts.check('16px Cinzel')"))
    pg.keyboard.press('Escape'); pg.wait_for_timeout(100)
    check('Escape leaves it undecided', consent(pg) is None)
    pg.reload(); pg.wait_for_timeout(500)
    check('so it is asked again next time', notice(pg))
    pg.click('#modal [data-act="onlineno"]')
    check('"Not now" is remembered', consent(pg) is False)
    pg.reload(); pg.wait_for_timeout(500)
    check('and not asked again', not pg.is_visible('#scrim.open'))
    check('still nothing fetched', out == [], out)
    check('no page errors', not errs, errs); ctx.close()

    print('Lookups off')
    ctx, pg, out, errs = fresh(consent=False)
    pg.goto(SEEDED.as_uri()); pg.wait_for_timeout(500)
    hw = pg.evaluate(f"charById('{BARD}').spells.find(s => s.name === 'Healing Word').id")
    pg.evaluate(f"spellModal('{BARD}', '{hw}')"); pg.wait_for_timeout(400)
    check('a spell pop-up fetches nothing and says why', o5(out) == [] and 'Online lookups are off' in pg.inner_text('#modal'), (out, pg.inner_text('#modal')[:200]))
    check('it still works out the cast rows from the sheet', 'Cast at' in pg.inner_text('#modal'))
    pg.click('#modal [data-act="o5once"]'); pg.wait_for_function("() => document.getElementById('modal').textContent.includes('Open5e · srd-2014')", timeout=5000)
    check('"just this once" fetches that lookup only', len(o5(out)) >= 1 and consent(pg) is False, out)
    n = len(o5(out))
    it = pg.evaluate(f"charById('{FIGHTER}').inventory[0].id")
    pg.evaluate("O5 = {}"); pg.evaluate(f"itemModal('{FIGHTER}', '{it}')"); pg.wait_for_timeout(400)
    check('the next pop-up asks again (nothing fetched)', len(o5(out)) == n and 'Online lookups are off' in pg.inner_text('#modal'), out[n:])
    pg.keyboard.press('Escape')
    pg.click('header [data-act="reference"]'); pg.fill('#refQ', 'healing'); pg.wait_for_timeout(600)
    check('Reference search fetches nothing and offers a one-off search', len(o5(out)) == n and pg.locator('#refBody [data-act="o5once"]').count() == 1)
    pg.click('#refBody [data-act="o5once"]'); pg.wait_for_timeout(600)
    check('which then searches', len(o5(out)) > n)
    pg.keyboard.press('Escape')
    pg.click('header [data-act="online"]')
    check('🌐 shows the current answer', 'Right now: off' in pg.inner_text('#modal'))
    pg.click('#modal [data-act="onlineyes"]')
    check('and turns lookups on', consent(pg) is True and 'On' in pg.inner_text('#onlineBtn'))
    n = len(o5(out)); pg.evaluate("O5 = {}"); pg.evaluate(f"spellModal('{BARD}', '{hw}')"); pg.wait_for_timeout(600)
    check('after agreeing, pop-ups look things up', len(o5(out)) > n)
    pg.keyboard.press('Escape'); pg.click('header [data-act="online"]'); pg.click('#modal [data-act="onlineno"]')
    check('and it can be turned off again', consent(pg) is False)
    check('no page errors', not errs, errs); ctx.close()

    print('PDF reader')
    ctx, pg, out, errs = fresh(consent=True)
    pg.goto(SEEDED.as_uri()); pg.wait_for_timeout(400)
    pg.click('header [data-act="menu"]')
    with pg.expect_file_chooser() as fc: pg.click('#modal [data-act="importUpdate"]')
    fc.value.set_files(str(FAKE_PDF)); pg.wait_for_selector('#modal [data-act="pdfyes"]')
    check('picking a PDF asks before downloading the reader', 'jsDelivr' in pg.inner_text('#modal') and not [u for u in out if 'jsdelivr' in u])
    pg.click('#modal [data-act="pdfno"]'); pg.wait_for_timeout(300)
    check('Cancel downloads nothing', not [u for u in out if 'jsdelivr' in u], out)
    pg.click('header [data-act="menu"]')
    with pg.expect_file_chooser() as fc: pg.click('#modal [data-act="importUpdate"]')
    fc.value.set_files(str(FAKE_PDF)); pg.wait_for_selector('#modal [data-act="pdfyes"]'); pg.click('#modal [data-act="pdfyes"]'); pg.wait_for_timeout(800)
    check('agreeing downloads the reader', [u for u in out if 'jsdelivr' in u], out)
    ctx.close()

    print('Journal floater')
    ctx, pg, out, errs = fresh(consent=False, width=1400, height=900)
    pg.goto(SEEDED.as_uri()); pg.wait_for_timeout(400)
    pg.click('header [data-act="journal"]'); pg.wait_for_selector('#journal .jhead')
    inside = lambda: pg.evaluate("(() => { const r = document.getElementById('journal').getBoundingClientRect(); return r.left >= 0 && r.top >= 0 && r.right <= innerWidth && r.bottom <= innerHeight; })()")
    h = pg.locator('#journal .jhead h2').bounding_box()
    pg.mouse.move(h['x'] + 20, h['y'] + 8); pg.mouse.down(); pg.mouse.move(h['x'] + 900, h['y'] + 700, steps=8); pg.mouse.up(); pg.wait_for_timeout(200)
    check('dragged towards a corner, the journal stays wholly on screen', inside())
    pg.click('#journal [data-act="jmin"]'); pg.wait_for_timeout(200)
    h = pg.locator('#journal .jhead h2').bounding_box()
    pg.mouse.move(h['x'] + 20, h['y'] + 8); pg.mouse.down(); pg.mouse.move(h['x'] + 2000, h['y'] + 2000, steps=8); pg.mouse.up(); pg.wait_for_timeout(200)
    check('minimised, it cannot be dragged out of reach', inside())
    pg.click('#journal [data-act="jmin"]'); pg.wait_for_timeout(300)
    check('restored at the bottom, it is pulled back into view', inside())
    pg.set_viewport_size({'width': 900, 'height': 600}); pg.wait_for_timeout(300)
    check('a smaller window keeps it in view', inside())
    pg.reload(); pg.wait_for_timeout(400)
    check('the corrected spot is remembered', inside())
    ctx.close()
    b.close()

print(f'\n{sum(results)}/{len(results)} passed'); sys.exit(0 if all(results) else 1)

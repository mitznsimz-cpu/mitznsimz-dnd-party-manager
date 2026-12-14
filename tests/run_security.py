#!/usr/bin/env python3
"""Security checks for the 0.15.0 release (from the Encounter Tracker audit, December 2026).

  * Hostile input: every string, number and true/false value in stored campaigns, the
    campaign index, view state, layout, appearance, portraits and the Open5e cache is
    replaced with markup. Every view is opened (cards, character sheets, every pop-up and
    form, journal, reference, home page). Nothing may become markup (no [data-xss]), no
    handler may run (window.__xss), and nothing may be fetched from xss.invalid. Run twice:
    with the security policy on, and with it bypassed, so escaping is proved on its own.
  * The same through every way in: campaign import, merge import, pasted item text,
    and Open5e replies.
  * Prototype pollution: an imported file full of __proto__ / constructor keys.
  * Security policy: fingerprints match the script, an injected onclick or <script> does
    nothing, and a request to another site is refused.
  * Existing data: storage saved by the live v0.14.0 build loads, moves to the new prefix,
    and saves back unchanged.
  * Rosters: survive a reload; removing a middle character keeps the others' stats; blank
    stays blank; restoring a different party leaves no old names; portraits survive.
  * Storage prefix: the move happens once, and the Encounter Tracker's keys are never touched.

    python3 tests/run_security.py
"""
import copy, json, os, pathlib, subprocess, sys, tempfile
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
subprocess.run([sys.executable, str(ROOT / 'tools' / 'build.py')], check=True, capture_output=True)
PROD, DEV = ROOT / 'index.html', ROOT / 'dev' / 'index.html'
LIVE = json.loads((ROOT / 'tests' / 'fixtures' / 'live_storage_v0.14.0.json').read_text(encoding='utf-8'))['storage']
TMP = pathlib.Path(tempfile.mkdtemp(prefix='pm-security-'))

# breaks out of an attribute, out of CSS url(''), and is markup in a text position
P = 'x\');" data-xss="1" onfocus="window.__xss=1" autofocus y="<b data-xss="1">'
P_CSS = "data:image/png;base64,AA'), url('https://xss.invalid/x.png"
SVG = 'data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIG9ubG9hZD0id2luZG93Ll9feHNzPTEiLz4='
TRACKER = {'enc_party': '{"keep":1}', 'enc_settings': 'tracker-owned', 'custom_monsters': '[{"name":"Owlbear"}]', 'custom_spells': '[]',
           '_parser_payload': 'tracker', 'dev_enc_party': '{"dev":1}', 'dev_custom_monsters': '[]'}

results = []
def check(name, ok, detail=''):
    results.append(bool(ok)); print(('PASS ' if ok else 'FAIL ') + name + (f'  [{str(detail)[:400]}]' if detail and not ok else ''))

def poison(v, kind):
    """Replace every value of one kind with the payload (keys stay)."""
    if isinstance(v, dict): return {k: poison(x, kind) for k, x in v.items()}
    if isinstance(v, list): return [poison(x, kind) for x in v]
    if kind == 'str' and isinstance(v, str): return P
    if kind == 'num' and isinstance(v, (int, float)) and not isinstance(v, bool): return P
    if kind == 'bool' and isinstance(v, bool): return P
    return v

camp_key = next(k for k in LIVE if k.startswith('mnzpm_c_'))
CAMP = json.loads(LIVE[camp_key])
CHAR_IDS = [c['id'] for c in CAMP['characters']]

def hostile_storage():
    """Three poisoned campaigns, plus poisoned index, view state, layout, look and Open5e cache."""
    s = {}
    ids = ['evilstr', 'evilnum', 'evilbool']
    for cid, kind in zip(ids, ['str', 'num', 'bool']):
        st = poison(copy.deepcopy(CAMP), kind)
        if kind == 'str':   # keep a few ids so pictures and view state still attach
            for c, real in zip(st['characters'], CHAR_IDS): c['id'] = real
        st['characters'][1]['hp'] = {'current': 0, 'max': 20, 'temp': 0} if kind != 'num' else st['characters'][1]['hp']
        st['characters'][2]['dead'] = True if kind != 'bool' else P
        s['partymgr_c_' + cid] = json.dumps(st)
        s['partymgr_img_' + cid] = json.dumps({CHAR_IDS[0]: P_CSS, CHAR_IDS[1]: P, CHAR_IDS[2]: SVG, CHAR_IDS[3]: 'https://xss.invalid/p.png'})
        s['partymgr_ui_v1_' + cid] = json.dumps({'open': {i: True for i in CHAR_IDS} | {P: True}, 'collapsed': {P: False}, 'spellView': {CHAR_IDS[1]: P}, 'invView': {CHAR_IDS[3]: P}, 'journalTab': P, '__proto__': {'polluted': 'yes'}})
    s['partymgr_index_v1'] = json.dumps({'list': [{'id': i, 'name': P, 'created': P, 'updated': 1} for i in ids] + [{'id': P, 'name': P}], 'current': ids[0]})
    s['partymgr_ui_v1'] = json.dumps({'sbMode': P, 'popPos': {'left': P, 'top': P}, 'journal': {'open': True, 'pos': {'left': P, 'top': P}, 'w': P, 'h': P}})
    s['partymgr_look_v1'] = json.dumps({'theme': P, 'accent': P, 'font': P, 'size': P})
    s['partymgr_online_v1'] = json.dumps({'ok': False, 'at': P})
    # cached Open5e replies for the numbers campaign (names intact), every field poisoned
    num = json.loads(s['partymgr_c_evilnum'])
    o5 = {}
    for c in num['characters']:
        for sp in c['spells']:
            o5[f"spell|2014|{sp['name'].lower()}"] = {'t': 9e12, 'data': {'name': P, 'level': P, 'school': {'name': P}, 'desc': P, 'higher_level': P, 'components': P, 'material': P, 'casting_time': P, 'range_text': P, 'duration': P, 'document': {'name': P, 'key': P}}}
        for it in c['inventory']:
            o5[f"item|2014|{it['name'].lower()}"] = {'t': 9e12, 'data': {'name': P, 'rarity': {'name': P}, 'category': {'name': P}, 'desc': P, 'weight': P, 'cost': P, 'damage_dice': P, 'requires_attunement': P, 'document': {'name': P}}}
    s['partymgr_o5e_cache_v2'] = json.dumps(o5)
    return s

VIEW_ACTS = ['featinfo', 'spellinfo', 'iteminfo', 'iactinfo', 'atkinfo', 'resinfo', 'concinfo', 'condinfo', 'cond', 'tmpstat', 'hdinfo',
             'editcore', 'editfeat', 'editspell', 'edititem', 'editiact', 'editres', 'editatk', 'charmenu', 'checks', 'shortRest', 'longRest',
             'rename', 'purse', 'menu', 'appearance', 'online', 'reference']
SWEEP = """async (acts) => {
  const hits = []; const look = (where) => { if (document.querySelector('[data-xss]')) hits.push(where); if (window.__xss) hits.push('handler ran: ' + where); };
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  renderAll(); look('cards');
  for (const mode of ['side', 'below']){ UI.sbMode = mode; S.characters.forEach(c => UI.open[c.id] = true); renderAll(); look('sheets ' + mode);
    document.querySelectorAll('[data-act="sect"]').forEach(e => { try { e.click(); } catch(err){} }); look('sections ' + mode); }
  for (const act of acts){
    const els = [...document.querySelectorAll(`[data-act="${act}"]`)].slice(0, 25);
    for (let i = 0; i < els.length; i++){ const el = document.querySelectorAll(`[data-act="${act}"]`)[i]; if (!el) break;
      try { el.click(); } catch(err){} await sleep(15); look(act);
      for (const sub of ['refkind', 'condrule', 'jtab']) document.querySelectorAll(`#modal [data-act="${sub}"]`).forEach(x => { try { x.click(); look(act + '>' + sub); } catch(err){} });
      closeModal(); }
  }
  if (!document.getElementById('journal') || document.getElementById('journal').hidden) document.querySelector('[data-act="journal"]') && document.querySelector('[data-act="journal"]').click();
  look('journal'); document.querySelectorAll('#journal [data-act="jtab"]').forEach(x => { x.click(); look('journal tab'); });
  goHome(); look('home');
  return hits;
}"""

def browser(pw, bypass=False):
    b = pw.chromium.launch(executable_path=os.environ.get('CHROME', '/usr/bin/google-chrome'), args=['--no-sandbox'])
    return b

def context(b, storage=None, bypass=False, viewport=(1400, 900)):
    ctx = b.new_context(viewport={'width': viewport[0], 'height': viewport[1]}, bypass_csp=bypass, accept_downloads=True)
    sent = []
    ctx.on('request', lambda r: sent.append(r.url) if not r.url.split(':')[0] in ('file', 'data', 'blob', 'about') else None)
    ctx.route('https://xss.invalid/**', lambda r: r.abort())
    ctx.route('https://api.open5e.com/**', lambda r: r.abort())
    if storage is not None:
        ctx.add_init_script("if (!sessionStorage.getItem('seeded')){ sessionStorage.setItem('seeded', '1'); localStorage.clear(); const s = " + json.dumps(storage) + "; for (const k in s) localStorage.setItem(k, s[k]); }")
    pg = ctx.new_page(); errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    return ctx, pg, sent, errs

def no_xss(pg): return pg.evaluate("!document.querySelector('[data-xss]') && !window.__xss")

with sync_playwright() as pw:
    b = browser(pw)

    print('Hostile stored data')
    for bypass in (False, True):
        mode = 'policy bypassed' if bypass else 'policy on'
        ctx, pg, sent, errs = context(b, hostile_storage(), bypass)
        pg.goto(PROD.as_uri()); pg.wait_for_timeout(500)
        check(f'home page with a poisoned index and campaigns ({mode})', no_xss(pg))
        for cid in ['evilstr', 'evilnum', 'evilbool']:
            pg.evaluate(f"openCampaign('{cid}')"); pg.wait_for_timeout(150)
            hits = pg.evaluate(SWEEP, VIEW_ACTS)
            check(f'every view of the {cid[4:]} campaign stays text ({mode})', not hits, hits[:5])
        check(f'nothing fetched from xss.invalid ({mode})', not [u for u in sent if 'xss.invalid' in u], sent[:5])
        check(f'no handler ran ({mode})', pg.evaluate("!window.__xss"))
        check(f'Object.prototype untouched ({mode})', pg.evaluate("({}).polluted === undefined && Object.prototype.polluted === undefined"))
        check(f'no page errors ({mode})', not errs, errs[:3])
        ctx.close()

    print('Hostile files, pastes and replies')
    ctx, pg, sent, errs = context(b, {k.replace('mnzpm_', 'partymgr_', 1): v for k, v in LIVE.items()}, bypass=True)
    pg.goto(PROD.as_uri()); pg.wait_for_timeout(400)
    evil = poison(copy.deepcopy(CAMP), 'str')
    evil['__proto__'] = {'polluted': 'yes'}; evil['characters'][0]['__proto__'] = {'polluted': 'yes'}
    evil['characters'][0]['constructor'] = {'prototype': {'polluted': 'yes'}}; evil['characters'][0]['abilities']['__proto__'] = {'polluted': 'yes'}
    f = TMP / 'evil-campaign.json'
    f.write_text('{"__proto__": {"polluted": "yes"}, "constructor": {"prototype": {"polluted": "yes"}}, "campaign": ' + json.dumps(evil).replace('"__proto__"', '"__proto__"') + ', "portraits": {"' + CHAR_IDS[0] + '": "' + P_CSS.replace('"', '\\"') + '"}}')
    pg.evaluate("closeModal(); jsonMode = 'importcamp'")
    with pg.expect_file_chooser() as fc: pg.evaluate("document.getElementById('fileJson').click()")
    fc.value.set_files(str(f)); pg.wait_for_timeout(400)
    check('importing a hostile campaign file: no prototype pollution', pg.evaluate("({}).polluted === undefined && Object.prototype.polluted === undefined && (function(){}).polluted === undefined"))
    newid = pg.evaluate("IDX.list[IDX.list.length - 1].id")
    pg.evaluate(f"openCampaign('{newid}')"); hits = pg.evaluate(SWEEP, VIEW_ACTS)
    check('every view of the imported campaign stays text', not hits, hits[:5])
    check('the imported portrait with a second web address was dropped', pg.evaluate(f"!Object.values(P).length"))
    # merge import of a hostile character
    pg.evaluate(f"openCampaign(IDX.list[0].id)")
    fc_file = TMP / 'evil-char.json'; ch = poison(copy.deepcopy(CAMP['characters'][0]), 'str'); ch['id'] = CHAR_IDS[0]; ch['name'] = CAMP['characters'][0]['name']
    fc_file.write_text(json.dumps({'characters': [ch], 'warnings': {CHAR_IDS[0]: [P]}}))
    pg.evaluate("jsonMode = 'merge'")
    with pg.expect_file_chooser() as fc: pg.evaluate("document.getElementById('fileJson').click()")
    fc.value.set_files(str(fc_file)); pg.wait_for_timeout(300)
    check('merge preview of a hostile character stays text', no_xss(pg) and pg.locator('#modal [data-act="applyMerge"]').count() == 1)
    pg.evaluate("document.querySelectorAll('#modal input[type=checkbox]').forEach(x => x.checked = true)"); pg.click('#modal [data-act="applyMerge"]'); pg.wait_for_timeout(200)
    hits = pg.evaluate(SWEEP, VIEW_ACTS)
    check('after merging it in, every view stays text', not hits, hits[:5])
    # pasted item text
    pg.evaluate(f"openCampaign(IDX.list[0].id)")
    iid = pg.evaluate(f"charById('{CHAR_IDS[3]}').inventory[0].id")
    pg.evaluate(f"pasteItemModal('{CHAR_IDS[3]}', '{iid}')")
    hostile_paste = f"{P}\nWondrous item, rare (requires attunement {P})\nThis {P} has 3 charges. It regains 1d3 expended charges daily at dawn.\n{P}. As a bonus action you can {P} for 1 minute.\nYou can expend 1 charge to cast {P}.\n+2 bonus to attack and damage rolls {P}. DC 14 Wisdom save {P}."
    pg.fill('#pasteText', hostile_paste); pg.click('#modal [data-act="pasteread"]'); pg.wait_for_timeout(100)
    check('paste preview of hostile text stays text', no_xss(pg))
    pg.click('#modal [data-act="pasteapply"]'); pg.wait_for_timeout(100)
    check('the item pop-up after applying it stays text', no_xss(pg))
    pg.evaluate("closeModal()"); hits = pg.evaluate(SWEEP, ['iteminfo', 'iactinfo', 'resinfo'])
    check('the card and item actions after a hostile paste stay text', not hits, hits[:5])
    # Open5e replies
    ctx.unroute('https://api.open5e.com/**')
    ctx.route('https://api.open5e.com/**', lambda r: r.fulfill(json={'count': 1, 'next': 'https://xss.invalid/next', 'results': [{'name': P, 'key': P, 'level': P, 'level_int': P, 'school': {'name': P}, 'desc': P, 'higher_level': P, 'casting_time': P, 'range_text': P, 'range': P, 'duration': P, 'rarity': {'name': P}, 'category': {'name': P}, 'weight': P, 'cost': P, 'document': {'name': P, 'key': 'srd-2014'}}]}))
    pg.evaluate("setOnlineConsent(true); O5 = {}")
    sid = pg.evaluate(f"charById('{CHAR_IDS[1]}').spells[0].id")
    pg.evaluate(f"spellModal('{CHAR_IDS[1]}', '{sid}')"); pg.wait_for_timeout(400)
    check('a hostile Open5e reply in a spell pop-up stays text', no_xss(pg))
    pg.evaluate(f"closeModal(); itemModal('{CHAR_IDS[3]}', charById('{CHAR_IDS[3]}').inventory[1].id)"); pg.wait_for_timeout(400)
    check('a hostile Open5e reply in an item pop-up stays text', no_xss(pg))
    pg.evaluate("closeModal(); refModal()"); pg.fill('#refQ', 'fire'); pg.wait_for_timeout(700)
    check('hostile Reference results stay text', no_xss(pg) and pg.locator('#refBody [data-act="refpick"]').count() >= 1)
    pg.click('#refBody [data-act="refpick"] >> nth=0'); pg.wait_for_timeout(100)
    check('a hostile Reference entry stays text', no_xss(pg))
    pg.click(f'#refBody [data-act="refadd"][data-cid="{CHAR_IDS[1]}"]'); pg.wait_for_timeout(100)
    hits = pg.evaluate(SWEEP, ['spellinfo'])
    check('a spell added from a hostile reply stays text', not hits, hits[:5])
    check('a "next page" address in a reply is never followed', not [u for u in sent if 'xss.invalid' in u], [u for u in sent if 'xss.invalid' in u])
    check('no page errors in the import checks', not errs, errs[:3])
    ctx.close()

    print('Security policy')
    r = subprocess.run([sys.executable, str(ROOT / 'tools' / 'csp.py'), '--check', str(PROD), str(DEV)], capture_output=True, text=True)
    check('the policy fingerprints match the scripts (production and dev)', r.returncode == 0, r.stdout)
    html = PROD.read_text(encoding='utf-8')
    pol = html.split('Content-Security-Policy" content="', 1)[1].split('"', 1)[0]
    check('policy: nothing by default, no unsafe script, only Open5e and the pdf.js path to connect to', "default-src 'none'" in pol and 'unsafe-eval' not in pol
          and "'unsafe-inline'" not in pol.split('script-src', 1)[1].split(';', 1)[0] and pol.split('connect-src', 1)[1].split(';', 1)[0].split() == ['https://api.open5e.com', 'https://cdn.jsdelivr.net/npm/pdfjs-dist@6.2.108/'], pol)
    ctx, pg, sent, errs = context(b, {})
    refused = []; pg.on('console', lambda m: refused.append(m.text) if 'Content Security Policy' in m.text or 'Refused' in m.text else None)
    pg.goto(PROD.as_uri()); pg.wait_for_timeout(300)
    pg.evaluate("""() => { const d = document.createElement('div'); d.innerHTML = '<button id="inj" onclick="window.__clicked=1">x</button><img src="x" onerror="window.__err=1">';
      document.body.appendChild(d); document.getElementById('inj').click();
      const s = document.createElement('script'); s.textContent = 'window.__script=1'; document.body.appendChild(s); }"""); pg.wait_for_timeout(300)
    check('an injected onclick, onerror or <script> does not run', pg.evaluate("!window.__clicked && !window.__err && !window.__script"))
    ok = pg.evaluate("fetch('https://xss.invalid/beacon').then(() => 'sent', e => 'refused')"); pg.wait_for_timeout(200)
    check('a request to another site is refused by the policy', ok == 'refused' and not [u for u in sent if 'xss.invalid' in u] and any('xss.invalid' in m for m in refused), (ok, sent, refused[:2]))
    ctx.close()

    print('Existing data (saved by the live v0.14.0 build)')
    ctx, pg, sent, errs = context(b, dict(LIVE) | TRACKER)
    pg.goto(PROD.as_uri()); pg.wait_for_timeout(400)
    store = pg.evaluate("Object.fromEntries(Object.keys(localStorage).map(k => [k, localStorage.getItem(k)]))")
    def moved(store, pre):
        # every old value arrived under the new prefix; the only later write is the journal recording its own size when it opens
        bad = []
        for k, v in LIVE.items():
            nk = k.replace('mnzpm_', pre, 1); got = store.get(nk)
            if got is None: bad.append(nk + ' missing'); continue
            a, g = json.loads(v), json.loads(got)
            if nk.endswith('ui_v1') and isinstance(g, dict) and isinstance(g.get('journal'), dict): g['journal'] = {x: y for x, y in g['journal'].items() if x not in ('w', 'h')}
            # the app reopens the last campaign at start-up, which stamps the new version and an 'updated' time
            if nk.startswith(pre + 'c_'): a.pop('appVersion', None); g.pop('appVersion', None)
            if nk.endswith('index_v1'): [e.pop('updated', None) for e in a.get('list', []) + g.get('list', [])]
            if a != g: bad.append(nk)
        return bad
    bad = moved(store, 'partymgr_')
    check('old keys moved to the partymgr_ prefix with every value intact', not bad and not [k for k in store if k.startswith('mnzpm_')], bad)
    check("the Encounter Tracker's keys are untouched", all(store.get(k) == v for k, v in TRACKER.items()))
    rebuilt = pg.evaluate("""(fx) => Object.fromEntries(Object.entries(fx).map(([k, raw]) => { const v = JSON.parse(raw), nk = k.replace('mnzpm_', '');
        return [k, nk.startsWith('c_') ? SAN.state(v) : nk.startsWith('img_') ? SAN.portraits(v) : nk === 'index_v1' ? SAN.index(v) : nk === 'ui_v1' ? Object.assign({}, v, SAN.layout(v)) : nk.startsWith('ui_v1_') ? SAN.uiState(v) : v]; }))""", LIVE)
    same = [k for k, v in LIVE.items() if json.loads(v) != rebuilt[k]]   # values, not key order
    check('rebuilding the saved data changes nothing (campaign, portraits, index, layout, view state)', not same, same)
    pg.evaluate("openCampaign(IDX.list[0].id)"); pg.wait_for_timeout(200)
    pg.evaluate("flushSave(); savePortraits(); saveUI()")
    after = json.loads(pg.evaluate(f"localStorage.getItem('partymgr_c_{camp_key[8:]}')"))
    before = json.loads(LIVE[camp_key]); after.pop('appVersion', None); before.pop('appVersion', None)
    check('opening and saving it back leaves the campaign unchanged', after == before)
    check('portraits survive', pg.evaluate("Object.keys(P).length") == 1)
    pg.reload(); pg.wait_for_timeout(300)
    store2 = pg.evaluate("Object.fromEntries(Object.keys(localStorage).map(k => [k, localStorage.getItem(k)]))")
    check('running the move again changes nothing', not [k for k in store2 if k.startswith('mnzpm_')] and all(store2.get(k) == v for k, v in TRACKER.items()))
    ctx.close()
    # dev build: moves dev_mnzpm_ keys only, and leaves production and tracker keys alone
    devlive = {'dev_' + k: v for k, v in LIVE.items()}
    ctx, pg, sent, errs = context(b, devlive | dict(LIVE) | TRACKER)
    pg.goto(DEV.as_uri()); pg.wait_for_timeout(300)
    store = pg.evaluate("Object.fromEntries(Object.keys(localStorage).map(k => [k, localStorage.getItem(k)]))")
    check('the dev copy moves only its own keys (to partymgr_dev_)', not moved(store, 'partymgr_dev_')
          and all(store.get(k) == v for k, v in LIVE.items()) and all(store.get(k) == v for k, v in TRACKER.items()) and not [k for k in store if k.startswith('dev_mnzpm_')])
    ctx.close()

    print('Rosters')
    ctx, pg, sent, errs = context(b, {k.replace('mnzpm_', 'partymgr_', 1): v for k, v in LIVE.items()})
    pg.goto(PROD.as_uri()); pg.wait_for_timeout(300); pg.evaluate("openCampaign(IDX.list[0].id)")
    pg.evaluate(f"mutate(() => {{ damage(charById('{CHAR_IDS[0]}'), 3); }}); flushSave()")
    hp = pg.evaluate(f"charById('{CHAR_IDS[0]}').hp.current")
    pg.reload(); pg.wait_for_timeout(300); pg.evaluate("openCampaign(IDX.list[0].id)")
    check('changes survive a reload', pg.evaluate(f"charById('{CHAR_IDS[0]}').hp.current") == hp)
    blank = pg.evaluate(f"charById('{CHAR_IDS[3]}').resources.find(r => r.id === 'shadow-step-uses').max")
    check('a blank value stays blank after a reload (not 0)', blank is None, blank)
    snap = pg.evaluate("S.characters.map(c => [c.id, c.name, c.ac, c.hp.max, c.abilities.str.score])")
    pg.evaluate(f"mutate(() => S.characters = S.characters.filter(c => c.id !== '{CHAR_IDS[1]}')); flushSave()")
    pg.reload(); pg.wait_for_timeout(300); pg.evaluate("openCampaign(IDX.list[0].id)")
    after = pg.evaluate("S.characters.map(c => [c.id, c.name, c.ac, c.hp.max, c.abilities.str.score])")
    check('removing a middle character keeps every other character\'s stats', after == [x for x in snap if x[0] != CHAR_IDS[1]], after)
    check('portraits stay with their character', pg.evaluate(f"!!picOf(P, '{CHAR_IDS[0]}')"))
    other = TMP / 'other-party.json'; other.write_text(json.dumps({'name': 'Other party', 'characters': [{'name': 'Zed Newcomer', 'abilities': {}, 'hp': {'max': 9}}], 'purse': {}}))
    pg.evaluate("jsonMode = 'restore'")
    with pg.expect_file_chooser() as fc: pg.evaluate("document.getElementById('fileJson').click()")
    fc.value.set_files(str(other)); pg.wait_for_timeout(300)
    names = pg.evaluate("S.characters.map(c => c.name)")
    check('restoring a different party leaves no old names', names == ['Zed Newcomer'], names)
    check('no page errors in the roster checks', not errs, errs[:3])
    ctx.close()
    b.close()

print(f'\n{sum(results)}/{len(results)} passed'); sys.exit(0 if all(results) else 1)

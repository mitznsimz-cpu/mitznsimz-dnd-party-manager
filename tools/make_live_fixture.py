#!/usr/bin/env python3
"""Make tests/fixtures/live_storage_v0.14.0.json: browser storage exactly as the live
version (v0.14.0, before the 0.15.0 security release) saves it, with most features in use.

The security tests load it into the new version and check that nothing is lost or changed
(apart from the storage prefix move). Re-run only to refresh it from an older live build:

  python3 tools/make_live_fixture.py <live src/party_manager.html> <out.json>
"""
import json, pathlib, sys
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
src = pathlib.Path(sys.argv[1]).read_text(encoding='utf-8')
out = pathlib.Path(sys.argv[2])
seed = json.loads((ROOT / 'tests' / 'fixtures' / 'party.json').read_text(encoding='utf-8'))
html = src.replace("/*NS*/'dev_'", "/*NS*/''").replace('/*SEED*/null', json.dumps(seed, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/'))
page = pathlib.Path('/tmp/live_fixture_page.html'); page.write_text(html, encoding='utf-8')
# a tiny real JPEG portrait, made the way the app makes them
PIC = 'data:image/jpeg;base64,/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8UHRofHh0aHBwgJC4nICIsIxwcKDcpLDAxNDQ0Hyc5PTgyPC4zNDL/wAALCAABAAEBAREA/8QAFAABAAAAAAAAAAAAAAAAAAAACf/EABQQAQAAAAAAAAAAAAAAAAAAAAD/2gAIAQEAAD8AKp//2Q=='
with sync_playwright() as pw:
    b = pw.chromium.launch(executable_path='/usr/bin/google-chrome', args=['--no-sandbox'])
    ctx = b.new_context(viewport={'width': 1400, 'height': 900}); ctx.route('https://**', lambda r: r.abort())
    pg = ctx.new_page(); pg.goto(page.as_uri()); pg.wait_for_timeout(400)
    pg.evaluate("setOnlineConsent(false); closeModal()")
    pg.evaluate("openCampaign(IDX.list[0].id)"); pg.wait_for_timeout(200)
    pg.evaluate(f"""(() => {{
      const [a, b, c, d] = S.characters;
      mutate(() => {{
        damage(a, 7); heal(a, 2); a.hp.temp = 5; a.conditions.push('Prone', 'Hexed by the hag'); a.exhaustion = 1;
        setTmp(a, 'ac', a.ac + 2, 'Shield of Faith', true, false); setTmp(b, 'hpMax', b.hp.max + 5, 'Aid', false, true);
        damage(c, c.hp.current); deathSave(c, 'roll', 14); deathSave(c, 'roll', 4);
        b.concentration = 'Bless'; b.myNotes = 'Owes the innkeeper 5 gp. "Never" trust the Baron.';
        S.customConds = ['Hexed by the hag'];
        b.spellSlots.forEach(s => s.used = Math.min(1, s.max)); if (b.hitDice[0]) b.hitDice[0].used = 1;
        if (a.resources[0]) a.resources[0].used = Math.min(1, a.resources[0].max || 0);
        const it = d.inventory[0]; it.notes = 'Found in the crypt'; it.desc = '*Wondrous item, rare*\\n\\nGlows faintly.'; it.edited = true;
        it.actions.push({{id: 'glow-x1', name: 'Glow', act: 'bonus', text: 'Shed light.', cost: 2}});
        d.inventory.push({{id: 'homebrew-blade-ab12', name: "Bel's Vengeance", qty: 1, weight: '6 lb', magic: true, attuned: true, consumable: false, notes: '', actions: [], open5eKey: null, custom: true, desc: 'A +1 glaive.'}});
        d.features.push({{id: 'shadow-step-xy1', name: 'Shadow Step', act: 'bonus', src: 'Homebrew', text: 'Teleport 30 ft.', custom: true}});
        d.resources.push({{id: 'shadow-step-uses', name: 'Shadow Step', max: null, used: 0, reset: 'long', die: null, notes: '', custom: true}});
        S.purse.gp += 123; S.sharedNotes = 'Party notes: the map is in the tower.';
        S.session = 3; UI.round = '2'; logEntry([a.id], 'Brand charges the ogre & shouts <Charge!>'); S.log[S.log.length - 1].star = true;
      }});
      P[a.id] = '{PIC}'; savePortraits();
      UI.open[a.id] = true; UI.collapsed[a.id + ':skills'] = false; UI.spellView[b.id] = 'prepared'; UI.invView[d.id] = 'magic'; saveUI();
      setLook({{theme: 'light', accent: 'blue', size: 1.2}});
      toggleJournal && toggleJournal(); flushSave();
    }})()""")
    pg.wait_for_timeout(300)
    store = pg.evaluate("Object.fromEntries(Object.keys(localStorage).sort().map(k => [k, localStorage.getItem(k)]))")
    b.close()
store = {k: v for k, v in store.items() if not k.endswith('o5e_cache_v2')}
out.write_text(json.dumps({'version': '0.14.0', 'note': 'localStorage saved by the live v0.14.0 build (production keys), anonymised test party', 'storage': store}, indent=1, ensure_ascii=False), encoding='utf-8')
print('wrote', out, len(store), 'keys:', ', '.join(store))

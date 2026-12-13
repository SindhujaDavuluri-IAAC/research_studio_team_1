"""Owner interface checks for studied roofs and unassessed candidates."""
import functools
import json
import re
import http.server
import threading
from pathlib import Path
from playwright.sync_api import expect, sync_playwright

WEB = Path(__file__).resolve().parents[1]


LOCK_NOTE = 'Wider ranges available on request as a service'
# 7 Dec 2026: the same three representative days on every day chart, both tabs, every worked example
DAY_BUTTONS = ['Open weekday', 'Closed weekend day', 'August weekday']


def fits(page, chart, bid):
    """No line or dot of the day chart above its top gridline or below 0."""
    svg = page.locator(f'{chart} svg')
    top, base = float(svg.get_attribute('data-y-top')), float(svg.get_attribute('data-y-base'))
    cys = [float(c) for c in page.eval_on_selector_all(f'{chart} circle', 'cs => cs.map(c => c.getAttribute("cy"))')]
    assert cys and all(top - 1e-6 <= c <= base + 1e-6 for c in cys), (bid, chart, top, base, min(cys), max(cys))
    for pl in page.eval_on_selector_all(f'{chart} polyline', 'ps => ps.map(p => p.getAttribute("points"))'):
        ys = [float(xy.split(',')[1]) for xy in pl.split()]
        assert all(top - 1e-6 <= v <= base + 1e-6 for v in ys), (bid, chart)


# 13 Dec 2026: after the scan the Sharing map moves in, tilted ~50 degrees, on the host and its partners
CLOSE_VIEW_JS = """() => {
  const m = document.getElementById('map').getBoundingClientRect();
  const boxes = ['#map-partners', '#map-legend', '#radar-overlay .radar-panel'].map(s => document.querySelector(s))
    .filter(e => e && !e.hidden && e.offsetParent).map(e => e.getBoundingClientRect());
  const top = (document.getElementById('map').dataset.partners || '').split('|').filter(Boolean)[0];
  const pts = [['host', window.OwnerPartners.hostOnScreen()], ...(top ? [[top, window.OwnerPartners.screenOf(top)]] : [])];
  return pts.filter(([id, q]) => {
    if (!q) return true;
    const x = m.left + q.x, y = m.top + q.y;
    return !(x > m.left && x < m.right && y > m.top && y < m.bottom) || boxes.some(b => x > b.left && x < b.right && y > b.top && y < b.bottom);
  }).map(([id]) => id);
}"""
TILTED = "() => { const t = window.OwnerPartners.tilt(); return t > 45 && t < 55; }"


def close_view_checks(page, bid):
    """the close view: tilt 45-55 once the camera settles; the host and the top partner on the map, under no panel"""
    # 30 s: in headless software rendering (swiftshader) the first building's map can take well over 15 s to settle
    # before the 1.6 s fly-in starts; on a real GPU it tilts about 2 s after the scan ends
    page.wait_for_function(TILTED, timeout=30000)
    page.wait_for_timeout(2500)
    hidden = page.evaluate(CLOSE_VIEW_JS)
    assert not hidden, (bid, 'off the map or under a panel', hidden)


def radar_checks(p, port):
    """Sharing tab radar (sharing-radar.js, 6 Dec 2026). It needs the live ArcGIS map, so this part lets the page reach
    the map service (the checks above block it); offline it says so and skips instead of failing."""
    browser = p.chromium.launch(channel='chrome', headless=True, args=['--use-angle=swiftshader', '--enable-unsafe-swiftshader'])
    showcase = [x for x in json.loads((WEB / 'data' / 'buildings.json').read_text(encoding='utf-8'))['buildings'] if x.get('showcase')]
    try:
        for viewport, ids in (({'width': 1440, 'height': 900}, [x['id'] for x in showcase]), ({'width': 390, 'height': 844}, ['cep9', 'esc_pereiv'])):
            page = browser.new_page(viewport=viewport)
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(f'http://127.0.0.1:{port}/', wait_until='domcontentloaded')
            try:
                page.wait_for_function("document.querySelector('#map canvas') !== null", timeout=30000)
            except Exception:
                print('Radar check skipped: the ArcGIS map did not start (no network?)')
                page.close()
                return
            for bid in ids:
                x = next(b for b in showcase if b['id'] == bid)
                if page.get_by_role('button', name='Change building').is_visible():
                    page.get_by_role('tab', name='Roof potential').click()
                    page.get_by_role('button', name='Change building').click()
                page.get_by_label('START WITH A BUILDING').fill(x['name'])
                page.locator(f'[data-id="{bid}"]').click()
                expect(page.locator('#case-name')).to_contain_text(x['name'])
                page.get_by_role('tab', name='Sharing').click()
                radar = page.locator('#radar-overlay')
                expect(radar).to_have_attribute('data-building', bid, timeout=20000)
                expect(radar).to_have_attribute('data-state', 'scanning')
                # rings and locks: the 150 m ring active; 13 Dec 2026: 500 m, 1 km and 2 km are locked chips with the
                # range note (the map opens on the 150 m ring, so no 500 m ring is drawn)
                expect(page.locator('#radar-overlay .radar-ring-100')).to_have_count(1)
                expect(page.locator('#radar-overlay [data-ring="500"]')).to_have_count(0)
                page.wait_for_function("(document.querySelector('#radar-overlay .radar-ring-100').getAttribute('d') || '').length > 20", timeout=5000)
                expect(page.locator('#radar-overlay .radar-chip.locked')).to_have_count(3)
                for r in ('500 m', '1 km', '2 km'):
                    expect(page.locator(f'#radar-overlay .radar-chip[data-range="{r}"]')).to_have_attribute('title', re.compile(LOCK_NOTE))
                expect(page.locator('#radar-count')).to_contain_text('Scanning')
                # ends in the static state: beam gone, counter final, Scan again offered
                expect(radar).to_have_attribute('data-state', 'done', timeout=15000)
                expect(page.locator('#radar-count')).to_contain_text(re.compile(r'eligible neighbours? within 150 m|Not run yet'))
                expect(page.locator('#radar-replay')).to_be_visible()
                # 13 Dec 2026: 10 s, not 3 s. Headless Chrome draws the 3D map in software (swiftshader), and the beam's 0.6 s
                # CSS fade sits at time 0 for about 4 s while those frames render, then ends at opacity 0 as it should
                page.wait_for_function("getComputedStyle(document.querySelector('#radar-overlay .radar-beam')).opacity === '0'", timeout=10000)
                if viewport['width'] > 1000:
                    close_view_checks(page, bid)
                if bid == 'esc_pereiv':   # the top-5 search now runs for Pere IV (7 Dec 2026): no "Not run yet"
                    expect(page.locator('#radar-count')).to_contain_text(re.compile(r'eligible neighbours? within 150 m'))
                    expect(page.locator('#radar-status')).not_to_contain_text('Not run yet')
                # leaving removes it; coming back shows the end state without scanning again
                page.get_by_role('tab', name='Roof potential').click()
                expect(radar).to_have_count(0)
                page.get_by_role('tab', name='Sharing').click()
                expect(radar).to_have_attribute('data-state', 'done', timeout=1500)
                # 7 Dec 2026: the spare-solar chart moved to the Energy to spare tab; no green button here
                expect(page.locator('#spare-toggle')).to_have_count(0)
                page.locator('#radar-replay').click()
                expect(radar).to_have_attribute('data-state', 'scanning')
                # 13 Dec 2026: Scan again goes back top-down for the scan, then moves in again
                if viewport['width'] > 1000:
                    page.wait_for_function("window.OwnerPartners.tilt() < 5", timeout=10000)
                expect(radar).to_have_attribute('data-state', 'done', timeout=15000)
                if viewport['width'] > 1000:
                    page.wait_for_function(TILTED, timeout=30000)
                # 7 Dec 2026: map labels show the building type only, never a plot number or cadastral code
                types = {'Housing', 'Commercial', 'Office', 'School', 'Fire station', 'Civic centre', 'Industrial', 'Sports centre', 'Building'}
                labels = [t for t in (page.locator('#map').get_attribute('data-partner-labels') or '').split('|') if t]
                assert set(labels) <= types, (bid, labels)   # P180's case file has no positioned neighbours: no labels
                if bid in ('cep9', 'esc_pereiv'):
                    assert labels, bid
                if bid == 'cep9':
                    assert {'School', 'Civic centre', 'Fire station'} <= set(labels), labels
                if page.locator('#member-list .partner-text').count():
                    expect(page.locator('#member-list .partner-text').first).not_to_contain_text(re.compile(r'\d{7}[A-Z]{2}\d{4}[A-Z]|plot'))
                # 7 Dec 2026: click a top partner on the map to remove it (its link and arrow go, grey, "removed"); again
                # to add it back. CEP9's members are its real agreement: nothing to click.
                partners = page.locator('#map').get_attribute('data-partners') or ''
                if bid == 'cep9':
                    assert partners == ''
                elif partners and viewport['width'] > 1000:
                    first = partners.split('|')[0]
                    # the camera settles after the scan; 13 Dec 2026: 5 s, not 1.5 s, as the map's click test needs the
                    # software-rendered (swiftshader) frames drawn first, which takes a few seconds on this machine
                    page.wait_for_timeout(5000)
                    # 13 Dec 2026: on the tilted close view the partner's ground point can be behind another building,
                    # so try points up its position (roof heights, its type label, the ground) until one toggles it
                    box = page.locator('#map').bounding_box()
                    at, tried = None, 0
                    before = page.evaluate(f"window.OwnerPartners.screenOf('{first}')")
                    for z in (20, 12, 30, 'true', 6, 0):
                        q = page.evaluate(f"window.OwnerPartners.screenOf('{first}', {z})")
                        if not q or not (0 < q['x'] < box['width'] and 0 < q['y'] < box['height']):
                            continue
                        tried += 1
                        page.mouse.click(box['x'] + q['x'], box['y'] + q['y'])
                        try:
                            expect(page.locator('#map')).to_have_attribute('data-removed', first, timeout=3000)
                            at = q
                            break
                        except AssertionError:
                            page.evaluate('window.OwnerPartners.reset()')    # a click on another partner's building: undo it
                            continue
                    if at:
                        expect(page.locator(f'#member-list .neighbour-row.off[data-partner="{first}"]')).to_have_count(1)
                        expect(page.locator('#map')).to_have_attribute('data-partner-labels', re.compile(r'(^|\|)[A-Z][a-z ]+ · removed(\||$)'))
                        # removing a partner does not move the camera (only the Investment tab refits)
                        page.wait_for_timeout(1500)
                        moved = page.evaluate(f"window.OwnerPartners.screenOf('{first}')")
                        assert abs(moved['x'] - before['x']) < 2 and abs(moved['y'] - before['y']) < 2, (bid, 'camera moved', before, moved)
                        page.wait_for_timeout(500)
                        page.mouse.click(box['x'] + at['x'], box['y'] + at['y'])
                        expect(page.locator('#map')).to_have_attribute('data-removed', '', timeout=5000)
                    else:
                        assert not tried, (bid, f'top partner {first} is on the map but no click on it toggled it')
                        print(f'{bid}: top partner {first} is off screen, map click not tried')
                # 7 Dec 2026: the Investment map draws at most 5 coloured arcs, one type-word label each, nothing else
                if page.locator('[data-view="investment"]').is_visible():
                    page.locator('[data-view="investment"]').click()
                    page.wait_for_function("document.querySelector('#map').dataset.arcs !== undefined", timeout=10000)
                    arcs = [a for a in (page.locator('#map').get_attribute('data-arcs') or '').split('|') if a]
                    inv_labels = [t for t in (page.locator('#map').get_attribute('data-partner-labels') or '').split('|') if t]
                    assert len(arcs) <= 5 and len(inv_labels) == len(arcs) and set(inv_labels) <= types, (bid, arcs, inv_labels)
                    if bid in ('cep9', 'esc_pereiv'):
                        assert arcs, bid
                    page.get_by_role('tab', name='Sharing').click()
            assert not errors, errors
            assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
            page.close()
        # prefers-reduced-motion: no sweep, the end state at once
        page = browser.new_page(viewport={'width': 1440, 'height': 900}, reduced_motion='reduce')
        page.goto(f'http://127.0.0.1:{port}/?building=cep9&tab=sharing', wait_until='domcontentloaded')
        expect(page.locator('#radar-overlay')).to_have_attribute('data-state', 'done', timeout=30000)
        close_view_checks(page, 'cep9 (reduced motion)')     # no flight: the close view at once
        page.close()
        print('Sharing radar: desktop, mobile and reduced motion passed')
    finally:
        browser.close()


def partner_list_checks(p, port):
    """10 Dec 2026: Pere IV's 5 listed partners are cards with a switch (was a numbered list). Both routes
    start with all 5 on; switching some off and one back on leaves only those two (hourly route), also on the Investment tab."""
    browser = p.chromium.launch(channel='chrome', headless=True)
    page = browser.new_page(viewport={'width': 1440, 'height': 900})
    page.route('https://**/*', lambda route: route.abort())          # no map needed for the list
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto(f'http://127.0.0.1:{port}/?building=esc_pereiv&tab=sharing', wait_until='domcontentloaded')
    cards = page.locator('#member-list .neighbour-row:not(.is-host)')
    switches = page.locator('#member-list [role=switch]')
    expect(cards).to_have_count(5, timeout=20000)
    expect(switches).to_have_count(5)
    expect(page.locator('#member-list .is-host [role=switch]')).to_have_count(0)
    expect(page.locator('#member-list .neighbour-row.off')).to_have_count(0)     # hourly route (the default): all 5 on
    expect(page.locator('#s-community .community-n')).to_contain_text('5 of 5 partners on (default)')
    expect(page.locator('#partners-reset')).to_have_count(0)
    expect(page.locator('#view-sharing')).to_contain_text('By default all listed partners are in the community; switch any off to see the effect.')
    line = re.compile(r'^[A-Z][a-z ]+ · \d+ m · [\d,]+ kWh of solar used a year · saves €[\d,]+ a year$')
    for i in range(5):
        expect(cards.nth(i).locator('.partner-text')).to_have_text(line)
    for i in (1, 2, 3, 4):
        switches.nth(i).click()
    switches.nth(2).click()                                                      # back on, alone
    expect(page.locator('#member-list [role=switch][aria-checked=true]')).to_have_count(2)
    expect(switches.nth(1)).to_have_attribute('aria-checked', 'false')
    expect(page.locator('#s-community .community-n')).to_contain_text('2 of 5 partners on')
    ids = [switches.nth(i).get_attribute('data-partner-toggle') for i in (0, 2)]
    expect(page.locator('#s-community p.scen-note')).to_have_attribute('data-subset', '|'.join(sorted(ids)))
    # the same switches on the Investment tab: the state is shared, and the neighbour slider is gone
    page.get_by_role('tab', name='Investment').click()
    expect(page.locator('#i-community, #view-investment input[type=range]')).to_have_count(0)
    rows = page.locator('#map-partners [role=switch]')
    expect(rows).to_have_count(5)
    expect(page.locator('#map-partners [role=switch][aria-checked=true]')).to_have_count(2)
    expect(page.locator('#map-partners .map-partner').first).to_contain_text('Host')
    two = page.locator('#i-npv').inner_text()
    rows.nth(1).click()
    expect(page.locator('#map-partners [role=switch][aria-checked=true]')).to_have_count(3)
    expect(page.locator('#i-npv')).not_to_have_text(two)                          # the money follows
    expect(rows.nth(1)).to_be_focused()                                          # redrawn, focus kept
    page.get_by_role('tab', name='Sharing').click()
    expect(switches.nth(1)).to_have_attribute('aria-checked', 'true')
    page.locator('#partners-reset').click()
    expect(page.locator('#member-list [role=switch][aria-checked=true]')).to_have_count(5)
    page.evaluate("document.querySelector('#seg-conn [data-conn=legal]').click()")
    expect(page.locator('#seg-conn [data-conn=legal]')).to_have_attribute('aria-pressed', 'true')
    expect(cards).to_have_count(5)
    expect(page.locator('#member-list .neighbour-row.off')).to_have_count(0)     # all 5 are members
    expect(page.locator('#member-list .partner-text').first).to_have_text(line)
    assert not errors, errors
    browser.close()
    print('Partner list: hourly and fixed routes passed')


def legal_fee0_checks():
    """8 Dec 2026: case files keep legal_fee0 next to legal (no manager fee since 4 Dec 2026, so they are the same
    run): every option's NPV must agree within EUR 1, in every scenario, schedule and layout of every case file."""
    def walk(o, path, out):
        if isinstance(o, dict):
            if isinstance(o.get('legal'), dict) and isinstance(o.get('legal_fee0'), dict) and 'options' in o['legal']:
                out.append((path, o['legal'], o['legal_fee0']))
            for k, v in o.items():
                walk(v, f'{path}.{k}', out)
        elif isinstance(o, list):
            for i, v in enumerate(o):
                walk(v, f'{path}[{i}]', out)
        return out
    n = 0
    for f in sorted((WEB / 'data').glob('*_case.json')):
        for path, a, b in walk(json.loads(f.read_text(encoding='utf-8')), f.name, []):
            assert set(a['options']) == set(b['options']), (path, sorted(a['options']), sorted(b['options']))
            for o in a['options']:
                d = abs(a['options'][o]['npv_eur'] - b['options'][o]['npv_eur'])
                assert d <= 1, (path, o, a['options'][o]['npv_eur'], b['options'][o]['npv_eur'])
                n += 1
    print(f'legal_fee0 = legal: {n} option NPVs within EUR 1')


def legal_fee0_button_checks(p, port, screening='sa65'):
    """8 Dec 2026: a case file with legal and legal_fee0 shows ONE "Legal, fixed" route button, pressed by default.
    13 Dec 2026: no case file has legal_fee0 any more (SA65 was the last, until its 12 Dec rerun), and every case opens on
    its default route (legal_hourly): still ONE "Legal, fixed" button, and the pressed one is the case's default route."""
    browser = p.chromium.launch(channel='chrome', headless=True)
    page = browser.new_page(viewport={'width': 1440, 'height': 900})
    page.route('https://**/*', lambda route: route.abort())
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto(f'http://127.0.0.1:{port}/?building={screening}', wait_until='domcontentloaded')
    legal = page.locator('#seg-conn button', has_text='Legal, fixed')
    expect(legal).to_have_count(1, timeout=20000)
    conn = json.loads((WEB / 'data' / f'{screening}_case.json').read_text(encoding='utf-8')).get('default_conn') or 'legal_fee0'
    expect(page.locator('#seg-conn button[aria-pressed=true]')).to_have_count(1)
    expect(page.locator('#seg-conn button[aria-pressed=true]')).to_have_text(
        {'legal_hourly': 'Legal, hourly coefficients', 'legal_fee0': 'Legal, fixed', 'legal': 'Legal, fixed'}[conn])
    assert not errors, errors
    browser.close()
    print(f'Route buttons: one "Legal, fixed" on {screening}, the default route pressed')


def orientation_checks(p, port, example='esc_pereiv', screening='sa65'):
    """7 Dec 2026: the Panel orientation buttons. On a worked example, South changes the panel count shown and East-West
    brings its numbers back; on a screening-only building South is locked ("worked examples only") and East-West shows."""
    browser = p.chromium.launch(channel='chrome', headless=True)
    page = browser.new_page(viewport={'width': 1440, 'height': 900})
    page.route('https://**/*', lambda route: route.abort())          # no map needed for the numbers
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto(f'http://127.0.0.1:{port}/?building={example}', wait_until='domcontentloaded')
    seg = page.locator('#seg-orient')
    expect(seg.locator('button')).to_have_count(2)
    expect(seg).to_have_attribute('aria-label', 'Panel orientation')
    ew, south = seg.locator('[data-orient=ew]'), seg.locator('[data-orient=south]')
    expect(page.locator('#m-panels')).to_have_text(re.compile(r'^[\d,]+'), timeout=20000)
    expect(ew).to_have_attribute('aria-pressed', 'true')
    expect(ew.locator('.seg-sub')).to_have_text('10°')
    expect(south.locator('.seg-sub')).to_contain_text(re.compile(r'^best tilt: \d+°'))
    before = (page.locator('#kwp-foot').inner_text(), page.locator('#kwp').inner_text(), page.locator('#f-kwh').inner_text())
    south.click()
    expect(south).to_have_attribute('aria-pressed', 'true')
    expect(page.locator('#kwp-foot')).not_to_have_text(before[0])
    expect(page.locator('#roof-copy')).to_contain_text("facing the building's southern side")
    expect(page.locator('#metric-label')).to_contain_text('SOUTH')
    expect(page.locator('#roof-copy')).to_contain_text('tilts from 10° to 35°')
    # 8 Dec 2026 (follow-up): Sharing and Investment always use East-West; South is a what-if on the roof tabs only,
    # so no route is locked, the money stays East-West's and a one-line note says so
    fixed, typical = page.locator('#seg-conn [data-conn=legal]'), page.locator('[data-sched-seg] [data-sched=typical]')
    for b in (fixed, typical.first):
        expect(b).to_be_enabled()
    expect(page.locator('#invest-ew-note')).to_have_text('Sharing and money use East-West, the preferred layout. South is a what-if on the roof tabs only.')
    expect(page.locator('#sharing-ew-note')).to_be_attached()
    expect(page.locator('#invest-orient [data-orient=south]')).to_have_attribute('title', 'East-West only: South is a what-if on Roof potential and Energy to spare')
    expect(page.locator('#ic-costs')).not_to_have_attribute('data-layout', re.compile('_south$'))
    ew.click()
    expect(page.locator('#invest-ew-note')).to_be_hidden()
    expect(ew).to_have_attribute('aria-pressed', 'true')
    for b in (fixed, typical.first):
        expect(b).to_be_enabled()
        expect(b).not_to_contain_text('East-West only')
    expect(page.locator('#kwp-foot')).to_have_text(before[0])
    assert (page.locator('#kwp').inner_text(), page.locator('#f-kwh').inner_text()) == before[1:]
    page.goto(f'http://127.0.0.1:{port}/?building={screening}', wait_until='domcontentloaded')
    expect(page.locator('#m-panels')).to_have_text(re.compile(r'^[\d,]+'), timeout=20000)
    south = page.locator('#seg-orient [data-orient=south]')
    expect(south).to_be_disabled()
    expect(south).to_have_class(re.compile(r'\blocked\b'))
    expect(south.locator('.seg-sub')).to_have_text('worked examples only')
    expect(page.locator('#seg-orient [data-orient=ew]')).to_have_attribute('aria-pressed', 'true')
    assert not errors, errors
    browser.close()
    print('Panel orientation: South on a worked example, locked on a screening building passed')


def project_research_link_checks(p, port):
    """13 Dec 2026: no Research tab. The header's "Project research" link and the evidence links open research.html
    (at their section) as a normal page, and an old ?tab=research&at=roi address lands on research.html#roi."""
    browser = p.chromium.launch(channel='chrome', headless=True)
    page = browser.new_page(viewport={'width': 1440, 'height': 900})
    page.route('https://**/*', lambda route: route.abort())
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto(f'http://127.0.0.1:{port}/', wait_until='domcontentloaded')
    expect(page.locator('#tab-research')).to_have_count(0)
    expect(page.locator('#research-frame')).to_have_count(0)
    link = page.locator('.top-right a[href="research.html"]')
    expect(link).to_have_text('Project research ↗')
    link.click()
    page.wait_for_url(re.compile(r'/research\.html$'))
    expect(page.locator('#overview')).to_be_attached()
    page.goto(f'http://127.0.0.1:{port}/', wait_until='domcontentloaded')
    page.locator('[data-id="esc_pereiv"]').click()
    expect(page.get_by_role('tab', name='Research')).to_have_count(0)
    page.get_by_role('tab', name='Investment').click()
    page.locator('#view-investment .evidence-link a[href="research.html#roi"]').click()
    page.wait_for_url(re.compile(r'/research\.html#roi$'))
    expect(page.locator('#roi')).to_be_in_viewport()
    page.goto(f'http://127.0.0.1:{port}/index.html?tab=research&at=roi', wait_until='domcontentloaded')
    page.wait_for_url(re.compile(r'/research\.html#roi$'))
    page.goto(f'http://127.0.0.1:{port}/ai-models.html', wait_until='domcontentloaded')
    page.wait_for_url(re.compile(r'/research\.html#ai-models$'))
    assert not errors, errors
    browser.close()
    print('Project research: header link, evidence link and old ?tab=research address open research.html')


def install_today_checks(p, port):
    """10 Dec 2026: the break-even chart starts today (2026-2051); CEP9's real plant keeps its history from 2021."""
    browser = p.chromium.launch(channel='chrome', headless=True)
    page = browser.new_page(viewport={'width': 1440, 'height': 900})
    page.route('https://**/*', lambda route: route.abort())
    for bid in ('esc_pereiv', 'esc_bogatell', 'p180', 'a160', 'cem_bogatell', 'cem_marbella', 'incubadora_165', 'cep9'):
        page.goto(f'http://127.0.0.1:{port}/?building={bid}&tab=investment', wait_until='domcontentloaded')
        box = page.locator('#money-so-far')
        expect(box).to_be_visible(timeout=20000)
        if bid == 'cep9':
            expect(page.locator('#money-so-far-title')).to_have_text('Money the owner has made so far')
            expect(box).to_contain_text('2021')
            continue
        expect(page.locator('#money-so-far-title')).to_have_text('If you install today: when you break even')
        expect(page.locator('#money-so-far-tag')).to_have_text('MODELLED')
        expect(page.locator('#money-so-far-svg')).to_have_attribute('aria-label', re.compile('from 2026 to 2051'))
        expect(box).not_to_contain_text(re.compile('CEP9|2021'))
        expect(page.locator('#money-so-far .ms-today, #money-so-far .ms-past')).to_have_count(0)
    browser.close()
    print('Break-even chart: install today passed')


def hourly_days_checks():
    """8 Dec 2026: the day charts are averages of every matching date, not one date of the typical year, so the
    open weekday's solar has no single-cloud dip (an hour 08-16 below half the mean of its two neighbours)."""
    showcase = [x for x in json.loads((WEB / 'data' / 'buildings.json').read_text(encoding='utf-8'))['buildings'] if x.get('showcase')]
    for x in showcase:
        if not x.get('hourly'):
            continue
        hd = json.loads((WEB / 'data' / x['hourly']).read_text(encoding='utf-8'))
        blocks = [hd] + [L for L in (hd.get('layouts') or {}).values() if L.get('days')]
        for b in blocks:
            for k, d in b['days'].items():
                assert d.get('n_days', 0) >= 8 and len(d.get('dates', [])) == d['n_days'], (x['id'], k, d.get('n_days'))
            prod = b['days']['open_weekday']['production_kwh']
            for h in range(8, 17):
                assert prod[h] >= 0.5 * (prod[h - 1] + prod[h + 1]) / 2, (x['id'], 'dip at', h, prod[h - 1:h + 2])
    print('Day charts: averages of 8+ days, no single-cloud dip')


def main():
    legal_fee0_checks()
    hourly_days_checks()
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(WEB))
    # the research card loads 10 files at once: Python's default queue of 5 refuses some on Windows
    server = type('Server', (http.server.ThreadingHTTPServer,), {'request_queue_size': 64})(('127.0.0.1', 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(channel='chrome', headless=True)
            for viewport in ({'width': 1440, 'height': 900}, {'width': 390, 'height': 844}):
                page = browser.new_page(viewport=viewport)
                errors = []
                page.on('pageerror', lambda error: errors.append(str(error)))
                page.route('https://**/*', lambda route: route.abort())
                page.goto(f'http://127.0.0.1:{server.server_port}/', wait_until='domcontentloaded')
                # 2 development cases + 8 offices + 5 schools and sports centres (3 Dec 2026)
                expect(page.locator('#building-list button')).to_have_count(15)
                # the 5 surplus hosts (3 Dec 2026): 4 layouts each with its own sharing and money, legal no fee first
                for bid, search, sports, beach in (('cem_marbella', 'Mar Bella', True, True), ('cem_bogatell', 'Complex Esportiu Municipal Bogatell', True, False),
                                                   ('esc_bogatell', 'Escola Bogatell', False, False), ('esc_pereiv', 'Pere IV', False, False),
                                                   ('esc_marbella', 'Escola La Mar Bella', False, False)):
                    page.get_by_label('START WITH A BUILDING').fill(search)
                    page.locator(f'[data-id="{bid}"]').click()
                    expect(page.locator('#case-kind')).to_contain_text('SURPLUS HOST CANDIDATE')
                    expect(page.locator('#m-panels')).to_have_text(re.compile(r'^[\d,]+'))
                    expect(page.locator('#roof-hypo')).to_contain_text('Screening estimate: synthetic demand, roof treated as empty, not measured')
                    if sports:
                        expect(page.locator('#roof-hypo')).to_contain_text('Sports electricity use per m² unconfirmed (ASSUMPTION)')
                    assert page.locator('#roof-pvgis').is_hidden()          # all 5 on LiDAR now
                    page.get_by_role('tab', name='Sharing').click()
                    expect(page.locator('#s-guests')).to_be_visible()
                    # neighbour range (4 Dec 2026): 100 m active (shown as 150 m from 9 Dec 2026), 500 m / 1 km / 2 km locked with the service note
                    expect(page.locator('#s-range button[aria-pressed=true]')).to_have_text('150 m')
                    expect(page.locator('#s-range button.locked:disabled')).to_have_count(3)
                    expect(page.locator('#s-range')).to_contain_text('Wider ranges available on request as a service (Spanish rules allow up to 5 km for solar up to 5 MW, RDL 7/2026)')
                    if beach:
                        expect(page.locator('#s-guests')).to_contain_text('No buildings within 150 m')
                    elif bid == 'esc_marbella':     # 13 Dec 2026: since the 12 Dec rerun (one panel axis per part) it has
                        # 2,738 kWh of spare solar and partners share it (before: under 5% to the grid, no guest added)
                        expect(page.locator('#s-guests')).to_contain_text('share the solar')
                    else:                           # fixed shares: why sharing can earn less (4 Dec 2026)
                        # 10 Dec 2026: in the drop-down "Why sharing can earn less, and how partners are picked", closed by default
                        expect(page.locator('#s-why > summary')).to_be_visible()
                        expect(page.locator('#s-fixed-why')).not_to_have_attribute('hidden', re.compile('.*'))
                    page.get_by_role('tab', name='Investment').click()
                    expect(page.locator('#invest-full')).to_be_visible()
                    expect(page.locator('#map-investment')).to_be_visible()
                    # 10 Dec 2026: the gain / loss option rows are gone; "Compare the options" shows every option
                    expect(page.locator('#options, #options-head')).to_have_count(0)
                    expect(page.locator('.investment-chart .investment-chart-row').first).to_be_visible()
                    # each case opens on its own default route (4 Dec 2026: legal_hourly once rerun with hourly coefficients)
                    conn = json.loads((WEB / 'data' / f'{bid}_case.json').read_text(encoding='utf-8')).get('default_conn')
                    expect(page.locator('#seg-conn button[aria-pressed="true"]')).to_have_text(
                        {'legal_hourly': 'Legal, hourly coefficients', 'legal_fee0': 'Legal, fixed'}[conn])
                    expect(page.locator('#seg-conn')).not_to_contain_text('€25')
                    if conn == 'legal_hourly':
                        expect(page.locator('#conn-note')).to_contain_text('our proposed table, not a signed agreement')
                    # 13 Dec 2026: one row per East-West layout listed in the case file (4, or fewer when a main-layout
                    # rerun left a layout with only old results off the website: Escola La Mar Bella's 420 W Fill since 12 Dec)
                    case_layouts = json.loads((WEB / 'data' / f'{bid}_case.json').read_text(encoding='utf-8')).get('layouts') or {}
                    n_lay = len([k for k in case_layouts if not k.endswith('_south')]) or 4
                    expect(page.locator('#lc-body tr')).to_have_count(n_lay)
                    expect(page.locator('#lc-body')).not_to_contain_text('ecommended')
                    # 7 Dec 2026: gain / loss bars grouped by layout (3 each: sell, share, battery), the table behind
                    # "Show as table"; a layout that does not fit shows one line for its group, no bars
                    fit_rows = 3 * (n_lay - page.locator('#lc-body td.nofit[colspan]').count())
                    expect(page.locator('#lc-chart .lc-group')).to_have_count(n_lay)
                    expect(page.locator('#lc-chart .lc-row')).to_have_count(fit_rows)
                    expect(page.locator('#lc-chart .lc-chart-title')).to_have_text('Total return over 25 years')
                    expect(page.locator('#lc-chart')).not_to_contain_text("doesn't pay back")
                    expect(page.locator('#lc-chart .lc-group .lc-shown')).to_have_count(1)   # one grey band: the picked layout
                    expect(page.locator('#lc-chart')).not_to_contain_text('pays back')
                    expect(page.locator('#lc-table')).to_be_hidden()
                    page.locator('#lc-toggle').click()
                    expect(page.locator('#lc-table')).to_be_visible()
                    expect(page.locator('#lc-chart')).to_be_hidden()
                    expect(page.locator('#lc-toggle')).to_have_text('Show as chart')
                    page.locator('#lc-toggle').click()
                    expect(page.locator('#lc-chart .lc-row')).to_have_count(fit_rows)
                    first = page.locator('#lc-body tr.shown td').first.inner_text()
                    page.get_by_role('tab', name='Roof potential').click()
                    other = 'neat' if bid == 'esc_marbella' else 'max'        # Escola La Mar Bella opens on fill (no neat block fits)
                    page.locator(f'#seg-option button[data-option="{other}"]').click()
                    page.get_by_role('tab', name='Investment').click()
                    if bid == 'esc_marbella':
                        expect(page.locator('#invest-reason')).to_contain_text('Does not fit')
                    else:
                        assert page.locator('#lc-body tr.shown td').first.inner_text() != first   # the layout switch moved the money
                    page.get_by_role('tab', name='Roof potential').click()
                    page.get_by_role('button', name='Change building').click()
                # A100: stopped at step 02 (no roof in the LiDAR): candidate pin with its reason
                page.get_by_label('START WITH A BUILDING').fill('Almog')
                page.locator('[data-id="a100"]').click()
                expect(page.get_by_text('Roof potential is not yet available')).to_be_visible()
                expect(page.locator('#candidate-scale')).to_contain_text('Pending: no usable roof')
                assert page.locator('#roof-ready').is_hidden()
                page.get_by_role('tab', name='Investment').click()
                expect(page.locator('#invest-reason')).to_contain_text('Pending:')
                page.get_by_role('tab', name='Roof potential').click()
                # Incubadora: no office floor in Catastro; since 13 Dec 2026 its demand is the covered floor ('floor':
                # 'covered'), so it is a full worked example: no pending reason, the Sharing tab's hourly chart
                page.get_by_role('button', name='Change building').click()
                page.get_by_label('START WITH A BUILDING').fill('Incubadora')
                page.locator('[data-id="incubadora_165"]').click()
                expect(page.locator('#m-panels')).to_have_text(re.compile(r'^[\d,]+'))
                page.get_by_role('tab', name='Sharing').click()
                expect(page.locator('#sharing-reason')).not_to_contain_text('Catastro lists no office floor area')
                expect(page.locator('#sharing-profile-title')).to_have_text('Production vs consumption')
                page.get_by_role('tab', name='Roof potential').click()
                # SA65: full building with no surplus: one line on the Sharing tab, A vs C on the Investment tab
                page.get_by_role('button', name='Change building').click()
                page.get_by_label('START WITH A BUILDING').fill('Sancho')
                page.locator('[data-id="sa65"]').click()
                expect(page.locator('#case-example')).to_have_text('Screening only, not a worked example')
                expect(page.locator('#roof-note')).to_contain_text('Study assumption: the roof is treated as empty')
                page.get_by_role('tab', name='Sharing').click()
                expect(page.locator('#sharing-none-text')).to_contain_text('nothing is left to share')
                page.get_by_role('tab', name='Investment').click()
                expect(page.locator('.investment-chart')).to_contain_text('Add a battery')
                page.get_by_role('tab', name='Roof potential').click()
                # ATRIUM: four towers added into one roof result
                page.get_by_role('button', name='Change building').click()
                page.get_by_label('START WITH A BUILDING').fill('ATRIUM')
                page.locator('[data-id="atrium_22"]').click()
                expect(page.locator('#m-panels')).to_have_text(re.compile(r'^[\d,]+'))
                expect(page.locator('#roof-note')).to_contain_text('Terraces (not used)')
                # P180: full building, no duplicate pin, roof treated as empty (no switch)
                page.get_by_role('button', name='Change building').click()
                page.get_by_label('START WITH A BUILDING').fill('Pallars 180')
                expect(page.locator('[data-id="p180"]')).to_have_count(1)
                page.locator('[data-id="p180"]').click()
                expect(page.locator('#case-example')).to_have_text('Worked example')       # 4 Dec 2026: one of the five
                expect(page.locator('#m-panels')).to_have_text('180')
                assert page.locator('#roof-state-box').is_hidden()
                expect(page.get_by_text('screening estimate: synthetic demand, hypothetical panels, not measured').first).to_be_attached()
                page.get_by_role('tab', name='Investment').click()
                expect(page.locator('#invest-full')).to_be_visible()
                expect(page.locator('#i-npv')).not_to_have_text('—')
                page.get_by_role('tab', name='Roof potential').click()
                page.get_by_role('button', name='Change building').click()
                page.get_by_label('START WITH A BUILDING').fill('A160')
                page.locator('[data-id="a160"]').click()
                expect(page.locator('#m-panels')).to_have_text(re.compile(r'^[\d,]+'))
                assert page.locator('#roof-pending').is_hidden()
                page.get_by_role('button', name='Change building').click()
                page.get_by_label('START WITH A BUILDING').fill('Quatre Cantons')
                page.locator('[data-id="cep9"]').click()
                page.get_by_role('tab', name='Sharing').click()
                expect(page.locator('#sharing-profile')).to_be_visible()
                expect(page.locator('#sharing-profile-chart svg')).to_have_count(1)
                # 7 Dec 2026: CEP9's partners' consumption = its real members' hourly demand (step 7 guest demand file),
                # on the same three days as the other worked examples; its 124 kWh peak fits one axis
                expect(page.locator('#sharing-profile-chart svg')).to_have_attribute('aria-label', "Open weekday hourly comparison. Production, Host consumption, Sharing partners' consumption, Shared nearby and Still to the grid.")
                expect(page.locator('#profile-day-options button')).to_have_text(DAY_BUTTONS)
                page.get_by_role('button', name='August weekday').click()
                expect(page.locator('#profile-day-options button[aria-pressed="true"]')).to_have_text('August weekday')
                page.get_by_role('button', name='Open weekday').click()
                expect(page.locator('#sharing-profile-chart svg')).not_to_have_attribute('data-y-max-right', re.compile('.*'))
                assert 124 <= float(page.locator('#sharing-profile-chart svg').get_attribute('data-y-max')) <= 200
                expect(page.locator('#sharing-profile-gap')).to_contain_text('Average of 22 open weekdays, May 2023 · Open weekday.')
                expect(page.locator('#sharing-profile-gap')).to_contain_text('the 4 real community members')
                expect(page.locator('#sharing-profile-gap')).not_to_contain_text('right-hand scale')
                page.get_by_role('tab', name='Investment').click()
                expect(page.locator('#invest-full')).to_be_visible()
                expect(page.locator('#seg-conn button[aria-pressed="true"]')).to_have_text('Legal, fixed')   # CEP9: real fixed shares
                expect(page.locator('#seg-conn')).to_contain_text('What if: Legal, hourly coefficients')
                expect(page.locator('#i-npv')).not_to_have_text('—')
                # 6 Dec 2026: every worked example shows the hourly day chart in the Sharing tab, and (7 Dec 2026) the
                # 8,760-hour spare chart in the Energy to spare tab (hourly-charts.js, data/hourly/<id>.json); one
                # layout charted, the others locked
                showcase = [x for x in json.loads((WEB / 'data' / 'buildings.json').read_text(encoding='utf-8'))['buildings'] if x.get('showcase')]
                for x in showcase:
                    page.get_by_role('tab', name='Roof potential').click()
                    page.get_by_role('button', name='Change building').click()
                    page.get_by_label('START WITH A BUILDING').fill(x['name'])
                    page.locator(f'[data-id="{x["id"]}"]').click()
                    page.get_by_role('tab', name='Sharing').click()
                    expect(page.locator('#spare-toggle')).to_have_count(0)
                    if not x.get('hourly'):
                        page.get_by_role('tab', name='Energy to spare').click()
                        expect(page.locator('#spare-not-run')).to_contain_text('Not run yet')
                        continue
                    # Sharing (7 Dec 2026): "Production vs consumption" with the chosen partners' consumption (purple), shaded
                    # Shared nearby = min(spare, partners) and Still to the grid; solid lines only
                    expect(page.locator('#sharing-profile-title')).to_have_text('Production vs consumption')
                    expect(page.locator('#hourly-day-chart')).to_have_count(0)
                    hd = json.loads((WEB / 'data' / x['hourly']).read_text(encoding='utf-8'))
                    partners = not hd.get('partner_demand_note')
                    expect(page.locator('#sharing-profile-chart polyline')).to_have_count(3 if partners else 2)
                    if partners:
                        expect(page.locator('#sharing-profile-chart polyline[data-series="partners"]')).to_have_attribute('stroke', '#6b4bc4')
                        expect(page.locator('#sharing-profile-legend')).to_contain_text("Sharing partners' consumption")
                        expect(page.locator('#sharing-profile-legend')).to_contain_text('Shared nearby')
                        expect(page.locator('#sharing-profile-legend')).to_contain_text('Still to the grid')
                    elif not any((hd.get('sharing_partners') or {}).values()):
                        # 13 Dec 2026: a worked example with no guests within 100 m (CEM Mar Bella): the page says so,
                        # the chart has production and host consumption only, and no error
                        expect(page.locator('#sharing-profile-gap')).to_contain_text('No sharing partners on this route.')
                        expect(page.locator('#sharing-profile-chart polyline[data-series="partners"]')).to_have_count(0)
                    else:
                        expect(page.locator('#sharing-profile-gap')).to_contain_text("Partners' hourly use not exported yet.")
                    expect(page.locator('#sharing-profile-chart polyline[stroke-dasharray]')).to_have_count(0)
                    expect(page.locator('#sharing-profile-legend')).to_contain_text('Production')
                    expect(page.locator('#sharing-profile-legend')).to_contain_text('Host consumption')
                    expect(page.locator('#profile-day-options button')).to_have_text(DAY_BUTTONS)
                    for btn in page.locator('#profile-day-options button').all():
                        btn.click()
                        fits(page, '#sharing-profile-chart', x['id'])
                        expect(page.locator('#sharing-profile-chart [data-offscale]')).to_have_count(0)
                        lines = page.locator('#sharing-profile-chart polyline')
                        assert lines.nth(0).get_attribute('points') != lines.nth(1).get_attribute('points'), (x['id'], btn.inner_text())
                        assert page.locator('#sharing-profile-chart polygon').count() <= 2
                        assert page.locator('#sharing-profile-chart polygon:not(.profile-spare-area):not(.profile-shared-area)').count() == 0
                        # shared never above the spare solar or the partners' line; host + shared + to grid = production
                        for h in json.loads(page.locator('#sharing-profile-chart svg').get_attribute('data-hours')):
                            if h['shared'] is None:
                                continue
                            assert h['shared'] <= h['spare'] + 1e-9 and h['shared'] <= h['partners'] + 1e-9, (x['id'], h)
                            if h['production'] > h['host']:
                                assert abs(h['host'] + h['shared'] + h['to_grid'] - h['production']) < 1e-6, (x['id'], h)
                        # 9 Dec 2026: the pies under the chart are for the day the chart shows only, and use the same hours:
                        # from the panels = min(production, host use) for the host, "shared nearby" for the partners
                        hours = json.loads(page.locator('#sharing-profile-chart svg').get_attribute('data-hours'))
                        expect(page.locator('#sharing-pies .share-day')).to_have_count(1)
                        active = page.locator('#sharing-pies .share-day.is-active')
                        expect(active.locator('strong')).to_have_text(btn.inner_text())
                        hf = active.locator('figure[data-who="host"]')
                        assert abs(float(hf.get_attribute('data-solar')) - sum(min(h['production'], h['host']) for h in hours)) < 0.1, x['id']
                        assert abs(float(hf.get_attribute('data-use')) - sum(h['host'] for h in hours)) < 0.1, x['id']
                        pf = active.locator('figure[data-who="partners"]')
                        if partners and pf.get_attribute('data-solar') is not None:
                            assert abs(float(pf.get_attribute('data-solar')) - sum(h['shared'] or 0 for h in hours)) < 0.1, x['id']
                            assert abs(float(pf.get_attribute('data-use')) - sum(h['partners'] or 0 for h in hours)) < 0.1, x['id']
                    if x['id'] == 'esc_pereiv':   # the brief's check: Base, 21 May 2025, the purple line drawn
                        page.locator('#profile-day-options button', has_text='Open weekday').click()
                        expect(page.locator('#sharing-profile-gap')).to_contain_text('Average of 21 open weekdays, May 2025')
                        expect(page.locator('#sharing-profile-chart polyline[data-series="partners"]')).to_have_count(1)
                        # the partners dwarf the building: one log scale for every line (9 Dec 2026; was a right-hand
                        # axis), the Energy to spare chart stays linear
                        expect(page.locator('#sharing-profile-chart svg')).to_have_attribute('data-scale', 'log')
                        expect(page.locator('#sharing-profile-chart [data-axis="right"]')).to_have_count(0)
                        expect(page.locator('#sharing-profile-chart [data-axis="left"].profile-axis-title')).to_have_text('kWh each hour (log scale)')
                        expect(page.locator('#sharing-profile-gap')).to_contain_text('Log scale: each gridline is 10 times the one below')
                        page.get_by_role('tab', name='Energy to spare').click()
                        page.locator('#spare-day-options button', has_text='Open weekday').click()
                        expect(page.locator('#spare-day-chart svg')).to_have_attribute('data-scale', 'linear')
                        page.get_by_role('tab', name='Sharing').click()
                    # 10 Dec 2026: the switches set the partners (the slider is gone): the purple line and the pies follow them
                    expect(page.locator('#view-sharing input[type=range]')).to_have_count(0)
                    switches = page.locator('#member-list [data-partner-toggle]')
                    if switches.count():
                        n = switches.count()
                        for i in range(1, n):
                            if switches.nth(i).get_attribute('aria-checked') == 'true':
                                switches.nth(i).click()
                        expect(page.locator('#sharing-profile-gap')).to_contain_text('the one partner chosen')
                        one = float(page.locator('#sharing-pies .is-active figure[data-who="partners"]').get_attribute('data-use'))
                        for i in range(1, n):
                            switches.nth(i).click()
                        if n > 1:
                            expect(page.locator('#sharing-profile-gap')).to_contain_text(f'the {n} partners chosen')
                        # more partners, more use to cover (9 Dec 2026)
                        assert float(page.locator('#sharing-pies .is-active figure[data-who="partners"]').get_attribute('data-use')) >= one, x['id']
                        # 10 Dec 2026 (round 2): all listed partners on is the default, so there is nothing to reset
                        expect(page.locator('#partners-reset')).to_have_count(0)
                        assert page.locator('#member-list [data-partner-toggle][aria-checked=false]').count() == 0, x['id']
                    # 7 Dec 2026: remove a partner (map click or the list's link, the same toggle); the numbers come from
                    # the precomputed subsets (step 07 --partner-subsets, step 08 roi subsets), never worked out here
                    toggles = page.locator('#member-list [data-partner-toggle]')
                    if x['id'] == 'cep9':
                        expect(toggles).to_have_count(0)
                    elif toggles.count():
                        n = page.locator('#member-list [data-partner-toggle][aria-checked=true]').count()     # the default community
                        before = page.locator('#s-community .scen-note').inner_text()
                        first = toggles.first.get_attribute('data-partner-toggle')
                        toggles.first.click()
                        expect(page.locator(f'#member-list .neighbour-row.off[data-partner="{first}"]')).to_have_count(1)
                        expect(page.locator('#s-community .community-n')).to_contain_text('1 removed by you')
                        expect(page.locator(f'#member-list [data-partner-toggle="{first}"]')).to_have_attribute('aria-checked', 'false')
                        expect(page.locator('#partners-reset')).to_be_visible()
                        expect(page.locator('#partners-no-replace')).to_have_text('Removed partners are not replaced; the search only ranks the top 5 (ASSUMPTION).')
                        summary = page.locator('#s-community p.scen-note[data-subset]')
                        assert summary.get_attribute('data-subset') != 'missing', (x['id'], 'subset not exported')
                        if n == 1:
                            expect(summary).to_contain_text('No partners: the host uses its own solar and the rest goes to the grid')
                        else:
                            # the summary now reads the subset without the removed partner; its rounded numbers can
                            # match the full set (P180: little spare energy, the others absorb the share)
                            assert first not in summary.get_attribute('data-subset').split('|'), (x['id'], before)
                            expect(page.locator('#sharing-profile-gap')).to_contain_text('(1 removed by you)')
                        page.get_by_role('tab', name='Investment').click()
                        expect(page.locator('#i-partners')).to_be_visible()
                        assert page.locator('#i-partners').get_attribute('data-subset') != 'missing', x['id']
                        page.get_by_role('tab', name='Sharing').click()
                        for t in page.locator('#member-list [data-partner-toggle]').all():   # switch off everyone left
                            if t.get_attribute('aria-checked') == 'true':
                                t.click()
                        expect(page.locator('#s-community p.scen-note[data-subset]')).to_contain_text('No partners: the host uses its own solar')
                        expect(page.locator('#sharing-profile-gap')).to_contain_text('No partners: the host uses its own solar')
                        page.get_by_role('tab', name='Investment').click()
                        expect(page.locator('#i-partners')).to_contain_text('No partners')
                        expect(page.locator('.investment-chart')).not_to_contain_text('Share with neighbours')
                        page.get_by_role('tab', name='Sharing').click()
                        page.locator('#partners-reset').click()
                        expect(page.locator('#member-list [data-partner-toggle][aria-checked=true]')).to_have_count(n)
                        expect(page.locator('#s-community p.scen-note[data-subset]')).to_have_text(before)
                    if x['id'] == 'esc_bogatell':   # the route (Investment tab) redraws the partners
                        page.get_by_role('tab', name='Investment').click()
                        fixed = page.locator('#seg-conn button', has_text='Legal, fixed')
                        if fixed.count():
                            fixed.click()
                            page.get_by_role('tab', name='Sharing').click()
                            expect(page.locator('#sharing-profile-gap')).to_contain_text('(Legal, fixed)')
                            page.get_by_role('tab', name='Investment').click()
                            page.locator('#seg-conn button', has_text='Legal, hourly coefficients').click()
                        page.get_by_role('tab', name='Sharing').click()
                        expect(page.locator('#sharing-profile-gap')).to_contain_text('(Legal, hourly coefficients)')
                    # Energy to spare: the plain day chart (moved here, 7 Dec 2026), Production and Host consumption
                    page.get_by_role('tab', name='Energy to spare').click()
                    expect(page.locator('#spare-day-title')).to_have_text('Production vs consumption')
                    expect(page.locator('#spare-day-chart polyline')).to_have_count(2)
                    expect(page.locator('#spare-day-legend')).to_contain_text('Spare solar')
                    expect(page.locator('#spare-day-note')).not_to_contain_text('Sharing not rerun yet')
                    expect(page.locator('#spare-day-note')).to_contain_text("Host consumption = the building's hourly demand")
                    expect(page.locator('#spare-day-options button')).to_have_text(DAY_BUTTONS)
                    expect(page.locator('#spare-day').get_by_text('Modelled average day')).to_have_count(1)
                    for btn in page.locator('#spare-day-options button').all():
                        btn.click()
                        fits(page, '#spare-day-chart', x['id'])
                        expect(page.locator('#spare-day-note')).to_contain_text(f"· {btn.inner_text()}.")
                    page.get_by_role('tab', name='Sharing').click()
                    # Energy to spare: the charted layout selected and named, the others locked with the note;
                    # produced, used by the building (= produced - spare), spare and its share from the same file
                    page.get_by_role('tab', name='Energy to spare').click()
                    # 7 Dec 2026: a scrolling panel replaces the 3D map (hidden, kept): the plan on top, then the charts;
                    # the switches and the four numbers stay in the tab
                    expect(page.locator('#spare-left')).to_be_visible()
                    expect(page.locator('#spare-charts')).to_have_attribute('data-building', x['id'])
                    expect(page.locator('#spare-left #spare-heatmap svg')).to_have_count(1)
                    expect(page.locator('#view-spare #spare-totals')).to_have_count(1)
                    if viewport['width'] > 900:   # desktop: the map is only hidden; a phone hides the map column, the panel sits in the tab
                        assert page.evaluate("getComputedStyle(document.getElementById('map')).visibility") == 'hidden'
                        assert page.evaluate("document.getElementById('map').clientWidth") > 300, 'the map keeps its size'
                    else:
                        expect(page.locator('#spare-stage-slot #spare-left')).to_have_count(1)
                    owner = json.loads((WEB / 'data' / x['map']).read_text(encoding='utf-8'))
                    if x['id'] == 'cep9':
                        expect(page.locator('#spare-plan-title')).to_have_text('Panel placement · As installed')
                        expect(page.locator('#spare-plan-svg')).to_have_attribute('data-real-blocks', str(len(owner['real']['outline']['features'])))
                    else:
                        expect(page.locator('#spare-plan-title')).to_have_text('Panel placement · Commercial Standard, Neat blocks')
                        expect(page.locator('#spare-plan-svg')).to_have_attribute('data-panel-shapes', str(len(owner['layouts']['540_neat']['geojson']['features'])))
                    expect(page.locator('#spare-plan-svg image, #spare-plan-svg .plan-bg')).not_to_have_count(0)
                    main_layout = 'As installed' if x['id'] == 'cep9' else 'Commercial Standard, Neat blocks'
                    expect(page.locator('#spare-title')).to_have_text(f'Spare solar, every hour of the year · {main_layout} · Base demand')
                    # 8 Dec 2026: the Roof tab's Panel type and Layout switches (CEP9: As installed greys the panel type)
                    expect(page.locator('#spare-layouts [data-picker="option"] button[aria-pressed="true"]')).to_have_text('As installed' if x['id'] == 'cep9' else 'Neat blocks')
                    if x['id'] == 'cep9':   # 8 Dec 2026 (B2): both panel types open their what-if layouts
                        expect(page.locator('#spare-layouts [data-picker="wp"] button.locked')).to_have_count(0)
                        expect(page.locator('#spare-layouts [data-option] .seg-sub')).to_have_text(['what-if', 'what-if'])
                    else:
                        expect(page.locator('#spare-layouts [data-picker="wp"] button[aria-pressed="true"]')).to_have_attribute('data-wp', '540')
                    # 7 Dec 2026: every layout has hourly results (step 03) for the 5 worked examples: nothing locked
                    expect(page.locator('#spare-layouts [data-picker="option"] button.locked')).to_have_count(0)
                    expect(page.locator('#spare-layout-note')).to_have_count(0)
                    if x['id'] == 'cep9':   # low / high stay locked for CEP9
                        expect(page.locator('#spare-scenario button.locked:disabled')).to_have_count(2)
                        expect(page.locator('#spare-scenario-note')).to_contain_text('Not run yet: no hourly results for this option.')
                    expect(page.locator('#spare-label')).to_contain_text('Actual case study' if x['id'] == 'cep9' else 'Worked example · modelled from synthetic demand')
                    for scen in ['low', 'high', 'base'] if len(hd['scenarios']) == 3 else ['base']:
                        page.locator('#spare-scenario button', has_text=scen.title()).click()
                        P, S = hd['production_kwh_year'], hd['totals'][scen]['spare_kwh']
                        share = round(S / P * 1000) / 10
                        expect(page.locator('#spare-totals [data-fact="produced"] strong')).to_have_text(f'{P:,} kWh')
                        expect(page.locator('#spare-totals [data-fact="used"]')).to_contain_text(f'{P - S:,} kWh{100 - share:.1f}% of the solar')
                        expect(page.locator('#spare-totals [data-fact="spare"] strong')).to_have_text(f'{S:,} kWh')
                        expect(page.locator('#spare-totals [data-fact="share"] strong')).to_have_text(f'{share:.1f}%')
                        # the day chart follows the scenario switch
                        expect(page.locator('#spare-day-note')).to_contain_text(f'{scen.title()} demand')
                    if x['id'] == 'cep9':   # As installed / Base keeps CEP9's figures
                        expect(page.locator('#spare-totals [data-fact="produced"] strong')).to_have_text('72,398 kWh')   # 8 Dec 2026: East-West on blocks B, C, D (was 77,405 south x 108/85)
                        expect(page.locator('#spare-totals [data-fact="used"] strong')).to_contain_text('40,965 kWh')
                        expect(page.locator('#spare-totals [data-fact="spare"] strong')).to_have_text('31,433 kWh')
                    # each layout x scenario: used + spare = produced, from its own block; the title, the plan, the day
                    # chart and the Roof tab's switches follow; the loop ends on the default layout, base demand
                    labels = {'540_neat': 'Commercial Standard, Neat blocks', '540_max': 'Commercial Standard, Fill the roof',
                              '420_neat': 'Residential Standard, Neat blocks', '420_max': 'Residential Standard, Fill the roof', 'as_installed': 'As installed'}

                    def pick_layout(k):
                        if k == 'as_installed':
                            page.locator('#spare-layouts [data-key="as_installed"]').click()
                            return
                        wp_btn = page.locator(f'#spare-layouts [data-picker="wp"] button[data-wp="{k[:3]}"]')
                        if wp_btn.get_attribute('aria-pressed') != 'true':
                            if wp_btn.is_disabled():    # As installed: pick a layout option first, then the panel type
                                page.locator(f'#spare-layouts [data-option="{k[4:]}"]').click()
                                wp_btn = page.locator(f'#spare-layouts [data-picker="wp"] button[data-wp="{k[:3]}"]')
                            if wp_btn.get_attribute('aria-pressed') != 'true':
                                wp_btn.click()
                        opt = page.locator(f'#spare-layouts [data-option="{k[4:]}"]')
                        if opt.get_attribute('aria-pressed') != 'true':
                            opt.click()
                        expect(page.locator(f'#spare-layouts [data-option="{k[4:]}"]')).to_have_attribute('aria-pressed', 'true')
                    order = [k for k in ['540_neat', '540_max', '420_neat', '420_max', 'as_installed'] if k != hd['layout'] and (k != 'as_installed' or x['id'] == 'cep9')] + [hd['layout']]
                    days = []
                    for k in order:
                        lab = labels[k]
                        pick_layout(k)
                        L = hd if k == hd['layout'] else hd['layouts'][k]
                        for scen in [sc for sc in ['low', 'high', 'base'] if sc in L['scenarios']]:
                            page.locator('#spare-scenario button', has_text=scen.title()).click()
                            P, S = L['production_kwh_year'], L['totals'][scen]['spare_kwh']
                            share = round(S / P * 1000) / 10
                            wi = ' (what-if)' if x['id'] == 'cep9' and k != 'as_installed' else ''
                            expect(page.locator('#spare-title')).to_have_text(f'Spare solar, every hour of the year · {lab}{wi} · {scen.title()} demand')
                            expect(page.locator('#spare-totals [data-fact="produced"] strong')).to_have_text(f'{P:,} kWh')
                            expect(page.locator('#spare-totals [data-fact="used"]')).to_contain_text(f'{P - S:,} kWh{100 - share:.1f}% of the solar')
                            expect(page.locator('#spare-totals [data-fact="spare"] strong')).to_have_text(f'{S:,} kWh')
                            if k != 'as_installed':   # the Roof table's kWh for this layout
                                assert abs(P - owner['layouts'][k]['yearly_kwh']) <= 0.01 * owner['layouts'][k]['yearly_kwh']
                        days.append(page.locator('#spare-day-chart polyline').first.get_attribute('points'))
                        wi = ' (what-if)' if x['id'] == 'cep9' and k != 'as_installed' else ''
                        expect(page.locator('#spare-plan-title')).to_have_text(f'Panel placement · {lab}{wi}')   # the plan follows
                        if x['id'] == 'cep9':   # the real plant stays on the plan with every layout (B2)
                            expect(page.locator('#spare-plan-svg')).to_have_attribute('data-real-blocks', str(len(owner['real']['outline']['features'])))
                        if k != 'as_installed':   # the plan and the map follow the layout picked here
                            expect(page.locator('#spare-plan-svg')).to_have_attribute('data-panel-shapes', str(len(owner['layouts'][k]['geojson']['features'])))
                            expect(page.locator('#seg-wp button[aria-pressed="true"]')).to_have_attribute('data-wp', k[:3])
                            expect(page.locator(f'#seg-option button[data-option="{k[4:]}"]')).to_have_attribute('aria-pressed', 'true')
                    assert len(set(days)) == len(order), 'the day chart follows the layout'
                    if x['id'] == 'esc_pereiv':   # the rerun of 11 Dec 2026 (the better pair direction), base
                        expect(page.locator('#spare-totals [data-fact="used"]')).to_contain_text('55,901 kWh40.7% of the solar')
                        expect(page.locator('#spare-totals [data-fact="spare"] strong')).to_have_text('81,368 kWh')
                    page.get_by_role('tab', name='Sharing').click()
                    expect(page.locator('#spare-left')).to_be_hidden()
                    assert page.evaluate("getComputedStyle(document.getElementById('map')).visibility") == 'visible'
                # a building with no hourly results: the note, no numbers
                other = next(x for x in json.loads((WEB / 'data' / 'buildings.json').read_text(encoding='utf-8'))['buildings'] if not x.get('hourly'))
                page.get_by_role('tab', name='Roof potential').click()
                page.get_by_role('button', name='Change building').click()
                page.get_by_label('START WITH A BUILDING').fill(other['name'])
                page.locator(f'[data-id="{other["id"]}"]').click()
                page.get_by_role('tab', name='Energy to spare').click()
                expect(page.locator('#spare-not-run')).to_contain_text('Not run yet')
                expect(page.locator('#spare-totals')).to_have_count(0)
                # keyboard: the new tab sits between Roof potential and Sharing
                page.locator('#tab-spare').focus()
                page.keyboard.press('ArrowRight')
                expect(page.locator('#tab-sharing')).to_be_focused()
                page.keyboard.press('ArrowLeft')
                page.keyboard.press('ArrowLeft')
                expect(page.locator('#tab-roof')).to_be_focused()
                page.keyboard.press('ArrowRight')
                expect(page.locator('#tab-spare')).to_have_attribute('aria-selected', 'true')
                assert not errors, errors
                assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
                page.close()
            browser.close()
            partner_list_checks(p, server.server_port)
            orientation_checks(p, server.server_port)
            legal_fee0_button_checks(p, server.server_port)
            project_research_link_checks(p, server.server_port)
            install_today_checks(p, server.server_port)
            radar_checks(p, server.server_port)
    finally:
        server.shutdown()
        server.server_close()
    print('Candidate selection: desktop and mobile passed')


if __name__ == '__main__':
    main()

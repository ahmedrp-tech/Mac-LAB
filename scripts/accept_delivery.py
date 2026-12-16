"""Exercise the full scenario and fault catalogs and capture the locally served UI."""
import hashlib
import os
from pathlib import Path
import re

from playwright.sync_api import expect, sync_playwright


def api(page, path):
    response = page.request.get('/api/v1/' + path)
    assert response.ok, (path, response.status, response.text())
    return response.json()


def prepare(page, scenario, rate, paired):
    if not page.locator('#scenario').is_visible():
        page.locator('#setup-panel > summary').click()
    page.locator('#scenario').select_option(scenario)
    page.locator('#rate').select_option(rate)
    page.locator('#compare').set_checked(paired)
    with page.expect_response(lambda response: response.url.endswith('/api/v1/runs')
                              and response.request.method == 'POST') as created:
        page.locator('#create').click()
    response = created.value
    assert response.ok, response.text()
    expect(page.locator('#run-state')).to_have_text('READY')
    return 'runs/' + response.json()['id']


def verify_catalog(page):
    catalog = api(page, 'catalog')
    scenarios = [scenario['id'] for scenario in catalog['scenarios']]
    assert set(scenarios) == {'A', 'B', 'C', 'F', 'CUSTOM', 'TRAFFIC'}
    schedule = {'kill_agent': .10, 'sensor_loss': .20, 'thermal_spike': .30, 'sensor_restore': .40,
                'restore_agent': .50, 'weather': .60, 'stale_ttl': .65, 'bus_delay': .70, 'sudden_obstacle': 1}
    assert set(schedule) == set(catalog['fault_kinds'])
    for scenario in scenarios:
        run = prepare(page, scenario, '0', False)
        if scenario == 'CUSTOM':
            page.locator('#fault-panel > summary').click()
            for kind, when in schedule.items():
                page.locator('#fault-kind').select_option(kind)
                page.locator('#fault-time').fill(str(when))
                if kind in {'kill_agent', 'restore_agent'}:
                    page.locator('#fault-agent').select_option('DYN')
                with page.expect_response(lambda response: response.url.endswith('/faults')) as accepted:
                    page.locator('#inject').click()
                assert accepted.value.ok, accepted.value.text()
                assert accepted.value.json()['t_ms'] == round(when * 1000)
        page.locator('[data-action=start]').click()
        expect(page.locator('#run-state')).to_have_text('COMPLETED', timeout=60000)
        latest = api(page, run)['latest']
        assert set(latest['agents']) == {'SAF', 'PER', 'DYN', 'NAV', 'CAB'}
        print(f'PASS browser accepted preset {scenario} through {latest["t_ms"]} ms', flush=True)
        if scenario == 'CUSTOM':
            events = api(page, run + '/events')['events']
            received = {event['fault']['kind']: event for event in events if event['source'] == 'injection'}
            assert received.keys() == schedule.keys()
            assert all(event['outcomes']['arbitrated'] == 'applied' for event in received.values()), received
            frames = api(page, run + '/frames?limit=160')['frames']
            at = {frame['t_ms']: frame for frame in frames}
            assert not at[100]['agents']['DYN']['alive'] and at[500]['agents']['DYN']['alive']
            assert at[200]['health']['camera'] == at[200]['health']['lidar'] == 0
            assert at[400]['health']['camera'] > 0 and at[400]['health']['lidar'] > 0
            assert at[300]['battery_temp_c'] > at[290]['battery_temp_c'] + 7
            assert at[600]['rain_intensity'] == .9 and at[600]['mu'] == .4 and at[600]['visibility_m'] == 40
            assert at[650]['ttl_drops'] > at[640]['ttl_drops']
            assert any(actor['id'] == received['sudden_obstacle']['event_id'] for actor in at[1000]['obstacles'])
            print('PASS all nine UI fault submissions became typed engine events and trace changes', flush=True)
        assert page.request.delete('/api/v1/' + run).ok


def capture(page, out):
    run = prepare(page, 'A', '1', True)
    page.locator('[data-action=start]').click()
    page.wait_for_function("parseFloat(document.querySelector('#scene-clock').textContent) >= 3.8")
    page.locator('[data-action=pause]').click()
    expect(page.locator('#run-state')).to_have_text('PAUSED')
    latest = api(page, run)['latest']
    expect(page.locator('#live-metrics')).to_contain_text(f'{latest["speed_kmh"]:.1f}')
    expect(page.locator('#live-metrics')).to_contain_text(f'{latest["distance_m"]:.1f}')
    expect(page.locator('.actor-label:visible').first).to_contain_text(f'{latest["distance_m"]:.1f} m')
    assert latest['rain_intensity'] == .8
    canvas = page.locator('#scene canvas')
    scene = page.locator('.scene-wrap')
    page.evaluate('scrollTo(0,0)')
    page.screenshot(path=out / 'lab.png')
    views = {'chase': 'chase', 'top': 'top-down', 'cockpit': 'cockpit', 'orbit': 'orbit'}
    hashes = set()
    for mode, name in views.items():
        control = page.locator(f'[data-view={mode}]')
        control.click()
        expect(control).to_have_attribute('aria-pressed', 'true')
        page.wait_for_timeout(800)
        hashes.add(hashlib.sha256(scene.screenshot(path=out / f'{name}.png')).hexdigest())
    assert len(hashes) == len(views)
    original = canvas.screenshot()
    canvas.focus()
    canvas.press('ArrowLeft')
    page.wait_for_timeout(350)
    assert canvas.screenshot() != original
    page.locator('#fullscreen').click()
    expect(page.get_by_role('button', name='Exit fullscreen')).to_be_visible()
    assert scene.bounding_box()['width'] >= 1500
    page.locator('.scene-panel').screenshot(path=out / 'fullscreen.png')
    page.locator('#fullscreen').click()
    for width in (320, 390, 768, 1024, 1536):
        page.set_viewport_size({'width': width, 'height': 900 if width < 768 else 1024})
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), width
        toggle=page.get_by_role('button',name='Toggle sidebar')
        if width<=850 and toggle.get_attribute('aria-expanded')=='false': toggle.click()
        nav_name = 'Main navigation' if width <= 850 else 'Workspace views'
        expect(page.get_by_role('navigation', name=nav_name).get_by_role('link', name='Simulation')).to_be_visible()
        if width<=850: toggle.click()
        if width == 390:
            page.evaluate('scrollTo(0,0)')
            page.screenshot(path=out / 'mobile.png')
    page.locator('[data-view=chase]').click()
    page.wait_for_timeout(1000)
    stats = canvas.get_attribute('data-cinematic-stats')
    assert stats is not None
    page.wait_for_timeout(1600)
    assert canvas.get_attribute('data-cinematic-stats') == stats
    print(f'PASS cameras, keyboard and responsive viewport, idle render and engine HUD at {latest["t_ms"]} ms', flush=True)
    page.locator('[data-action=resume]').click()
    expect(page.locator('#run-state')).to_have_text('COMPLETED', timeout=45000)
    # Keep the real canvas and context reference across the client-side route transition.
    page.evaluate('''() => { const canvas = document.querySelector('#scene canvas');
      window.finalLabCanvas = canvas; window.finalLabContext = canvas.getContext('webgl2'); }''')
    page.locator('#current-results').click()
    expect(page.get_by_role('button', name='Baseline comparison')).to_be_visible()
    page.wait_for_function('!window.finalLabCanvas.isConnected && window.finalLabContext.isContextLost()')
    expect(page.locator('#result-charts svg')).to_have_count(4, timeout=30000)
    page.screenshot(path=out / 'results.png', full_page=True)
    page.get_by_role('button', name='Baseline comparison').click()
    page.screenshot(path=out / 'comparison.png', full_page=True)
    page.get_by_text('Export results', exact=True).click()
    expect(page.get_by_role('link', name='Baseline trace')).to_be_visible()
    expect(page.get_by_role('link', name='Arbitrated trace')).to_be_visible()
    page.keyboard.press('Escape')
    page.set_viewport_size({'width': 390, 'height': 900})
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    print('PASS results and comparison with prior WebGL context released', flush=True)


def verify_fallback(browser, url, canvas_only):
    page = browser.new_page(base_url=url)
    if not canvas_only:
        page.route('**/assets/media/track/fastback.glb', lambda route: route.abort())
    page.goto('/lab')
    page.get_by_role('button', name='Open simulation').click()
    label = 'Canvas · 2D fallback' if canvas_only else 'WebGL · 3D'
    expect(page.locator('[data-renderer]')).to_have_text(label, timeout=30000)
    prepare(page, 'A', '1', False)
    page.locator('[data-action=start]').click()
    expect(page.locator('#scene canvas')).to_be_visible()
    expect(page.locator('#graphics-quality')).to_be_hidden()
    page.locator('.workspace-account summary').click()
    page.get_by_role('button', name='Log out').click()
    expect(page.get_by_role('button', name='Open simulation')).to_be_visible()
    page.close()
    print(f'PASS {label} after forcing fallback', flush=True)


def main():
    url = os.environ['MAC_DELIVERY_URL'].rstrip('/')
    out = Path(os.environ.get('MAC_EVIDENCE_DIR', 'output/playwright/stage5/visual'))
    out.mkdir(parents=True, exist_ok=True)
    errors, external, assets = [], [], set()
    with sync_playwright() as pw, pw.chromium.launch(headless=True,
            executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),
            args=['--enable-gpu', '--force_high_performance_gpu']) as browser:
        page = browser.new_page(base_url=url, viewport={'width': 1536, 'height': 1024}, reduced_motion='reduce')
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.on('console', lambda message: errors.append(message.text)
                if message.type == 'error' and ('THREE.' in message.text or 'Shader Error' in message.text) else None)
        page.on('response', lambda response: assets.add(response.url.partition('/assets/')[2])
                if response.ok and response.url.startswith(url + '/assets/') else None)

        def origin_only(route):
            if route.request.url.startswith(url + '/'):
                route.continue_()
            else:
                external.append(route.request.url)
                route.abort()

        page.route(re.compile('^https?://'), origin_only)
        page.goto(url + '/lab')
        expect(page.get_by_role('button', name='Open simulation')).to_be_visible()
        page.keyboard.press('Tab')
        expect(page.get_by_role('link', name='Skip to examiner access')).to_be_focused()
        page.keyboard.press('Enter')
        expect(page.locator('#examiner')).to_be_focused()
        page.mouse.click(5, 5)
        page.screenshot(path=out / 'login.png', full_page=True)
        page.get_by_role('button', name='Open simulation').click()
        expect(page.locator('[data-renderer]')).to_have_text('Three.js · 3D', timeout=60000)
        device = page.locator('#scene canvas').evaluate('''canvas => { const gl = canvas.getContext('webgl2');
          const info = gl.getExtension('WEBGL_debug_renderer_info'); return gl.getParameter(info.UNMASKED_RENDERER_WEBGL); }''')
        print(f'Chromium {browser.version} · {device}', flush=True)
        verify_catalog(page)
        capture(page, out)
        expected = {'media/test-track.webp', 'media/track/fastback.glb', 'media/track/evening-road.hdr',
                    'media/track/asphalt-color.webp', 'media/track/asphalt-normal.webp', 'media/track/asphalt-roughness.webp',
                    'vendor/three/three.module.js'}
        assert expected <= assets, expected - assets
        assert not external, external
        assert not errors, errors
        page.locator('.workspace-account summary').click()
        page.get_by_role('button', name='Log out').click()
        expect(page.get_by_role('button', name='Open simulation')).to_be_visible()
        print(f'PASS loopback-only delivery, {len(assets)} local assets, and no browser or shader errors', flush=True)
        verify_fallback(browser, url, False)
        with pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),
                                args=['--disable-webgl']) as canvas_browser:
            verify_fallback(canvas_browser, url, True)


if __name__ == '__main__':
    main()

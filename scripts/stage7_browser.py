"""Stage 7 workspace, driving decisions and short actual-browser recordings."""
import os
from pathlib import Path
import socket
import tempfile

from playwright.sync_api import expect, sync_playwright

from .stage6_browser import start, stop


def seek(page,t_ms):
    page.locator('#replay-seek').evaluate('''(input, time) => {
      input.value=String(time); input.dispatchEvent(new Event('input'));
    }''',t_ms)
    expect(page.locator('#scene-clock')).to_have_text(f'{t_ms/1000:.2f} s')


def complete(page,case,length):
    if not page.locator('#scenario').is_visible():
        page.locator('#setup-panel > summary').click()
    page.locator('#scenario').select_option(case)
    page.locator('#duration').fill(str(length))
    page.locator('#rate').select_option('0')
    page.locator('#compare').uncheck()
    with page.expect_response(lambda r:r.url.endswith('/api/v1/runs') and r.request.method=='POST') as created:
        page.locator('#create').click()
    assert created.value.status==201,created.value.text()
    run=created.value.json()['id']
    page.locator('[data-action=start]').click()
    expect(page.locator('#run-state')).to_have_text('COMPLETED',timeout=45000)
    expect(page.locator('#replay-seek')).to_have_attribute('max',str(round(length*1000)),timeout=40000)
    return run


def save_video(context,page,target):
    recording=page.video
    context.close()
    recording.save_as(target)


def main():
    out=Path(os.environ.get('MAC_EVIDENCE_DIR','output/playwright/stage7/product'))
    out.mkdir(parents=True,exist_ok=True)
    with socket.socket() as listener:
        listener.bind(('127.0.0.1',0)); port=listener.getsockname()[1]
    url=f'http://127.0.0.1:{port}'
    with tempfile.TemporaryDirectory(prefix='mac-stage7-') as temp,(out/'server.log').open('w') as log:
        server=start(url,port,Path(temp)/'stage7.sqlite3',log)
        try:
            with sync_playwright() as pw,pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),
                    args=['--enable-gpu','--force_high_performance_gpu']) as browser:
                viewport={'width':1536,'height':1024}
                clip={'width':1200,'height':800}
                errors=[]
                context=browser.new_context(base_url=url,viewport=viewport,record_video_dir=temp,record_video_size=clip)
                page=context.new_page()
                page.on('pageerror',lambda error:errors.append(str(error)))
                page.goto('/')
                expect(page.locator('#landing-motion')).to_have_count(0)
                canvas=page.locator('canvas.hero-motion')
                expect(canvas).to_be_visible()
                first=canvas.evaluate('c=>c.toDataURL()')
                page.wait_for_function("before=>document.querySelector('canvas.hero-motion').toDataURL()!==before",arg=first,timeout=12000)
                page.screenshot(path=out/'landing.png')
                page.wait_for_timeout(4000)
                page.emulate_media(reduced_motion='reduce')
                expect(canvas).to_be_hidden()
                save_video(context,page,out/'landing-motion.webm')

                context=browser.new_context(base_url=url,viewport=viewport)
                page=context.new_page()
                page.on('pageerror',lambda error:errors.append(str(error)))
                page.goto('/')
                page.get_by_role('link',name='Create account').click()
                page.get_by_label('Display name').fill('Workspace demonstration')
                page.get_by_label('Email').fill('stage7@example.com')
                page.get_by_label('Password').fill('stage seven test password')
                page.get_by_role('button',name='Create account').click()
                expect(page.get_by_role('heading',name='User Dashboard')).to_be_visible()
                expect(page.locator('.preset-card')).to_have_count(6)
                page.screenshot(path=out/'dashboard-empty.png')
                sidebar=page.get_by_role('button',name='Toggle sidebar')
                expect(sidebar).to_have_attribute('aria-expanded','false')
                sidebar.click()
                expect(sidebar).to_have_attribute('aria-expanded','true')
                sidebar.click()
                page.get_by_role('link',name='Simulation',exact=True).click()
                expect(page.locator('[data-renderer]')).to_have_text('Three.js · 3D',timeout=45000)
                urban=complete(page,'B',14.5)
                seek(page,3300)
                expect(page.locator('#driving-readout')).to_contain_text('pedestrian')
                page.evaluate('scrollTo(0,0)')
                page.screenshot(path=out/'urban-yield.png')
                seek(page,6200)
                expect(page.locator('#driving-readout')).to_contain_text('Road closure')
                course=complete(page,'C',29)
                seek(page,3700)
                expect(page.locator('#driving-readout')).to_contain_text('Passing')
                page.evaluate('scrollTo(0,0)'); page.screenshot(path=out/'thermal-pass.png')
                fault=complete(page,'F',18)
                seek(page,4500)
                expect(page.locator('#driving-readout')).to_contain_text('Controlled stop')
                expect(page.locator('#driving-readout')).to_contain_text('NAV')
                page.evaluate('scrollTo(0,0)'); page.screenshot(path=out/'navigation-fallback.png')
                traffic=complete(page,'TRAFFIC',28)
                seek(page,25000)
                last=page.request.get(f'/api/v1/runs/{traffic}/frames?offset=2500&limit=1').json()['frames'][0]
                assert last['speed_kmh']>45 and not last['collision']
                page.evaluate('scrollTo(0,0)'); page.screenshot(path=out/'traffic-recovery.png')
                assert {r['id'] for r in page.request.get('/api/v1/runs').json()} >= {urban,course,fault,traffic}
                page.goto('/history')
                expect(page.get_by_role('heading',name='Experiment History')).to_be_visible()
                page.screenshot(path=out/'history.png')
                page.set_viewport_size({'width':390,'height':860})
                expect(page.get_by_role('button',name='Toggle sidebar')).to_have_attribute('aria-expanded','false')
                page.get_by_role('button',name='Toggle sidebar').click()
                expect(page.get_by_role('navigation',name='Main navigation')).to_be_visible()
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
                page.screenshot(path=out/'sidebar-mobile.png')
                page.keyboard.press('Escape')
                expect(page.get_by_role('button',name='Toggle sidebar')).to_be_focused()
                credentials=context.storage_state()
                context.close()

                context=browser.new_context(base_url=url,viewport=viewport,storage_state=credentials,
                                            record_video_dir=temp,record_video_size=clip)
                page=context.new_page()
                page.on('pageerror',lambda error:errors.append(str(error)))
                page.goto('/lab?run='+course)
                expect(page.locator('#replay-seek')).to_have_attribute('max','29000',timeout=45000)
                seek(page,18000)
                page.evaluate('scrollTo(0,0)')
                page.get_by_role('button',name='Play recording').click()
                expect(page.locator('#driving-readout')).to_contain_text('return center',timeout=15000,ignore_case=True)
                page.wait_for_timeout(5000)
                save_video(context,page,out/'overtake-return.webm')
                assert not errors,errors
                print('PASS moving artwork and accessible controls; empty dashboard and responsive sidebar; urban, thermal pass, fallback and traffic recovery; archived history and live browser recordings',flush=True)
        finally:
            if server.poll() is None: stop(server)


if __name__=='__main__': main()

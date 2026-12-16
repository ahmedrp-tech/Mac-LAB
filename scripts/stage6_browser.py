"""Browser acceptance for accounts, durable runs, traffic, replay, and exports."""
import csv
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import time

import httpx
from playwright.sync_api import expect, sync_playwright


def start(url, port, database, log):
    process=subprocess.Popen([sys.executable,'-m','mac_sim','--serve-web','--port',str(port)],
        env={**os.environ,'MAC_DATABASE':str(database)},stdout=log,stderr=subprocess.STDOUT)
    for _ in range(100):
        try:
            if httpx.get(url+'/api/v1/health',timeout=.4,trust_env=False).is_success: return process
        except httpx.HTTPError: pass
        time.sleep(.1)
    process.terminate(); process.wait(timeout=10)
    raise RuntimeError('Stage 6 test server did not start')


def stop(process):
    process.terminate()
    process.wait(timeout=15)


def main():
    output=Path(os.environ.get('MAC_EVIDENCE_DIR','output/playwright/stage6/product'))
    output.mkdir(parents=True,exist_ok=True)
    with socket.socket() as listener:
        listener.bind(('127.0.0.1',0))
        port=listener.getsockname()[1]
    url=f'http://127.0.0.1:{port}'
    with tempfile.TemporaryDirectory(prefix='mac-lab-stage6-') as temp, (output/'server.log').open('w') as log:
        database=Path(temp)/'accounts.sqlite3'
        server=start(url,port,database,log)
        try:
            with sync_playwright() as pw, pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_EXECUTABLE'),
                    args=['--enable-gpu','--force_high_performance_gpu']) as browser:
                context=browser.new_context(base_url=url,viewport={'width':1536,'height':1024},accept_downloads=True)
                page=context.new_page()
                errors=[]
                external=[]
                page.on('pageerror',lambda error:errors.append(str(error)))
                page.on('console',lambda message:errors.append(message.text) if message.type=='error' and
                        ('THREE.' in message.text or 'Shader Error' in message.text) else None)
                def local_only(route):
                    if route.request.url.startswith(url+'/'): route.continue_()
                    else: external.append(route.request.url); route.abort()
                context.route(re.compile('^https?://'),local_only)

                page.goto('/')
                expect(page.locator('#landing-motion')).to_have_count(0)
                canvas=page.locator('canvas.hero-motion')
                expect(canvas).to_be_visible()
                first=canvas.evaluate('c=>c.toDataURL()')
                page.wait_for_function("before=>document.querySelector('canvas.hero-motion').toDataURL()!==before",arg=first,timeout=12000)
                page.emulate_media(reduced_motion='reduce')
                expect(canvas).to_be_hidden()
                page.screenshot(path=output/'landing.png',full_page=True)
                page.get_by_role('link',name='Create account').click()
                expect(page.get_by_role('heading',name='Sign Up')).to_be_visible()
                page.screenshot(path=output/'signup.png')
                page.get_by_label('Display name').fill('Defense test')
                page.get_by_label('Email').fill('defense@example.com')
                page.get_by_label('Password').fill('very long local browser secret')
                page.get_by_role('button',name='Create account').click()
                expect(page.get_by_role('heading',name='User Dashboard')).to_be_visible()
                page.locator('.workspace-account summary').click()
                page.get_by_role('link',name='Profile',exact=True).click()
                page.get_by_label('Display name').fill('Traffic researcher')
                page.get_by_role('button',name='Save profile').click()
                expect(page.get_by_role('status')).to_contain_text('Profile saved')
                page.screenshot(path=output/'profile.png')
                page.get_by_role('link',name='Simulation',exact=True).click()
                expect(page.locator('[data-renderer]')).to_have_text('Three.js · 3D',timeout=45000)
                page.locator('#scenario').select_option('TRAFFIC')
                page.locator('#duration').fill('20')
                page.locator('#traffic-count').fill('4')
                page.locator('#traffic-pedestrians').check()
                page.locator('#rate').select_option('2')
                page.get_by_label('Configuration name').fill('Traffic demonstration')
                page.get_by_role('button',name='Save configuration').click()
                expect(page.locator('#save-setup [role=status]')).to_contain_text('Configuration saved')
                with page.expect_response(lambda response:response.url.endswith('/api/v1/runs') and response.request.method=='POST') as create:
                    page.locator('#create').click()
                assert create.value.ok,create.value.text()
                run=create.value.json()['id']
                page.locator('[data-action=start]').click()
                expect(page.locator('#render-fps')).to_have_text(re.compile(r'[1-9]\d* FPS'),timeout=12000)
                page.evaluate('scrollTo(0,0)')
                page.screenshot(path=output/'traffic.png')
                page.get_by_role('button',name='Toggle sidebar').click()
                page.get_by_role('navigation',name='Main navigation').get_by_role('link',name='System Architecture').click()
                page.locator('#watch-run').select_option(run)
                expect(page.locator('#observed-messages')).to_contain_text('world.state')
                page.screenshot(path=output/'architecture.png',full_page=True)
                page.goto('/lab?run='+run)
                expect(page.locator('#run-state')).to_have_text('COMPLETED',timeout=60000)
                expect(page.get_by_label('Seek recording')).to_have_attribute('max','20000',timeout=45000)
                page.locator('#replay-seek').evaluate("e => { e.value='12000'; e.dispatchEvent(new Event('input')); }")
                expect(page.locator('#scene-clock')).to_have_text('12.00 s')
                frame=page.request.get(f'/api/v1/runs/{run}/frames?offset=1200&limit=1').json()['frames'][0]
                assert {'pedestrian','cyclist'} <= {actor['kind'] for actor in frame['obstacles']}
                assert len(frame['obstacles'])==7 and frame['t_ms']==12000
                page.get_by_role('button',name='Play recording').click()
                expect(page.get_by_role('button',name='Pause recording')).to_be_visible()
                page.wait_for_timeout(400)
                assert float(page.locator('#scene-clock').inner_text().split()[0]) > 12
                page.get_by_role('button',name='Pause recording').click()
                page.get_by_role('button',name='Latest frame').click()
                expect(page.locator('#scene-clock')).to_have_text('20.00 s')
                page.locator('#current-results').click()
                expect(page.locator('#result-charts svg')).to_have_count(4,timeout=60000)
                page.get_by_label('Inspect Vehicle speed by time').press('End')
                expect(page.locator('.inspect-chart output').first).to_contain_text('20.00 s')
                page.screenshot(path=output/'results.png',full_page=True)
                page.get_by_role('button',name='Baseline comparison').click()
                expect(page.get_by_role('table')).to_contain_text('Non-arbitrated baseline')
                page.screenshot(path=output/'comparison.png',full_page=True)
                for label,filename in [('PDF report','traffic-report.pdf'),('Arbitrated CSV','traffic.csv'),('Arbitrated trace','traffic.json')]:
                    link=page.get_by_role('link',name=label)
                    if not link.is_visible(): page.get_by_text('Export results', exact=True).click()
                    with page.expect_download() as download:
                        link.click()
                    download.value.save_as(output/filename)
                assert (output/'traffic-report.pdf').read_bytes().startswith(b'%PDF')
                with (output/'traffic.csv').open(newline='') as csv_file:
                    assert list(csv.DictReader(csv_file))[-1]['t_ms']=='20000'
                exported=json.loads((output/'traffic.json').read_text(encoding='utf-8'))
                assert exported['frames'][1200]==frame
                print('PASS artwork motion, fallback, account, saved setup, real traffic, messages, replay, charts, CSV/PDF/JSON',flush=True)

                stop(server)
                server=start(url,port,database,log)
                page.goto('/dashboard')
                expect(page.get_by_text('Traffic researcher',exact=False)).to_be_visible()
                expect(page.get_by_text('Traffic demonstration',exact=True)).to_be_visible()
                page.screenshot(path=output/'dashboard.png',full_page=True)
                page.get_by_role('link',name='Experiment History',exact=True).click()
                expect(page.get_by_role('link',name='Replay',exact=True)).to_be_visible()
                page.screenshot(path=output/'history.png',full_page=True)
                archived=page.request.get(f'/api/v1/runs/{run}/trace').json()
                assert archived==exported
                for width in (320,390,768,1024):
                    page.set_viewport_size({'width':width,'height':850})
                    page.wait_for_function('document.documentElement.scrollWidth<=innerWidth')
                    if width == 320:
                        assert page.get_by_role('button',name='Toggle sidebar').bounding_box()['width'] >= 35
                page.locator('.workspace-account summary').click()
                page.get_by_role('button',name='Log out').click()
                expect(page.get_by_role('button',name='Open simulation')).to_be_visible()
                page.get_by_role('link',name='Sign in',exact=True).click()
                page.screenshot(path=output/'signin.png')
                page.get_by_label('Email').fill('defense@example.com')
                page.get_by_label('Password').fill('incorrect credential')
                page.get_by_role('button',name='Sign In',exact=True).click()
                expect(page.get_by_role('alert')).to_contain_text('Email or password is incorrect')
                page.get_by_label('Password').fill('very long local browser secret')
                page.get_by_role('button',name='Sign In',exact=True).click()
                expect(page.get_by_role('heading',name='User Dashboard')).to_be_visible()

                guest=browser.new_page(base_url=url,reduced_motion='reduce')
                guest.goto('/')
                guest.get_by_role('button',name='Open simulation').click()
                expect(guest.get_by_role('heading',name='Simulation')).to_be_visible()
                assert guest.request.get(f'/api/v1/runs/{run}/results').status==404
                assert guest.request.get('/api/v1/configurations').status==403
                assert not errors,errors
                assert not external,external
                print('PASS Windows server restart, unchanged recorded trace, account re-entry, guest isolation, responsive navigation and local assets',flush=True)
        finally:
            if server.poll() is None: stop(server)


if __name__=='__main__': main()

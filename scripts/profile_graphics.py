"""Measure live Three.js rendering with actual Python telemetry and Chromium."""
import argparse
import json
import os
from pathlib import Path
import socket
import statistics
import subprocess
import sys
import time

import httpx
from playwright.sync_api import expect, sync_playwright

SOFTWARE = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader']


def measure(browser, url, mode, seconds, headed):
    page = browser.new_page(viewport={'width': 1536, 'height': 1024}, device_scale_factor=1)
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('console', lambda message: errors.append(message.text)
            if message.type == 'error' and ('THREE.' in message.text or 'Shader Error' in message.text) else None)
    page.goto(url + '/lab')
    page.get_by_role('button', name='Examiner access').click()
    expect(page.locator('[data-renderer]')).to_have_text('Three.js · 3D', timeout=60000)
    canvas = page.locator('#scene canvas')
    actual = canvas.evaluate('''el => {
      const gl = el.getContext('webgl2') || el.getContext('webgl');
      const info = gl.getExtension('WEBGL_debug_renderer_info');
      return info ? gl.getParameter(info.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER);
    }''')
    report = {'mode': mode, 'headed': headed, 'renderer': actual, 'chromium': browser.version,
              'viewport': [1536, 1024], 'scenario': 'A', 'profiles': []}
    print(json.dumps({key: value for key, value in report.items() if key != 'profiles'}), flush=True)
    quality = page.get_by_role('combobox', name='Graphics quality')
    page.locator('#duration').fill('40')
    page.locator('#compare').uncheck()
    page.locator('#create').click()
    for profile in ('low', 'balanced', 'high'):
        quality.select_option(profile)
        expect(page.locator('#run-state')).to_have_text('READY', timeout=15000)
        page.locator('[data-action=start]').click()
        expect(page.locator('#run-state')).to_have_text('RUNNING')
        page.wait_for_function('''profile => {
          const stats = document.querySelector('#scene canvas').dataset.cinematicStats;
          return stats && JSON.parse(stats).profile === profile;
        }''', arg=profile, timeout=60000)
        page.wait_for_timeout(1800)
        samples = page.evaluate('''async seconds => {
          const canvas = document.querySelector('#scene canvas');
          const samples = [];
          const end = performance.now() + seconds * 1000;
          while (performance.now() < end) {
            const stats = JSON.parse(canvas.dataset.cinematicStats);
            if (stats.frames !== samples.at(-1)?.frames) samples.push(stats);
            await new Promise(resolve => setTimeout(resolve, 150));
          }
          return samples;
        }''', seconds)
        page.locator('[data-action=stop]').click()
        fps = [sample['fps'] for sample in samples[1:] if sample.get('fps') is not None]
        assert fps, (profile, samples)
        row = {'profile': profile, 'median_fps': statistics.median(fps), 'fps': fps,
               'buffer': [samples[-1]['width'], samples[-1]['height']],
               'draw_calls': sorted({sample['drawCalls'] for sample in samples[1:]}),
               'triangles': sorted({sample['triangles'] for sample in samples[1:]}),
               'samples': samples[1:]}
        report['profiles'].append(row)
        print(json.dumps({key: value for key, value in row.items() if key != 'samples'}), flush=True)
        if profile != 'high':
            expect(page.locator('#run-state')).to_have_text('STOPPED')
            page.locator('[data-action=reset]').click()
    assert not errors, errors
    page.close()
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode', choices=('hardware', 'software'), required=True)
    parser.add_argument('--headed', action='store_true')
    parser.add_argument('--seconds', type=float, default=6)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        port = listener.getsockname()[1]
    url = f'http://127.0.0.1:{port}'
    with args.output.with_suffix('.server.log').open('w', encoding='utf-8') as log:
        server = subprocess.Popen([sys.executable, '-m', 'mac_sim', '--serve-web', '--port', str(port)],
                                  cwd=root, stdout=log, stderr=subprocess.STDOUT)
        try:
            for _ in range(120):
                try:
                    if httpx.get(url + '/api/v1/health', timeout=.4, trust_env=False).is_success:
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(.1)
            else:
                raise RuntimeError('The local MAC LAB server did not start')
            flags = SOFTWARE if args.mode == 'software' else ['--enable-gpu', '--force_high_performance_gpu']
            with sync_playwright() as pw, pw.chromium.launch(headless=not args.headed,
                    executable_path=os.environ.get('CHROMIUM_EXECUTABLE'), args=flags) as browser:
                report = measure(browser, url, args.mode, args.seconds, args.headed)
                args.output.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
        finally:
            server.terminate()
            server.wait(timeout=10)


if __name__ == '__main__':
    main()

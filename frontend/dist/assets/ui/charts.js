import { esc, fmt } from './dom.js';
import { chartSeries } from '../features/results/series.js';
import { frameIndex } from '../features/simulation/replay.js';
const colors = ['var(--cyan)', '#e7b673', '#9caecc'];
export function renderCharts(root, frames, baseline, margin, options = {}) {
    const a = chartSeries(frames, margin), b = chartSeries(baseline, margin);
    const specs = [
        { title: options.live ? 'Speed' : 'Vehicle speed', unit: 'km/h', keys: [['speedKmh', 'Actual'], ['speedCommandKmh', 'Command']], base: 'speedKmh' },
        { title: options.live ? 'Clearance' : 'Clearance & stopping margin', unit: 'm', keys: [['distanceM', 'Clearance'], ['marginM', options.live ? 'Safety margin' : 'Stopping margin'], ['marginTargetM', options.live ? 'Target' : 'Margin target']], base: 'distanceM' },
        { title: 'Power & envelope', unit: 'kW', keys: [['powerKw', 'Actual'], ['powerCapKw', 'Cap'], ['powerCommandKw', 'Command']], base: 'powerKw' },
        { title: 'Battery temperature', unit: '°C', keys: [['batteryTempC', 'Pack']], base: 'batteryTempC' }
    ];
    const listeners = [];
    root.innerHTML = specs.map(spec => {
        const sets = spec.keys.map(([key, label], i) => ({ data: a, key, label, color: colors[i], dash: key === 'marginTargetM' || key === 'speedCommandKmh' ? '6 5' : '' }));
        if (b.length)
            sets.push({ data: b, key: spec.base, label: spec.base === 'distanceM' ? 'Baseline clearance' : 'Baseline', color: 'var(--baseline)', dash: '5 5' });
        const values = sets.flatMap(s => s.data.map(p => p[s.key]).filter((v) => v !== null && Number.isFinite(v)));
        if (!values.length) {
            listeners.push(() => { });
            return `<section class="chart panel"><h3>${esc(spec.title)}</h3><div class="empty">No measured values yet.</div></section>`;
        }
        let lo = Infinity, hi = -Infinity;
        for (const value of values) {
            lo = Math.min(lo, value);
            hi = Math.max(hi, value);
        }
        if (lo === hi) {
            lo -= 1;
            hi += 1;
        }
        const span = hi - lo;
        lo -= span * .07;
        hi += span * .07;
        if (spec.base === 'speedKmh')
            lo = Math.max(0, lo);
        const start = options.live ? (a[0]?.timeSeconds ?? 0) : 0;
        const end = Math.max(start + .01, a.at(-1)?.timeSeconds ?? 0, b.at(-1)?.timeSeconds ?? 0);
        const width = options.live ? 270 : 580, plotWidth = width - 62;
        const X = (v) => 44 + (v - start) / (end - start) * plotWidth, Y = (v) => 16 + (hi - v) / (hi - lo) * 128;
        const paths = sets.map(s => { let d = '', open = false; for (const p of s.data) {
            const v = p[s.key];
            if (v == null || !Number.isFinite(v)) {
                open = false;
                continue;
            }
            d += `${open ? 'L' : 'M'}${X(p.timeSeconds).toFixed(1)} ${Y(v).toFixed(1)} `;
            open = true;
        } return `<path d="${d}" stroke="${s.color}" stroke-dasharray="${s.dash}" fill="none" stroke-width="1.8" vector-effect="non-scaling-stroke"/>`; }).join('');
        const grid = Array.from({ length: 5 }, (_, i) => { const v = lo + (hi - lo) * i / 4, y = Y(v); return `<line x1="44" x2="${width - 18}" y1="${y}" y2="${y}" stroke="var(--line)"/><text x="38" y="${y + 4}" text-anchor="end">${fmt(v, 1)}</text>`; }).join('');
        const tickCount = options.live ? 3 : 5;
        const ticks = Array.from({ length: tickCount }, (_, i) => { const time = start + (end - start) * i / (tickCount - 1); return `<text x="${X(time)}" y="166" text-anchor="middle">${fmt(time, 1)}s</text>`; }).join('');
        const markers = (options.markers ?? []).filter(marker => marker.t_ms >= start * 1000 && marker.t_ms <= end * 1000)
            .map(marker => `<line x1="${X(marker.t_ms / 1000)}" x2="${X(marker.t_ms / 1000)}" y1="20" y2="144" class="chart-event"><title>${esc(marker.label)} · ${fmt(marker.t_ms / 1000, 3)} s</title></line>`).join('');
        listeners.push(chart => {
            if (options.live || !frames.length)
                return;
            const svg = chart.querySelector('svg');
            const cursor = svg.querySelector('.chart-cursor');
            const output = chart.querySelector('output');
            const slider = chart.querySelector('input');
            function show(index) {
                const frame = frames[index], point = a[index];
                cursor.setAttribute('x1', String(X(point.timeSeconds)));
                cursor.setAttribute('x2', String(X(point.timeSeconds)));
                cursor.removeAttribute('visibility');
                slider.value = String(index);
                output.textContent = [`${fmt(point.timeSeconds, 2)} s`, ...sets.map(set => {
                        const data = set.data === a ? point : b[frameIndex(baseline, frame.t_ms)];
                        return `${set.label} ${fmt(data?.[set.key], 1)} ${spec.unit}`;
                    })].join(' · ');
                slider.setAttribute('aria-valuetext', `${fmt(point.timeSeconds, 2)} seconds`);
            }
            slider.oninput = () => show(Number(slider.value));
            svg.addEventListener('pointermove', event => {
                const transform = svg.getScreenCTM();
                if (!transform)
                    return;
                const x = new DOMPoint(event.clientX, event.clientY).matrixTransform(transform.inverse()).x;
                show(frameIndex(frames, (start + (end - start) * (x - 44) / plotWidth) * 1000));
            });
        });
        return `<section class="chart panel"><div class="panel-head"><h3>${esc(spec.title)}</h3><span class="muted">${esc(spec.unit)}</span></div><div class="legend">${sets.map(s => `<span><i style="--series:${s.color}" class="${s.dash ? 'dashed' : ''}"></i>${s.label}</span>`).join('')}</div><svg viewBox="0 0 ${width} 176" role="img" aria-label="${esc(spec.title)} over simulation time">${grid}${ticks}${markers}${paths}<line class="chart-cursor" y1="16" y2="145" visibility="hidden"/></svg>${!options.live && frames.length ? `<div class="inspect-chart"><label>Inspect recorded values<input type="range" min="0" max="${frames.length - 1}" value="0" aria-label="Inspect ${esc(spec.title)} by time"></label><output>Move the cursor or adjust the slider.</output></div>` : ''}</section>`;
    }).join('');
    Array.from(root.children).forEach((chart, index) => listeners[index](chart));
}

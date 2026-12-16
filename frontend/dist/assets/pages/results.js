import { api } from '../api/client.js';
import { esc, fmt, $, notice, errorText, icon } from '../ui/dom.js';
import { renderCharts } from '../ui/charts.js';
export async function loadFrames(id, controller, signal) {
    let offset = 0;
    let generation;
    const frames = [];
    while (true) {
        const page = await api.frames(id, controller, offset, 500, signal);
        if (generation !== undefined && generation !== page.generation)
            throw Error('Run reset during history download. Reopen results.');
        generation = page.generation;
        frames.push(...page.frames);
        if (page.next_offset >= page.total)
            break;
        if (page.next_offset <= offset)
            throw Error('History cursor did not advance');
        offset = page.next_offset;
    }
    return { frames, generation };
}
const measurement = (value, unit, digits = 2) => value == null ? '—' : `${fmt(value, digits)} ${unit}`;
function values(summary) {
    const m = summary.metrics;
    return [
        m.collision ? 'Collision' : 'No collision',
        measurement(m.min_distance_m, 'm'),
        measurement(m.min_ttc_s, 's'),
        m.stop_completed ? measurement(m.stopping_time_s, 's') : 'Not completed',
        measurement(m.peak_battery_temp_c, '°C'),
        measurement(m.min_margin_m, 'm'),
        m.minimum_margin_breached == null ? 'Not observed' : m.minimum_margin_breached ? 'Breached' : 'Met',
        measurement(summary.timing.perception_to_command_simulated.p99_ms, 'ms', 1),
        String(summary.ttl_drops),
        summary.final_mode?.replaceAll('_', ' ') ?? '—',
    ];
}
const metricRows = [
    { name: 'Collision outcome' },
    { name: 'Minimum measured clearance', description: 'Smallest recorded bumper gap', delta: 'min_distance_m', unit: 'm' },
    { name: 'Minimum TTC', delta: 'min_ttc_s', unit: 's' },
    { name: 'Time to requested stop', delta: 'stopping_time_s', unit: 's' },
    { name: 'Peak battery temperature', delta: 'peak_battery_temp_c', unit: '°C' },
    { name: 'Minimum stopping margin', description: 'Clearance minus modeled stopping distance', delta: 'min_margin_m', unit: 'm' },
    { name: 'Stopping margin target' },
    { name: 'Observed reaction p99' },
    { name: 'Expired messages' },
    { name: 'Final mode' },
];
function comparison(result) {
    const baseline = result.baseline;
    const primaryValues = values(result.arbitrated);
    const baselineValues = baseline ? values(baseline) : null;
    return `<section class="panel comparison" id="comparison-panel" aria-labelledby="comparison-title">
    <div class="section-heading"><h2 id="comparison-title">${baseline ? 'Controller comparison' : 'Measured outcomes'}</h2>
      ${baseline ? '<p>Both controllers start with the same inputs and scheduled faults. The baseline bypasses Tier-0 arbitration, TTL enforcement, and watchdog intervention.</p>' : ''}
    </div>
    <div class="table-scroll" tabindex="0" role="region" aria-label="Outcome metrics">
      <table>
        <thead><tr><th scope="col">Outcome metric</th><th scope="col">Arbitrated</th>${baseline ? '<th scope="col">Non-arbitrated baseline</th><th scope="col">Δ Arbitrated − baseline</th>' : ''}</tr></thead>
        <tbody>${metricRows.map(({ name, description, delta, unit }, index) => {
        const value = delta ? result.delta_arbitrated_minus_baseline[delta] : null;
        const tone = index === 0 && result.arbitrated.metrics.collision ? 'bad' : '';
        return `<tr${description ? ' class="key-metric"' : ''}><th scope="row" aria-label="${name}">${name}${description ? `<small>${description}</small>` : ''}</th><td class="${tone}">${esc(primaryValues[index])}</td>${baselineValues
            ? `<td class="${index === 0 && baseline?.metrics.collision ? 'bad' : ''}">${esc(baselineValues[index])}</td>
               <td class="muted">${value != null && value > 0 ? '+' : ''}${measurement(value, unit ?? '')}</td>` : ''}</tr>`;
    }).join('')}</tbody>
      </table>
    </div>
  </section>`;
}
function outcomeLead(result) {
    const { metrics } = result.arbitrated;
    const targetStatus = metrics.minimum_margin_breached == null ? 'not observed'
        : metrics.minimum_margin_breached ? 'breached' : 'met';
    return `<section class="panel outcome-lead" aria-labelledby="outcome-title">
    <div><h2 id="outcome-title" class="${metrics.collision ? 'bad' : ''}">${metrics.collision ? 'Collision recorded under arbitration' : 'No collision recorded under arbitration'}</h2>
      ${result.baseline ? `<p>${result.baseline.metrics.collision ? 'The baseline collided during the same scenario.' : 'The baseline recorded no collision.'}</p>` : ''}</div>
    <span class="tag ${metrics.minimum_margin_breached ? 'warn' : ''}">${fmt(metrics.minimum_margin_target_m, 0)} m stopping margin target ${targetStatus}</span>
  </section>`;
}
function overview(result) {
    const { metrics } = result.arbitrated;
    const stat = (label, value, style = '') => `<div class="outcome-stat"><span>${label}</span><strong class="${style}">${esc(value)}</strong></div>`;
    return `<section class="panel outcome-panel" id="overview-panel" aria-label="Arbitrated outcome metrics">
    <div class="outcome-stats">
      ${stat('Minimum measured clearance', measurement(metrics.min_distance_m, 'm'))}
      ${stat('Minimum TTC', measurement(metrics.min_ttc_s, 's'))}
      ${stat('Minimum stopping margin', measurement(metrics.min_margin_m, 'm'), metrics.minimum_margin_breached ? 'warn-text' : '')}
      ${stat('Peak pack temp.', measurement(metrics.peak_battery_temp_c, '°C'))}
    </div>
  </section>`;
}
function metricGuide(result) {
    const target = fmt(result.arbitrated.metrics.minimum_margin_target_m, 0);
    return `<section class="notice metric-guide" aria-label="Clearance and stopping margin definitions">
    <p><strong>Measured clearance</strong> is the bumper gap to the nearest actor in the vehicle’s current path.</p>
    <p><strong>Stopping margin</strong> is clearance minus the ego vehicle’s modeled stopping distance, treating the actor as stationary. A negative margin means the modeled stop needs more room than the measured gap. The ${target} m target applies to this remaining margin.</p>
    ${result.config.driving_model === 'footprints-v2' ? '<p>The controller uses a separate following envelope for confidently detected moving vehicles. The two reported minima can occur at different times.</p>' : '<p>The two reported minima can occur at different times.</p>'}
  </section>`;
}
export function mountResults(root, id, goLab) {
    const abort = new AbortController();
    let alive = true;
    root.innerHTML = `<div class="results-page">
    <header class="results-heading">
      <div><p id="result-meta" class="muted"></p><h1>Run results</h1><a href="/lab" id="back" class="back-link">← Simulation</a></div>
      <div class="button-row trace-actions" id="trace-actions"></div>
    </header>
    <div id="result-notice" class="notice" role="status">Loading results…</div>
    <div id="result-body"></div>
    <section id="result-traces" class="panel result-traces" aria-labelledby="traces-title" tabindex="-1" hidden>
      <div class="section-heading"><h2 id="traces-title">Recorded telemetry</h2><p>Engine measurements over simulated time.</p></div>
      <div class="charts-grid" id="result-charts"></div>
    </section>
    <div id="result-events" tabindex="-1"></div>
  </div>`;
    $(root, '#back').onclick = event => {
        if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey)
            return;
        event.preventDefault();
        goLab();
    };
    const message = $(root, '#result-notice');
    void (async () => {
        try {
            const s = await api.status(id, abort.signal);
            const result = await api.results(id);
            if (!alive)
                return;
            const model = result.config.driving_model === 'footprints-v2' ? 'Footprint model v2' : 'Reference model v1';
            $(root, '#result-meta').textContent = `Scenario ${result.config.scenario} · Seed ${result.config.seed} · ${fmt(result.elapsed_ms / 1000, 2)} / ${fmt(result.duration_ms / 1000, 2)} s · ${model} · Run ${id.slice(0, 8)}`;
            $(root, '#trace-actions').innerHTML = `<a class="secondary" href="/lab?run=${esc(id)}">Replay in lab</a>
        <details class="result-export"><summary class="primary">${icon('download')} Export results ${icon('chevron')}</summary><div>
        <a class="secondary" href="${api.traceUrl(id)}" download>Arbitrated trace</a>
        ${result.baseline ? `<a class="secondary" href="${api.traceUrl(id, 'baseline')}" download>${icon('download')} Baseline trace</a>` : ''}
        <a class="secondary" href="${api.csvUrl(id)}" download>${icon('download')} Arbitrated CSV</a>
        ${result.baseline ? `<a class="secondary" href="${api.csvUrl(id, 'baseline')}" download>${icon('download')} Baseline CSV</a>` : ''}
        <a class="secondary" href="${api.reportUrl(id)}" download>${icon('download')} PDF report</a></div></details>`;
            const exports = $(root, '.result-export');
            exports.onkeydown = event => {
                if (event.key === 'Escape' && exports.open) {
                    exports.open = false;
                    $(exports, 'summary').focus();
                }
            };
            exports.addEventListener('focusout', event => {
                if (!exports.contains(event.relatedTarget))
                    exports.open = false;
            });
            $(root, '#result-body').innerHTML = `${outcomeLead(result)}<div class="result-navigation">${result.baseline ? `<div class="view-switch result-switch" role="group" aria-label="Results view">
        <button data-result-view="overview" aria-controls="overview-panel" aria-pressed="true">${icon('results')} Overview</button>
        <button data-result-view="baseline" aria-controls="comparison-panel" aria-pressed="false">${icon('top')} Baseline comparison</button>
      </div>` : ''}<div class="result-jumps" role="group" aria-label="Run details" hidden><button type="button" data-section="result-traces">Trace</button><button type="button" data-section="result-events">Events</button></div></div>${overview(result)}${comparison(result)}${metricGuide(result)}`;
            if (result.baseline) {
                const buttons = Array.from(root.querySelectorAll('[data-result-view]'));
                const select = (baselineView) => {
                    $(root, '#overview-panel').hidden = baselineView;
                    $(root, '#comparison-panel').hidden = !baselineView;
                    for (const button of buttons)
                        button.setAttribute('aria-pressed', String((button.dataset.resultView === 'baseline') === baselineView));
                };
                select(new URLSearchParams(location.search).get('view') === 'baseline');
                for (const button of buttons)
                    button.onclick = () => {
                        const baselineView = button.dataset.resultView === 'baseline';
                        const url = new URL(location.href);
                        if (baselineView)
                            url.searchParams.set('view', 'baseline');
                        else
                            url.searchParams.delete('view');
                        history.replaceState(null, '', url);
                        select(baselineView);
                    };
            }
            notice(message, 'Loading recorded chart history…');
            const [a, b] = await Promise.all([
                loadFrames(id, 'arbitrated', abort.signal),
                result.baseline ? loadFrames(id, 'baseline', abort.signal) : Promise.resolve(null),
            ]);
            if (!alive)
                return;
            if (a.generation !== s.generation || (b && b.generation !== s.generation))
                throw Error('Run changed during result load. Reopen results.');
            const markers = result.events.filter(event => event.source === 'injection' || /obstacle|appears|crowd|obstruction|lead|road users|clearance/i.test(event.title ?? ''))
                .map(event => ({ t_ms: event.t_ms, label: event.title ?? event.fault?.kind ?? event.source }));
            const brake = a.frames.find(frame => frame.signals.brake);
            if (brake)
                markers.push({ t_ms: brake.t_ms, label: 'First recorded brake signal' });
            const m = result.arbitrated.metrics;
            if (m.stop_completed && m.stop_request_ms != null && m.stopping_time_s != null)
                markers.push({ t_ms: m.stop_request_ms + m.stopping_time_s * 1000, label: 'Arbitrated stop completed' });
            renderCharts($(root, '#result-charts'), a.frames, b?.frames ?? [], m.minimum_margin_target_m, { markers });
            $(root, '#result-traces').hidden = false;
            $(root, '#result-traces').insertAdjacentHTML('beforeend', `<details class="inner-details metric-guide"><summary>How to read TTC and stopping time</summary>
        <p>TTC is the remaining time at the current positive closing speed. Stopping time starts at the uninterrupted stop request.</p>
        ${result.config.scenario === 'A' && result.baseline && result.config.driving_model !== 'footprints-v2' ? '<p>In this reference scenario, the baseline leaves the stalled vehicle’s path earlier. Its clearance minimum excludes subsequent samples in the other lane. Its speed produces a negative stopping margin during approach.</p>' : ''}</details>`);
            $(root, '#result-events').innerHTML = `<section class="panel result-events">
        <div class="section-heading"><h2>Experiment event log</h2><p>${result.events.length} recorded events</p></div>
        <div class="event-log">${result.events.map(event => `<div class="event">
          <time>${fmt(event.t_ms / 1000, 3)} s</time><div><strong>${esc(event.title ?? event.fault?.kind ?? event.source)}</strong>
          <p>${esc(event.description ?? JSON.stringify(event.fault ?? {}))}</p>${event.outcomes ? `<small>${esc(JSON.stringify(event.outcomes))}</small>` : ''}</div>
        </div>`).join('') || '<p class="muted">No events recorded.</p>'}</div>
      </section>`;
            const jumps = $(root, '.result-jumps');
            jumps.querySelectorAll('[data-section]').forEach(button => {
                button.onclick = () => {
                    const section = $(root, `#${button.dataset.section}`);
                    section.focus({ preventScroll: true });
                    section.scrollIntoView({ block: 'start' });
                };
            });
            jumps.hidden = false;
            notice(message, result.complete ? '' : `Partial observation · Run ${s.state} before the configured duration.`, 'warn');
        }
        catch (error) {
            if (alive)
                notice(message, errorText(error), 'danger');
        }
    })();
    return () => { alive = false; abort.abort(); };
}

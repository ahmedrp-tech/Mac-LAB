import { api } from '../api/client.js';
import { kindNames, faultFields, readFault } from '../features/simulation/fault-form.js';
import { createRunController } from '../app/run-controller.js';
import { mountScene } from '../simulation/renderer.js';
import { esc, fmt, $, notice, errorText, terminal, icon } from '../ui/dom.js';
import { renderCharts } from '../ui/charts.js';
import { frameIndex } from '../features/simulation/replay.js';
const option = (v, label = v) => `<option value="${esc(v)}">${esc(label)}</option>`;
const hints = {
    seed: 'Use the same seed and inputs to reproduce a run.',
    duration: 'Length of simulated time. Execution rate changes how fast this time elapses in the browser.',
    mu: 'Initial tire-road friction coefficient. Weather events can change it during the run.',
    rain: 'Initial intensity from 0 for dry conditions to 1 for the heaviest setting.',
    visibility: 'Initial atmospheric visibility in metres. Perception also considers sensor health.',
    delay: 'Simulated message bus latency in milliseconds.', jitter: 'Maximum variation in simulated message arrival time.',
};
const input = (id, label, min, max, step, value) => `<label class="field"${hints[id] ? ` title="${esc(hints[id])}"` : ''}><span>${label}</span><input id="${id}" name="${id}" type="number" min="${min}" max="${max}" step="${step}" value="${value}" required></label>`;
function disclosure(id, label, mark, content, open = false) {
    return `<details class="panel disclosure" id="${id}"${open ? ' open' : ''}>
    <summary class="panel-heading">${icon(mark)}<h2>${label}</h2></summary>
    <div class="panel-body">${content}</div>
  </details>`;
}
function transportButton(action, label, mark) {
    const primary = action === 'start' || action === 'resume';
    return `<button type="button" class="${primary ? 'primary transport-primary' : 'secondary icon-button'}" data-action="${action}" aria-label="${label}" title="${label}" disabled>${icon(mark)}${primary ? `<span>${label}</span>` : ''}</button>`;
}
function cameraButton(view, label, mark) {
    return `<button type="button" data-view="${view}" aria-pressed="${view === 'chase'}">${icon(mark)}<span>${label}</span></button>`;
}
function viewButton(view, label, mark, selected = false) {
    return `<button type="button" data-deck="${view}" aria-controls="deck-${view}" aria-pressed="${selected}">${icon(mark)}<span>${label}</span></button>`;
}
export function mountLab(root, c, results, options = {}) {
    let alive = true, status, busy = false, audio = false, lastVoice = '', voiceAt = -Infinity, dirty = true, runList = [];
    const controller = createRunController(e => { if (alive) {
        notice($(root, '#stream-notice'), e instanceof Error ? e.message : 'Telemetry connection interrupted. Reconnect if it does not recover.', 'warn');
    } });
    const t = controller.telemetry;
    root.innerHTML = `
  <header class="lab-heading">
    <div><p id="active-run">No experiment selected</p><h1>Simulation</h1></div>
    <button type="button" id="configure-link" class="secondary">${icon('adjust')} Configure</button>
  </header>
  <div id="lab-notice" class="notice" role="status" hidden></div>
  <div id="stream-notice" class="notice" role="status" hidden></div>
  <div class="lab-grid">
    <div class="center-stack">
      <section class="panel scene-panel" aria-labelledby="viewport-title">
        <h2 id="viewport-title" class="visually-hidden">Vehicle environment</h2>
        <div class="viewport-toolbar">
          <div class="camera-controls" aria-label="Camera view" role="group">
            ${cameraButton('chase', 'Chase', 'camera')}${cameraButton('top', 'Top-down', 'top')}${cameraButton('cockpit', 'Cockpit', 'cockpit')}
            ${cameraButton('orbit', 'Orbit', 'orbit')}
            <button type="button" class="fullscreen-control" id="fullscreen" aria-label="Fullscreen inspection" aria-pressed="false" title="Fullscreen inspection">${icon('fullscreen')}</button>
          </div>
          <div class="transport-controls" id="transport" aria-label="Simulation controls" role="group">
            ${transportButton('start', 'Start', 'play')}${transportButton('pause', 'Pause', 'pause')}
            ${transportButton('resume', 'Resume', 'play')}${transportButton('stop', 'Stop', 'stop')}${transportButton('reset', 'Reset', 'reset')}
          </div>
        </div>
        <div class="scene-wrap">
          <div id="scene" class="scene"></div>
          <div class="scene-top">
            <div class="scene-hud"><span class="tag" id="scene-state">Standby</span><span id="scene-clock" class="mono">—</span></div>
            <div class="scene-hud"><span class="tag renderer-label" id="render-fps" title="Measured viewport draw rate" hidden></span><span class="tag renderer-label" data-renderer>Initializing renderer</span></div>
          </div>
          <div class="scene-empty" id="scene-empty"><div class="standby-icon">${icon('road')}</div><strong id="standby-title">Awaiting telemetry</strong><span id="standby-help">Prepare an experiment to start the simulation.</span></div>
          <div class="scene-legend" aria-label="Sensor overlays"><span><i class="camera"></i>Camera</span><span><i class="lidar"></i>LiDAR</span><span><i class="radar"></i>Radar</span><span class="sensor-note">Illustrative coverage · Ground-truth gaps</span></div>
        </div>
        <div class="live-metrics" id="live-metrics" aria-label="Current vehicle telemetry"></div>
        <div class="run-strip">
          <div class="run-status"><span id="run-state" class="tag" role="status">NO RUN</span><span class="mono" id="progress-text">—</span></div>
          <div class="progress-track" aria-hidden="true"><div id="progress-bar"></div></div>
          <div class="viewport-options">
            <label class="check"><input type="checkbox" id="sensor-cones" name="sensor-cones" checked> Sensor cones</label>
            <select aria-label="Displayed controller" id="display-controller" name="controller"><option value="arbitrated">Arbitrated</option><option value="baseline">Baseline</option></select>
            <select aria-label="Graphics quality" id="graphics-quality" name="graphics-quality" title="Graphics quality"><option value="low">Low</option><option value="balanced" selected>Balanced</option><option value="high">High</option></select>
            <button class="secondary small reconnect" id="reconnect" disabled title="Reconnect telemetry" aria-label="Reconnect telemetry">${icon('reset')}</button>
            <button class="primary small" id="current-results" hidden>Results ${icon('arrow')}</button>
          </div>
        </div>
        <div class="driving-readout" aria-label="Current driving decision" id="driving-readout">
          <strong>Awaiting driving decision</strong><small>Start a prepared run to see the current maneuver and controller reason.</small>
        </div>
        <div id="replay" class="replay-strip" hidden aria-label="Recorded telemetry replay">
          <button type="button" id="replay-play" class="secondary small">Play recording</button>
          <label><span class="mini">Recorded timeline</span><input aria-label="Seek recording" type="range" id="replay-seek" min="0" max="0" step="10" value="0"></label>
          <output id="replay-time" class="mono" for="replay-seek">0.00 s</output>
          <button type="button" id="replay-latest" class="secondary small">Latest frame</button>
        </div>
        <a class="asset-credits" href="/assets/media/track/credits.txt" target="_blank" rel="noopener">3D asset credits</a>
      </section>

      <section class="panel telemetry-deck" aria-label="Simulation telemetry">
        <header class="telemetry-header">
          <div class="view-switch" aria-label="Telemetry view" role="group">
            ${viewButton('telemetry', 'Telemetry', 'results', true)}
            ${viewButton('events', 'Events', 'event')}
            ${viewButton('messages', 'Messages', 'message')}
          </div>
          <span id="deck-state" class="mini muted">Waiting for a run</span>
        </header>
        <div id="deck-telemetry" class="deck-content"><p class="mini muted" id="chart-window">Latest 6 simulated seconds</p><div id="live-charts" class="live-charts"></div></div>
        <div id="deck-events" class="deck-content" hidden><h2>Event timeline <span class="tag" id="event-count">0 events</span></h2><div class="event-log" id="event-log"><p class="muted">No recorded events.</p></div></div>
        <div id="deck-messages" class="deck-content" hidden><h2>Message bus <span class="tag" id="bus-drops">—</span></h2><div id="bus-topics" class="bus-topics muted mini">Awaiting telemetry</div></div>
      </section>
    </div>

    <aside class="left-stack" aria-label="Experiment configuration">
      ${disclosure('setup-panel', 'Scenario setup', 'adjust', `
        <form id="setup-form" autocomplete="off">
          <label class="field"><span>Scenario</span><select id="scenario" name="scenario">${c.scenarios.map(s => option(s.id, `${s.id} · ${s.title}`)).join('')}</select></label>
          <p class="scenario-desc" id="scenario-desc"></p>
          <div class="field-grid">${input('seed', 'Seed', 0, 4294967295, 1, 42)}${input('duration', 'Duration (s)', .1, 120, .01, 16)}</div>
          <fieldset class="environment-fields"><legend>Vehicle &amp; initial weather</legend>
            <div class="field-grid">${input('speed', 'Speed (km/h)', 0, 160, .1, 90)}${input('mu', 'Friction μ', .05, 1.5, .01, .4)}${input('rain', 'Rain (0–1)', 0, 1, .01, .8)}${input('visibility', 'Visibility (m)', 0, 2000, 1, 40)}</div>
          </fieldset>
          <fieldset id="traffic-fields" hidden class="environment-fields"><legend>Traffic course</legend>
            <div class="field-grid">${input('traffic-count', 'Vehicle count', 1, 18, 1, 7)}${input('traffic-speed', 'Traffic speed (km/h)', 0, 130, 1, 64)}</div>
            <div class="field-grid"><label class="field"><span>Density</span><select id="traffic-density"><option>sparse</option><option selected>moderate</option><option>dense</option></select></label>
            <label class="field"><span>Traffic lanes</span><select id="traffic-lanes"><option>1</option><option>2</option><option selected>3</option></select></label></div>
            <p class="mini muted">Density controls spacing. Weather, visibility and friction above set initial conditions.</p>
            ${[['traffic-obstacle', 'Stationary obstruction', true], ['traffic-pedestrians', 'Pedestrian', false], ['traffic-cyclists', 'Cyclist', true], ['traffic-recovery', 'Course clearance event', true]].map(([id, label, checked]) => `<label class="check mini"><input id="${id}" type="checkbox" ${checked ? 'checked' : ''}> ${label}</label>`).join('')}
          </fieldset>
          <label class="field"><span>Execution rate</span><select id="rate" name="rate">${option('1', '1× · Real time')}${option('2', '2×')}${option('4', '4×')}${option('0', 'Unrestricted · Offline')}</select></label>
          <details class="inner-details"><summary>Bus timing</summary><div class="field-grid">${input('delay', 'Delay (ms)', 0, 500, 1, 0)}${input('jitter', 'Jitter (ms)', 0, 250, 1, 0)}</div></details>
          <label class="check"><input id="compare" name="compare" type="checkbox" checked><span>Compare with baseline</span></label>
          <button class="primary full" type="submit" id="create">${icon('play')} Prepare experiment</button>
        </form>${options.registered ? `<form id="save-setup" class="save-setup">
          <label class="field"><span>Configuration name</span><input name="name" maxlength="80" required></label>
          <button class="secondary small" type="submit">Save configuration</button><p class="notice" hidden role="status"></p></form>` : ''}`, true)}

      ${disclosure('fault-panel', 'Fault injection', 'fault', `
        <form id="fault-form" autocomplete="off">
          <label class="field"><span>Fault type</span><select id="fault-kind" name="fault-kind">${c.fault_kinds.map(k => option(k, kindNames[k] ?? k)).join('')}</select></label>
          <div id="fault-fields" class="field-grid"></div>
          <label class="field"><span>Simulation time (s)</span><input type="number" id="fault-time" name="fault-time" min="0" max="120" step=".001" placeholder="Next available tick…"></label>
          <button class="warning full" type="submit" id="inject" disabled>${icon('fault')} Inject / schedule fault</button>
        </form>
        <p class="muted mini">Paired runs receive the same fault schedule.</p>
        <p id="fault-receipt" class="mini receipt" role="status"></p>`)}
    </aside>
    <aside class="right-stack" aria-label="System monitoring">
      ${disclosure('safety-panel', 'Arbitration', 'shield', `
        <dl id="safety-overview" class="safety-overview"></dl>
        <details class="inner-details"><summary>Decision &amp; fallback</summary>
          <div id="decision" class="empty">Awaiting decision from the engine.</div>
          <h3>Fallback ladder</h3><div id="fallback"></div>
        </details>
        <details class="inner-details"><summary>Rules R0–R5</summary><div id="rules"></div></details>`, true)}
      ${disclosure('agents-panel', 'Agents', 'agents', '<div id="agent-list"></div>', true)}
      ${disclosure('sensors-panel', 'Sensor health', 'radar', '<p id="agent-health" class="mini muted">Awaiting telemetry.</p><div id="health" aria-label="Sensor health"></div>')}
      ${disclosure('vehicle-panel', 'Vehicle state &amp; live weather', 'road', '<div id="vehicle-state" class="mini muted">Awaiting telemetry.</div>', true)}
      ${disclosure('cabin-panel', 'Cabin advisory', 'message', `<div id="cabin" class="muted mini">Awaiting telemetry</div><label class="check mini"><input type="checkbox" id="audio" name="audio"> Enable spoken alerts</label>`)}
    </aside>
  </div>
  <section class="panel runs-panel">
    <div class="panel-head"><h2>Session experiments</h2><button id="refresh-runs" class="secondary small">${icon('reset')} Refresh</button></div>
    <div id="runs"></div>
  </section>`;
    const scene = mountScene($(root, '#scene'), c.lane_width_m);
    const viewport = $(root, '.scene-panel');
    const fullscreen = $(root, '#fullscreen');
    const setup = $(root, '#setup-form');
    const faultForm = $(root, '#fault-form');
    const message = $(root, '#lab-notice');
    const receipt = $(root, '#fault-receipt');
    const controllerSelect = $(root, '#display-controller');
    const replay = $(root, '#replay');
    const seek = $(replay, '#replay-seek');
    const play = $(replay, '#replay-play');
    const fps = $(root, '#render-fps');
    let previousDrawStats;
    let measuredFps = null;
    let replayAt;
    let playback;
    let playbackRequest = 0;
    const transport = $(root, '#transport');
    const actionButtons = Array.from(transport.querySelectorAll('[data-action]'));
    const cameraButtons = Array.from(root.querySelectorAll('[data-view]'));
    const deckButtons = Array.from(root.querySelectorAll('[data-deck]'));
    const val = (id) => $(root, '#' + id).value;
    const num = (id) => Number(val(id));
    const set = (id, value) => { $(root, '#' + id).value = String(value); };
    const actions = {
        ready: ['start', 'reset'], running: ['pause', 'stop'], paused: ['resume', 'stop'],
        completed: ['reset'], stopped: ['reset'], failed: ['reset'],
    };
    let runContext = '';
    let deckView = 'telemetry';
    let chartContext = '';
    let chartFrame;
    let chartPaintedAt = -Infinity;
    let refreshVersion = 0;
    const renderedMarkup = new Map();
    function paint(id, html) {
        if (renderedMarkup.get(id) === html)
            return;
        $(root, '#' + id).innerHTML = html;
        renderedMarkup.set(id, html);
    }
    function preset() {
        const p = c.scenarios.find(s => s.id === val('scenario'));
        set('duration', p.duration_ms / 1000);
        set('speed', Number(p.speed_kmh.toFixed(3)));
        set('mu', p.mu);
        set('rain', p.rain);
        set('visibility', p.visibility_m);
        $(root, '#scenario-desc').textContent = `${p.duration_ms / 1000} s preset`;
        $(root, '#traffic-fields').disabled = p.id !== 'TRAFFIC';
        $(root, '#traffic-fields').hidden = p.id !== 'TRAFFIC';
    }
    function updateFault() { $(root, '#fault-fields').innerHTML = faultFields(val('fault-kind'), c); }
    $(root, '#scenario').onchange = preset;
    $(root, '#fault-kind').onchange = updateFault;
    if (c.scenarios.some(entry => entry.id === options.presetId))
        $(root, '#scenario').value = options.presetId;
    function fillSetup(current) {
        $(root, '#scenario').value = current.scenario ?? 'A';
        preset();
        set('seed', current.seed ?? 0);
        if (current.duration_ms != null)
            set('duration', current.duration_ms / 1000);
        if (current.speed_kmh != null)
            set('speed', current.speed_kmh);
        if (current.mu != null)
            set('mu', current.mu);
        if (current.rain != null)
            set('rain', current.rain);
        if (current.visibility_m != null)
            set('visibility', current.visibility_m);
        set('delay', current.delay_ms ?? 0);
        set('jitter', current.jitter_ms ?? 0);
        $(root, '#compare').checked = current.compare_baseline ?? true;
        if (current.traffic) {
            const traffic = current.traffic;
            set('traffic-count', traffic.vehicle_count ?? 7);
            set('traffic-speed', traffic.traffic_speed_kmh ?? 64);
            $(root, '#traffic-density').value = traffic.density ?? 'moderate';
            $(root, '#traffic-lanes').value = String(traffic.lanes ?? 3);
            $(root, '#traffic-obstacle').checked = traffic.stationary_obstacle ?? true;
            $(root, '#traffic-pedestrians').checked = traffic.pedestrians ?? false;
            $(root, '#traffic-cyclists').checked = traffic.cyclists ?? true;
            $(root, '#traffic-recovery').checked = traffic.recovery ?? true;
        }
    }
    if (options.configuration)
        fillSetup(options.configuration);
    else
        preset();
    updateFault();
    $(root, '#configure-link').onclick = () => {
        const panel = $(root, '#setup-panel');
        panel.open = true;
        panel.scrollIntoView({ block: 'start' });
        $(root, '#setup-panel summary').focus({ preventScroll: true });
    };
    setup.addEventListener('invalid', event => {
        let panel = event.target.closest('details');
        while (panel) {
            panel.open = true;
            panel = panel.parentElement?.closest('details') ?? null;
        }
    }, true);
    function config() {
        return {
            config: {
                scenario: val('scenario'), seed: num('seed'),
                duration_ms: Math.round(num('duration') * 1000), speed_kmh: num('speed'),
                mu: num('mu'), rain: num('rain'), visibility_m: num('visibility'),
                delay_ms: num('delay'), jitter_ms: num('jitter'),
                compare_baseline: $(root, '#compare').checked,
                faults: options.configuration?.faults ?? [],
                ...(options.configuration ? { driving_model: options.configuration.driving_model ?? 'reference-v1' } : {}),
                ...(val('scenario') === 'TRAFFIC' ? { traffic: {
                        vehicle_count: num('traffic-count'), traffic_speed_kmh: num('traffic-speed'),
                        density: val('traffic-density'), lanes: num('traffic-lanes'),
                        stationary_obstacle: $(root, '#traffic-obstacle').checked,
                        pedestrians: $(root, '#traffic-pedestrians').checked,
                        cyclists: $(root, '#traffic-cyclists').checked,
                        recovery: $(root, '#traffic-recovery').checked,
                    } } : {}),
            },
            rate: num('rate'),
        };
    }
    function runRows() {
        $(root, '#runs').innerHTML = runList.map(run => `<div class="run-row">
     <div><strong>Scenario ${esc(run.config.scenario)} · seed ${esc(run.config.seed)}</strong>
       <small class="mono">${esc(run.id.slice(0, 8))} · ${esc(run.state)} · ${fmt(run.elapsed_ms / 1000, 2)} s</small></div>
     <div class="button-row">
       <button class="secondary small" data-attach="${esc(run.id)}">${status?.id === run.id ? 'Selected' : 'Open'}</button>
       ${terminal(run.state) ? `<button class="secondary small" data-results="${esc(run.id)}">Results ${icon('arrow')}</button>` : ''}
       <button class="secondary small danger-text" data-delete="${esc(run.id)}">Delete</button>
     </div></div>`).join('') || '<p class="muted mini">No experiments in this session.</p>';
    }
    async function refresh() {
        const version = ++refreshVersion;
        try {
            const runs = await api.runs();
            if (alive && version === refreshVersion) {
                runList = runs;
                runRows();
                options.onRuns?.(runs);
            }
        }
        catch (error) {
            if (alive && version === refreshVersion)
                notice(message, errorText(error), 'danger');
        }
    }
    function syncRunContext() {
        const generation = Math.max(status?.generation ?? 0, t.getSnapshot().cursor.generation);
        const next = status ? `${status.id}:${generation}` : '';
        if (next !== runContext) {
            runContext = next;
            receipt.textContent = '';
            lastVoice = '';
            voiceAt = -Infinity;
            stopPlayback();
            replayAt = undefined;
            if ('speechSynthesis' in window)
                speechSynthesis.cancel();
        }
        return runContext;
    }
    function stopPlayback() {
        playback = undefined;
        cancelAnimationFrame(playbackRequest);
        play.textContent = 'Play recording';
    }
    function tickPlayback(time) {
        if (!playback)
            return;
        replayAt = Math.min(Number(seek.max), playback.offset + time - playback.start);
        dirty = true;
        if (replayAt >= Number(seek.max))
            stopPlayback();
        else
            playbackRequest = requestAnimationFrame(tickPlayback);
    }
    play.onclick = () => {
        if (playback) {
            stopPlayback();
            return;
        }
        playback = { start: performance.now(), offset: (replayAt ?? 0) >= Number(seek.max) ? 0 : replayAt ?? 0 };
        play.textContent = 'Pause recording';
        playbackRequest = requestAnimationFrame(tickPlayback);
    };
    seek.oninput = () => { stopPlayback(); replayAt = Number(seek.value); dirty = true; };
    $(replay, '#replay-latest').onclick = () => { stopPlayback(); replayAt = undefined; dirty = true; };
    function controls() {
        syncRunContext();
        const stream = t.getSnapshot();
        const state = status ? (stream.cursor.generation >= status.generation ? stream.state : status.state) : 'none';
        transport.dataset.state = state;
        actionButtons.forEach(button => {
            button.disabled = busy || !(actions[state] ?? []).includes(button.dataset.action);
        });
        $(root, '#inject').disabled = busy || !status || !['ready', 'running', 'paused'].includes(state);
        $(root, '#create').disabled = busy;
        $(root, '#reconnect').disabled = busy || !status;
        controllerSelect.options[1].disabled = !status?.config.compare_baseline;
        if (!status?.config.compare_baseline)
            controllerSelect.value = 'arbitrated';
        const runState = $(root, '#run-state');
        const stateLabel = state === 'none' ? 'NO RUN' : state.toUpperCase();
        if (runState.textContent !== stateLabel)
            runState.textContent = stateLabel;
        runState.dataset.state = state;
        const resultButton = $(root, '#current-results');
        resultButton.hidden = !terminal(state);
        resultButton.disabled = busy;
        $(root, '#active-run').textContent = status
            ? `Scenario ${status.config.scenario} / ${c.scenarios.find(scenario => scenario.id === status?.config.scenario)?.title ?? status.config.scenario} / Seed ${status.config.seed}`
            : 'No experiment selected';
        $(root, '#standby-title').textContent = state === 'ready' ? 'Ready to start' : 'Awaiting telemetry';
        $(root, '#standby-help').textContent = state === 'ready'
            ? 'Select Start to run the prepared experiment.'
            : 'Prepare an experiment to start the simulation.';
        return state;
    }
    async function perform(action) {
        if (busy)
            return;
        busy = true;
        controls();
        notice(message, '');
        try {
            await action();
        }
        catch (error) {
            if (alive)
                notice(message, errorText(error), 'danger');
        }
        finally {
            busy = false;
            if (alive) {
                dirty = true;
                controls();
                void refresh();
            }
        }
    }
    const selectedRunKey = 'mac.selected-run';
    async function attachRun(id) {
        status = await controller.attach(id);
        sessionStorage.setItem(selectedRunKey, status.id);
        fillSetup(status.config);
        $(root, '#rate').value = String(status.rate);
    }
    setup.onsubmit = event => {
        event.preventDefault();
        void perform(async () => {
            status = await controller.create(config());
            sessionStorage.setItem(selectedRunKey, status.id);
            notice(message, 'Experiment prepared. Start the run or schedule a fault.');
        });
    };
    const saveSetup = root.querySelector('#save-setup');
    if (saveSetup)
        saveSetup.onsubmit = async (event) => {
            event.preventDefault();
            if (!setup.reportValidity())
                return;
            const button = $(saveSetup, 'button');
            button.disabled = true;
            try {
                await api.saveConfiguration({ name: String(new FormData(saveSetup).get('name')), config: config().config });
                notice($(saveSetup, '[role=status]'), 'Configuration saved.');
            }
            catch (error) {
                notice($(saveSetup, '[role=status]'), errorText(error), 'danger');
            }
            finally {
                button.disabled = false;
            }
        };
    faultForm.onsubmit = event => {
        event.preventDefault();
        void perform(async () => {
            const context = syncRunContext();
            const accepted = await controller.inject(readFault(faultForm));
            if (alive && context === syncRunContext()) {
                receipt.textContent = `Accepted · ${fmt(accepted.t_ms / 1000, 3)}s · ${accepted.event_id.slice(0, 8)}`;
            }
        });
    };
    transport.onclick = event => {
        const button = event.target.closest('[data-action]');
        if (button)
            void perform(async () => {
                const action = button.dataset.action;
                status = await controller.control(action);
                if (action === 'start')
                    $(root, '#setup-panel').open = false;
            });
    };
    $(root, '#runs').onclick = event => {
        const button = event.target.closest('button');
        if (!button)
            return;
        if (button.dataset.results) {
            results(button.dataset.results);
            return;
        }
        const attachId = button.dataset.attach;
        if (attachId)
            void perform(() => attachRun(attachId));
        const deleteId = button.dataset.delete;
        if (deleteId && confirm('Delete this experiment and its recorded trace?')) {
            void perform(async () => {
                if (status?.id === deleteId) {
                    await controller.remove();
                    status = undefined;
                    sessionStorage.removeItem(selectedRunKey);
                    scene.update(undefined);
                }
                else
                    await api.remove(deleteId);
            });
        }
    };
    $(root, '#refresh-runs').onclick = () => void refresh();
    $(root, '#reconnect').onclick = () => { if (status)
        controller.reconnect(); };
    $(root, '#current-results').onclick = () => { if (status)
        results(status.id); };
    cameraButtons.forEach(button => button.onclick = () => {
        scene.view(button.dataset.view);
        viewport.dataset.camera = button.dataset.view;
        cameraButtons.forEach(camera => camera.setAttribute('aria-pressed', String(camera === button)));
    });
    $(root, '#graphics-quality').onchange = event => scene.quality(event.target.value);
    function fullscreenState() {
        const active = document.fullscreenElement === viewport || viewport.classList.contains('expanded-viewport');
        fullscreen.setAttribute('aria-pressed', String(active));
        fullscreen.setAttribute('aria-label', active ? 'Exit fullscreen' : 'Fullscreen inspection');
        fullscreen.title = active ? 'Exit fullscreen' : 'Fullscreen inspection';
        fullscreen.innerHTML = icon(active ? 'collapse' : 'fullscreen');
    }
    fullscreen.onclick = async () => {
        if (document.fullscreenElement === viewport)
            await document.exitFullscreen();
        else if (viewport.classList.contains('expanded-viewport'))
            viewport.classList.remove('expanded-viewport');
        else {
            try {
                await viewport.requestFullscreen();
            }
            catch {
                if (alive)
                    viewport.classList.add('expanded-viewport');
            }
        }
        if (alive)
            fullscreenState();
    };
    const escapeInspection = (event) => {
        if (event.key !== 'Escape' || !viewport.classList.contains('expanded-viewport'))
            return;
        viewport.classList.remove('expanded-viewport');
        fullscreenState();
        fullscreen.focus();
    };
    document.addEventListener('fullscreenchange', fullscreenState);
    document.addEventListener('keydown', escapeInspection);
    $(root, '#sensor-cones').onchange = event => scene.sensors(event.target.checked);
    controllerSelect.onchange = () => { dirty = true; };
    $(root, '#audio').onchange = event => {
        audio = event.target.checked;
        if (!audio && 'speechSynthesis' in window)
            speechSynthesis.cancel();
    };
    deckButtons.forEach(button => button.onclick = () => {
        deckView = button.dataset.deck;
        for (const tab of deckButtons) {
            tab.setAttribute('aria-pressed', String(tab === button));
            $(root, '#deck-' + tab.dataset.deck).hidden = tab !== button;
        }
        dirty = true;
    });
    function instruments(frame) {
        const item = (label, mark, value, unit, digits, danger = false) => `<div class="instrument">${icon(mark)}<div><span>${label}</span><strong class="${danger ? 'bad' : ''}">${fmt(value, digits)}${value == null ? '' : ` <small>${unit}</small>`}</strong></div></div>`;
        const margin = frame?.margin_m;
        paint('live-metrics', item('Speed', 'speed', frame?.speed_kmh, 'km/h', 1) +
            item('Measured clearance', 'road', frame?.distance_m, 'm', 1) +
            item('Time to collision', 'time', frame?.ttc_s, 's', 2) +
            item('Stopping margin', 'shield', margin, 'm', 1, margin != null && margin < c.margin_target_m));
    }
    function monitoring(frame, baseline) {
        paint('agent-list', c.agents.map(agent => {
            const agentState = frame?.agents[agent.id];
            const label = !agentState ? 'Waiting' : baseline && agent.id === 'SAF' ? 'Bypassed'
                : !agentState.alive ? 'Offline' : agentState.timed_out ? 'Timed out' : 'Active';
            const tone = label === 'Active' ? 'good' : label === 'Offline' || label === 'Timed out' ? 'bad' : 'muted';
            return `<div class="agent-row"><span class="agent-id">${esc(agent.id)}</span>
       <div><strong>${esc(agent.name)}</strong><small>Tier ${agent.tier} · ${agent.hz} Hz</small></div>
       <span class="agent-status ${tone}"><i></i>${label}</span></div>`;
        }).join(''));
        const decision = frame?.decision;
        const nav = frame?.navigation;
        const actual = frame?.actual_accel_ms2 ?? 0;
        const silent = frame ? Object.entries(frame.agents).filter(([, agent]) => agent.timed_out).map(([name]) => name) : [];
        const proposal = nav?.maneuver.replaceAll('_', ' ');
        const maneuver = proposal ? proposal[0].toUpperCase() + proposal.slice(1) : 'Awaiting plan';
        const intent = !frame ? 'Awaiting driving decision' : frame.collision ? 'Contact recorded · vehicle halted'
            : decision?.veto ? 'Emergency braking' : decision?.stop_requested ? 'Controlled stop'
                : Math.abs(frame.target_lateral_m - frame.lateral_m) > .05 ? 'Changing lanes'
                    : actual < -.15 ? 'Decelerating' : actual > .15 ? 'Accelerating' : 'Holding lane';
        const reason = frame?.collision ? 'The plant recorded physical contact.' : decision?.veto
            ? frame?.safety.reason || 'Safety veto latched until fresh perception clears the hazard.'
            : decision?.stop_requested ? (silent.length ? `Lost heartbeat · ${silent.join(', ')}`
                : decision.notes.find(note => /stop|missing|failsafe/i.test(note)) || nav?.note) : nav?.note;
        const detected = frame?.perception;
        const sensed = detected ? detected.nearest_path_m == null ? `No in-path detection · ${detected.sample_age_ms} ms old`
            : `${fmt(detected.nearest_path_m, 1)} m detected · ${detected.sample_age_ms} ms old`
            : !frame ? 'Waiting for telemetry' : 'perception' in frame ? 'No fresh perception sample' : 'Perception distance unavailable in this recording';
        paint('driving-readout', `<div><strong>${esc(intent)}</strong><small>${esc(reason ?? 'Waiting for a recorded controller reason.')}</small></div>
     <div><span>Navigation proposal</span><strong>${esc(maneuver)}</strong>${nav && nav.note !== reason ? `<small>${esc(nav.note)}</small>` : ''}</div>
     <div><span>Perception estimate</span><strong>${esc(sensed)}</strong></div>`);
        const communicating = frame ? c.agents.filter(agent => frame.agents[agent.id]?.alive && !frame.agents[agent.id]?.timed_out).length : 0;
        $(root, '#agent-health').textContent = frame ? `${communicating} active agents · Sensor health` : 'Awaiting telemetry.';
        const displayMode = frame?.mode?.replaceAll('_', ' ') ?? (frame && baseline ? 'Baseline' : '—');
        const fallbackLevel = frame?.mode ? c.modes.indexOf(frame.mode) : -1;
        const badge = decision?.rule ?? (frame && baseline ? 'BASELINE' : '—');
        paint('safety-overview', `
     <div><dt>Active rule</dt><dd><span id="veto-badge" class="tag ${decision?.veto ? 'danger' : ''}">${esc(badge)}</span></dd></div>
     <div><dt>Tier-0 veto</dt><dd>${baseline ? 'Bypassed' : decision ? decision.veto ? 'Active' : 'Inactive' : '—'}</dd></div>
     <div><dt>Operating mode</dt><dd class="accent mode-value">${esc(displayMode)}</dd></div>
     <div><dt>Fallback level</dt><dd>${fallbackLevel >= 0 ? 'L' + fallbackLevel : '—'}</dd></div>
     <div><dt>Margin target</dt><dd>${c.margin_target_m} m</dd></div>`);
        paint('fallback', c.modes.map((mode, index) => `<div class="ladder ${frame?.mode === mode ? 'current' : ''}">
     <span>L${index}</span><span>${esc(mode.replaceAll('_', ' '))}</span>${frame?.mode === mode ? '<b>Active</b>' : ''}</div>`).join(''));
        const fired = decision?.fired ?? [];
        paint('rules', Object.entries(c.rules).map(([code, title]) => `<div class="rule ${fired.includes(code) ? 'fired' : ''}">
     <strong>${esc(code)}</strong><span>${esc(title)}</span>${fired.includes(code) ? '<small>Fired</small>' : ''}</div>`).join(''));
        paint('health', [['camera', 'Camera'], ['lidar', 'LiDAR'], ['radar', 'Radar']].map(([key, label]) => {
            const value = frame?.health[key];
            return `<div class="health"><div><span>${label}</span><b>${value == null ? '—' : fmt(value * 100, 0) + '%'}</b></div>
       <div class="health-track" aria-hidden="true"><i class="${value != null && value < .5 ? 'low' : ''}" style="width:${value == null ? 0 : Math.max(0, Math.min(100, value * 100))}%"></i></div></div>`;
        }).join(''));
        const details = $(root, '#decision');
        details.className = decision ? 'decision-grid' : 'empty';
        paint('decision', decision ? `<div><span>Brake authority</span><strong>${fmt(decision.brake_ms2, 1)} m/s²</strong></div>
     <div><span>Lane change</span><strong>${decision.lane_change_allowed ? 'Allowed' : 'Blocked'}</strong></div>
     <div><span>Stop request</span><strong>${decision.stop_requested ? 'Yes' : 'No'}</strong></div>
     <div><span>Pull-over request</span><strong>${decision.pull_over_requested ? 'Yes' : 'No'}</strong></div>
     <p>${esc(decision.notes.join(' · ') || decision.clamp || 'No additional notes')}</p>` : 'Awaiting decision from the engine.');
        const voice = frame?.fallback_voice || frame?.cabin?.voice || '';
        paint('cabin', frame
            ? `<strong>${esc(frame.cabin_fallback.replaceAll('_', ' '))}</strong><p>${esc(frame.cabin?.hud ?? '')}</p><p>${esc(voice)}</p>`
            : 'Awaiting telemetry');
        if (audio && replayAt === undefined && !baseline && voice && voice !== lastVoice && frame && frame.t_ms - voiceAt > 1000 && 'speechSynthesis' in window) {
            speechSynthesis.cancel();
            speechSynthesis.speak(new SpeechSynthesisUtterance(voice));
            lastVoice = voice;
            voiceAt = frame.t_ms;
        }
    }
    function render() {
        const state = controls();
        const stream = t.getSnapshot();
        const baseline = controllerSelect.value === 'baseline';
        const frames = baseline ? stream.baselineFrames : stream.frames;
        const latest = frames.at(-1);
        replay.hidden = !terminal(state) || !latest;
        if (!replay.hidden) {
            seek.max = String(latest?.t_ms ?? 0);
            seek.value = String(replayAt ?? latest?.t_ms ?? 0);
            $(replay, '#replay-time').textContent = `${fmt(Number(seek.value) / 1000, 2)} s`;
        }
        const index = replayAt === undefined ? frames.length - 1 : frameIndex(frames, replayAt);
        const frame = frames[index];
        scene.update(frame);
        $(root, '#scene-empty').hidden = !!frame;
        const sceneState = $(root, '#scene-state');
        sceneState.textContent = frame ? frame.collision ? 'Collision' : frame.mode?.replaceAll('_', ' ') ?? 'Baseline' : 'Standby';
        sceneState.className = `tag ${frame?.collision ? 'danger' : frame?.decision?.veto ? 'warn' : ''}`;
        $(root, '#scene-clock').textContent = frame ? `${fmt(frame.t_ms / 1000, 2)} s` : '—';
        const duration = stream.durationMs || status?.duration_ms || 0;
        $(root, '#progress-bar').style.width = `${duration ? Math.min(100, stream.elapsedMs / duration * 100) : 0}%`;
        $(root, '#progress-text').textContent = duration ? `${fmt(stream.elapsedMs / 1000, 2)} / ${fmt(duration / 1000, 2)} s` : '—';
        const deckState = $(root, '#deck-state');
        deckState.textContent = state === 'running' ? 'Live' : frame ? 'Recorded frames' : 'Waiting for a run';
        deckState.dataset.state = state;
        instruments(frame);
        monitoring(frame, baseline);
        paint('vehicle-state', frame ? `<p>Vehicle speed · ${fmt(frame.speed_kmh, 1)} km/h</p><p>Rain · ${fmt(frame.rain_intensity * 100, 0)}%</p>
     <p>Visibility · ${fmt(frame.visibility_m, 0)} m</p><p>Friction μ · ${fmt(frame.mu, 2)}</p><p>Battery temperature · ${fmt(frame.battery_temp_c, 1)} °C</p>` : 'Awaiting telemetry.');
        if (deckView === 'telemetry') {
            const next = `${runContext}:${controllerSelect.value}`;
            const now = performance.now();
            if (next !== chartContext || (frame !== chartFrame && ((!playback && state !== 'running') || now - chartPaintedAt >= 250))) {
                renderCharts($(root, '#live-charts'), frames.slice(Math.max(0, index - Math.floor(6000 / c.sample_interval_ms)), index + 1), [], c.margin_target_m, { live: true });
                chartContext = next;
                chartFrame = frame;
                chartPaintedAt = now;
            }
        }
        else if (deckView === 'events') {
            $(root, '#event-count').textContent = `${stream.events.length} events`;
            $(root, '#event-log').innerHTML = stream.events.slice(-12).reverse().map(event => `<div class="event">
       <time>${fmt(event.t_ms / 1000, 3)} s</time><div><strong>${esc(event.title ?? kindNames[event.fault?.kind ?? ''] ?? event.source)}</strong>
       <p>${esc(event.description ?? JSON.stringify(event.fault ?? {}))}</p></div></div>`).join('') || '<p class="muted mini">No recorded events.</p>';
        }
        else {
            $(root, '#bus-drops').textContent = frame ? `${frame.ttl_drops} TTL drops` : '—';
            $(root, '#bus-topics').innerHTML = frame ? frame.messages.map(message => `<div class="bus-row">
       <strong class="${message.expired ? 'bad' : ''}">${esc(message.topic)}</strong>
       <span>${esc(message.sender)} · #${message.seq}</span><small>${message.age_ms} / ${message.ttl_ms} ms · ${fmt(message.confidence * 100, 0)}% confidence</small></div>`).join('') || 'No delivered messages' : 'Awaiting telemetry';
        }
    }
    let previousState = '';
    const unsubscribe = t.subscribe(() => {
        dirty = true;
        if (!alive)
            return;
        const snapshot = t.getSnapshot();
        notice($(root, '#stream-notice'), snapshot.error ?? '', 'danger');
        if (snapshot.state !== previousState) {
            previousState = snapshot.state;
            void refresh();
        }
    });
    const interval = window.setInterval(() => {
        const drawRate = root.querySelector('#scene canvas')?.dataset.cinematicStats;
        if (drawRate !== previousDrawStats) {
            previousDrawStats = drawRate;
            measuredFps = drawRate ? JSON.parse(drawRate).fps : null;
        }
        fps.hidden = measuredFps == null || $(root, '#run-state').dataset.state !== 'running';
        if (!fps.hidden) {
            const text = `${measuredFps} FPS`;
            if (fps.textContent !== text)
                fps.textContent = text;
        }
        if (!alive || !dirty)
            return;
        dirty = false;
        render();
    }, 50);
    render();
    void refresh().then(() => {
        const remembered = runList.find(run => run.id === sessionStorage.getItem(selectedRunKey));
        const fallback = runList.find(run => !terminal(run.state)) ?? runList[0];
        const id = options.selectedRun || (!options.fresh ? (remembered ?? fallback)?.id : undefined);
        if (alive && !status && id)
            void perform(() => attachRun(id));
    });
    return () => {
        alive = false;
        clearInterval(interval);
        stopPlayback();
        unsubscribe();
        controller.dispose();
        scene.dispose();
        document.removeEventListener('fullscreenchange', fullscreenState);
        document.removeEventListener('keydown', escapeInspection);
        if (document.fullscreenElement === viewport)
            void document.exitFullscreen().catch(() => { });
        if ('speechSynthesis' in window)
            speechSynthesis.cancel();
    };
}

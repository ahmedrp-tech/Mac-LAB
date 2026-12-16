import { api, subscribe } from '../api/client.js';
import { $, esc, fmt, terminal } from '../ui/dom.js';
const roles = {
    SAF: 'Arbitrates competing requests and can veto unsafe commands.',
    PER: 'Fuses simulated sensor health, visibility and obstacle observations.',
    DYN: 'Supplies grip, braking and thermal limits from the plant state.',
    NAV: 'Proposes routes, lane selection and target speed.',
    CAB: 'Reports operating state and driver-facing advisory messages.',
};
export function mountArchitecture(root, catalog, runs) {
    const stages = [
        ['Physical plant', 'Updates vehicle and actor state. Provides a consistent snapshot to the agents.'],
        ['Typed message bus', 'Agents publish typed topics at their own rates. Heartbeats expose missing agents. TTL prevents stale proposals from directing the arbitrated controller.'],
        ['Arbitration core', 'SAF evaluates rules R0–R5 and selects the command within available limits.'],
        ['Actuation controller', 'Applies the selected command through physical constraints. The next tick feeds the results back to the plant.'],
        ['FastAPI and browser', 'SSE carries recorded frames and discrete events. REST provides run controls, results and trace exports.'],
    ];
    root.innerHTML = `<div class="results-heading"><div><h1>System Architecture</h1><p class="muted">From a physical tick to a recorded decision.</p></div></div>
    <section class="panel workspace-list"><h2>Design relationships</h2><ol class="architecture-flow">${stages.map(([name, text]) => `<li><strong>${name}</strong><p>${text}</p></li>`).join('')}</ol></section>
    <section class="panel workspace-list"><h2>Specialist agents</h2>${catalog.agents.map(agent => `<details class="inner-details"><summary>${esc(agent.id)} · ${esc(agent.name)} · Tier ${agent.tier}</summary><p>${esc(roles[agent.id])} ${agent.hz} Hz.</p></details>`).join('')}
      <details class="inner-details"><summary>R0–R5 rules</summary>${Object.entries(catalog.rules).map(([rule, title]) => `<p><strong>${esc(rule)}</strong> ${esc(title)}</p>`).join('')}</details>
      <details class="inner-details"><summary>Fallback ladder</summary>${catalog.modes.map((mode, index) => `<p>L${index} · ${esc(mode.replaceAll('_', ' '))}</p>`).join('')}</details></section>
    <section class="panel workspace-list"><h2>Observed communication</h2><p class="muted">Delivered message snapshots from the selected Python run. The engine exposes snapshots at its frame interval.</p>
      <label class="field"><span>Experiment</span><select id="watch-run"><option value="">Select an experiment</option>${runs.map(run => `<option value="${esc(run.id)}">${esc(run.config.scenario)} · ${esc(run.id.slice(0, 8))} · ${esc(run.state)}</option>`).join('')}</select></label>
      <p class="muted" id="message-state" role="status">Waiting for an experiment.</p><div id="observed-messages"></div></section>`;
    const selector = $(root, '#watch-run');
    const status = $(root, '#message-state');
    const messages = $(root, '#observed-messages');
    let unsubscribe;
    let generation = 0;
    selector.onchange = async () => {
        const current = ++generation;
        unsubscribe?.();
        messages.replaceChildren();
        const run = runs.find(entry => entry.id === selector.value);
        status.textContent = run ? 'Waiting for telemetry…' : 'Waiting for an experiment.';
        if (!run)
            return;
        const show = (frame) => {
            if (current !== generation)
                return;
            status.textContent = `${fmt(frame.t_ms / 1000, 3)} s · ${frame.ttl_drops} TTL drops · ${terminal(run.state) ? 'Recorded frame' : 'Observed frame'}`;
            messages.innerHTML = frame.messages.map(event => `<div class="bus-row"><strong>${esc(event.topic)}</strong>
        <span>${esc(event.sender)} · #${event.seq}</span><small>${event.age_ms} / ${event.ttl_ms} ms${event.expired ? ' · expired' : ''}</small></div>`).join('')
                || '<p class="muted">No messages in this frame.</p>';
        };
        if (terminal(run.state)) {
            try {
                const snapshot = await api.status(run.id);
                if (snapshot.latest)
                    show(snapshot.latest);
            }
            catch {
                if (current === generation)
                    status.textContent = 'The recorded frame is unavailable.';
            }
            return;
        }
        unsubscribe = subscribe(run.id, {
            packet(packet) { const frame = packet.frames.at(-1); if (frame)
                show(frame); },
            end() { }, error() { if (current === generation)
                status.textContent = 'Telemetry connection interrupted.'; },
        }, { generation: run.generation, offset: Math.max(0, run.frame_count - 1), eventOffset: run.event_count });
    };
    return () => { generation++; unsubscribe?.(); };
}

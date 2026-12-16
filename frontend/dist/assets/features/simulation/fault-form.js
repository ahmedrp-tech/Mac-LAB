import { esc, $ } from '../../ui/dom.js';
const option = (v, label = v) => `<option value="${esc(v)}">${esc(label)}</option>`;
const input = (id, label, min, max, step, value) => `<label class="field"><span>${label}</span><input id="${id}" name="${id}" type="number" min="${min}" max="${max}" step="${step}" value="${value}" required></label>`;
export const kindNames = { kill_agent: 'Kill agent', restore_agent: 'Restore agent', sensor_loss: 'Sensor loss', sensor_restore: 'Restore sensors', thermal_spike: 'Thermal spike', bus_delay: 'Bus delay / jitter', stale_ttl: 'Stale TTL packet', sudden_obstacle: 'Sudden obstacle', weather: 'Weather / grip' };
export function faultFields(kind, c) { switch (kind) {
    case 'kill_agent':
    case 'restore_agent': return `<label class="field"><span>Agent</span><select id="fault-agent" name="fault-agent">${c.agents.map(a => option(a.id, `${a.id} · ${a.name}`)).join('')}</select></label>`;
    case 'sensor_loss':
    case 'sensor_restore': return `<div class="sensor-checks">${['camera', 'lidar', 'radar'].map(s => `<label><input type="checkbox" name="sensor" value="${s}" ${s !== 'radar' ? 'checked' : ''}> ${s.toUpperCase()}</label>`).join('')}</div>`;
    case 'thermal_spike': return input('fault-temp', 'Temperature increase (°C)', .1, 30, .1, 8);
    case 'bus_delay': return input('fault-delay', 'Delay (ms)', 0, 500, 1, 80) + input('fault-jitter', 'Jitter (ms)', 0, 250, 1, 10);
    case 'stale_ttl': return `<label class="field"><span>Topic</span><select id="fault-topic" name="fault-topic">${c.topics.filter(t => t.name !== 'hazard.event').map(t => option(t.name)).join('')}</select></label>` + input('fault-age', 'Packet age (ms)', 1, 5000, 1, 500);
    case 'sudden_obstacle': return input('fault-distance', 'Clearance (m)', .1, 500, .1, 35) + input('fault-speed', 'Obstacle speed (km/h)', 0, 160, 1, 0) + `<label class="field"><span>Lane</span><select id="fault-lane" name="fault-lane">${['ego', 'left', 'right'].map(x => option(x)).join('')}</select></label>`;
    case 'weather': return input('fault-rain', 'Rain (0–1)', 0, 1, .05, .9) + input('fault-vis', 'Visibility (m)', 0, 2000, 1, 40) + input('fault-mu', 'Friction μ', .05, 1.5, .01, .4);
    default: return '';
} }
export function readFault(form) { const str = (id) => $(form, '#' + id).value; const n = (id) => Number(str(id)); const k = str('fault-kind'); let fault; switch (k) {
    case 'kill_agent':
    case 'restore_agent':
        fault = { kind: k, agent: str('fault-agent') };
        break;
    case 'sensor_loss':
    case 'sensor_restore': {
        const sensors = Array.from(form.querySelectorAll('input[name=sensor]:checked')).map(x => x.value);
        if (!sensors.length)
            throw Error('Select at least one sensor.');
        fault = { kind: k, sensors };
        break;
    }
    case 'thermal_spike':
        fault = { kind: k, delta_c: n('fault-temp') };
        break;
    case 'bus_delay':
        fault = { kind: k, delay_ms: n('fault-delay'), jitter_ms: n('fault-jitter') };
        break;
    case 'stale_ttl':
        fault = { kind: k, topic: str('fault-topic'), age_ms: n('fault-age') };
        break;
    case 'sudden_obstacle':
        fault = { kind: k, distance_m: n('fault-distance'), speed_kmh: n('fault-speed'), lane: str('fault-lane') };
        break;
    case 'weather':
        fault = { kind: k, rain: n('fault-rain'), visibility_m: n('fault-vis'), mu: n('fault-mu') };
        break;
    default: throw Error('Unknown fault');
} const t = str('fault-time'); return { fault, t_ms: t === '' ? null : Math.round(Number(t) * 1000) }; }

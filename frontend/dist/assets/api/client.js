const ROOT = '/api/v1';
const runPath = (id) => `${ROOT}/runs/${encodeURIComponent(id)}`;
export class ApiError extends Error {
    status;
    detail;
    constructor(status, detail) {
        super(typeof detail === 'string' ? detail : `HTTP ${status}`);
        this.status = status;
        this.detail = detail;
        this.name = 'ApiError';
    }
}
async function request(path, method = 'GET', body, signal) {
    const response = await fetch(path, {
        method, credentials: 'same-origin', signal,
        headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
        body: body === undefined ? undefined : JSON.stringify(body),
    });
    if (!response.ok) {
        if (response.status === 401 && path !== `${ROOT}/auth/login` && typeof window !== 'undefined')
            window.dispatchEvent(new Event('mac:session-expired'));
        const value = await response.json().catch(() => null);
        const detail = typeof value === 'object' && value !== null && 'detail' in value ? value.detail : response.statusText;
        throw new ApiError(response.status, detail);
    }
    if (response.status === 204)
        return undefined;
    return await response.json();
}
export const api = {
    session: () => request(`${ROOT}/auth/session`),
    loginDemo: () => request(`${ROOT}/auth/demo`, 'POST'),
    register: (input) => request(`${ROOT}/auth/register`, 'POST', input),
    signIn: (input) => request(`${ROOT}/auth/login`, 'POST', input),
    logout: () => request(`${ROOT}/auth/logout`, 'POST'),
    profile: () => request(`${ROOT}/profile`),
    updateProfile: (name) => request(`${ROOT}/profile`, 'PATCH', { name }),
    configurations: () => request(`${ROOT}/configurations`),
    saveConfiguration: (input) => request(`${ROOT}/configurations`, 'POST', input),
    removeConfiguration: (id) => request(`${ROOT}/configurations/${encodeURIComponent(id)}`, 'DELETE'),
    catalog: () => request(`${ROOT}/catalog`),
    runs: () => request(`${ROOT}/runs`),
    create: (input) => request(`${ROOT}/runs`, 'POST', input),
    status: (id, signal) => request(runPath(id), 'GET', undefined, signal),
    remove: (id) => request(runPath(id), 'DELETE'),
    control: (id, action) => request(`${runPath(id)}/control`, 'POST', { action }),
    inject: (id, input) => request(`${runPath(id)}/faults`, 'POST', input),
    frames: (id, controller = 'arbitrated', offset = 0, limit = 100, signal) => request(`${runPath(id)}/frames?${new URLSearchParams({ controller, offset: String(offset), limit: String(limit) })}`, 'GET', undefined, signal),
    events: (id) => request(`${runPath(id)}/events`),
    results: (id) => request(`${runPath(id)}/results`),
    traceUrl: (id, controller = 'arbitrated') => `${runPath(id)}/trace?controller=${controller}`,
    csvUrl: (id, controller = 'arbitrated') => `${runPath(id)}/trace.csv?controller=${controller}`,
    reportUrl: (id) => `${runPath(id)}/report.pdf`,
};
/** Browser EventSource reconnects with Last-Event-ID automatically. Explicitly
 * close on terminal end or component unmount. A reset starts a new generation. */
export function subscribe(id, callbacks, cursor = { generation: 0, offset: 0, eventOffset: 0 }) {
    const query = new URLSearchParams({ generation: String(cursor.generation), offset: String(cursor.offset), event_offset: String(cursor.eventOffset) });
    const source = new EventSource(`${runPath(id)}/stream?${query}`, { withCredentials: true });
    source.addEventListener('packet', (event) => {
        try {
            callbacks.packet(JSON.parse(event.data));
        }
        catch (error) {
            callbacks.error(error instanceof Error ? error : new Error(String(error)));
        }
    });
    source.addEventListener('end', (event) => {
        source.close();
        try {
            const value = JSON.parse(event.data);
            callbacks.end(value.state, value.generation);
        }
        catch (error) {
            callbacks.error(error instanceof Error ? error : new Error(String(error)));
        }
    });
    source.onerror = callbacks.error;
    return () => source.close();
}

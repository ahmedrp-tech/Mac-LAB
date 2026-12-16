import { api, subscribe } from '../api/client.js';
import { createTelemetryStore } from '../features/simulation/telemetry-store.js';
/** One run controller per mounted lab. UI can remain declarative and dumb. */
export function createRunController(onError) {
    const telemetry = createTelemetryStore();
    let id;
    let unsubscribe;
    let connection = 0;
    let disposed = false;
    function disconnect() { connection++; unsubscribe?.(); unsubscribe = undefined; }
    function connect(runId) {
        disconnect();
        if (disposed)
            return;
        const token = connection;
        const active = () => !disposed && token === connection;
        unsubscribe = subscribe(runId, {
            packet: (packet) => { if (active())
                telemetry.accept(packet); },
            end: () => { if (active())
                disconnect(); },
            error: (error) => {
                if (!active())
                    return;
                // EventSource may already have advanced Last-Event-ID when a packet
                // could not be applied. Do not let it skip unapplied history.
                if (error instanceof Error)
                    disconnect();
                onError(error);
            },
        }, telemetry.getSnapshot().cursor);
    }
    function currentId() { if (!id)
        throw new Error('No run selected'); return id; }
    async function attach(status) {
        if (disposed)
            return status;
        disconnect();
        id = status.id;
        telemetry.clear();
        connect(status.id);
        return status;
    }
    return {
        telemetry,
        create: async (input) => attach(await api.create(input)),
        attach: async (runId) => attach(await api.status(runId)),
        async control(action) {
            const status = await api.control(currentId(), action);
            if (action === 'reset') {
                telemetry.clear();
                connect(status.id);
            }
            if (action === 'start' && !unsubscribe)
                connect(status.id);
            return status;
        },
        inject: (input) => api.inject(currentId(), input),
        results: () => api.results(currentId()),
        reconnect: () => connect(currentId()),
        async remove() { const runId = currentId(); disconnect(); try {
            await api.remove(runId);
        }
        catch (error) {
            connect(runId);
            throw error;
        } id = undefined; telemetry.clear(); },
        dispose() { disposed = true; disconnect(); },
    };
}

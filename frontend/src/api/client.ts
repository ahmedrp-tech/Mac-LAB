/** Single same-origin API boundary. No physics or mock responses in the browser. */
import type {
  AuthState, Catalog, CreateRun, Control, Inject, FaultReceipt, RunStatus,
  FramePage, EventPage, RunResult, StreamPacket, Credentials, Register, Profile, SaveConfiguration, SavedConfiguration,
} from './types.generated';

export type Controller = 'arbitrated' | 'baseline';
const ROOT = '/api/v1';
const runPath = (id: string) => `${ROOT}/runs/${encodeURIComponent(id)}`;

export class ApiError extends Error {
  constructor(public readonly status: number, public readonly detail: unknown) {
    super(typeof detail === 'string' ? detail : `HTTP ${status}`);
    this.name = 'ApiError';
  }
}

async function request<T>(path: string, method = 'GET', body?: unknown, signal?: AbortSignal): Promise<T> {
  const response = await fetch(path, {
    method, credentials: 'same-origin', signal,
    headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) {
    if (response.status === 401 && path !== `${ROOT}/auth/login` && typeof window !== 'undefined') window.dispatchEvent(new Event('mac:session-expired'));
    const value: unknown = await response.json().catch(() => null);
    const detail = typeof value === 'object' && value !== null && 'detail' in value ? value.detail : response.statusText;
    throw new ApiError(response.status, detail);
  }
  if (response.status === 204) return undefined as T;
  return await response.json() as T;
}

export const api = {
  session: () => request<AuthState>(`${ROOT}/auth/session`),
  loginDemo: () => request<AuthState>(`${ROOT}/auth/demo`, 'POST'),
  register: (input: Register) => request<AuthState>(`${ROOT}/auth/register`, 'POST', input),
  signIn: (input: Credentials) => request<AuthState>(`${ROOT}/auth/login`, 'POST', input),
  logout: () => request<void>(`${ROOT}/auth/logout`, 'POST'),
  profile: () => request<Profile>(`${ROOT}/profile`),
  updateProfile: (name: string) => request<Profile>(`${ROOT}/profile`, 'PATCH', {name}),
  configurations: () => request<SavedConfiguration[]>(`${ROOT}/configurations`),
  saveConfiguration: (input: SaveConfiguration) => request<SavedConfiguration>(`${ROOT}/configurations`, 'POST', input),
  removeConfiguration: (id: string) => request<void>(`${ROOT}/configurations/${encodeURIComponent(id)}`, 'DELETE'),
  catalog: () => request<Catalog>(`${ROOT}/catalog`),
  runs: () => request<RunStatus[]>(`${ROOT}/runs`),
  create: (input: CreateRun) => request<RunStatus>(`${ROOT}/runs`, 'POST', input),
  status: (id: string, signal?: AbortSignal) => request<RunStatus>(runPath(id), 'GET', undefined, signal),
  remove: (id: string) => request<void>(runPath(id), 'DELETE'),
  control: (id: string, action: Control['action']) => request<RunStatus>(`${runPath(id)}/control`, 'POST', { action }),
  inject: (id: string, input: Inject) => request<FaultReceipt>(`${runPath(id)}/faults`, 'POST', input),
  frames: (id: string, controller: Controller = 'arbitrated', offset = 0, limit = 100, signal?: AbortSignal) =>
    request<FramePage>(`${runPath(id)}/frames?${new URLSearchParams({controller, offset: String(offset), limit: String(limit)})}`, 'GET', undefined, signal),
  events: (id: string) => request<EventPage>(`${runPath(id)}/events`),
  results: (id: string) => request<RunResult>(`${runPath(id)}/results`),
  traceUrl: (id: string, controller: Controller = 'arbitrated') => `${runPath(id)}/trace?controller=${controller}`,
  csvUrl: (id: string, controller: Controller = 'arbitrated') => `${runPath(id)}/trace.csv?controller=${controller}`,
  reportUrl: (id: string) => `${runPath(id)}/report.pdf`,
};

export type Cursor = { generation: number; offset: number; eventOffset: number };
export interface StreamCallbacks {
  packet: (packet: StreamPacket) => void;
  end: (state: string, generation: number) => void;
  error: (event: Event | Error) => void;
}

/** Browser EventSource reconnects with Last-Event-ID automatically. Explicitly
 * close on terminal end or component unmount. A reset starts a new generation. */
export function subscribe(id: string, callbacks: StreamCallbacks, cursor: Cursor = { generation: 0, offset: 0, eventOffset: 0 }): () => void {
  const query = new URLSearchParams({ generation: String(cursor.generation), offset: String(cursor.offset), event_offset: String(cursor.eventOffset) });
  const source = new EventSource(`${runPath(id)}/stream?${query}`, { withCredentials: true });
  source.addEventListener('packet', (event: MessageEvent<string>) => {
    try { callbacks.packet(JSON.parse(event.data) as StreamPacket); }
    catch (error) { callbacks.error(error instanceof Error ? error : new Error(String(error))); }
  });
  source.addEventListener('end', (event: MessageEvent<string>) => {
    source.close();
    try {
      const value = JSON.parse(event.data) as {state: string; generation: number};
      callbacks.end(value.state, value.generation);
    } catch (error) { callbacks.error(error instanceof Error ? error : new Error(String(error))); }
  });
  source.onerror = callbacks.error;
  return () => source.close();
}

/** Framework-neutral incremental state; Phase 3 React binds via useSyncExternalStore.
 * Server frames remain canonical; the browser does not run a parallel simulation. */
import type { Frame, EventRecord, StreamPacket, RunStatus } from '../../api/types.generated';
import type { Cursor } from '../../api/client';

export interface TelemetryState {
  cursor: Cursor;
  state: RunStatus['state'];
  elapsedMs: number;
  durationMs: number;
  frames: readonly Frame[];
  baselineFrames: readonly Frame[];
  events: readonly EventRecord[];
  error: string | null;
}
export function initialTelemetry(): TelemetryState {
  return { cursor: {generation: 0, offset: 0, eventOffset: 0}, state:'ready', elapsedMs:0, durationMs:0,
    frames: [], baselineFrames: [], events: [], error: null };
}

export function applyPacket(previous: TelemetryState, packet: StreamPacket): TelemetryState {
  if (packet.generation < previous.cursor.generation) return previous;
  const state = packet.generation === previous.cursor.generation ? previous : initialTelemetry();
  // Reject gaps instead of silently fabricating or dropping telemetry. Reconnect
  // with the last known cursor, or use paginated history to recover the gap.
  if (packet.offset > state.cursor.offset || packet.event_offset > state.cursor.eventOffset) throw new Error('Telemetry gap; reconnect from last cursor');
  if (packet.next_offset < state.cursor.offset || packet.next_event_offset < state.cursor.eventOffset) return state;
  const frameSkip = Math.max(0, state.cursor.offset - packet.offset);
  const eventSkip = Math.max(0, state.cursor.eventOffset - packet.event_offset);
  return {
    cursor: { generation: packet.generation, offset: packet.next_offset, eventOffset: packet.next_event_offset },
    state: packet.state, elapsedMs: packet.elapsed_ms, durationMs: packet.duration_ms,
    frames: [...state.frames, ...packet.frames.slice(frameSkip)],
    baselineFrames: [...state.baselineFrames, ...packet.baseline_frames.slice(frameSkip)],
    events: [...state.events, ...packet.events.slice(eventSkip)], error: packet.error,
  };
}

export function createTelemetryStore() {
  let state = initialTelemetry();
  const listeners = new Set<() => void>();
  return {
    getSnapshot: () => state,
    subscribe(listener: () => void) { listeners.add(listener); return () => { listeners.delete(listener); }; },
    accept(packet: StreamPacket) { state = applyPacket(state, packet); listeners.forEach(listener => listener()); },
    clear() { state = initialTelemetry(); listeners.forEach(listener => listener()); },
  };
}

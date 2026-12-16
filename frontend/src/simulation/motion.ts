import type { Frame } from '../api/types.generated';
import { sceneModel } from './scene-model';

export type Quality = 'low' | 'balanced' | 'high';
export type CameraView = 'chase' | 'top' | 'cockpit' | 'orbit';
export const TRACK_ASSETS = '/assets/media/track/';
export const CAR_HALF_LENGTH = 2.3;
export const WHEEL_RADIUS = .345;

const clamp = (n: number, min: number, max: number) => Math.max(min, Math.min(max, n));
const mix = (a: number, b: number, t: number) => a + (b - a) * t;
type Model = ReturnType<typeof sceneModel>;

/** A one-packet visual blend. Every authoritative frame and fault stays intact. */
export function createMotion() {
  let current: Model | undefined;
  let from: Model | undefined;
  let source: Frame | undefined;
  let previousObjects = new Map<string, Model['objects'][number]>();
  let receivedAt = 0;
  let blendMs = 0;

  function push(frame: Frame | undefined, now: number) {
    if (source === frame) return false;
    from = frame && source && frame.controller === source.controller && frame.t_ms > source.t_ms ? current : undefined;
    previousObjects = new Map(from?.objects.map(object => [object.id, object]));
    blendMs = from ? clamp(now - receivedAt, 25, 105) : 0;
    receivedAt = now;
    source = frame;
    current = frame ? sceneModel(frame) : undefined;
    return true;
  }

  function sample(now: number) {
    if (!current || !source) return undefined;
    const end = current;
    const amount = blendMs ? clamp((now - receivedAt) / blendMs, 0, 1) : 1;
    const first = from;
    if (!first || amount === 1) return { ...end, frame: source, settling: false };
    return {
      ...end, frame: source, settling: true, tMs: mix(first.tMs, end.tMs, amount),
      ego: { ...end.ego, x: mix(first.ego.x, end.ego.x, amount), traveledM: mix(first.ego.traveledM, end.ego.traveledM, amount) },
      objects: end.objects.map(object => {
        const previous = previousObjects.get(object.id);
        return previous ? { ...object, x: mix(previous.x, object.x, amount), z: mix(previous.z, object.z, amount) } : object;
      }),
    };
  }
  return { push, sample };
}

/** Display the simulator's range policy with illustrative angular envelopes. */
export function sensorRanges(health: Record<string, number>, visibility: number) {
  // SENSOR_RANGE_M in mac_sim/config.py. The API supplies current visibility and health.
  const horizon = 150;
  const perceptionRange = (health.radar ?? 0) < .5 ? Math.min(horizon, visibility) : horizon;
  return {
    camera: (health.camera ?? 0) > 0 ? Math.min(visibility, perceptionRange) : 0,
    lidar: (health.lidar ?? 0) > 0 ? perceptionRange : 0,
    radar: (health.radar ?? 0) > 0 ? perceptionRange : 0,
  };
}

export function actorSceneZ(gap: number, halfLength: number) {
  return -gap - CAR_HALF_LENGTH - halfLength;
}

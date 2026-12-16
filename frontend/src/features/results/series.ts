import type { Frame } from '../../api/types.generated';

/** Display-only mapping. Null measurements stay null; no client-side metrics. */
export function chartSeries(frames: readonly Frame[], marginTargetM: number) {
  return frames.map(frame => ({
    timeSeconds: frame.t_ms / 1000,
    speedKmh: frame.speed_kmh, speedCommandKmh: frame.speed_cmd_kmh,
    distanceM: frame.distance_m, marginM: frame.margin_m, marginTargetM,
    ttcSeconds: frame.ttc_s, powerKw: frame.power_kw,
    powerCommandKw: frame.power_cmd_kw, powerCapKw: frame.power_cap_kw,
    batteryTempC: frame.battery_temp_c,
  }));
}

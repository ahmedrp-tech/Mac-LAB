import type { Frame } from '../api/types.generated';

/** Visual coordinate adapter only. Origin follows the ego's longitudinal position.
 * Obstacle distances are bumper-gap coordinates, not CAD vehicle-center positions.
 * Three.js camera/mesh offsets belong to Phase 3 rendering, not the physics. */
export function sceneModel(frame: Frame) {
  return {
    tMs: frame.t_ms,
    ego: { x: frame.lateral_m, z: 0, traveledM: frame.position_m,
      speedMs: frame.speed_kmh / 3.6, targetX: frame.target_lateral_m,
      brake: frame.signals.brake, turn: frame.signals.turn, hazard: frame.signals.hazard },
    objects: frame.obstacles.map(o => ({ id: o.id, kind: o.kind, x: o.lateral_m,
      z: (o.center_position_m ?? o.position_m) - frame.position_m, centered: o.center_position_m != null, speedMs: o.speed_ms })),
    sensors: frame.health, rainIntensity: frame.rain_intensity, visibilityM: frame.visibility_m,
    collision: frame.collision,
  };
}

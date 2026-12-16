import { AdditiveBlending, BufferGeometry, Float32BufferAttribute, Group, LineBasicMaterial, LineSegments, Mesh, MeshBasicMaterial, Vector3, DoubleSide, } from 'three';
import { sensorRanges } from './motion.js';
const sensors = [
    { id: 'camera', angle: .47, color: 0x7de4ff, alpha: .072 },
    { id: 'lidar', angle: .87, color: 0x41e4bf, alpha: .043 },
    { id: 'radar', angle: .24, color: 0xeda965, alpha: .054 },
];
function sector(angle, color) {
    const triangles = [], lines = [];
    const count = 48;
    function point(a, radius) { return [Math.sin(a) * radius, 0, -Math.cos(a) * radius]; }
    for (let i = 0; i < count; i++) {
        const a = -angle + 2 * angle * i / count;
        const b = -angle + 2 * angle * (i + 1) / count;
        triangles.push(0, 0, 0, ...point(a, 1), ...point(b, 1));
        for (const radius of [.12, .23, .37, .54, .75, 1]) {
            if (i % 2 === 0 || radius === 1)
                lines.push(...point(a, radius), ...point(b, radius));
        }
    }
    for (const turn of [-angle, -angle / 2, 0, angle / 2, angle])
        lines.push(0, 0, 0, ...point(turn, 1));
    const surface = new Mesh(new BufferGeometry().setAttribute('position', new Float32BufferAttribute(triangles, 3)), new MeshBasicMaterial({ color, side: DoubleSide, transparent: true, depthWrite: false, blending: AdditiveBlending, opacity: .12, toneMapped: false }));
    const wire = new LineSegments(new BufferGeometry().setAttribute('position', new Float32BufferAttribute(lines, 3)), new LineBasicMaterial({ color, transparent: true, opacity: .6, depthWrite: false, toneMapped: false }));
    surface.renderOrder = 5;
    wire.position.y = .005;
    wire.renderOrder = 6;
    const group = new Group();
    group.add(surface, wire);
    return { group, surface, wire };
}
export function createSensors() {
    const root = new Group();
    const sectors = sensors.map(spec => ({ ...spec, ...sector(spec.angle, spec.color) }));
    for (const item of sectors)
        root.add(item.group);
    let enabled = true;
    return {
        root,
        show(visible) { enabled = visible; root.visible = visible; },
        update(x, health, visibility) {
            if (!enabled)
                return;
            root.position.set(x, .042, -2.23);
            const ranges = sensorRanges(health, visibility);
            sectors.forEach(({ id, group, surface, wire, alpha }, index) => {
                const range = ranges[id];
                group.visible = range > 0;
                group.scale.set(range, 1, range);
                group.position.y = index * .008;
                const strength = health[id] ?? 0;
                surface.material.opacity = alpha * strength;
                wire.material.opacity = .58 * strength;
            });
        },
        dispose() {
            for (const { surface, wire } of sectors) {
                surface.material.dispose();
                surface.geometry.dispose();
                wire.material.dispose();
                wire.geometry.dispose();
            }
        },
    };
}
export function createActorLabels(host) {
    const hud = document.createElement('div');
    hud.className = 'actor-hud';
    hud.setAttribute('aria-label', 'Actor locations and ground-truth gaps');
    host.append(hud);
    const projection = new Vector3();
    const placed = Array.from({ length: 3 }, () => new Vector3());
    const labels = Array.from({ length: 3 }, () => {
        const element = document.createElement('div');
        element.className = 'actor-label';
        element.hidden = true;
        hud.append(element);
        return element;
    });
    const name = { pedestrian: 'Pedestrian', cyclist: 'Cyclist', unknown: 'Unknown object', stalled_vehicle: 'Stalled vehicle' };
    return {
        paint(markers, camera, visible) {
            const selected = visible ? markers.filter(m => m.gap >= 0 && m.gap <= 150)
                .sort((a, b) => Number(b.closest) - Number(a.closest) || a.gap - b.gap).slice(0, labels.length) : [];
            let visibleCount = 0;
            labels.forEach((element, i) => {
                const marker = selected[i];
                if (!marker) {
                    element.hidden = true;
                    return;
                }
                projection.set(marker.x, marker.y, marker.z).project(camera);
                const outside = projection.z > 1 || projection.z < -1 || Math.abs(projection.x) > .88 || Math.abs(projection.y) > .72;
                const overlap = placed.some((p, j) => j < visibleCount && Math.abs(p.x - projection.x) < .25
                    && Math.abs(p.y - projection.y) < .14);
                element.hidden = outside || overlap;
                if (element.hidden)
                    return;
                placed[visibleCount++].copy(projection);
                const text = `${name[marker.kind] ?? 'Vehicle'} · ${marker.gap.toFixed(1)} m`;
                if (element.textContent !== text)
                    element.textContent = text;
                element.classList.toggle('closest', marker.closest);
                element.style.left = `${((1 + projection.x) * 50).toFixed(2)}%`;
                element.style.top = `${((1 - projection.y) * 50).toFixed(2)}%`;
            });
        },
        dispose() { hud.remove(); },
    };
}

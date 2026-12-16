import { sceneModel } from './scene-model.js';
const mix = (c, s) => c.map(x => x * s);
export function makeGeometry(frame, view, laneWidth, showSensors) {
    const m = sceneModel(frame), x = m.ego.x, travel = m.ego.traveledM;
    const tri = [], line = [];
    const vertex = (out, p, c) => out.push(...p, ...c);
    const triangle = (a, b, c, col) => [a, b, c].forEach(p => vertex(tri, p, col));
    const quad = (a, b, c, d, col) => { triangle(a, b, c, col); triangle(a, c, d, col); };
    const segment = (a, b, c) => { vertex(line, a, c); vertex(line, b, c); };
    function box(x, y, z, w, h, d, c) {
        let a = x - w / 2, b = x + w / 2, l = z - d / 2, r = z + d / 2, t = y + h;
        quad([a, y, l], [b, y, l], [b, t, l], [a, t, l], mix(c, .72));
        quad([a, y, r], [a, t, r], [b, t, r], [b, y, r], mix(c, .85));
        quad([a, y, l], [a, t, l], [a, t, r], [a, y, r], mix(c, .78));
        quad([b, y, l], [b, y, r], [b, t, r], [b, t, l], mix(c, .93));
        quad([a, t, l], [b, t, l], [b, t, r], [a, t, r], c);
    }
    function wheel(wx, wz, phase) { const r = .34, y = .35, half = .115, N = 14; for (let i = 0; i < N; i++) {
        const a = i * 2 * Math.PI / N, b = (i + 1) * 2 * Math.PI / N;
        const p = (dx, t, rad) => [wx + dx, y + Math.sin(t) * rad, wz + Math.cos(t) * rad];
        quad(p(-half, a, r), p(half, a, r), p(half, b, r), p(-half, b, r), [.045, .06, .075]);
        for (const side of [-half, half]) {
            triangle([wx + side, y, wz], p(side, a, r), p(side, b, r), [.10, .13, .17]);
            triangle([wx + side * 1.02, y, wz], p(side * 1.02, a, .22), p(side * 1.02, b, .22), [.35, .43, .50]);
        }
    } for (let k = 0; k < 5; k++) {
        const a = phase + k * 2 * Math.PI / 5;
        for (const side of [-half * 1.04, half * 1.04])
            segment([wx + side, y, wz], [wx + side, y + Math.sin(a) * .2, wz + Math.cos(a) * .2], [.03, .06, .09]);
    } }
    function car(cx, z, c, ego = false) { box(cx, .28, z, 1.82, .50, 4.2, c); box(cx, .78, z + .16, 1.48, .52, 2.05, [.10, .23, .32]); box(cx, 1.30, z + .18, 1.45, .08, 1.67, c); box(cx, .75, z - 1.5, 1.72, .11, .95, mix(c, .95)); for (const s of [-1, 1]) {
        wheel(cx + s * .93, z - 1.28, ego ? travel / .34 : 0);
        wheel(cx + s * .93, z + 1.28, ego ? travel / .34 : 0);
        box(cx + s * .61, .54, z + 2.12, .49, .16, .08, ego && m.ego.brake ? [1, .12, .1] : [.36, .045, .06]);
        box(cx + s * .62, .54, z - 2.12, .42, .13, .08, [.77, .91, 1]);
        if (ego && (m.ego.hazard || m.ego.turn === (s < 0 ? 'left' : 'right')) && Math.floor(m.tMs / 350) % 2 === 0)
            box(cx + s * .81, .68, z + 2.13, .18, .12, .09, [1, .56, .05]);
    } }
    const width = laneWidth * 3;
    quad([-100, -.04, -260], [100, -.04, -260], [100, -.04, 90], [-100, -.04, 90], [.055, .095, .11]);
    quad([-width / 2, 0, -250], [width / 2, 0, -250], [width / 2, 0, 80], [-width / 2, 0, 80], [.16, .20, .24]);
    for (const edge of [-width / 2, width / 2])
        quad([edge - .06, .012, -250], [edge + .06, .012, -250], [edge + .06, .012, 80], [edge - .06, .012, 80], [.65, .74, .77]);
    const offset = travel % 12;
    for (let z = -250 + offset; z < 80; z += 12)
        for (const lx of [-laneWidth / 2, laneWidth / 2])
            quad([lx - .045, .014, z], [lx + .045, .014, z], [lx + .045, .014, z + 5], [lx - .045, .014, z + 5], [.55, .63, .68]);
    for (let z = -240 + travel % 24; z < 70; z += 24)
        for (const side of [-1, 1]) {
            box(side * (width / 2 + 2), 0, z, .09, 1.0, .09, [.39, .50, .54]);
            box(side * (width / 2 + 2), .86, z, .18, .12, .16, [.82, .89, .89]);
        }
    if (view !== 'cockpit')
        car(x, 0, [.12, .72, .83], true);
    // Keep the same bumper reference through the pass, including negative gaps.
    for (const o of m.objects) {
        if (o.z > 245 || o.z < -75)
            continue;
        const half = o.kind === 'pedestrian' ? .2 : o.kind === 'cyclist' ? .55 : o.kind === 'unknown' ? 1.15 : 2.1;
        const z = o.centered ? -o.z : -o.z - 2.1 - half;
        if (o.kind === 'pedestrian') {
            box(o.x, 0, z, .43, 1.25, .4, [.88, .68, .30]);
            box(o.x, 1.25, z, .35, .35, .35, [.78, .57, .42]);
        }
        else if (o.kind === 'cyclist') {
            box(o.x, 0, z, .35, 1.1, 1.1, [.87, .55, .18]);
        }
        else if (o.kind === 'unknown') {
            box(o.x, .05, z, 1.8, 1.5, 2.3, [.86, .55, .19]);
        }
        else
            car(o.x, z, [.65, .32, .27]);
    }
    if (showSensors) {
        const sensors = [['camera', 18, .38, [.45, .86, 1]], ['lidar', 13, .77, [.38, .88, .61]], ['radar', 32, .21, [.95, .66, .25]]];
        for (const [key, len, angle, col] of sensors) {
            const health = m.sensors[key] ?? 0;
            if (health <= 0)
                continue;
            const radius = Math.min(len, Math.max(1, m.visibilityM));
            const tint = mix(col, .35 + .65 * health);
            const origin = [x, 1.45, -1.8];
            for (let i = 0; i <= 14; i++) {
                const a = -angle + 2 * angle * i / 14;
                const p = [x + Math.sin(a) * radius, .08, -1.8 - Math.cos(a) * radius];
                if (i === 0 || i === 14 || i % 4 === 0)
                    segment(origin, p, tint);
                if (i > 0) {
                    const b = a - 2 * angle / 14;
                    segment([x + Math.sin(b) * radius, .08, -1.8 - Math.cos(b) * radius], p, tint);
                }
            }
        }
    }
    // Cosmetic rain derives solely from authoritative rain intensity and simulated time.
    for (let i = 0; i < Math.floor(m.rainIntensity * 95); i++) {
        const rx = x + ((i * 73.17) % 28) - 14, rz = -((i * 37.11) % 85) + 10, ry = (((i * 13.9) - m.tMs * .006) % 8 + 8) % 8;
        segment([rx, ry, rz], [rx + .12, ry + .55, rz + .12], [.30, .46, .56]);
    }
    const eye = view === 'top' ? [x, 52, -14] : view === 'cockpit' ? [x, 1.56, -.65] : [x + 4.4, 5.0, 9.5];
    const target = view === 'top' ? [x, 0, -14.01] : view === 'cockpit' ? [x, 1.2, -45] : [x, .35, -15];
    return { tri, line, eye, target, up: view === 'top' ? [0, 0, -1] : [0, 1, 0], fog: Math.max(20, Math.min(250, m.visibilityM)) };
}

import { makeGeometry } from './geometry.js';
const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const norm = (a) => { const d = Math.hypot(...a) || 1; return a.map(x => x / d); };
function matrix(g, aspect) { const z = norm(sub(g.eye, g.target)), x = norm(cross(g.up, z)), y = cross(z, x); const v = [x[0], y[0], z[0], 0, x[1], y[1], z[1], 0, x[2], y[2], z[2], 0, -dot(x, g.eye), -dot(y, g.eye), -dot(z, g.eye), 1]; const f = 1 / Math.tan(Math.PI / 5.8), n = .1, far = 320; const p = [f / aspect, 0, 0, 0, 0, f, 0, 0, 0, 0, (far + n) / (n - far), -1, 0, 0, 2 * far * n / (n - far), 0]; const out = new Float32Array(16); for (let c = 0; c < 4; c++)
    for (let r = 0; r < 4; r++)
        for (let k = 0; k < 4; k++)
            out[c * 4 + r] += p[k * 4 + r] * v[c * 4 + k]; return out; }
function size(canvas) { const dpr = Math.min(devicePixelRatio || 1, 1.5); const w = Math.max(1, Math.round(canvas.clientWidth * dpr)), h = Math.max(1, Math.round(canvas.clientHeight * dpr)); if (canvas.width !== w || canvas.height !== h) {
    canvas.width = w;
    canvas.height = h;
} }
function webgl(canvas) {
    const gl = canvas.getContext('webgl', { antialias: true, alpha: false });
    if (!gl)
        throw Error('WebGL unavailable');
    const shader = (type, src) => { const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s); if (!gl.getShaderParameter(s, gl.COMPILE_STATUS))
        throw Error(gl.getShaderInfoLog(s) || 'Shader failed'); return s; };
    const vs = shader(gl.VERTEX_SHADER, 'attribute vec3 pos;attribute vec3 color;uniform mat4 matrix;uniform vec3 eye;uniform float fog;varying vec3 c;void main(){gl_Position=matrix*vec4(pos,1.);float t=clamp((distance(pos,eye)-fog*.25)/(fog*.85+1.),0.,.93);c=mix(color,vec3(.075,.12,.17),t);}');
    const fs = shader(gl.FRAGMENT_SHADER, 'precision mediump float;varying vec3 c;void main(){gl_FragColor=vec4(c,1.);}');
    const program = gl.createProgram();
    gl.attachShader(program, vs);
    gl.attachShader(program, fs);
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS))
        throw Error('WebGL link failed');
    gl.useProgram(program);
    const buffer = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    const pos = gl.getAttribLocation(program, 'pos'), color = gl.getAttribLocation(program, 'color');
    gl.enableVertexAttribArray(pos);
    gl.enableVertexAttribArray(color);
    gl.vertexAttribPointer(pos, 3, gl.FLOAT, false, 24, 0);
    gl.vertexAttribPointer(color, 3, gl.FLOAT, false, 24, 12);
    gl.enable(gl.DEPTH_TEST);
    gl.clearColor(.075, .12, .17, 1);
    return { label: 'WebGL · 3D', draw(g) { size(canvas); gl.viewport(0, 0, canvas.width, canvas.height); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT); gl.uniformMatrix4fv(gl.getUniformLocation(program, 'matrix'), false, matrix(g, canvas.width / canvas.height)); gl.uniform3fv(gl.getUniformLocation(program, 'eye'), g.eye); gl.uniform1f(gl.getUniformLocation(program, 'fog'), g.fog); for (const [data, mode] of [[g.tri, gl.TRIANGLES], [g.line, gl.LINES]]) {
            gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(data), gl.DYNAMIC_DRAW);
            gl.drawArrays(mode, 0, data.length / 6);
        } }, dispose() { gl.deleteBuffer(buffer); gl.deleteProgram(program); gl.deleteShader(vs); gl.deleteShader(fs); } };
}
function map2d(canvas) { const ctx = canvas.getContext('2d'); if (!ctx)
    throw Error('No canvas context'); return { label: 'Canvas · 2D fallback', draw(g) { size(canvas); const w = canvas.width, h = canvas.height; ctx.fillStyle = '#112332'; ctx.fillRect(0, 0, w, h); const scale = Math.min(w / 24, h / 65), cx = w / 2, cy = h * .76; const rgb = (r, g, b) => `rgb(${Math.round(r * 255)},${Math.round(g * 255)},${Math.round(b * 255)})`; for (let i = 0; i < g.tri.length; i += 18) {
        ctx.fillStyle = rgb(g.tri[i + 3], g.tri[i + 4], g.tri[i + 5]);
        ctx.beginPath();
        for (let j = 0; j < 3; j++) {
            const p = i + j * 6;
            const x = cx + g.tri[p] * scale, y = cy + g.tri[p + 2] * scale;
            j ? ctx.lineTo(x, y) : ctx.moveTo(x, y);
        }
        ctx.closePath();
        ctx.fill();
    } for (let i = 0; i < g.line.length; i += 12) {
        ctx.strokeStyle = rgb(g.line[i + 3], g.line[i + 4], g.line[i + 5]);
        ctx.beginPath();
        ctx.moveTo(cx + g.line[i] * scale, cy + g.line[i + 2] * scale);
        ctx.lineTo(cx + g.line[i + 6] * scale, cy + g.line[i + 8] * scale);
        ctx.stroke();
    } }, dispose() { } }; }
export function mountScene(host, laneWidth) {
    let canvas = document.createElement('canvas');
    canvas.setAttribute('aria-label', 'Vehicle simulation scene');
    canvas.hidden = true;
    host.append(canvas);
    let fallback;
    let primary;
    let last;
    let view = 'chase';
    let quality = 'balanced';
    let sensors = true;
    let disposed = false;
    let label = 'Loading 3D environment';
    const panel = host.closest('.scene-panel');
    const labelEl = panel?.querySelector('[data-renderer]');
    function setLabel(value, mode) {
        label = value;
        if (labelEl)
            labelEl.textContent = value;
        if (panel)
            panel.dataset.renderMode = mode;
    }
    function replaceCanvas() {
        const next = document.createElement('canvas');
        next.setAttribute('aria-label', 'Vehicle simulation scene');
        canvas.replaceWith(next);
        canvas = next;
    }
    function drawFallback() {
        if (!fallback)
            return;
        canvas.hidden = !last;
        if (last) {
            const camera = fallback.label.includes('2D') ? 'top' : view === 'orbit' ? 'chase' : view;
            fallback.draw(makeGeometry(last, camera, laneWidth, sensors));
        }
    }
    function startFallback() {
        if (disposed)
            return;
        primary?.dispose();
        primary = undefined;
        fallback?.dispose();
        replaceCanvas();
        try {
            fallback = webgl(canvas);
        }
        catch {
            replaceCanvas();
            try {
                fallback = map2d(canvas);
            }
            catch {
                setLabel('Renderer unavailable', 'unavailable');
                return;
            }
        }
        setLabel(fallback.label, 'fallback');
        drawFallback();
    }
    async function init() {
        setLabel(label, 'loading');
        try {
            const base = '/assets/';
            const config = await import(base + 'renderer-config.js');
            if (!config.threeAvailable) {
                startFallback();
                return;
            }
            const { createCinematic } = await import('./cinematic.js');
            const renderer = await createCinematic(canvas, host, laneWidth, startFallback);
            if (disposed || fallback) {
                renderer.dispose();
                return;
            }
            primary = renderer;
            setLabel(renderer.label, 'cinematic');
            renderer.view(view);
            renderer.quality(quality);
            renderer.sensors(sensors);
            renderer.update(last);
        }
        catch (error) {
            if (!disposed)
                console.warn('Three.js environment unavailable; using built-in fallback.', error);
            startFallback();
        }
    }
    void init();
    const observer = new ResizeObserver(drawFallback);
    observer.observe(host);
    return {
        update(frame) {
            last = frame;
            primary?.update(frame);
            drawFallback();
        },
        view(next) {
            view = next;
            primary?.view(next);
            drawFallback();
        },
        sensors(next) {
            sensors = next;
            primary?.sensors(next);
            drawFallback();
        },
        quality(next) {
            quality = next;
            primary?.quality(next);
        },
        dispose() {
            disposed = true;
            observer.disconnect();
            primary?.dispose();
            fallback?.dispose();
        },
        get label() { return label; },
    };
}

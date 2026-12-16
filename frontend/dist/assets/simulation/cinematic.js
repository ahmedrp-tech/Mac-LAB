import { ACESFilmicToneMapping, BufferGeometry, Color, DirectionalLight, EquirectangularReflectionMapping, Float32BufferAttribute, FogExp2, Group, HemisphereLight, LineSegments, Mesh, MeshBasicMaterial, PCFSoftShadowMap, PerspectiveCamera, PlaneGeometry, PMREMGenerator, Scene, ShaderMaterial, SRGBColorSpace, Texture, TextureLoader, Vector3, WebGLRenderer, CanvasTexture, } from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { RGBELoader } from 'three/addons/loaders/RGBELoader.js';
import { actorSceneZ, createMotion, TRACK_ASSETS } from './motion.js';
import { createTrack } from './track.js';
import { createActorProps, vehicle } from './vehicles.js';
import { createActorLabels, createSensors } from './sensors.js';
const profiles = {
    low: { dpr: .60, maxPixels: 315_000, reflection: 0, reflectionMs: 0, shadow: 0, drops: 150 },
    balanced: { dpr: .90, maxPixels: 625_000, reflection: 256, reflectionMs: 75, shadow: 0, drops: 380 },
    high: { dpr: 1.40, maxPixels: 1_520_000, reflection: 448, reflectionMs: 33, shadow: 768, drops: 700 },
};
// The reflector renders layer 0. Screen overlays and near-field effects belong to the main camera only.
const VIEWPORT_LAYER = 1;
function rainField() {
    const capacity = profiles.high.drops;
    const vertices = [], ends = [];
    for (let i = 0; i < capacity; i++) {
        const x = (i * .61803398875 % 1) * 34 - 17;
        const y = (i * .752089 % 1) * 13;
        const z = (i * .438579 % 1) * 53 - 42;
        vertices.push(x, y, z, x, y, z);
        ends.push(0, 1);
    }
    const geometry = new BufferGeometry();
    geometry.setAttribute('position', new Float32BufferAttribute(vertices, 3));
    geometry.setAttribute('end', new Float32BufferAttribute(ends, 1));
    const material = new ShaderMaterial({
        transparent: true, depthWrite: false,
        uniforms: { runTime: { value: 0 }, travel: { value: 0 }, wet: { value: 0 } },
        vertexShader: `
      attribute float end;
      uniform float runTime;
      uniform float travel;
      varying float alpha;
      void main() {
        vec3 p = position;
        p.x = mod(p.x + 17. - runTime * .73, 34.) - 17.;
        p.y = mod(p.y - runTime * (7.4 + fract(p.x * .41) * 3.1), 13.);
        p.z = mod(p.z + travel, 53.) - 42.;
        p += end * vec3(.028,.26,-.025);
        vec4 view = modelViewMatrix * vec4(p, 1.);
        alpha = end * smoothstep(.7, 2.8, -view.z) * (1. - smoothstep(15., 46., -view.z));
        gl_Position = projectionMatrix * view;
      }`,
        fragmentShader: `
      uniform float wet;
      varying float alpha;
      void main() { gl_FragColor = vec4(.66,.78,.93, alpha * (.24 + wet * .38)); }`,
    });
    const mesh = new LineSegments(geometry, material);
    mesh.frustumCulled = false;
    mesh.renderOrder = 7;
    return { mesh, geometry, material };
}
function contactShadow() {
    const canvas = document.createElement('canvas');
    canvas.width = canvas.height = 64;
    const ctx = canvas.getContext('2d');
    const shade = ctx.createRadialGradient(32, 32, 4, 32, 32, 31);
    shade.addColorStop(0, 'rgba(5,10,15,.86)');
    shade.addColorStop(.58, 'rgba(5,10,15,.61)');
    shade.addColorStop(1, 'rgba(5,10,15,0)');
    ctx.fillStyle = shade;
    ctx.fillRect(0, 0, 64, 64);
    const texture = new CanvasTexture(canvas);
    const mesh = new Mesh(new PlaneGeometry(3.25, 6.1), new MeshBasicMaterial({ map: texture, transparent: true, opacity: .83, depthWrite: false, toneMapped: false }));
    mesh.rotation.x = -Math.PI / 2;
    mesh.position.y = .026;
    mesh.renderOrder = 3;
    return { mesh, texture };
}
function brakeGlow() {
    const canvas = document.createElement('canvas');
    canvas.width = canvas.height = 64;
    const ctx = canvas.getContext('2d');
    const glow = ctx.createRadialGradient(32, 32, 0, 32, 32, 31);
    glow.addColorStop(0, 'rgba(251,51,53,.68)');
    glow.addColorStop(.35, 'rgba(225,25,27,.28)');
    glow.addColorStop(1, 'rgba(225,12,18,0)');
    ctx.fillStyle = glow;
    ctx.fillRect(0, 0, 64, 64);
    const texture = new CanvasTexture(canvas);
    texture.colorSpace = SRGBColorSpace;
    const mesh = new Mesh(new PlaneGeometry(2.9, 4.4), new MeshBasicMaterial({ map: texture, transparent: true, depthWrite: false, toneMapped: false }));
    mesh.rotation.x = -Math.PI / 2;
    mesh.position.set(0, .031, 3.0);
    mesh.renderOrder = 4;
    return { mesh, texture };
}
function disposeModels(...roots) {
    const geometries = new Set();
    const materials = new Set();
    const textures = new Set();
    for (const root of roots)
        root.traverse(item => {
            if (!(item instanceof Mesh || item instanceof LineSegments))
                return;
            geometries.add(item.geometry);
            for (const material of (Array.isArray(item.material) ? item.material : [item.material]))
                materials.add(material);
        });
    for (const material of materials) {
        for (const value of Object.values(material))
            if (value instanceof Texture)
                textures.add(value);
        material.dispose();
    }
    for (const geometry of geometries)
        geometry.dispose();
    for (const texture of textures) {
        texture.dispose();
        if (texture.image instanceof ImageBitmap)
            texture.image.close();
    }
}
export async function createCinematic(canvas, host, lane, onContextLoss) {
    const renderer = new WebGLRenderer({ canvas, antialias: true, alpha: false, powerPreference: 'high-performance' });
    renderer.outputColorSpace = SRGBColorSpace;
    renderer.toneMapping = ACESFilmicToneMapping;
    renderer.shadowMap.type = PCFSoftShadowMap;
    renderer.shadowMap.autoUpdate = false;
    renderer.info.autoReset = false;
    const textureLoader = new TextureLoader();
    const assets = await Promise.allSettled([
        new GLTFLoader().loadAsync(TRACK_ASSETS + 'fastback.glb'),
        new RGBELoader().loadAsync(TRACK_ASSETS + 'evening-road.hdr'),
        textureLoader.loadAsync(TRACK_ASSETS + 'asphalt-color.webp'),
        textureLoader.loadAsync(TRACK_ASSETS + 'asphalt-normal.webp'),
        textureLoader.loadAsync(TRACK_ASSETS + 'asphalt-roughness.webp'),
    ]);
    const [carAsset, skyAsset, diffuseAsset, normalAsset, roughAsset] = assets;
    if (carAsset.status !== 'fulfilled' || skyAsset.status !== 'fulfilled' || diffuseAsset.status !== 'fulfilled'
        || normalAsset.status !== 'fulfilled' || roughAsset.status !== 'fulfilled') {
        if (carAsset.status === 'fulfilled')
            disposeModels(carAsset.value.scene);
        for (const entry of [skyAsset, diffuseAsset, normalAsset, roughAsset]) {
            if (entry.status === 'fulfilled')
                entry.value.dispose();
        }
        renderer.dispose();
        renderer.forceContextLoss();
        throw new Error('The local track assets could not be loaded.');
    }
    const carModel = carAsset.value.scene;
    const sky = skyAsset.value;
    sky.mapping = EquirectangularReflectionMapping;
    const pmrem = new PMREMGenerator(renderer);
    const reflectionEnvironment = pmrem.fromEquirectangular(sky);
    pmrem.dispose();
    const scene = new Scene();
    scene.background = sky;
    scene.environment = reflectionEnvironment.texture;
    scene.backgroundBlurriness = .016;
    const fog = new FogExp2(0x596e87, .021);
    const clearAir = new Color(0x465b71), rainyAir = new Color(0x253746);
    scene.fog = fog;
    const skyLight = new HemisphereLight(0xaacbfb, 0x554c42, 1.35);
    const key = new DirectionalLight(0xffdbc0, 2.2);
    key.position.set(-11, 15, -10);
    key.shadow.camera.left = -14;
    key.shadow.camera.right = 14;
    key.shadow.camera.top = 14;
    key.shadow.camera.bottom = -14;
    key.shadow.camera.near = 1;
    key.shadow.camera.far = 54;
    key.shadow.normalBias = .056;
    key.shadow.bias = -.00035;
    const rim = new DirectionalLight(0x6ca4ff, .85);
    rim.position.set(12, 8, 10);
    scene.add(skyLight, rim, key, key.target);
    const track = createTrack(lane, diffuseAsset.value, normalAsset.value, roughAsset.value);
    const ego = vehicle(carModel, true);
    const shadow = contactShadow();
    const brake = brakeGlow();
    const rain = rainField();
    const coverage = createSensors();
    const markers = createActorLabels(host);
    const props = createActorProps();
    const actors = new Group();
    for (const group of [shadow.mesh, brake.mesh, rain.mesh, coverage.root]) {
        group.traverse(item => item.layers.set(VIEWPORT_LAYER));
    }
    scene.add(track.root, shadow.mesh, brake.mesh, ego.root, actors, rain.mesh, coverage.root);
    const pool = new Map();
    const camera = new PerspectiveCamera(50, 1, .055, 560);
    camera.layers.enable(VIEWPORT_LAYER);
    const desired = new PerspectiveCamera(50, 1, .055, 560);
    const look = new Vector3();
    const orbitTarget = new Vector3();
    const orbit = new OrbitControls(camera, canvas);
    orbit.enabled = false;
    orbit.enableDamping = true;
    orbit.enablePan = false;
    orbit.minDistance = 3.6;
    orbit.maxDistance = 23;
    orbit.minPolarAngle = .22;
    orbit.maxPolarAngle = 1.43;
    let mode = 'chase';
    let orbitTracking = false;
    let previousFocus = 0;
    let graphics = 'balanced';
    let quality = profiles[graphics];
    let last;
    let sensorsVisible = true;
    let dirty = true;
    let snapCamera = true;
    let cameraMoving = false;
    let motionWasSettling = false;
    let shadowX = Infinity;
    let lastDraw = -Infinity;
    let count = 0;
    let perfStarted = 0;
    let statsStarted = 0;
    let fpsFrames = 0;
    let cpuMs = 0;
    let request = 0;
    let disposed = false;
    let size = { width: 0, height: 0, dpr: 0 };
    const reduceMotion = matchMedia('(prefers-reduced-motion: reduce)');
    const motion = createMotion();
    const projected = [];
    const retained = new Set();
    const resize = () => {
        const width = canvas.clientWidth, height = canvas.clientHeight;
        if (!width || !height)
            return;
        const dpr = Math.min(devicePixelRatio || 1, quality.dpr, Math.sqrt(quality.maxPixels / (width * height)));
        if (width === size.width && height === size.height && dpr === size.dpr)
            return;
        size = { width, height, dpr };
        renderer.setPixelRatio(dpr);
        renderer.setSize(width, height, false);
        camera.aspect = width / height;
        camera.updateProjectionMatrix();
        invalidate();
    };
    const observer = new ResizeObserver(resize);
    observer.observe(host);
    const resized = () => { if (size.width === 0 || size.height === 0)
        resize(); };
    orbit.addEventListener('change', invalidate);
    function setQuality(value) {
        graphics = value;
        quality = profiles[value];
        renderer.shadowMap.enabled = quality.shadow > 0;
        key.castShadow = quality.shadow > 0;
        shadowX = Infinity;
        if (quality.shadow > 0 && key.shadow.mapSize.x !== quality.shadow) {
            key.shadow.map?.dispose();
            key.shadow.map = null;
            key.shadow.mapSize.set(quality.shadow, quality.shadow);
        }
        track.detail(quality.reflection, quality.reflectionMs);
        canvas.dataset.quality = value;
        resize();
        invalidate();
    }
    setQuality(graphics);
    function cameraPose(view, x) {
        desired.up.set(0, 1, 0);
        if (view === 'top') {
            desired.position.set(x, 42, -15);
            desired.up.set(0, 0, -1);
            look.set(x, 0, -15);
            desired.fov = 56;
        }
        else if (view === 'cockpit') {
            desired.position.set(x - .336, 1.138, -.168);
            look.set(x - .292, -2.45, -25);
            desired.fov = 65;
        }
        else if (view === 'orbit') {
            desired.position.set(x + 4.7, 3.05, 4.0);
            look.set(x, .65, 0);
            desired.fov = 48;
        }
        else {
            const narrow = camera.aspect < 1.05;
            desired.position.set(x + (narrow ? 1.85 : 2.95), narrow ? 2.8 : 2.73, narrow ? 6.6 : 6.65);
            look.set(x, .56, narrow ? -4.1 : -5.1);
            desired.fov = narrow ? 56 : 48;
        }
        desired.lookAt(look);
    }
    function updateCamera(x, dt) {
        if (mode === 'orbit' && orbitTracking && !snapCamera) {
            camera.position.x += x - previousFocus;
            orbitTarget.set(x, .65, 0);
            orbit.target.copy(orbitTarget);
            previousFocus = x;
            cameraMoving = orbit.update();
            return;
        }
        cameraPose(mode, x);
        const alpha = snapCamera || reduceMotion.matches ? 1 : 1 - Math.exp(-dt * 12);
        camera.position.lerp(desired.position, alpha);
        camera.quaternion.slerp(desired.quaternion, alpha);
        camera.fov += (desired.fov - camera.fov) * alpha;
        camera.updateProjectionMatrix();
        cameraMoving = camera.position.distanceToSquared(desired.position) > .000009
            || camera.quaternion.angleTo(desired.quaternion) > .0015 || Math.abs(camera.fov - desired.fov) > .03;
        if (mode === 'orbit' && !cameraMoving) {
            orbit.target.set(x, .65, 0);
            previousFocus = x;
            orbitTracking = orbit.enabled = true;
            orbit.update();
        }
        snapCamera = false;
    }
    function keyboard(event) {
        if (mode !== 'orbit' || !orbitTracking || !['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', '+', '-'].includes(event.key))
            return;
        event.preventDefault();
        const offset = camera.position.clone().sub(orbit.target);
        const radius = offset.length();
        const azimuth = Math.atan2(offset.x, offset.z) + (event.key === 'ArrowLeft' ? .10 : event.key === 'ArrowRight' ? -.10 : 0);
        const polar = Math.max(.23, Math.min(1.43, Math.acos(offset.y / radius) + (event.key === 'ArrowUp' ? -.08 : event.key === 'ArrowDown' ? .08 : 0)));
        const distance = Math.max(3.6, Math.min(23, radius * (event.key === '+' ? .9 : event.key === '-' ? 1.11 : 1)));
        camera.position.set(distance * Math.sin(polar) * Math.sin(azimuth), distance * Math.cos(polar), distance * Math.sin(polar) * Math.cos(azimuth)).add(orbit.target);
        orbit.update();
        invalidate();
    }
    canvas.addEventListener('keydown', keyboard);
    const lost = (e) => { e.preventDefault(); onContextLoss(); };
    canvas.addEventListener('webglcontextlost', lost);
    function visit(id, kind) {
        const existing = pool.get(id);
        if (existing?.kind === kind)
            return existing;
        if (existing) {
            existing.root.removeFromParent();
            existing.car?.dispose();
        }
        const car = ['vehicle', 'stalled_vehicle'].includes(kind) ? vehicle(carModel, false) : undefined;
        const rig = car ?? props.create(['pedestrian', 'cyclist'].includes(kind) ? kind : 'unknown');
        const entry = { kind, root: rig.root, halfLength: rig.halfLength, car };
        pool.set(id, entry);
        actors.add(entry.root);
        return entry;
    }
    function schedule() {
        if (!request && !disposed && last)
            request = requestAnimationFrame(draw);
    }
    function invalidate() {
        dirty = true;
        schedule();
    }
    function draw(time) {
        request = 0;
        if (!last || disposed)
            return;
        // Allow 60 Hz display jitter while limiting work on high-refresh displays.
        if (time - lastDraw < 14) {
            schedule();
            return;
        }
        const sample = motion.sample(reduceMotion.matches ? Infinity : time);
        if (!sample || (!dirty && !sample.settling && !motionWasSettling && !cameraMoving))
            return;
        resized();
        if (!size.width)
            return;
        const drawStarted = performance.now();
        const dt = Number.isFinite(lastDraw) ? Math.min(.25, (time - lastDraw) / 1000) : 1 / 30;
        if (time - lastDraw > 1200) {
            statsStarted = time;
            fpsFrames = 0;
            cpuMs = 0;
        }
        dirty = false;
        motionWasSettling = sample.settling;
        lastDraw = time;
        const { ego: car, frame, rainIntensity: wet, visibilityM, tMs } = sample;
        const density = Math.min(.064, Math.max(.004, .93 / Math.max(14, visibilityM) + wet * .004));
        fog.density = density;
        fog.color.lerpColors(clearAir, rainyAir, wet);
        scene.backgroundIntensity = .46 - wet * .35;
        renderer.toneMappingExposure = 1.14 - wet * .13;
        key.intensity = 2.1 - wet * 1.30;
        skyLight.intensity = 1.12 - wet * .48;
        track.move(car.traveledM);
        track.weather(wet, density, quality.reflection > 0 && mode !== 'top');
        ego.root.position.x = car.x;
        ego.roll(car.traveledM);
        ego.signals(car.brake, car.turn, car.hazard, frame.t_ms);
        shadow.mesh.position.x = car.x;
        brake.mesh.position.x = car.x;
        brake.mesh.material.opacity = (car.brake ? .82 : .20) * (.25 + wet * .75);
        if (quality.shadow && Math.abs(shadowX - car.x) > .045) {
            shadowX = car.x;
            key.target.position.x = car.x;
            key.position.x = car.x - 11;
            renderer.shadowMap.needsUpdate = true;
        }
        rain.mesh.position.x = car.x;
        rain.mesh.visible = wet > 0;
        rain.geometry.setDrawRange(0, Math.ceil(wet * quality.drops) * 2);
        rain.material.uniforms.runTime.value = reduceMotion.matches ? 0 : tMs / 1000;
        rain.material.uniforms.travel.value = car.traveledM;
        rain.material.uniforms.wet.value = wet;
        coverage.update(car.x, sample.sensors, visibilityM);
        retained.clear();
        projected.length = 0;
        for (const [index, object] of sample.objects.entries()) {
            if (object.z < -60 || object.z > 235)
                continue;
            const rig = visit(object.id, object.kind);
            retained.add(object.id);
            const z = object.centered ? -object.z : actorSceneZ(object.z, rig.halfLength);
            rig.root.position.set(object.x, 0, z);
            rig.root.visible = true;
            rig.car?.roll(car.traveledM + object.z);
            const truth = frame.obstacles[index];
            if (truth)
                projected.push({ id: truth.id, kind: truth.kind, gap: truth.in_path_gap_m ?? truth.distance_m, x: object.x,
                    z, y: object.kind === 'pedestrian' ? 1.93 : 1.68,
                    closest: frame.distance_m != null && Math.abs(frame.distance_m - (truth.in_path_gap_m ?? truth.distance_m)) < .001 });
        }
        for (const [id, item] of pool) {
            if (retained.has(id))
                continue;
            item.root.removeFromParent();
            item.car?.dispose();
            pool.delete(id);
        }
        updateCamera(car.x, dt);
        renderer.info.reset();
        renderer.render(scene, camera);
        markers.paint(projected, camera, sensorsVisible);
        count++;
        fpsFrames++;
        cpuMs += performance.now() - drawStarted;
        if (!statsStarted)
            statsStarted = time;
        if (!perfStarted || time - statsStarted >= 800) {
            canvas.dataset.cinematicStats = JSON.stringify({
                frames: count, drawCalls: renderer.info.render.calls, triangles: renderer.info.render.triangles,
                width: canvas.width, height: canvas.height, profile: graphics,
                sceneTextures: renderer.info.memory.textures, sceneGeometries: renderer.info.memory.geometries,
                cpuSubmissionMs: Math.round(cpuMs * 100 / fpsFrames) / 100,
                fps: perfStarted ? Math.round(fpsFrames * 1000 / (time - statsStarted)) : null,
            });
            statsStarted = time;
            perfStarted = time;
            fpsFrames = 0;
            cpuMs = 0;
        }
        if (sample.settling || cameraMoving || dirty)
            schedule();
    }
    return {
        label: 'Three.js · 3D',
        update(frame) {
            if (!motion.push(frame, performance.now()))
                return;
            const first = !last;
            if (!last || !frame || frame.t_ms < last.t_ms || frame.controller !== last.controller) {
                snapCamera = true;
                orbitTracking = orbit.enabled = false;
            }
            last = frame;
            canvas.hidden = !frame;
            if (frame && first)
                resize();
            if (!frame) {
                markers.paint([], camera, false);
                for (const item of pool.values()) {
                    item.root.removeFromParent();
                    item.car?.dispose();
                }
                pool.clear();
            }
            invalidate();
        },
        view(next) {
            mode = next;
            orbitTracking = orbit.enabled = false;
            canvas.tabIndex = mode === 'orbit' ? 0 : -1;
            canvas.setAttribute('aria-label', mode === 'orbit' ? 'Orbit camera. Drag or use arrow keys to rotate. Plus and minus zoom.' : 'Vehicle simulation scene');
            invalidate();
        },
        sensors(next) { sensorsVisible = next; coverage.show(next); invalidate(); },
        quality: setQuality,
        dispose() {
            disposed = true;
            if (request)
                cancelAnimationFrame(request);
            canvas.removeEventListener('keydown', keyboard);
            canvas.removeEventListener('webglcontextlost', lost);
            observer.disconnect();
            orbit.dispose();
            markers.dispose();
            disposeModels(scene, carModel);
            track.dispose();
            props.dispose();
            reflectionEnvironment.dispose();
            sky.dispose();
            key.shadow.dispose();
            renderer.dispose();
            renderer.forceContextLoss();
        },
    };
}

import { BoxGeometry, CanvasTexture, Color, CylinderGeometry, Group, InstancedMesh, Mesh, MeshBasicMaterial, MeshPhongMaterial, MeshStandardMaterial, Object3D, PlaneGeometry, RepeatWrapping, SRGBColorSpace, Matrix4, Vector2, } from 'three';
import { Reflector } from 'three/addons/objects/Reflector.js';
const PERIOD = 96;
const LENGTH = 672;
const CENTER = -216;
const standard = (color, roughness = .85, metalness = 0) => new MeshStandardMaterial({ color, roughness, metalness });
const reflectorShader = {
    name: 'Wet asphalt reflection',
    uniforms: { color: { value: null }, tDiffuse: { value: null }, textureMatrix: { value: new Matrix4() },
        wet: { value: 0 }, density: { value: .02 } },
    vertexShader: `
    uniform mat4 textureMatrix;
    varying vec4 reflectedUv;
    varying vec3 surface;
    void main() {
      reflectedUv = textureMatrix * vec4(position, 1.);
      surface = (modelMatrix * vec4(position, 1.)).xyz;
      gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.);
    }`,
    fragmentShader: `
    uniform sampler2D tDiffuse;
    uniform float wet;
    uniform float density;
    varying vec4 reflectedUv;
    varying vec3 surface;
    void main() {
      vec2 p = reflectedUv.xy / reflectedUv.w;
      float ripple = sin(surface.z * 23. + surface.x * 8.) * cos(surface.x * 19. - surface.z * 6.);
      p += vec2(ripple * .0022, ripple * .001) * wet;
      vec3 reflected = texture2D(tDiffuse, p).rgb;
      vec3 toEye = cameraPosition - surface;
      float fresnel = pow(1. - max(normalize(toEye).y, 0.), 2.7);
      float haze = exp(-pow(length(toEye) * density, 2.));
      float film = .73 + .27 * sin(surface.x * 2.3 + cos(surface.z * .45));
      gl_FragColor = vec4(reflected * vec3(.58,.64,.72), wet * (.19 + .53 * fresnel) * haze * film);
      #include <tonemapping_fragment>
      #include <colorspace_fragment>
    }`,
};
function bitmap(width, height, paint) {
    const canvas = document.createElement('canvas');
    canvas.width = width;
    canvas.height = height;
    const context = canvas.getContext('2d');
    paint(context);
    const texture = new CanvasTexture(canvas);
    texture.colorSpace = SRGBColorSpace;
    return texture;
}
export function createTrack(lane, map, normal, roughness) {
    const root = new Group();
    const landscape = new Group();
    const buildings = new Group();
    root.add(landscape, buildings);
    const width = lane * 3;
    const edge = width / 2;
    const at = new Object3D();
    const tile = (texture, rx, rz) => {
        texture.wrapS = texture.wrapT = RepeatWrapping;
        texture.repeat.set(rx, rz);
        texture.anisotropy = 4;
    };
    for (const texture of [map, normal, roughness])
        tile(texture, width / 2, LENGTH / 2);
    map.colorSpace = SRGBColorSpace;
    const asphalt = new MeshStandardMaterial({
        color: 0x636f7e, map, normalMap: normal, roughnessMap: roughness,
        normalScale: new Vector2(.83, .83), roughness: .87, metalness: .03, envMapIntensity: .39,
    });
    const lowAsphalt = new MeshPhongMaterial({ color: 0x586574, map, specular: 0x26303c, shininess: 11 });
    const road = new Mesh(new PlaneGeometry(width, LENGTH), asphalt);
    road.rotation.x = -Math.PI / 2;
    road.position.z = CENTER;
    road.receiveShadow = true;
    landscape.add(road);
    const reflector = new Reflector(new PlaneGeometry(width, LENGTH), {
        textureWidth: 384, textureHeight: 256, clipBias: .001,
        multisample: 0, shader: reflectorShader,
    });
    const mirrorMaterial = reflector.material;
    mirrorMaterial.transparent = true;
    mirrorMaterial.depthWrite = false;
    reflector.rotation.x = -Math.PI / 2;
    reflector.position.set(0, .013, CENTER);
    reflector.renderOrder = 1;
    landscape.add(reflector);
    const reflect = reflector.onBeforeRender.bind(reflector);
    let reflectionInterval = 0;
    let lastReflection = -Infinity;
    reflector.onBeforeRender = (...args) => {
        const now = performance.now();
        if (now - lastReflection < reflectionInterval)
            return;
        reflect(...args);
        lastReflection = now;
    };
    const ground = new Mesh(new PlaneGeometry(780, 970), standard(0x29372f));
    ground.rotation.x = -Math.PI / 2;
    ground.position.set(0, -.103, CENTER);
    ground.receiveShadow = true;
    landscape.add(ground);
    const apronMap = map.clone();
    tile(apronMap, 1.2, LENGTH / 2);
    const apron = new MeshStandardMaterial({ color: 0x76807f, map: apronMap, roughness: .92 });
    const box = new BoxGeometry(1, 1, 1);
    function repeat(geometry, material, placements, parent = landscape) {
        const instances = new InstancedMesh(geometry, material, placements.length);
        placements.forEach(([x, y, z, sx = 1, sy = 1, sz = 1, yaw = 0], i) => {
            at.position.set(x, y, z);
            at.scale.set(sx, sy, sz);
            at.rotation.set(0, yaw, 0);
            at.updateMatrix();
            instances.setMatrixAt(i, at.matrix);
        });
        parent.add(instances);
        instances.instanceMatrix.needsUpdate = true;
        return instances;
    }
    function slab(x, span, material, y = -.015) {
        const mesh = new Mesh(new PlaneGeometry(span, LENGTH), material);
        mesh.rotation.x = -Math.PI / 2;
        mesh.position.set(x, y, CENTER);
        mesh.receiveShadow = true;
        landscape.add(mesh);
    }
    for (const side of [-1, 1])
        slab(side * (edge + 1.18), 2.4, apron);
    const white = standard(0xd5dfeb, .68);
    const marking = [];
    const rails = [];
    const backs = [];
    const posts = [];
    const studs = [];
    const poles = [];
    const arms = [];
    const luminaries = [];
    const housings = [];
    const reflectorPositions = [];
    for (const side of [-1, 1]) {
        marking.push([side * (edge - .14), .004, CENTER, .14, .007, LENGTH]);
        rails.push([side * (edge + .87), .61, CENTER, .19, .18, LENGTH]);
        rails.push([side * (edge + .91), .49, CENTER, .09, .10, LENGTH]);
        backs.push([side * (edge + 1.67), .13, CENTER, .27, .32, LENGTH]);
        for (let z = -550; z < 118; z += 3) {
            posts.push([side * (edge + .96), .35, z, .102, .78, .122]);
            if (z % 12 === 2)
                studs.push([side * (edge - .26), .014, z, .065, .024, .085]);
        }
        for (let z = -550; z < 118; z += 12) {
            marking.push([side * lane / 2, .003, z, .103, .006, 5.1]);
        }
        for (let z = -531 + (side === 1 ? 16 : 0); z < 116; z += 32) {
            const x = side * (edge + 2.23);
            poles.push([x, 3.03, z, .10, 6.05, .10]);
            arms.push([x - side * .66, 6.02, z, 1.39, .08, .095]);
            housings.push([x - side * 1.30, 6.00, z, .65, .133, .285]);
            luminaries.push([x - side * 1.34, 5.922, z, .48, .018, .215]);
            reflectorPositions.push([side * (edge + .754), .636, z, .047, .065, .16]);
        }
    }
    repeat(box, white, marking);
    repeat(box, standard(0x8795a1, .45, .74), rails);
    repeat(box, standard(0x8e938e, .51, .12), backs);
    repeat(box, standard(0x566675, .45, .55), posts);
    repeat(box, new MeshStandardMaterial({ color: 0x99b9d1, emissive: 0x4d7084, emissiveIntensity: .5 }), studs);
    repeat(box, standard(0x3a4852, .46, .68), [...poles, ...arms, ...housings]);
    repeat(box, new MeshStandardMaterial({ color: 0xfaf0df, emissive: 0xffd2a3, emissiveIntensity: 3.8 }), luminaries);
    repeat(box, new MeshStandardMaterial({ color: 0xffcf95, emissive: 0xffa352, emissiveIntensity: 1.9 }), reflectorPositions);
    const spillTexture = bitmap(128, 128, ctx => {
        const gradient = ctx.createRadialGradient(64, 64, 2, 64, 64, 63);
        gradient.addColorStop(0, 'rgba(255,180,108,.72)');
        gradient.addColorStop(.28, 'rgba(255,163,96,.43)');
        gradient.addColorStop(.68, 'rgba(243,138,66,.10)');
        gradient.addColorStop(1, 'rgba(232,131,55,0)');
        ctx.fillStyle = gradient;
        ctx.fillRect(0, 0, 128, 128);
    });
    const spillGeo = new PlaneGeometry(1, 1);
    spillGeo.rotateX(-Math.PI / 2);
    const spillMaterial = new MeshBasicMaterial({ map: spillTexture, transparent: true, opacity: .25, depthWrite: false });
    const spill = repeat(spillGeo, spillMaterial, luminaries.map(([x, , z]) => [x * .62, .018, z, 2.8, 1, 8.1]));
    spill.renderOrder = 2;
    // Re-used terrain and vegetation follow the same longitudinal world offset as the asphalt.
    function random(seed) {
        seed = Math.imul(seed ^ (seed >>> 16), 0x45d9f3b);
        seed = Math.imul(seed ^ (seed >>> 16), 0x45d9f3b);
        return ((seed ^ (seed >>> 16)) >>> 0) / 4294967296;
    }
    const bases = [], branches = [], crowns = [];
    function tree(radial, tiers) {
        const geometry = new CylinderGeometry(1, 1, 1, radial, tiers);
        const vertices = geometry.getAttribute('position');
        for (let i = 0; i < vertices.count; i++) {
            const x = vertices.getX(i), z = vertices.getZ(i), y = vertices.getY(i);
            const angle = Math.atan2(z, x);
            const height = y + .5;
            const taper = .045 + Math.pow(1 - height, .85) * (.78 + .22 * Math.sin(height * 47 + angle * 2.2));
            const jagged = 1 + .22 * Math.sin(angle * 6 + y * 12) + .12 * Math.cos(angle * 11 - y * 8);
            vertices.setXYZ(i, x * jagged * taper, y + .025 * Math.sin(angle * 4 + y * 12), z * jagged * taper);
        }
        geometry.computeVertexNormals();
        return geometry;
    }
    const foliage = tree(10, 8);
    const distantFoliage = tree(6, 4);
    function terrainHeight(x, z) {
        const depth = Math.max(0, Math.abs(x) - 12);
        const phase = 2 * Math.PI * z / PERIOD;
        const waves = .57 + .24 * Math.sin(phase + x * .047) + .19 * Math.cos(phase * 2 - x * .061);
        return -.18 + Math.min(24, depth * .17) * waves;
    }
    const treesPerTile = 18;
    for (let i = 0; i < treesPerTile * 7; i++) {
        const slot = i % treesPerTile;
        const tile = Math.floor(i / treesPerTile) - 5;
        const side = slot % 2 ? 1 : -1;
        const x = side * (edge + 5.8 + random(slot * 6 + 8) * (slot < 11 ? 26 : 64));
        const z = (tile + random(slot * 6 + 9)) * PERIOD;
        const h = 4.6 + random(slot * 6 + 10) * 11;
        const spread = .65 + h * .133;
        const y = terrainHeight(x, z) - .18;
        const rotation = random(slot * 6 + 11) * 6.3;
        bases.push([x, y + h * .29, z, .14, h * .61, .14, rotation]);
        (slot % 4 ? branches : crowns).push([x, y + h * .61, z, spread, h * .79, spread, rotation]);
    }
    repeat(new CylinderGeometry(.55, 1, 1, 7), standard(0x4b3e34), bases);
    const pines = repeat(foliage, standard(0x243c35), branches);
    const tips = repeat(foliage, standard(0x314239), crowns);
    for (const grove of [pines, tips]) {
        const stride = grove.count / 7;
        for (let i = 0; i < grove.count; i++)
            grove.setColorAt(i, new Color().setScalar(.65 + random(230 + i % stride) * .48));
    }
    const hills = new PlaneGeometry(335, LENGTH, 28, 56);
    hills.rotateX(-Math.PI / 2);
    const hillsPos = hills.getAttribute('position');
    for (let i = 0; i < hillsPos.count; i++) {
        const x = hillsPos.getX(i), z = hillsPos.getZ(i);
        hillsPos.setY(i, terrainHeight(x, z + CENTER));
    }
    hills.computeVertexNormals();
    const terrain = new Mesh(hills, standard(0x303e36));
    terrain.position.z = CENTER;
    landscape.add(terrain);
    const walls = standard(0x435367, .83);
    const flashing = standard(0x303d49, .55, .37);
    const facadeMap = bitmap(1024, 256, ctx => {
        ctx.fillStyle = '#354454';
        ctx.fillRect(0, 0, 1024, 256);
        for (let i = 0; i < 32; i++) {
            ctx.fillStyle = i % 3 ? '#3f4d5a' : '#343f4a';
            ctx.fillRect(i * 32, 19, 31, 32);
            ctx.fillRect(i * 32, 220, 31, 36);
        }
        for (let i = 0; i < 16; i++) {
            const x = i * 64 + 4;
            const glass = ctx.createLinearGradient(0, 53, 0, 222);
            glass.addColorStop(0, '#4a607b');
            glass.addColorStop(.54, '#26364a');
            glass.addColorStop(1, '#101b29');
            ctx.fillStyle = '#192330';
            ctx.fillRect(x - 2, 53, 61, 164);
            ctx.fillStyle = glass;
            ctx.fillRect(x, 55, 57, 49);
            ctx.fillRect(x, 116, 57, 99);
            if (i % 5 < 2) {
                const room = ctx.createLinearGradient(0, 119, 0, 215);
                room.addColorStop(0, '#a57955');
                room.addColorStop(.5, '#5c514d');
                room.addColorStop(1, '#252f3a');
                ctx.fillStyle = room;
                ctx.fillRect(x + 2, 121, 53, 91);
                ctx.fillStyle = '#ffe0ad';
                ctx.fillRect(x + 8, 124, 39, 3);
                ctx.fillStyle = '#252b32';
                ctx.fillRect(x + 10, 185, 36, 11);
            }
            ctx.fillStyle = '#526172';
            ctx.fillRect(x + 27, 55, 2, 158);
        }
        ctx.fillStyle = '#b9c9d7';
        ctx.fillRect(0, 108, 1024, 2);
        ctx.font = 'italic bold 27px Arial';
        ctx.fillText('MAC LAB', 744, 37);
    });
    facadeMap.anisotropy = 4;
    const facadeMaterial = new MeshStandardMaterial({ map: facadeMap, emissiveMap: facadeMap, emissive: 0xcfac88,
        emissiveIntensity: .38, roughness: .63, metalness: .10 });
    const front = new PlaneGeometry(47, 7.46);
    for (const site of [-866, -716, -548, -386, -221, -86, 64]) {
        const x = -edge - 11.35;
        const facade = x + 6.23;
        repeat(box, walls, [[x, 3.76, site, 12.4, 7.5, 47]], buildings);
        repeat(box, flashing, [[x, 7.62, site, 13, .36, 48], [facade + .1, 4.41, site, .56, .28, 47]], buildings);
        const facadeFace = new Mesh(front, facadeMaterial);
        facadeFace.rotation.y = Math.PI / 2;
        facadeFace.position.set(facade, 3.76, site);
        buildings.add(facadeFace);
    }
    const textures = [map, normal, roughness, apronMap, facadeMap, spillTexture];
    let resolution = 0;
    return {
        root,
        move(traveled) {
            landscape.position.z = ((traveled % PERIOD) + PERIOD) % PERIOD;
            // Repeat the campus well beyond the near field, without resetting road markings.
            buildings.position.z = ((traveled % 780) + 780) % 780;
        },
        detail(reflectionSize, everyMs) {
            const economy = reflectionSize === 0;
            road.material = economy ? lowAsphalt : asphalt;
            pines.geometry = tips.geometry = economy ? distantFoliage : foliage;
            if (reflectionSize && reflectionSize !== resolution) {
                reflector.getRenderTarget().setSize(reflectionSize, Math.round(reflectionSize * .66));
                resolution = reflectionSize;
            }
            reflectionInterval = everyMs;
            lastReflection = -Infinity;
        },
        weather(wet, density, reflectRoad) {
            lowAsphalt.shininess = 11 + 27 * wet;
            reflector.visible = wet > .025 && reflectRoad;
            if (!reflector.visible)
                lastReflection = -Infinity;
            mirrorMaterial.uniforms.wet.value = wet;
            mirrorMaterial.uniforms.density.value = density;
            asphalt.roughness = .92 - wet * .51;
            asphalt.metalness = .02 + wet * .18;
            asphalt.envMapIntensity = .39 + wet * .29;
            spillMaterial.opacity = .22 + wet * .54;
        },
        dispose() {
            reflector.dispose();
            asphalt.dispose();
            lowAsphalt.dispose();
            foliage.dispose();
            distantFoliage.dispose();
            for (const texture of textures)
                texture.dispose();
        },
    };
}

import { BoxGeometry, CapsuleGeometry, Color, CylinderGeometry, Group, Mesh, MeshStandardMaterial, Quaternion, SphereGeometry, TorusGeometry, Vector3, } from 'three';
import { CAR_HALF_LENGTH, WHEEL_RADIUS } from './motion.js';
const rollAxis = new Vector3(1, 0, 0);
const spin = new Quaternion();
const material = (color, roughness = .75) => new MeshStandardMaterial({ color, roughness });
const cloth = material(0xa18346);
const trousers = material(0x273345);
const skin = material(0x9e7762);
const bicyclePaint = material(0x348fa3, .35);
const rubber = material(0x202630);
const metal = new MeshStandardMaterial({ color: 0x7893a0, metalness: .7, roughness: .37 });
const simplifiedMaterials = new Set([
    'Paint_Teal', 'Arch', 'Under', 'Plastic', 'Glass', 'Glass_Dark', 'Seal', 'LED', 'LED_Red',
    'Lens_Red', 'Mirror', 'Alloy', 'Alloy_Dark', 'Tyre', 'Dark',
]);
export function vehicle(template, ego) {
    const root = new Group();
    const shell = template.clone(true);
    shell.rotation.y = Math.PI; // File faces +Z. The lab faces -Z.
    root.add(shell);
    const owned = new Map();
    const brakeLamps = [];
    const wheels = [];
    const leftSignal = { value: 0 }, rightSignal = { value: 0 };
    function signalLens(lens, threshold) {
        lens.onBeforeCompile = shader => {
            shader.uniforms.macLeftSignal = leftSignal;
            shader.uniforms.macRightSignal = rightSignal;
            shader.vertexShader = 'varying float macLensSide;\n' + shader.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\nmacLensSide = position.x;');
            shader.fragmentShader = 'uniform float macLeftSignal;\nuniform float macRightSignal;\nvarying float macLensSide;\n'
                + shader.fragmentShader.replace('#include <emissivemap_fragment>', `
          #include <emissivemap_fragment>
          float signal = step(${threshold}, macLensSide) * macLeftSignal + step(${threshold}, -macLensSide) * macRightSignal;
          totalEmissiveRadiance = mix(totalEmissiveRadiance, vec3(3.4, .72, .024), signal);
        `);
        };
        lens.customProgramCacheKey = () => 'mac-signal-' + threshold;
    }
    shell.traverse(node => {
        if (node.name.startsWith('Wheel_'))
            wheels.push({ node, rest: node.quaternion.clone() });
        if (!(node instanceof Mesh) || Array.isArray(node.material))
            return;
        const original = node.material;
        const name = original.name;
        if (!ego && !simplifiedMaterials.has(name)) {
            node.visible = false;
            return;
        }
        if (!owned.has(original)) {
            const copy = original.clone();
            if (name === 'Paint_Teal') {
                copy.color.set(ego ? '#435872' : '#695052');
                copy.metalness = .59;
                copy.roughness = .31;
                copy.envMapIntensity = .91;
            }
            if (name.startsWith('Glass')) {
                copy.envMapIntensity = .57;
                copy.roughness = .21;
                copy.depthWrite = !copy.transparent;
            }
            if (name === 'Tyre') {
                copy.color.set(0x22262c);
                copy.roughness = .91;
            }
            if (name === 'Screens') {
                // The source model's decorative map is unrelated to this simulation.
                copy.map = null;
                copy.emissiveMap = null;
                copy.vertexColors = false;
                copy.color.set(0x14212c);
                copy.emissive.set(0x060b10);
                copy.emissiveIntensity = .25;
                copy.roughness = .42;
            }
            if (name === 'LED_Red') {
                copy.emissive.set(new Color(0xff172a));
                copy.emissiveIntensity = .9;
                if (ego) {
                    brakeLamps.push(copy);
                    signalLens(copy, .64);
                }
            }
            if (ego && name === 'Lamp_Amber')
                signalLens(copy, .6);
            owned.set(original, copy);
        }
        node.material = owned.get(original);
        node.castShadow = ego && (name === 'Paint_Teal' || name === 'Tyre');
    });
    return {
        root, halfLength: CAR_HALF_LENGTH,
        roll(distance) {
            spin.setFromAxisAngle(rollAxis, (distance / WHEEL_RADIUS) % (Math.PI * 2));
            for (const { node, rest } of wheels)
                node.quaternion.multiplyQuaternions(spin, rest);
        },
        signals(brake, turn, hazard, tMs) {
            const flashing = tMs % 760 < 380;
            for (const source of brakeLamps)
                source.emissiveIntensity = brake ? 3.1 : .9;
            leftSignal.value = Number(flashing && (hazard || turn === 'left'));
            rightSignal.value = Number(flashing && (hazard || turn === 'right'));
        },
        dispose() { for (const entry of owned.values())
            entry.dispose(); },
    };
}
export function createActorProps() {
    const ball = new SphereGeometry(.12, 12, 8);
    const body = new CapsuleGeometry(.145, .4, 5, 10);
    const limb = new CapsuleGeometry(.048, .31, 4, 8);
    const bikeWheel = new TorusGeometry(.305, .024, 6, 24);
    const bikeDisc = new CylinderGeometry(.29, .29, .015, 20, 1, true);
    const bar = new CylinderGeometry(.022, .022, 1, 8);
    const barrier = new BoxGeometry(1.55, .92, 1.12);
    const geometries = [ball, body, limb, bikeWheel, bikeDisc, bar, barrier];
    function part(root, geo, mat, x, y, z) {
        const mesh = new Mesh(geo, mat);
        mesh.position.set(x, y, z);
        root.add(mesh);
        return mesh;
    }
    function person() {
        const root = new Group();
        part(root, ball, skin, 0, 1.62, -.02);
        part(root, body, cloth, 0, 1.19, 0);
        for (const side of [-1, 1]) {
            part(root, limb, cloth, side * .188, 1.16, .03).rotation.z = side * .13;
            const leg = part(root, limb, trousers, side * .095, .40, side * .039);
            leg.scale.y = 1.95;
            leg.rotation.x = side * .10;
        }
        return root;
    }
    function tube(root, first, last, mat) {
        const length = first.distanceTo(last);
        const mesh = part(root, bar, mat, 0, 0, 0);
        mesh.position.lerpVectors(first, last, .5);
        mesh.quaternion.setFromUnitVectors(new Vector3(0, 1, 0), last.clone().sub(first).normalize());
        mesh.scale.y = length;
    }
    const installed = new Map();
    for (const kind of ['pedestrian', 'cyclist', 'unknown']) {
        if (kind === 'pedestrian') {
            installed.set(kind, { root: person(), halfLength: .2 });
            continue;
        }
        const root = new Group();
        if (kind === 'unknown') {
            part(root, barrier, cloth, 0, .46, 0);
            part(root, barrier, trousers, 0, .16, .02).scale.set(1.015, .22, 1.01);
            installed.set(kind, { root, halfLength: .56 });
            continue;
        }
        for (const z of [-.51, .51]) {
            part(root, bikeWheel, rubber, 0, .325, z).rotateY(Math.PI / 2);
            part(root, bikeDisc, metal, 0, .325, z).rotateZ(Math.PI / 2);
        }
        const a = new Vector3(0, .38, 0), b = new Vector3(0, .81, .26), c = new Vector3(0, .79, -.33);
        tube(root, a, b, bicyclePaint);
        tube(root, b, c, bicyclePaint);
        tube(root, c, a, bicyclePaint);
        tube(root, b, new Vector3(0, .325, .51), metal);
        tube(root, c, new Vector3(0, .325, -.51), metal);
        tube(root, new Vector3(-.19, .86, -.37), new Vector3(.19, .86, -.37), metal);
        part(root, body, cloth, 0, 1.13, -.045).rotation.x = -.53;
        part(root, ball, skin, 0, 1.43, -.205);
        for (const side of [-1, 1]) {
            tube(root, new Vector3(side * .13, 1.24, -.17), new Vector3(side * .16, .87, -.37), trousers);
            tube(root, new Vector3(side * .13, .89, .20), new Vector3(side * .12, .62, -.05), trousers);
            tube(root, new Vector3(side * .12, .62, -.05), new Vector3(side * .1, .40, .09), trousers);
        }
        installed.set(kind, { root, halfLength: .82 });
    }
    return {
        create(kind) {
            const prop = installed.get(kind);
            return { root: prop.root.clone(true), halfLength: prop.halfLength };
        },
        dispose() { for (const geo of geometries)
            geo.dispose(); },
    };
}

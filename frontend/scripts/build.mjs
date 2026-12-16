import {execFileSync} from 'node:child_process';
import {mkdirSync,rmSync,cpSync,readFileSync,writeFileSync,readdirSync,existsSync} from 'node:fs';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
const root = new URL('../', import.meta.url); process.chdir(fileURLToPath(root));
rmSync('dist',{recursive:true,force:true});mkdirSync('dist/assets',{recursive:true});
execFileSync(process.platform==='win32'?'cmd.exe':'tsc',process.platform==='win32'?['/d','/s','/c','tsc --noEmit false --outDir dist/assets']:['--noEmit','false','--outDir','dist/assets'],{stdio:'inherit'});
function fix(dir){for(const f of readdirSync(dir,{withFileTypes:true})){const p=join(dir,f.name);if(f.isDirectory())fix(p);else if(p.endsWith('.js')){let s=readFileSync(p,'utf8');s=s.replace(/(\bfrom\s+|\bimport\s+)(['"])(\.\.?\/[^'"\n]+)\2/g,(_,prefix,q,path)=>prefix+q+(path.endsWith('.js')?path:path+'.js')+q);writeFileSync(p,s);}}}fix('dist/assets');
cpSync('index.html','dist/index.html');cpSync('src/styles/app.css','dist/assets/app.css');
cpSync('src/media','dist/assets/media',{recursive:true});
const three='node_modules/three';let available=false;
if (existsSync(three+'/build/three.module.js')) {
  const destination = 'dist/assets/vendor/three';
  mkdirSync(destination, {recursive:true});
  cpSync(three+'/build/three.module.js', destination+'/three.module.js');
  cpSync(three+'/LICENSE', destination+'/LICENSE');
  for (const addon of [
    'controls/OrbitControls.js', 'loaders/GLTFLoader.js', 'loaders/RGBELoader.js',
    'objects/Reflector.js', 'utils/BufferGeometryUtils.js',
  ]) {
    mkdirSync(join(destination, 'addons', addon.split('/')[0]), {recursive:true});
    cpSync(join(three, 'examples/jsm', addon), join(destination, 'addons', addon));
  }
  available=true;
}
writeFileSync('dist/assets/renderer-config.js',`export const threeAvailable = ${available};\n`);
console.log(`Built local UI. Three.js: ${available?'primary renderer bundled':'missing; native WebGL renderer enabled'}`);

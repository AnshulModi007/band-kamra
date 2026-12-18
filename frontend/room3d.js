// Band Kamra: the 3D room (three.js). Shared by the web page (frontend/index.html) and the film (band-kamra-film3d).
// createRoom(THREE, canvas) builds the scene; update(st, clock) poses it for one moment:
//   st = { ppm, fire 0..1, open 0..1, tIn, tOut }, clock = seconds (drives breathing, flicker, smoke).
export function createRoom(THREE, canvas, opts = {}) {
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, preserveDrawingBuffer: true });
renderer.setPixelRatio(opts.pixelRatio || Math.min(devicePixelRatio || 1, 2));
renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap;
renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.2;
renderer.outputColorSpace = THREE.SRGBColorSpace;
const scene = new THREE.Scene();
scene.background = new THREE.Color(0x090b14);
scene.fog = new THREE.FogExp2(0x3a322c, 0);
const camera = new THREE.PerspectiveCamera(36, 1, 0.1, 60);
// ---------- deterministic randomness
function mulberry(a) { return () => { a |= 0; a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
const rnd = mulberry(7);

// ---------- painted textures (canvas, no downloads)
function tex(w, h, draw, rep) {
  const c = document.createElement("canvas"); c.width = w; c.height = h; draw(c.getContext("2d"), w, h);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4;
  if (rep) { t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(rep[0], rep[1]); }
  return t;
}
function speckle(g, w, h, n, cols, a) { const r = mulberry(n); for (let i = 0; i < n; i++) { g.globalAlpha = a * r(); g.fillStyle = cols[Math.floor(r() * cols.length)]; g.fillRect(r() * w, r() * h, 1 + r() * 3, 1 + r() * 3); } g.globalAlpha = 1; }
// lime-washed wall: pale ochre above, a painted sea-green dado below, as in many North Indian homes
const wallTex = tex(512, 512, (g, w, h) => {
  g.fillStyle = "#d8c49f"; g.fillRect(0, 0, w, h);
  g.fillStyle = "#5f8f86"; g.fillRect(0, h * 0.69, w, h * 0.31);
  g.fillStyle = "#3f6b63"; g.fillRect(0, h * 0.685, w, 5);
  speckle(g, w, h, 9000, ["#000", "#fff", "#8a6d45"], .08);
  const r = mulberry(3); g.strokeStyle = "rgba(90,70,40,.10)";
  for (let i = 0; i < 40; i++) { g.lineWidth = 1 + r() * 2; g.beginPath(); const x = r() * w, y = r() * h; g.moveTo(x, y); g.lineTo(x + (r() - .5) * 60, y + r() * 40); g.stroke(); }
});
// red-oxide floor, polished, with joints
const floorTex = tex(512, 512, (g, w, h) => {
  g.fillStyle = "#7e3426"; g.fillRect(0, 0, w, h);
  speckle(g, w, h, 12000, ["#000", "#b3523d", "#5a2219"], .18);
  g.strokeStyle = "rgba(30,10,6,.55)"; g.lineWidth = 2;
  for (let i = 0; i <= 4; i++) { g.beginPath(); g.moveTo(i * w / 4, 0); g.lineTo(i * w / 4, h); g.stroke(); g.beginPath(); g.moveTo(0, i * h / 4); g.lineTo(w, i * h / 4); g.stroke(); }
}, [2, 2]);
// razai: block-printed maroon quilt
const quiltTex = tex(512, 512, (g, w, h) => {
  g.fillStyle = "#7d1f2b"; g.fillRect(0, 0, w, h);
  for (let y = 0; y < 8; y++) for (let x = 0; x < 8; x++) {
    const cx = (x + .5) * w / 8 + (y % 2) * w / 16, cy = (y + .5) * h / 8;
    g.fillStyle = "#e0a93a"; g.beginPath(); for (let k = 0; k < 8; k++) { const a = k * Math.PI / 4, r = k % 2 ? 9 : 20; g.lineTo(cx + r * Math.cos(a), cy + r * Math.sin(a)); } g.closePath(); g.fill();
    g.fillStyle = "#7d1f2b"; g.beginPath(); g.arc(cx, cy, 5, 0, 7); g.fill();
  }
  g.strokeStyle = "#e0a93a"; g.lineWidth = 6; g.strokeRect(10, 10, w - 20, h - 20);
  speckle(g, w, h, 5000, ["#000", "#fff"], .06);
}, [2, 2]);
const durryTex = tex(256, 256, (g, w, h) => {
  const cols = ["#2d4f7c", "#e8e1d0", "#2d4f7c", "#b8483a", "#e8e1d0"];
  for (let i = 0; i < 20; i++) { g.fillStyle = cols[i % cols.length]; g.fillRect(0, i * h / 20, w, h / 20); }
  speckle(g, w, h, 3000, ["#000", "#fff"], .1);
});
const woodTex = tex(256, 256, (g, w, h) => {
  g.fillStyle = "#6b4426"; g.fillRect(0, 0, w, h); const r = mulberry(11);
  for (let i = 0; i < 70; i++) { g.strokeStyle = `rgba(${40 + r() * 30},${22 + r() * 15},10,${.25 + r() * .3})`; g.lineWidth = 1 + r() * 2; g.beginPath(); const y = r() * h; g.moveTo(0, y); g.bezierCurveTo(w * .3, y + (r() - .5) * 12, w * .7, y + (r() - .5) * 12, w, y + (r() - .5) * 8); g.stroke(); }
});
const emberTex = tex(256, 256, (g, w, h) => {
  g.fillStyle = "#1a0d08"; g.fillRect(0, 0, w, h); const r = mulberry(5);
  for (let i = 0; i < 140; i++) { const x = r() * w, y = r() * h, s = 8 + r() * 22; const gr = g.createRadialGradient(x, y, 0, x, y, s);
    gr.addColorStop(0, r() < .5 ? "#ffd27a" : "#ff8a2a"); gr.addColorStop(.45, "#e2451a"); gr.addColorStop(1, "rgba(40,10,5,0)"); g.fillStyle = gr; g.beginPath(); g.arc(x, y, s, 0, 7); g.fill(); }
});

// ---------- materials
const M = {
  wall: new THREE.MeshStandardMaterial({ map: wallTex, roughness: .95 }),
  floor: new THREE.MeshStandardMaterial({ map: floorTex, roughness: .35, metalness: .05 }),
  ceil: new THREE.MeshStandardMaterial({ color: 0xcdbb98, roughness: 1 }),
  wood: new THREE.MeshStandardMaterial({ map: woodTex, roughness: .7 }),
  mattress: new THREE.MeshStandardMaterial({ color: 0xe6dccb, roughness: .95 }),
  quilt: new THREE.MeshStandardMaterial({ map: quiltTex, roughness: .9, side: THREE.DoubleSide }),
  pillow: new THREE.MeshStandardMaterial({ color: 0xece4d4, roughness: .95 }),
  skin: new THREE.MeshStandardMaterial({ color: 0x7a4a30, roughness: .9 }),
  hair: new THREE.MeshStandardMaterial({ color: 0x15100d, roughness: .8 }),
  iron: new THREE.MeshStandardMaterial({ color: 0x2b2725, roughness: .55, metalness: .75 }),
  coal: new THREE.MeshStandardMaterial({ color: 0x3a2a22, map: emberTex, emissiveMap: emberTex, emissive: 0xffffff, emissiveIntensity: 2, roughness: 1 }),
  lump: new THREE.MeshStandardMaterial({ color: 0x1b1715, emissive: 0xff5a1a, emissiveIntensity: .6, roughness: 1, flatShading: true }),
  glass: new THREE.MeshStandardMaterial({ color: 0xa9c8ff, roughness: .05, metalness: .1, transparent: true, opacity: .16 }),
  durry: new THREE.MeshStandardMaterial({ map: durryTex, roughness: 1 }),
  steel: new THREE.MeshStandardMaterial({ color: 0xb9bec4, roughness: .25, metalness: .95 }),
};
function add(geo, mat, x, y, z, o = {}) {
  const m = new THREE.Mesh(geo, mat); m.position.set(x, y, z);
  m.castShadow = o.cast ?? true; m.receiveShadow = o.recv ?? true;
  if (o.rot) m.rotation.set(...o.rot); (o.parent || scene).add(m); return m;
}

// ---------- the room: 3.5 x 3.0 x 2.9 m, cut away at the front and on the right
const RX = 1.75, RZ = 1.5, RY = 2.9;
const WIN = { x0: 0.2, x1: 1.2, y0: 1.0, y1: 2.05 };
add(new THREE.PlaneGeometry(2 * RX, 2 * RZ), M.floor, 0, 0, 0, { rot: [-Math.PI / 2, 0, 0], cast: false });
add(new THREE.PlaneGeometry(2 * RX, 2 * RZ), M.ceil, 0, RY, 0, { rot: [Math.PI / 2, 0, 0], cast: false });
// back wall, with the window opening; UVs mapped to the whole wall so the dado lines up
{
  const sh = new THREE.Shape(); sh.moveTo(-RX, 0); sh.lineTo(RX, 0); sh.lineTo(RX, RY); sh.lineTo(-RX, RY); sh.closePath();
  const hole = new THREE.Path(); hole.moveTo(WIN.x0, WIN.y0); hole.lineTo(WIN.x1, WIN.y0); hole.lineTo(WIN.x1, WIN.y1); hole.lineTo(WIN.x0, WIN.y1); hole.closePath(); sh.holes.push(hole);
  const geo = new THREE.ExtrudeGeometry(sh, { depth: 0.22, bevelEnabled: false });
  const uv = geo.attributes.uv, pos = geo.attributes.position;
  for (let i = 0; i < uv.count; i++) uv.setXY(i, (pos.getX(i) + RX) / (2 * RX), pos.getY(i) / RY);
  add(geo, M.wall, 0, 0, -RZ - 0.22);
}
// left wall with the door
{
  const wall = add(new THREE.BoxGeometry(0.22, RY, 2 * RZ + .22), M.wall, -RX - .11, RY / 2, -.11);
  const uv = wall.geometry.attributes.uv; // keep dado at the bottom on every face
  const pos = wall.geometry.attributes.position; for (let i = 0; i < uv.count; i++) uv.setXY(i, (pos.getZ(i) + RZ) / (2 * RZ), (pos.getY(i) + RY / 2) / RY);
  add(new THREE.BoxGeometry(.05, 2.05, .9), M.wood, -RX + .02, 1.025, .65);
  add(new THREE.BoxGeometry(.06, 2.12, .06), M.wood, -RX + .03, 1.06, .17);
  add(new THREE.BoxGeometry(.06, 2.12, .06), M.wood, -RX + .03, 1.06, 1.13);
  add(new THREE.BoxGeometry(.06, .06, 1.02), M.wood, -RX + .03, 2.1, .65);
  add(new THREE.SphereGeometry(.03, 12, 8), M.steel, -RX + .08, 1.0, .3);
  add(new THREE.BoxGeometry(.03, .02, .14), M.steel, -RX + .06, 1.95, .38);   // the bolt, shut
}
{ const w = add(new THREE.BoxGeometry(0.22, RY, 2 * RZ + .22), M.wall, RX + .11, RY / 2, -.11);
  const uv = w.geometry.attributes.uv, pos = w.geometry.attributes.position; for (let i = 0; i < uv.count; i++) uv.setXY(i, (pos.getZ(i) + RZ) / (2 * RZ), (pos.getY(i) + RY / 2) / RY); }
// front wall: hidden on the page (the room is cut open there); the film shows it for close shots that face it
const frontWall = add(new THREE.BoxGeometry(2 * RX + .44, RY, .22), M.wall, 0, RY / 2, RZ + .11); frontWall.visible = false;
// window: frame, bars, and a top-hung sash that swings out
const sash = new THREE.Group(); sash.position.set((WIN.x0 + WIN.x1) / 2, WIN.y1, -RZ - .2); scene.add(sash);
{
  const cx = (WIN.x0 + WIN.x1) / 2, cy = (WIN.y0 + WIN.y1) / 2, w = WIN.x1 - WIN.x0, h = WIN.y1 - WIN.y0, z = -RZ - .11;
  add(new THREE.BoxGeometry(w + .12, .07, .26), M.wood, cx, WIN.y0 - .035, z);
  add(new THREE.BoxGeometry(w + .12, .07, .26), M.wood, cx, WIN.y1 + .035, z);
  add(new THREE.BoxGeometry(.07, h, .26), M.wood, WIN.x0 - .035, cy, z);
  add(new THREE.BoxGeometry(.07, h, .26), M.wood, WIN.x1 + .035, cy, z);
  for (let i = 1; i < 5; i++) add(new THREE.CylinderGeometry(.008, .008, h, 8), M.iron, WIN.x0 + i * w / 5, cy, -RZ - .03);
  add(new THREE.PlaneGeometry(w - .04, h - .04), M.glass, 0, -h / 2, 0, { parent: sash, cast: false });
  for (const [bw, bh, x, y] of [[w, .045, 0, -.02], [w, .045, 0, -h + .02], [.045, h, -w / 2 + .02, -h / 2], [.045, h, w / 2 - .02, -h / 2], [.03, h, 0, -h / 2]])
    add(new THREE.BoxGeometry(bw, bh, .035), M.wood, x, y, 0, { parent: sash });
}
// the night outside: sky, stars, moon
{
  const sky = new THREE.Mesh(new THREE.PlaneGeometry(14, 8), new THREE.ShaderMaterial({ fog: false, uniforms: {},
    vertexShader: "varying vec2 vUv; void main(){ vUv=uv; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }",
    fragmentShader: `varying vec2 vUv;
      float h(vec2 p){ return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453); }
      void main(){ vec3 c=mix(vec3(.03,.05,.12), vec3(.09,.13,.26), smoothstep(.0,.9,vUv.y));
        vec2 g=floor(vUv*vec2(260.,150.)); float s=step(.993,h(g)); c+=s*vec3(.8,.85,1.)*h(g+3.);
        vec2 m=(vUv-vec2(.56,.72))*vec2(1.75,1.); float d=length(m); c+=vec3(.95,.93,.85)*smoothstep(.028,.024,d)+vec3(.25,.3,.45)*exp(-d*9.)*.6;
        gl_FragColor=vec4(c,1.); }` }));
  sky.position.set(0.7, 1.6, -4.5); scene.add(sky);
  add(new THREE.PlaneGeometry(14, 6), new THREE.MeshStandardMaterial({ color: 0x0c0f0c, roughness: 1 }), 0.7, -0.05, -4, { rot: [-Math.PI / 2, 0, 0], cast: false });
}
// furniture: a wooden takht with a mattress, pillows, a durry, a steel trunk, a framed photo, a wall shelf
const BED = { x0: -1.68, x1: -0.2, z0: -1.46, z1: 0.32, top: 0.42 };
{
  const cx = (BED.x0 + BED.x1) / 2, cz = (BED.z0 + BED.z1) / 2, w = BED.x1 - BED.x0, d = BED.z1 - BED.z0;
  add(new THREE.BoxGeometry(w, .08, d), M.wood, cx, BED.top - .04, cz);
  for (const x of [BED.x0 + .05, BED.x1 - .05]) for (const z of [BED.z0 + .05, BED.z1 - .05]) add(new THREE.BoxGeometry(.07, BED.top - .08, .07), M.wood, x, (BED.top - .08) / 2, z);
  add(new THREE.BoxGeometry(w - .04, .1, d - .04), M.mattress, cx, BED.top + .05, cz);
  for (const x of [-1.38, -0.95, -0.52]) { const p = add(new THREE.CapsuleGeometry(.09, .22, 6, 12), M.pillow, x, BED.top + .14, -1.28, { rot: [0, 0, Math.PI / 2] }); p.scale.set(.75, 1, .9); }
  add(new THREE.PlaneGeometry(1.1, 1.5), M.durry, 0.35, .004, 0.55, { rot: [-Math.PI / 2, 0, 0], cast: false });
  const trunk = add(new THREE.BoxGeometry(.75, .42, .45), M.steel, 1.25, .21, -1.2); trunk.material = M.steel.clone(); trunk.material.color.set(0x7d8a96);
  add(new THREE.BoxGeometry(.5, .38, .03), M.wood, -0.9, 1.75, -RZ + .02);
  add(new THREE.PlaneGeometry(.42, .3), new THREE.MeshStandardMaterial({ color: 0x9a8f7c, roughness: .9 }), -0.9, 1.75, -RZ + .037);
  add(new THREE.BoxGeometry(.04, .7, .9), M.wood, -RX + .02, 1.9, -0.75);
  add(new THREE.CylinderGeometry(.06, .05, .16, 16), M.steel, -RX + .1, 1.83, -0.95);
  add(new THREE.CylinderGeometry(.05, .05, .2, 16), M.steel, -RX + .1, 1.85, -0.6);
}
// the family: two adults and a child under one quilt, heads on the pillows
const PEOPLE = [
  { x: -1.38, z0: -1.12, len: 1.32, w: .18, A: .15, r: .1, per: 4.3, ph: 0 },
  { x: -0.95, z0: -1.12, len: 1.26, w: .17, A: .14, r: .095, per: 3.9, ph: 1.7 },
  { x: -0.52, z0: -1.12, len: 0.86, w: .13, A: .105, r: .08, per: 3.1, ph: .6 },
];
for (const p of PEOPLE) {
  const g = new THREE.Group(); g.position.set(p.x, BED.top + .2 + p.r * .45, -1.22); g.rotation.set(-0.15, (p.x + .95) * .5, 0); scene.add(g);
  add(new THREE.SphereGeometry(p.r, 28, 20), M.skin, 0, 0, 0, { parent: g }).scale.set(.92, .82, 1.1);
  add(new THREE.SphereGeometry(p.r * 1.04, 28, 20, 0, Math.PI * 2, 0, Math.PI * .46), M.hair, 0, 0, -.008, { parent: g, rot: [-Math.PI / 2 - .7, 0, 0] }).scale.set(.94, .84, 1.12);
}
const QW = BED.x1 - BED.x0 + .1, QZ0 = -1.15, QD = BED.z1 + .06 - QZ0;
const quiltGeo = new THREE.PlaneGeometry(QW, QD, 70, 60); quiltGeo.rotateX(-Math.PI / 2);
const qBase = Float32Array.from(quiltGeo.attributes.position.array);
const QCX = (BED.x0 + BED.x1) / 2, QCZ = QZ0 + QD / 2;
add(quiltGeo, M.quilt, QCX, 0, QCZ, { cast: true });
function updateQuilt(time) {
  const pos = quiltGeo.attributes.position.array;
  for (let i = 0; i < pos.length; i += 3) {
    const x = qBase[i] + QCX, z = qBase[i + 2] + QCZ; let h = 0;
    for (const p of PEOPLE) {
      const zz = Math.min(Math.max(z, p.z0 + .12), p.z0 + p.len - .05), dx = (x - p.x) / p.w, dz = (z - zz) / .12;
      const chest = z < p.z0 + .5 * p.len ? 1 + .05 * Math.sin(2 * Math.PI * time / p.per + p.ph) : 1;
      const taper = 1 - .45 * Math.min(1, Math.max(0, (z - (p.z0 + .55 * p.len)) / (.45 * p.len)));
      h = Math.max(h, p.A * chest * taper * Math.exp(-(dx * dx + dz * dz)));
    }
    const edge = Math.min(x - BED.x0, BED.x1 - x, BED.z1 - z);
    const drop = edge < 0 ? Math.max(-.3, edge * 2.2) : 0;
    const fold = .008 * Math.sin(x * 29 + z * 9) * Math.sin(z * 17 - x * 5);
    pos[i + 1] = BED.top + .115 + h + drop + fold;
  }
  quiltGeo.attributes.position.needsUpdate = true; quiltGeo.computeVertexNormals();
}
// the angithi: an iron bucket on three legs, a bed of glowing coal
const FIRE = new THREE.Vector3(0.62, 0, -0.15);
{
  const prof = [[.12, .06], [.15, .06], [.19, .32], [.205, .34], [.205, .355], [.185, .355], [.17, .33]].map(([r, y]) => new THREE.Vector2(r, y));
  add(new THREE.LatheGeometry(prof, 36), M.iron, FIRE.x, 0, FIRE.z).material.side = THREE.DoubleSide;
  for (let i = 0; i < 3; i++) { const a = i * 2.094 + .4; add(new THREE.BoxGeometry(.035, .08, .035), M.iron, FIRE.x + .12 * Math.cos(a), .04, FIRE.z + .12 * Math.sin(a)); }
  add(new THREE.CircleGeometry(.175, 36), M.coal, FIRE.x, .3, FIRE.z, { rot: [-Math.PI / 2, 0, 0], cast: false });
  const r = mulberry(21);
  for (let i = 0; i < 16; i++) { const a = r() * 6.28, d = r() * .14; const l = add(new THREE.DodecahedronGeometry(.025 + r() * .02, 0), M.lump, FIRE.x + d * Math.cos(a), .31 + r() * .02, FIRE.z + d * Math.sin(a), { cast: false }); l.rotation.set(r() * 3, r() * 3, r() * 3); }
}
// ---------- light: moon through the window, the coal's glow, a little sky fill
scene.add(new THREE.HemisphereLight(0x56628a, 0x24180f, .8));
const fill = new THREE.DirectionalLight(0xffd6b0, .55); fill.position.set(1.5, 3, 5); scene.add(fill);
const moon = new THREE.DirectionalLight(0xa8c0ff, 1.1); moon.position.set(2.2, 4.2, -5.5); moon.target.position.set(0.3, 0, 0.4);
moon.castShadow = true; moon.shadow.mapSize.set(1024, 1024); Object.assign(moon.shadow.camera, { left: -3, right: 3, top: 3, bottom: -3, near: 1, far: 14 }); moon.shadow.bias = -.0008;
scene.add(moon, moon.target);
const glow = new THREE.PointLight(0xff7a2e, 6, 7, 1.6); glow.position.set(FIRE.x, .55, FIRE.z);
glow.castShadow = true; glow.shadow.mapSize.set(512, 512); glow.shadow.bias = -.004; scene.add(glow);

// ---------- the CO, made visible: a soft haze that fills the room as the model's ppm rises
const softVS = `attribute vec3 aSeed; uniform float uTime, uSize, uPix; varying float vA; varying vec3 vS;
  uniform vec3 uMin, uMax; uniform float uMode;
  void main(){
    vec3 p;
    if (uMode < .5) {
      p = mix(uMin, uMax, aSeed);
      p += vec3(sin(uTime*.21+aSeed.x*31.), .5*sin(uTime*.17+aSeed.y*23.), cos(uTime*.19+aSeed.z*27.))*.14;
      vA = 1.;
    } else {
      float age = fract(uTime*.11 + aSeed.x);
      float h = .32 + age*3.4; vec2 dir = normalize(vec2(aSeed.y-.5, aSeed.z-.5)+.001);
      vec3 base = vec3(${FIRE.x.toFixed(2)}, 0., ${FIRE.z.toFixed(2)});
      float spread = max(h-2.7,0.)*1.3; float wob = .05+.18*age;
      p = base + vec3(dir.x*(wob*aSeed.z + spread), min(h, 2.78 - .1*aSeed.y), dir.y*(wob*aSeed.y + spread));
      p.x += sin(uTime*1.3 + aSeed.x*20.)*.05*age;
      vA = (1.-age)*smoothstep(0.,.08,age);
    }
    vS = aSeed;
    vec4 mv = modelViewMatrix*vec4(p,1.); gl_Position = projectionMatrix*mv;
    gl_PointSize = uSize*(.6+.8*aSeed.y)*uPix/(-mv.z);
  }`;
const softFS = `uniform float uAlpha; uniform vec3 uCol; varying float vA; varying vec3 vS;
  void main(){ vec2 c=gl_PointCoord-.5; float d=dot(c,c)*4.; float a=exp(-d*2.6)*uAlpha*vA; if(a<.003) discard; gl_FragColor=vec4(uCol,a); }`;
function cloud(n, seed, size, mode) {
  const g = new THREE.BufferGeometry(), r = mulberry(seed), s = new Float32Array(n * 3);
  for (let i = 0; i < s.length; i++) s[i] = r();
  g.setAttribute("aSeed", new THREE.BufferAttribute(s, 3)); g.setAttribute("position", new THREE.BufferAttribute(new Float32Array(n * 3), 3));
  const m = new THREE.ShaderMaterial({ vertexShader: softVS, fragmentShader: softFS, transparent: true, depthWrite: false,
    uniforms: { uTime: { value: 0 }, uSize: { value: size }, uPix: { value: 400 }, uAlpha: { value: 0 }, uCol: { value: new THREE.Color() },
      uMin: { value: new THREE.Vector3(-RX + .1, .1, -RZ + .1) }, uMax: { value: new THREE.Vector3(RX - .05, RY - .1, RZ - .05) }, uMode: { value: mode } } });
  const p = new THREE.Points(g, m); p.frustumCulled = false; scene.add(p); return m;
}
const haze = cloud(1400, 41, .9, 0), plume = cloud(260, 43, .45, 1);
// embers lifting off the coal
const sparks = (() => {
  const n = 22, g = new THREE.BufferGeometry(), r = mulberry(17), s = new Float32Array(n * 3);
  for (let i = 0; i < s.length; i++) s[i] = r();
  g.setAttribute("aSeed", new THREE.BufferAttribute(s, 3)); g.setAttribute("position", new THREE.BufferAttribute(new Float32Array(n * 3), 3));
  const m = new THREE.ShaderMaterial({ transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, uniforms: { uTime: { value: 0 }, uFire: { value: 1 }, uPix: { value: 400 } },
    vertexShader: `attribute vec3 aSeed; uniform float uTime, uPix; varying float vA;
      void main(){ float age=fract(uTime*(.35+.3*aSeed.x)+aSeed.y);
        vec3 p=vec3(${FIRE.x.toFixed(2)}+(aSeed.z-.5)*.22+sin(uTime*3.+aSeed.x*9.)*.04*age, .33+age*.45, ${FIRE.z.toFixed(2)}+(aSeed.x-.5)*.22);
        vA=(1.-age); vec4 mv=modelViewMatrix*vec4(p,1.); gl_Position=projectionMatrix*mv; gl_PointSize=.03*uPix/(-mv.z); }`,
    fragmentShader: `uniform float uFire; varying float vA; void main(){ vec2 c=gl_PointCoord-.5; float a=smoothstep(.25,0.,dot(c,c))*vA*uFire; gl_FragColor=vec4(1.,.55,.18,a); }` });
  const p = new THREE.Points(g, m); p.frustumCulled = false; scene.add(p); return m;
})();
// ---------- stack effect at the window: cold air in low, warm air out high
const arrows = [];
{
  const mk = (col) => { const g = new THREE.Group(); const mat = new THREE.MeshBasicMaterial({ color: col, transparent: true, opacity: 0, depthWrite: false });
    const shaft = new THREE.Mesh(new THREE.CylinderGeometry(.018, .018, .26, 8), mat); shaft.rotation.x = Math.PI / 2; g.add(shaft);
    const head = new THREE.Mesh(new THREE.ConeGeometry(.05, .11, 12), mat); head.rotation.x = Math.PI / 2; head.position.z = .14; g.add(head);
    scene.add(g); return { g, mat }; };
  for (let i = 0; i < 6; i++) arrows.push({ ...mk(0x7cc4ff), inflow: true, k: i / 6, x: WIN.x0 + .15 + (i % 3) * .35, y: WIN.y0 + .1 + Math.floor(i / 3) * .1 });
  for (let i = 0; i < 6; i++) arrows.push({ ...mk(0xff9a55), inflow: false, k: i / 6, x: WIN.x0 + .15 + (i % 3) * .35, y: WIN.y1 - .1 - Math.floor(i / 3) * .1 });
}


const hazeGrey = new THREE.Color(0x8f8a84), hazeWarm = new THREE.Color(0xa06a58);
function resize(w, h) {
  renderer.setSize(w, h, false); camera.aspect = w / h; camera.updateProjectionMatrix();
  const px = h / (2 * Math.tan(camera.fov * Math.PI / 360)) * renderer.getPixelRatio();
  for (const m of [haze, plume, sparks]) m.uniforms.uPix.value = px;
}
function update(st, clock) {
  const f = st.fire, flick = f * (.82 + .12 * Math.sin(clock * 11.3) * Math.sin(clock * 7.1) + .06 * Math.sin(clock * 23.7));
  glow.intensity = 7.5 * flick; glow.color.setHSL(.06 + .02 * f, 1, .55);
  M.coal.emissiveIntensity = .1 + 1.5 * flick; M.lump.emissiveIntensity = .05 + .7 * flick;
  M.coal.emissive.setRGB(1, .3 + .25 * Math.min(1, f), .06 * f);
  sparks.uniforms.uTime.value = clock; sparks.uniforms.uFire.value = f > .6 ? f : 0;
  const ppm = st.ppm, k = Math.min(1, ppm / 1600);
  haze.uniforms.uTime.value = clock; haze.uniforms.uAlpha.value = .055 * Math.pow(k, .8) * (st.hazeGain ?? 1);
  haze.uniforms.uCol.value.copy(hazeGrey).lerp(hazeWarm, Math.min(1, Math.max(0, (ppm - 250) / 900)));
  plume.uniforms.uTime.value = clock; plume.uniforms.uAlpha.value = .16 * f; plume.uniforms.uCol.value.set(0x9a9189);
  scene.fog.density = (.01 + .045 * k) * Math.sqrt(st.hazeGain ?? 1);
  sash.rotation.x = st.open * .95;
  const dT = Math.max(0, st.tIn - st.tOut), flow = st.open > .02 && dT > 0;
  const speed = .35 * Math.sqrt(dT / 12) * (.45 + .55 * st.open);
  for (const a of arrows) {
    const s = (clock * speed + a.k) % 1, z0 = a.inflow ? -RZ - .9 : -RZ + .55, z1 = a.inflow ? -RZ + .55 : -RZ - .9;
    a.g.position.set(a.x, a.y + (a.inflow ? -.12 * s : .1 * s), z0 + (z1 - z0) * s);
    a.g.rotation.y = a.inflow ? 0 : Math.PI;
    a.mat.opacity = flow ? Math.sin(Math.PI * s) * .9 * Math.min(1, st.open * 3) : 0;
  }
  updateQuilt(clock);
}
return { renderer, scene, camera, resize, update, frontWall, render: () => renderer.render(scene, camera), FIRE, BED, WIN, PEOPLE };
}

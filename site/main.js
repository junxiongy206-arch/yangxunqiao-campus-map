import * as THREE from 'three';
import { PointerLockControls } from 'three/addons/controls/PointerLockControls.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';

const statusEl = document.getElementById('status');
const overlay = document.getElementById('overlay');
const panel = document.getElementById('panel');
const pTitle = document.getElementById('pTitle');
const pMeta = document.getElementById('pMeta');
const pBadges = document.getElementById('pBadges');
const pDesc = document.getElementById('pDesc');
const pSources = document.getElementById('pSources');
document.getElementById('closePanel').onclick = () => panel.classList.remove('visible');

const scene = new THREE.Scene();
scene.background = new THREE.Color(0xb7d4e8);
scene.fog = new THREE.Fog(0xb7d4e8, 280, 980);

const camera = new THREE.PerspectiveCamera(70, innerWidth / innerHeight, 0.1, 1400);
camera.position.set(0, 1.7, 80);

const renderer = new THREE.WebGLRenderer({ antialias: true });
renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
renderer.setSize(innerWidth, innerHeight);
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.06;
document.getElementById('app').appendChild(renderer.domElement);

const hemi = new THREE.HemisphereLight(0xe8f4ff, 0x6b7a4e, 0.95);
scene.add(hemi);
const sun = new THREE.DirectionalLight(0xfff2d9, 1.05);
sun.position.set(120, 180, 60);
sun.castShadow = true;
sun.shadow.mapSize.set(2048, 2048);
sun.shadow.camera.left = -280;
sun.shadow.camera.right = 280;
sun.shadow.camera.top = 280;
sun.shadow.camera.bottom = -280;
scene.add(sun);

const controls = new PointerLockControls(camera, renderer.domElement);
scene.add(controls.getObject());

const key = { w: false, a: false, s: false, d: false, up: false, down: false };
addEventListener('keydown', (e) => {
  if (e.code === 'KeyW') key.w = true;
  if (e.code === 'KeyA') key.a = true;
  if (e.code === 'KeyS') key.s = true;
  if (e.code === 'KeyD') key.d = true;
  if (e.code === 'Space') { key.up = true; e.preventDefault(); }
  if (e.code === 'ShiftLeft' || e.code === 'ShiftRight') key.down = true;
});
addEventListener('keyup', (e) => {
  if (e.code === 'KeyW') key.w = false;
  if (e.code === 'KeyA') key.a = false;
  if (e.code === 'KeyS') key.s = false;
  if (e.code === 'KeyD') key.d = false;
  if (e.code === 'Space') key.up = false;
  if (e.code === 'ShiftLeft' || e.code === 'ShiftRight') key.down = false;
});

overlay.addEventListener('click', () => controls.lock());
controls.addEventListener('lock', () => overlay.classList.add('hidden'));
controls.addEventListener('unlock', () => overlay.classList.remove('hidden'));

const pickables = [];
const raycaster = new THREE.Raycaster();
const pointer = new THREE.Vector2();
let selected = null;

function shapeFromRing(ring) {
  const shape = new THREE.Shape();
  ring.forEach(([x, z], i) => {
    if (i === 0) shape.moveTo(x, -z);
    else shape.lineTo(x, -z);
  });
  return shape;
}

function ringBounds(ring) {
  let minX = Infinity, maxX = -Infinity, minZ = Infinity, maxZ = -Infinity;
  for (const [x, z] of ring) {
    minX = Math.min(minX, x); maxX = Math.max(maxX, x);
    minZ = Math.min(minZ, z); maxZ = Math.max(maxZ, z);
  }
  return { minX, maxX, minZ, maxZ, cx: (minX + maxX) / 2, cz: (minZ + maxZ) / 2, w: maxX - minX, d: maxZ - minZ };
}

function addExtruded(ring, height, color, meta) {
  if (!ring || ring.length < 3) return null;
  const shape = shapeFromRing(ring);
  const geo = new THREE.ExtrudeGeometry(shape, { depth: height, bevelEnabled: false });
  geo.rotateX(-Math.PI / 2);
  const mat = new THREE.MeshStandardMaterial({ color, roughness: 0.85, metalness: 0.05 });
  const mesh = new THREE.Mesh(geo, mat);
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  mesh.userData = meta;
  scene.add(mesh);
  pickables.push(mesh);
  const edges = new THREE.LineSegments(
    new THREE.EdgesGeometry(geo),
    new THREE.LineBasicMaterial({ color: 0x2a3340, transparent: true, opacity: 0.35 })
  );
  mesh.add(edges);
  return mesh;
}

function addLakeBoardwalk(ring) {
  const wood = mat(0xc4a36a, { roughness: 0.78 });
  for (const e of ringEdges(ring)) {
    if (e.nz > -0.3 || e.len < 8) continue;
    if (e.mz > -15 || e.mx < -70 || e.mx > 60) continue;
    const runs = Math.max(3, Math.round(e.len / 6.5));
    for (let i = 0; i < runs; i++) {
      const along = ((i + 0.5) / runs - 0.5) * e.len * 0.94;
      const inset = i % 2 === 0 ? 3.0 : 6.8;
      const deck = new THREE.Mesh(
        new THREE.BoxGeometry(Math.min(5.2, (e.len / runs) * 0.86), 0.14, 2.15),
        wood
      );
      deck.position.set(
        e.mx + e.dx * along - e.nx * inset,
        0.34,
        e.mz + e.dz * along - e.nz * inset
      );
      deck.quaternion.copy(edgeQuat(e));
      scene.add(deck);
      if (i + 1 < runs) {
        const nextAlong = along + (e.len * 0.94) / runs;
        const link = new THREE.Mesh(new THREE.BoxGeometry(2.05, 0.14, 4.3), wood);
        link.position.set(
          e.mx + e.dx * ((along + nextAlong) * 0.5) - e.nx * 4.9,
          0.34,
          e.mz + e.dz * ((along + nextAlong) * 0.5) - e.nz * 4.9
        );
        link.quaternion.copy(edgeQuat(e));
        scene.add(link);
      }
    }
  }
}

function addFrame03Canopies() {
  // frame-03：折角楼和图书馆之间的空档里，沿水面一侧有一串白色尖顶罩棚。弯度和跨数按静帧估。
  const spine = [
    [40.5, -76],
    [38.2, -86],
    [36.4, -96],
    [35.6, -106],
    [36.8, -116],
  ];
  const white = mat(0xf7f8fa, { roughness: 0.4, metalness: 0.05, side: THREE.DoubleSide });
  const postMat = mat(0xd5d8dc, { metalness: 0.3 });
  const y0 = 3.05;
  const rise = 1.25;
  const half = 2.8;
  const corner = (px, pz, y, nx, nz, side) => new THREE.Vector3(px + nx * side * half, y, pz + nz * side * half);
  for (let i = 0; i < spine.length - 1; i++) {
    const [x0, z0] = spine[i];
    const [x1, z1] = spine[i + 1];
    const dx = x1 - x0;
    const dz = z1 - z0;
    const len = Math.hypot(dx, dz) || 1;
    const nx = -dz / len;
    const nz = dx / len;
    const midX = (x0 + x1) / 2;
    const midZ = (z0 + z1) / 2;
    addQuad([
      corner(x0, z0, y0, nx, nz, -1), corner(x0, z0, y0, nx, nz, 1),
      corner(midX, midZ, y0 + rise, nx, nz, 1), corner(midX, midZ, y0 + rise, nx, nz, -1),
    ], white);
    addQuad([
      corner(midX, midZ, y0 + rise, nx, nz, -1), corner(midX, midZ, y0 + rise, nx, nz, 1),
      corner(x1, z1, y0, nx, nz, 1), corner(x1, z1, y0, nx, nz, -1),
    ], white);
  }
  for (const [px, pz] of spine) {
    for (const side of [-1, 1]) {
      const post = new THREE.Mesh(new THREE.CylinderGeometry(0.06, 0.08, y0, 6), postMat);
      post.position.set(px + side * 1.7, y0 / 2, pz);
      scene.add(post);
    }
  }
}

function addFlat(ring, y, color, meta, opacity = 1) {
  if (!ring || ring.length < 3) return null;
  const shape = shapeFromRing(ring);
  const geo = new THREE.ShapeGeometry(shape);
  geo.rotateX(-Math.PI / 2);
  const mat = new THREE.MeshStandardMaterial({
    color, roughness: 1, transparent: opacity < 1, opacity,
  });
  const mesh = new THREE.Mesh(geo, mat);
  mesh.position.y = y;
  mesh.receiveShadow = true;
  mesh.userData = meta;
  scene.add(mesh);
  if (meta && meta.clickable !== false) pickables.push(mesh);
  return mesh;
}

const roadMaterials = new Map();
const roadJointGeos = new Map();

function roadMaterial(color) {
  let material = roadMaterials.get(color);
  if (!material) {
    material = new THREE.MeshStandardMaterial({ color, roughness: 1 });
    roadMaterials.set(color, material);
  }
  return material;
}

function roadRibbon(path, width, color, y = 0.04) {
  if (!path || path.length < 2) return;
  if (color === 0x5c5f66) {
    layRoad(path, width + 1.25, 0xc9c3b6, y - 0.012);
  }
  layRoad(path, width, color, y);
}

function layRoad(path, width, color, y) {
  const material = roadMaterial(color);
  const radius = Math.max(width * 0.5, 0.35);
  let jointGeo = roadJointGeos.get(radius);
  if (!jointGeo) {
    jointGeo = new THREE.CircleGeometry(radius, 14);
    roadJointGeos.set(radius, jointGeo);
  }
  const addJoint = (x, z) => {
    const joint = new THREE.Mesh(jointGeo, material);
    joint.rotation.x = -Math.PI / 2;
    joint.position.set(x, y, z);
    joint.receiveShadow = true;
    scene.add(joint);
  };
  addJoint(path[0][0], path[0][1]);
  for (let i = 0; i < path.length - 1; i++) {
    const [x1, z1] = path[i];
    const [x2, z2] = path[i + 1];
    const dx = x2 - x1;
    const dz = z2 - z1;
    const len = Math.hypot(dx, dz);
    if (len < 0.2) continue;
    const extra = Math.min(radius * 0.92, len * 0.45);
    const geo = new THREE.PlaneGeometry(width, len + extra * 2);
    const mesh = new THREE.Mesh(geo, material);
    mesh.rotation.x = -Math.PI / 2;
    mesh.position.set((x1 + x2) / 2, y, (z1 + z2) / 2);
    mesh.rotation.z = -Math.atan2(dx, dz);
    mesh.receiveShadow = true;
    scene.add(mesh);
    addJoint(x2, z2);
  }
}

function mat(color, opts = {}) {
  return new THREE.MeshStandardMaterial({ color, roughness: opts.roughness ?? 0.85, metalness: opts.metalness ?? 0.05, ...opts });
}

/** Pitched roof + optional PV strips on building footprint AABB. */
function ringOpen(ring) {
  const pts = ring.map((p) => [p[0], p[1]]);
  if (pts.length > 1) {
    const a = pts[0];
    const b = pts[pts.length - 1];
    if (Math.hypot(a[0] - b[0], a[1] - b[1]) < 1e-4) pts.pop();
  }
  return pts;
}

function ringEdges(ring) {
  const pts = ringOpen(ring);
  const c = ringBounds(ring);
  const edges = [];
  for (let i = 0; i < pts.length; i++) {
    const a = pts[i];
    const b = pts[(i + 1) % pts.length];
    const dx0 = b[0] - a[0];
    const dz0 = b[1] - a[1];
    const len = Math.hypot(dx0, dz0);
    if (len < 0.25) continue;
    const dx = dx0 / len;
    const dz = dz0 / len;
    let nx = -dz;
    let nz = dx;
    const mx = (a[0] + b[0]) / 2;
    const mz = (a[1] + b[1]) / 2;
    if ((mx - c.cx) * nx + (mz - c.cz) * nz < 0) {
      nx = -nx;
      nz = -nz;
    }
    edges.push({ a, b, dx, dz, len, nx, nz, mx, mz });
  }
  return edges;
}

function southFacade(ring) {
  let best = null;
  let score = -Infinity;
  for (const e of ringEdges(ring)) {
    if (e.nz > score) {
      score = e.nz;
      best = e;
    }
  }
  return best;
}

function scaleRing(ring, s) {
  const b = ringBounds(ring);
  const pts = ringOpen(ring).map(([x, z]) => [b.cx + (x - b.cx) * s, b.cz + (z - b.cz) * s]);
  pts.push([pts[0][0], pts[0][1]]);
  return pts;
}

function moveEdge(ring, edge, alongNormal) {
  const pts = ringOpen(ring).map(([x, z]) => {
    const onA = Math.hypot(x - edge.a[0], z - edge.a[1]) < 0.25;
    const onB = Math.hypot(x - edge.b[0], z - edge.b[1]) < 0.25;
    if (onA || onB) return [x + edge.nx * alongNormal, z + edge.nz * alongNormal];
    return [x, z];
  });
  pts.push([pts[0][0], pts[0][1]]);
  return pts;
}

function pointInRing(x, z, ring) {
  const pts = ringOpen(ring);
  let inside = false;
  for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) {
    const xi = pts[i][0];
    const zi = pts[i][1];
    const xj = pts[j][0];
    const zj = pts[j][1];
    const intersect = ((zi > z) !== (zj > z)) && (x < ((xj - xi) * (z - zi)) / ((zj - zi) || 1e-9) + xi);
    if (intersect) inside = !inside;
  }
  return inside;
}

function planFrame(ring) {
  const edges = ringEdges(ring).slice().sort((a, b) => b.len - a.len);
  const long = [edges[0].dx, edges[0].dz];
  const short = [-long[1], long[0]];
  let minL = Infinity;
  let maxL = -Infinity;
  let minS = Infinity;
  let maxS = -Infinity;
  for (const [x, z] of ringOpen(ring)) {
    const l = x * long[0] + z * long[1];
    const s = x * short[0] + z * short[1];
    minL = Math.min(minL, l);
    maxL = Math.max(maxL, l);
    minS = Math.min(minS, s);
    maxS = Math.max(maxS, s);
  }
  return { long, short, minL, maxL, minS, maxS, len: maxL - minL, wid: maxS - minS };
}

function framePoint(frame, l, s, y) {
  return new THREE.Vector3(
    l * frame.long[0] + s * frame.short[0],
    y,
    l * frame.long[1] + s * frame.short[1]
  );
}

function edgeQuat(edge) {
  const xAxis = new THREE.Vector3(edge.dx, 0, edge.dz).normalize();
  const yAxis = new THREE.Vector3(0, 1, 0);
  let zAxis = new THREE.Vector3().crossVectors(xAxis, yAxis).normalize();
  const outward = new THREE.Vector3(edge.nx, 0, edge.nz);
  if (zAxis.dot(outward) < 0) {
    xAxis.negate();
    zAxis = new THREE.Vector3().crossVectors(xAxis, yAxis).normalize();
  }
  return new THREE.Quaternion().setFromRotationMatrix(new THREE.Matrix4().makeBasis(xAxis, yAxis, zAxis));
}

function placeBox(edge, along, outset, y, sx, sy, sz, material) {
  const mesh = new THREE.Mesh(new THREE.BoxGeometry(sx, sy, sz), material);
  mesh.position.set(
    edge.mx + edge.dx * along + edge.nx * outset,
    y,
    edge.mz + edge.dz * along + edge.nz * outset
  );
  mesh.quaternion.copy(edgeQuat(edge));
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  scene.add(mesh);
  return mesh;
}

function extrudeBetween(ring, y0, y1, material, meta) {
  const geo = new THREE.ExtrudeGeometry(shapeFromRing(ring), { depth: Math.max(0.2, y1 - y0), bevelEnabled: false });
  geo.rotateX(-Math.PI / 2);
  const mesh = new THREE.Mesh(geo, material);
  mesh.position.y = y0;
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  if (meta) {
    mesh.userData = meta;
    pickables.push(mesh);
  }
  scene.add(mesh);
  return mesh;
}

function addQuad(corners, material) {
  const geo = new THREE.BufferGeometry();
  const pos = new Float32Array(12);
  corners.forEach((c, i) => {
    pos[i * 3] = c.x;
    pos[i * 3 + 1] = c.y;
    pos[i * 3 + 2] = c.z;
  });
  geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  geo.setAttribute('uv', new THREE.Float32BufferAttribute([0, 0, 1, 0, 1, 1, 0, 1], 2));
  geo.setIndex([0, 1, 2, 0, 2, 3]);
  geo.computeVertexNormals();
  const mesh = new THREE.Mesh(geo, material);
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  scene.add(mesh);
  return mesh;
}

let _tex;
function textures() {
  if (_tex) return _tex;
  const stoneC = document.createElement('canvas');
  stoneC.width = 256;
  stoneC.height = 256;
  const sg = stoneC.getContext('2d');
  sg.fillStyle = '#e6e2da';
  sg.fillRect(0, 0, 256, 256);
  for (let i = 0; i < 2200; i++) {
    const v = 175 + Math.random() * 55;
    sg.fillStyle = `rgba(${v},${v - 4},${v - 10},0.28)`;
    sg.fillRect(Math.random() * 256, Math.random() * 256, 2, 2);
  }
  sg.strokeStyle = 'rgba(130,126,118,0.28)';
  for (let y = 20; y < 256; y += 32) {
    sg.beginPath();
    sg.moveTo(0, y);
    sg.lineTo(256, y);
    sg.stroke();
  }
  const stone = new THREE.CanvasTexture(stoneC);
  stone.wrapS = stone.wrapT = THREE.RepeatWrapping;
  stone.colorSpace = THREE.SRGBColorSpace;

  const pvC = document.createElement('canvas');
  pvC.width = 128;
  pvC.height = 128;
  const pg = pvC.getContext('2d');
  pg.fillStyle = '#16304c';
  pg.fillRect(0, 0, 128, 128);
  for (let y = 0; y < 4; y++) {
    for (let x = 0; x < 4; x++) {
      pg.fillStyle = (x + y) % 2 ? '#1b3c62' : '#14283f';
      pg.fillRect(x * 32 + 2, y * 32 + 2, 28, 26);
      pg.strokeStyle = 'rgba(180,210,240,0.18)';
      pg.strokeRect(x * 32 + 2, y * 32 + 2, 28, 26);
    }
  }
  const pv = new THREE.CanvasTexture(pvC);
  pv.wrapS = pv.wrapT = THREE.RepeatWrapping;
  pv.colorSpace = THREE.SRGBColorSpace;

  const lotC = document.createElement('canvas');
  lotC.width = 512;
  lotC.height = 512;
  const lg = lotC.getContext('2d');
  lg.fillStyle = '#1f6f62';
  lg.fillRect(0, 0, 512, 512);
  for (let i = 0; i < 70; i++) {
    lg.fillStyle = 'rgba(32,120,140,0.55)';
    lg.beginPath();
    lg.ellipse(Math.random() * 512, Math.random() * 512, 18, 8, Math.random() * 3, 0, Math.PI * 2);
    lg.fill();
  }
  for (let i = 0; i < 260; i++) {
    const r = 7 + Math.random() * 16;
    lg.fillStyle = Math.random() > 0.45 ? '#3f9a46' : '#2d7a38';
    lg.beginPath();
    lg.ellipse(Math.random() * 512, Math.random() * 512, r, r * 0.72, Math.random() * 6, 0, Math.PI * 2);
    lg.fill();
    lg.strokeStyle = 'rgba(16,50,18,0.35)';
    lg.stroke();
  }
  const lotus = new THREE.CanvasTexture(lotC);
  lotus.wrapS = lotus.wrapT = THREE.RepeatWrapping;
  lotus.repeat.set(3, 2);
  lotus.colorSpace = THREE.SRGBColorSpace;

  const netC = document.createElement('canvas');
  netC.width = 128;
  netC.height = 128;
  const ng = netC.getContext('2d');
  ng.clearRect(0, 0, 128, 128);
  ng.strokeStyle = 'rgba(236,240,236,0.95)';
  ng.lineWidth = 2;
  for (let i = 0; i <= 128; i += 8) {
    ng.beginPath();
    ng.moveTo(i, 0);
    ng.lineTo(i, 128);
    ng.stroke();
    ng.beginPath();
    ng.moveTo(0, i);
    ng.lineTo(128, i);
    ng.stroke();
  }
  const net = new THREE.CanvasTexture(netC);
  net.wrapS = net.wrapT = THREE.RepeatWrapping;
  net.colorSpace = THREE.SRGBColorSpace;

  _tex = { stone, pv, lotus, net };
  return _tex;
}

function pvMaterial(rx = 5, ry = 3) {
  const map = textures().pv.clone();
  map.wrapS = map.wrapT = THREE.RepeatWrapping;
  map.repeat.set(rx, ry);
  map.needsUpdate = true;
  return new THREE.MeshStandardMaterial({
    map,
    roughness: 0.42,
    metalness: 0.28,
    side: THREE.DoubleSide,
  });
}

function stoneMaterial(color = 0xe4e0d8) {
  return mat(color, { roughness: 0.84, metalness: 0.02, map: textures().stone });
}

function glassMaterial(color = 0x1b3348) {
  return mat(color, {
    metalness: 0.55,
    roughness: 0.14,
    transparent: true,
    opacity: 0.94,
  });
}

function addTree(x, z, opts = {}) {
  const parent = opts.parent || scene;
  const h = opts.h || 7;
  const trunkH = h * 0.4;
  const trunk = new THREE.Mesh(
    new THREE.CylinderGeometry(0.15, 0.24, trunkH, 6),
    mat(0x6a4b34, { roughness: 0.95 })
  );
  trunk.position.set(x, trunkH / 2, z);
  parent.add(trunk);
  if (opts.whiteTrunk) {
    const paint = new THREE.Mesh(
      new THREE.CylinderGeometry(0.18, 0.22, trunkH * 0.86, 6),
      mat(0xf7f5ee, { roughness: 0.78 })
    );
    paint.position.set(x, trunkH * 0.46, z);
    parent.add(paint);
  }
  const crown = new THREE.Mesh(
    new THREE.SphereGeometry(h * 0.34, 8, 6),
    mat(opts.color || 0x3c7a3c, { roughness: 1 })
  );
  crown.position.set(x, trunkH + h * 0.2, z);
  crown.scale.y = 0.72;
  crown.castShadow = true;
  parent.add(crown);
}

function addWindowBands(ring, height, levels) {
  const floors = Math.max(3, levels || 4);
  const edges = ringEdges(ring).slice().sort((a, b) => b.len - a.len);
  const maxL = edges[0]?.len || 0;
  const glass = glassMaterial(0x2a455c);
  const pierMat = mat(0xd4d7d3, { roughness: 0.84 });
  const sillMat = mat(0xc5c9c6, { roughness: 0.88 });
  for (const e of edges) {
    if (e.len < maxL * 0.55) continue;
    const cols = Math.max(4, Math.round((e.len * 0.9) / 3.2));
    const span = e.len * 0.9;
    const cell = span / cols;
    for (let f = 0; f < floors; f++) {
      const y = (f + 0.58) * (height / floors);
      const wh = Math.min(1.45, (height / floors) * 0.46);
      for (let c = 0; c < cols; c++) {
        const along = ((c + 0.5) / cols - 0.5) * span;
        placeBox(e, along, 0.16, y, cell * 0.68, wh, 0.1, glass);
      }
      placeBox(e, 0, 0.2, y - wh * 0.62, span, 0.16, 0.22, sillMat);
    }
    for (let c = 0; c <= cols; c++) {
      const along = (c / cols - 0.5) * span;
      placeBox(e, along, 0.24, height * 0.5, 0.18, height * 0.9, 0.26, pierMat);
    }
  }
}

function addRibbonBands(ring, height, levels) {
  const floors = Math.max(3, levels || 4);
  const edges = ringEdges(ring).slice().sort((a, b) => b.len - a.len);
  const maxL = edges[0]?.len || 0;
  const glass = glassMaterial(0x243848);
  const mullion = mat(0xe7e9e6, { roughness: 0.7 });
  for (const e of edges) {
    if (e.len < Math.max(16, maxL * 0.45)) continue;
    const cols = Math.max(6, Math.round(e.len / 3.2));
    for (let f = 0; f < floors; f++) {
      const y = (f + 0.55) * (height / floors);
      const wh = Math.min(1.12, (height / floors) * 0.32);
      placeBox(e, 0, 0.1, y, e.len * 0.9, wh, 0.08, glass);
      for (let c = 0; c <= cols; c++) {
        const along = (c / cols - 0.5) * e.len * 0.9;
        placeBox(e, along, 0.16, y, 0.07, wh, 0.1, mullion);
      }
      placeBox(e, 0, 0.14, y - wh * 0.62, e.len * 0.92, 0.12, 0.16, mullion);
    }
  }
}

function addPunchedFacade(ring, height, floors, opts = {}) {
  const skipNz = opts.skipSouth ? 0.72 : 2;
  const glass = glassMaterial(opts.color || 0x4d6e88);
  const fh = height / Math.max(1, floors);
  for (const e of ringEdges(ring)) {
    if (opts.skipSouth && e.nz > skipNz) continue;
    if (opts.skipEdge && opts.skipEdge(e)) continue;
    if (e.len < 8) continue;
    const cols = Math.max(2, Math.floor(e.len / (opts.spacing || 4.6)));
    for (let f = 0; f < floors; f++) {
      const y = (opts.y0 || 0) + (f + 0.55) * (opts.fh || fh);
      if (y > height - 0.7 || y < 0.8) continue;
      for (let c = 0; c < cols; c++) {
        const along = ((c + 0.5) / cols - 0.5) * e.len * 0.86;
        const win = new THREE.Mesh(new THREE.BoxGeometry(opts.ww || 0.85, opts.wh || 1.15, 0.16), glass);
        win.position.set(e.mx + e.dx * along + e.nx * 0.22, y, e.mz + e.dz * along + e.nz * 0.22);
        win.quaternion.copy(new THREE.Quaternion().setFromUnitVectors(
          new THREE.Vector3(0, 0, 1),
          new THREE.Vector3(e.nx, 0, e.nz)
        ));
        scene.add(win);
      }
    }
  }
}

function buildArchGeometry(side) {
  const N = 64;
  const pts = [];
  for (let i = 0; i <= N; i++) {
    const t = i / N;
    const ang = t * Math.PI * 0.5;
    // Quarter-ellipse wall: wide base, tip stays apart so the gate reads as two stone walls.
    const radial = 8.4 + 8.2 * Math.cos(ang);
    const y = 0.35 + 10.2 * Math.sin(ang);
    const z = -0.2 * t;
    pts.push(new THREE.Vector3(side * radial, y, z));
  }
  const positions = [];
  const indices = [];
  const C = 4;
  for (let i = 0; i <= N; i++) {
    const t = i / N;
    const prev = pts[Math.max(0, i - 1)];
    const next = pts[Math.min(N, i + 1)];
    const tan = new THREE.Vector3().subVectors(next, prev).normalize();
    let nrm = new THREE.Vector3(-tan.y, tan.x, 0);
    if (nrm.lengthSq() < 1e-8) nrm.set(1, 0, 0);
    nrm.normalize();
    const bin = new THREE.Vector3().crossVectors(tan, nrm).normalize();
    // Rectangular section: a curved stone wall, not a round tube.
    const ht = 1.9 * (1 - t * 0.04);
    const hd = 3.35 * (1 - t * 0.03);
    const profile = [[ht, hd], [ht, -hd], [-ht, -hd], [-ht, hd]];
    for (let k = 0; k < C; k++) {
      const [ox, oy] = profile[k];
      const v = pts[i].clone().addScaledVector(nrm, ox).addScaledVector(bin, oy);
      positions.push(v.x, v.y, v.z);
    }
  }
  for (let i = 0; i < N; i++) {
    for (let k = 0; k < C; k++) {
      const k2 = (k + 1) % C;
      const a = i * C + k;
      const b = i * C + k2;
      const c = (i + 1) * C + k2;
      const d = (i + 1) * C + k;
      indices.push(a, d, b, b, d, c);
    }
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
  geo.setIndex(indices);
  geo.computeVertexNormals();
  return geo;
}

function makeInscriptionTexture() {
  const c = document.createElement('canvas');
  c.width = 1024;
  c.height = 512;
  const g = c.getContext('2d');
  g.fillStyle = '#d8d4cc';
  g.fillRect(0, 0, 1024, 512);
  for (let i = 0; i < 1800; i++) {
    const v = 186 + Math.random() * 40;
    g.fillStyle = `rgba(${v},${v - 3},${v - 8},0.22)`;
    g.fillRect(Math.random() * 1024, Math.random() * 512, 2, 2);
  }
  g.strokeStyle = '#7a3030';
  g.lineWidth = 12;
  g.beginPath();
  g.arc(512, 250, 74, 0, Math.PI * 2);
  g.stroke();
  g.lineWidth = 5;
  g.beginPath();
  g.arc(512, 250, 46, 0, Math.PI * 2);
  g.stroke();
  g.fillStyle = '#8a3838';
  g.beginPath();
  g.arc(512, 250, 9, 0, Math.PI * 2);
  g.fill();
  // Soft dark washes mark where lettering sits in the still. Glyphs are not legible, so none are drawn.
  g.fillStyle = 'rgba(48, 34, 32, 0.42)';
  for (const cx of [250, 774]) {
    g.beginPath();
    g.ellipse(cx, 268, 130, 26, -0.08, 0, Math.PI * 2);
    g.fill();
    g.beginPath();
    g.ellipse(cx, 214, 96, 14, 0.05, 0, Math.PI * 2);
    g.fill();
  }
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function addRoofPair(frame, l0, s0, y0, l1, s1, y1, l2, s2, y2, l3, s3, y3, topMat, underMat) {
  const quad = [
    framePoint(frame, l0, s0, y0),
    framePoint(frame, l1, s1, y1),
    framePoint(frame, l2, s2, y2),
    framePoint(frame, l3, s3, y3),
  ];
  addQuad(quad, topMat);
  addQuad(quad.map((p) => new THREE.Vector3(p.x, p.y - 0.28, p.z)), underMat);
}

function addFoldedRoof(ring, baseH, roof) {
  const frame = planFrame(ring);
  const bays = Math.max(4, Math.round(frame.len / 12.5));
  const bay = frame.len / bays;
  const pitch = ((Math.max(roof?.pitchDeg || 18, 20)) * Math.PI) / 180;
  const rise = Math.tan(pitch) * (bay / 2);
  const topMat = pvMaterial(Math.max(6, Math.round(bay / 2.1)), Math.max(4, Math.round(frame.wid / 3.2)));
  const underMat = mat(0x9aa3a8, { roughness: 0.92, side: THREE.DoubleSide });
  const s0 = frame.minS - 0.85;
  const s1 = frame.maxS + 0.85;
  for (let i = 0; i < bays; i++) {
    const lA = frame.minL + i * bay;
    const lB = lA + bay;
    const lM = (lA + lB) / 2;
    const e0 = i === 0 ? lA - 0.6 : lA;
    const e1 = i === bays - 1 ? lB + 0.6 : lB;
    addRoofPair(frame, e0, s0, baseH, lM, s0, baseH + rise, lM, s1, baseH + rise, e0, s1, baseH, topMat, underMat);
    addRoofPair(frame, lM, s0, baseH + rise, e1, s0, baseH, e1, s1, baseH, lM, s1, baseH + rise, topMat, underMat);
    const cap = new THREE.Mesh(new THREE.BoxGeometry(0.28, 0.18, frame.wid + 1.6), mat(0xe7e8ea, { roughness: 0.7 }));
    const mid = framePoint(frame, lM, (frame.minS + frame.maxS) / 2, baseH + rise + 0.12);
    cap.position.copy(mid);
    cap.quaternion.copy(new THREE.Quaternion().setFromRotationMatrix(new THREE.Matrix4().makeBasis(
      new THREE.Vector3(frame.long[0], 0, frame.long[1]),
      new THREE.Vector3(0, 1, 0),
      new THREE.Vector3(frame.short[0], 0, frame.short[1])
    )));
    scene.add(cap);
  }
  const fasciaMat = mat(0xe4e2da, { roughness: 0.78 });
  const yaw = new THREE.Quaternion().setFromRotationMatrix(new THREE.Matrix4().makeBasis(
    new THREE.Vector3(frame.long[0], 0, frame.long[1]),
    new THREE.Vector3(0, 1, 0),
    new THREE.Vector3(frame.short[0], 0, frame.short[1])
  ));
  for (const s of [frame.minS - 0.55, frame.maxS + 0.55]) {
    const fascia = new THREE.Mesh(new THREE.BoxGeometry(frame.len + 1.4, 0.42, 0.32), fasciaMat);
    fascia.position.copy(framePoint(frame, (frame.minL + frame.maxL) / 2, s, baseH + 0.12));
    fascia.quaternion.copy(yaw);
    fascia.castShadow = true;
    scene.add(fascia);
  }
}

function addPitchLines(cx, cz, cos, sin, halfL, halfW) {
  const y = 0.1;
  const color = 0xf3f5f2;
  const line = (x1, z1, x2, z2, width = 0.16) => {
    const wx1 = cx + x1 * cos - z1 * sin;
    const wz1 = cz + x1 * sin + z1 * cos;
    const wx2 = cx + x2 * cos - z2 * sin;
    const wz2 = cz + x2 * sin + z2 * cos;
    const dx = wx2 - wx1;
    const dz = wz2 - wz1;
    const len = Math.hypot(dx, dz);
    if (len < 0.05) return;
    const mesh = new THREE.Mesh(
      new THREE.PlaneGeometry(width, len),
      new THREE.MeshStandardMaterial({ color, roughness: 1 })
    );
    mesh.rotation.x = -Math.PI / 2;
    mesh.position.set((wx1 + wx2) / 2, y, (wz1 + wz2) / 2);
    mesh.rotation.z = -Math.atan2(dx, dz);
    scene.add(mesh);
  };
  line(-halfW, -halfL, halfW, -halfL);
  line(-halfW, halfL, halfW, halfL);
  line(-halfW, -halfL, -halfW, halfL);
  line(halfW, -halfL, halfW, halfL);
  line(-halfW, 0, halfW, 0);
  const ring = new THREE.Mesh(
    new THREE.RingGeometry(9.15, 9.32, 56),
    new THREE.MeshStandardMaterial({ color, side: THREE.DoubleSide, roughness: 1 })
  );
  ring.rotation.x = -Math.PI / 2;
  ring.position.set(cx, y + 0.002, cz);
  scene.add(ring);
  for (const end of [-1, 1]) {
    for (const [depth, width] of [[16.5, 40.32], [5.5, 18.32]]) {
      const zNear = end * halfL;
      const zFar = end * (halfL - depth);
      const x = width / 2;
      line(-x, zNear, x, zNear);
      line(-x, zNear, -x, zFar);
      line(x, zNear, x, zFar);
      line(-x, zFar, x, zFar);
    }
  }
}

function addStandCanopy(cx, cz, cos, sin, yaw, lx, lz, segLen) {
  // frame-05：中间罩棚是一排白色尖顶，不是单个双坡。尖顶个数按静帧估。
  const peaks = 5;
  const half = 7.2;
  const y0 = 4.15;
  const rise = 2.05;
  const white = mat(0xf7f8fa, { roughness: 0.42, metalness: 0.04, side: THREE.DoubleSide });
  const toW = (localX, y, localZ) => new THREE.Vector3(
    cx + localX * cos - localZ * sin,
    y,
    cz + localX * sin + localZ * cos
  );
  const span = segLen + 1.4;
  const seg = span / peaks;
  const zStart = -span / 2;
  for (let i = 0; i < peaks; i++) {
    const zA = zStart + i * seg;
    const zB = zA + seg;
    const zM = (zA + zB) / 2;
    addQuad([
      toW(lx - half, y0, lz + zA),
      toW(lx + half, y0, lz + zA),
      toW(lx + half, y0 + rise, lz + zM),
      toW(lx - half, y0 + rise, lz + zM),
    ], white);
    addQuad([
      toW(lx - half, y0 + rise, lz + zM),
      toW(lx + half, y0 + rise, lz + zM),
      toW(lx + half, y0, lz + zB),
      toW(lx - half, y0, lz + zB),
    ], white);
  }
  for (const oz of [-segLen * 0.32, 0, segLen * 0.32]) {
    const post = new THREE.Mesh(
      new THREE.CylinderGeometry(0.12, 0.15, y0 - 0.35, 6),
      mat(0xd5d8dc, { metalness: 0.35 })
    );
    const tlz = lz + oz;
    post.position.set(cx + (lx - 1.2) * cos - tlz * sin, (y0 - 0.35) / 2, cz + (lx - 1.2) * sin + tlz * cos);
    scene.add(post);
  }
}

function addEventTent(x, z, color) {
  const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.06, 2.1, 5), mat(0xf2f2f2));
  pole.position.set(x, 1.05, z);
  scene.add(pole);
  const top = new THREE.Mesh(new THREE.ConeGeometry(1.7, 0.7, 4), mat(color, { roughness: 0.7 }));
  top.position.set(x, 2.35, z);
  top.rotation.y = Math.PI / 8;
  scene.add(top);
}

function addAnnexMassing(b) {
  const H = b.height || 16.5;
  // frame-07：浅灰混凝土、横向玻璃带，屋顶光伏绕开中间一排白色室外机。
  extrudeBetween(b.footprint, 0.05, 2.2, mat(0x8d9298, { roughness: 0.88 }), null);
  const body = extrudeBetween(b.footprint, 2.2, H, mat(0xd9dce0, { roughness: 0.84 }), b);
  const ribbon = glassMaterial(0x24384a);
  const frameMat = mat(0xe7e8e6, { roughness: 0.72 });
  const floors = Math.max(3, (b.levels || 5) - 1);
  const punched = glassMaterial(0x3d5c72);
  for (const e of ringEdges(b.footprint)) {
    if (e.len < 12) continue;
    // frame-03：朝东的长边是点窗。朝湖、朝图书馆的几面仍按 frame-07 留横向玻璃带。
    if (e.nx > 0.85) {
      const pCols = Math.max(8, Math.round(e.len / 3.6));
      const pFloors = 4;
      for (let f = 0; f < pFloors; f++) {
        const y = 3.4 + f * 3.05;
        for (let c = 0; c < pCols; c++) {
          const along = ((c + 0.5) / pCols - 0.5) * e.len * 0.9;
          placeBox(e, along, 0.08, y, 1.35, 1.15, 0.22, frameMat);
          placeBox(e, along, 0.16, y, 1.05, 0.9, 0.12, punched);
        }
      }
      placeBox(e, 0, 0.12, H + 0.45, e.len, 0.9, 0.42, mat(0xe4e6e4, { roughness: 0.8 }));
      continue;
    }
    const cols = Math.max(5, Math.round(e.len / 2.8));
    for (let f = 0; f < floors; f++) {
      const y = 2.6 + (f + 0.45) * ((H - 3.2) / floors);
      const wh = Math.min(1.05, (H - 3.2) / floors * 0.42);
      placeBox(e, 0, 0.1, y, e.len * 0.88, wh, 0.08, ribbon);
      for (let c = 0; c <= cols; c++) {
        const along = (c / cols - 0.5) * e.len * 0.88;
        placeBox(e, along, 0.18, y, 0.08, wh * 1.05, 0.12, frameMat);
      }
      placeBox(e, 0, 0.16, y - wh * 0.62, e.len * 0.92, 0.14, 0.22, frameMat);
    }
    placeBox(e, 0, 0.12, H + 0.45, e.len, 0.9, 0.42, mat(0xe4e6e4, { roughness: 0.8 }));
  }
  const south = southFacade(b.footprint);
  for (let s = 0; s < 6; s++) {
    placeBox(
      south,
      0,
      0.7 + s * 0.7,
      0.16 + s * 0.16,
      Math.min(12, south.len * 0.34),
      0.18,
      0.7,
      mat(0xe4e6e2, { roughness: 0.88 })
    );
  }
  for (const e of ringEdges(b.footprint)) {
    if (e.len < 14) continue;
    placeBox(e, 0, 0.85, 0.42, e.len * 0.9, 0.65, 0.85, mat(0x8a2430, { roughness: 1 }));
  }
  addFlatPv(b.footprint, H, { pv: true, pvCoverage: 0.62 });
  const c = ringBounds(b.footprint);
  const unitMat = mat(0xe7eaee, { metalness: 0.2, roughness: 0.45 });
  const fanMat = mat(0x2c3136);
  for (let i = 0; i < 12; i++) {
    const col = i % 6;
    const row = Math.floor(i / 6);
    const unit = new THREE.Mesh(new THREE.BoxGeometry(2.2, 1.25, 1.8), unitMat);
    unit.position.set(c.cx - 6.2 + col * 2.5, H + 0.75, c.cz + row * 2.3);
    unit.castShadow = true;
    scene.add(unit);
    const fan = new THREE.Mesh(new THREE.CylinderGeometry(0.48, 0.48, 0.14, 10), fanMat);
    fan.position.set(unit.position.x, H + 1.42, unit.position.z);
    scene.add(fan);
  }
  return body;
}

function addPitchedRoof(ring, baseH, roof) {
  const frame = planFrame(ring);
  const pitch = ((roof.pitchDeg || 16) * Math.PI) / 180;
  const rise = Math.tan(pitch) * (frame.wid / 2);
  const topMat = roof?.pv
    ? pvMaterial(Math.max(8, Math.round(frame.len / 4)), Math.max(3, Math.round(frame.wid / 5)))
    : mat(0x5c656e, { roughness: 0.75, side: THREE.DoubleSide });
  const underMat = mat(0xc5c9cc, { roughness: 0.9, side: THREE.DoubleSide });
  const l0 = frame.minL - 0.55;
  const l1 = frame.maxL + 0.55;
  const sE = frame.minS - 0.7;
  const sR = (frame.minS + frame.maxS) / 2;
  const sW = frame.maxS + 0.7;
  const yR = baseH + rise;
  addRoofPair(frame, l0, sE, baseH, l1, sE, baseH, l1, sR, yR, l0, sR, yR, topMat, underMat);
  addRoofPair(frame, l0, sR, yR, l1, sR, yR, l1, sW, baseH, l0, sW, baseH, topMat, underMat);
  const cap = new THREE.Mesh(new THREE.BoxGeometry(frame.len + 1.2, 0.2, 0.35), mat(0xd5d8dc));
  cap.position.copy(framePoint(frame, (frame.minL + frame.maxL) / 2, sR, yR + 0.1));
  cap.quaternion.copy(new THREE.Quaternion().setFromRotationMatrix(new THREE.Matrix4().makeBasis(
    new THREE.Vector3(frame.long[0], 0, frame.long[1]),
    new THREE.Vector3(0, 1, 0),
    new THREE.Vector3(frame.short[0], 0, frame.short[1])
  )));
  scene.add(cap);
}

function addFlatPv(ring, baseH, roof) {
  if (!roof?.pv) return;
  const frame = planFrame(ring);
  const cover = roof.pvCoverage ?? 0.55;
  const inset = 1.2;
  const cols = Math.max(2, Math.round((frame.len - inset * 2) / 3.6));
  const rows = Math.max(2, Math.round((frame.wid - inset * 2) / 2.3));
  const panel = new THREE.BoxGeometry(
    Math.min(3.3, (frame.len - inset * 2) / cols * 0.86),
    0.08,
    Math.min(1.8, (frame.wid - inset * 2) / rows * 0.78)
  );
  const skin = pvMaterial(1, 1);
  const yaw = new THREE.Quaternion().setFromRotationMatrix(new THREE.Matrix4().makeBasis(
    new THREE.Vector3(frame.long[0], 0, frame.long[1]),
    new THREE.Vector3(0, 1, 0),
    new THREE.Vector3(frame.short[0], 0, frame.short[1])
  ));
  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < cols; c++) {
      if (cover < 0.32) {
        if ((r + 0.5) / rows > cover + 0.06) continue;
      } else if (cover < 0.85 && c >= Math.floor(cols * 0.4) && c < Math.ceil(cols * 0.6) && r >= Math.floor(rows * 0.32) && r < Math.ceil(rows * 0.62)) continue;
      const l = frame.minL + inset + (c + 0.5) * (frame.len - inset * 2) / cols;
      const s = frame.minS + inset + (r + 0.5) * (frame.wid - inset * 2) / rows;
      const p = framePoint(frame, l, s, baseH + 0.16);
      if (!pointInRing(p.x, p.z, ring)) continue;
      const mesh = new THREE.Mesh(panel, skin);
      mesh.position.copy(p);
      mesh.quaternion.copy(yaw);
      mesh.castShadow = true;
      scene.add(mesh);
    }
  }
}

function makeTextTexture(text, opts = {}) {
  const w = opts.w || 1024;
  const h = opts.h || 256;
  const canvas = document.createElement('canvas');
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext('2d');
  ctx.clearRect(0, 0, w, h);
  if (opts.bg) {
    ctx.fillStyle = opts.bg;
    ctx.fillRect(0, 0, w, h);
  }
  ctx.fillStyle = opts.color || '#b71c1c';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.font = opts.font || 'bold 140px "KaiTi", "STKaiti", "Songti SC", serif';
  ctx.fillText(text, w / 2, h / 2 + (opts.dy || 0));
  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.needsUpdate = true;
  return tex;
}

function addLibraryMassing(b) {
  const ring = b.footprint;
  const H = b.height || 22;
  const edge0 = southFacade(ring);
  let dx = edge0.dx;
  let dz = edge0.dz;
  if (dx < 0) {
    dx = -dx;
    dz = -dz;
  }
  const facade = {
    a: edge0.a,
    b: edge0.b,
    mx: edge0.mx,
    mz: edge0.mz,
    dx,
    dz,
    nx: edge0.nx,
    nz: edge0.nz,
    len: edge0.len,
  };
  const len = facade.len;
  const at = (u, v, y) => new THREE.Vector3(
    facade.mx + facade.dx * u + facade.nx * v,
    y,
    facade.mz + facade.dz * u + facade.nz * v
  );
  const stone = stoneMaterial(0xe7e4dc);
  const stoneDark = stoneMaterial(0xddd8d0);

  const recess = 6.2;
  const podiumTop = 4.05;
  extrudeBetween(moveEdge(ring, edge0, -recess), 0.02, podiumTop, stoneDark, b);
  extrudeBetween(ring, podiumTop, H, stone, b);

  placeBox(facade, 0, -1.05, 3.9, len * 0.96, 0.3, recess + 5.2, mat(0xd4d0c8, { roughness: 0.88 }));

  const colN = Math.max(8, Math.round(len / 7.5));
  for (let i = 0; i < colN; i++) {
    const u = ((i + 0.5) / colN - 0.5) * len * 0.9;
    if (Math.abs(u) < len * 0.07) continue;
    const col = new THREE.Mesh(new THREE.BoxGeometry(0.72, 3.65, 0.72), stone);
    const p = at(u, -0.35, 1.85);
    col.position.copy(p);
    col.castShadow = true;
    scene.add(col);
  }

  const glassH = H - 6.0;
  // 航拍里是偏蓝绿的反射玻璃，竖肋比较疏，还有几道横档。不是密的黑栅。
  const glass = placeBox(
    facade,
    0,
    0.42,
    podiumTop + 0.35 + glassH / 2,
    len * 0.9,
    glassH,
    0.22,
    mat(0x8eb6c8, { metalness: 0.28, roughness: 0.08, transparent: true, opacity: 0.78 })
  );
  glass.userData = b;
  pickables.push(glass);
  const jamb = mat(0xf6f3ec, { roughness: 0.62 });
  const gMid = podiumTop + 0.35 + glassH / 2;
  const finMat = mat(0xf3f1ec, { metalness: 0.18, roughness: 0.42 });
  placeBox(facade, len * 0.455, 0.78, gMid, 0.7, glassH + 0.4, 0.85, jamb);
  // frame-09：从南边看，幕墙西端转过角，角上是一块突出的实墙，不是侧面点窗。
  const cornerWhite = mat(0xf7f4ee, { roughness: 0.7 });
  const cornerU = -len * 0.4;
  const cornerW = Math.min(14, len * 0.16);
  placeBox(facade, cornerU, 1.15, gMid, cornerW, glassH * 0.94, 3.6, cornerWhite);
  const west = ringEdges(ring).filter((e) => e.nx < -0.55).sort((a, c) => c.len - a.len)[0];
  if (west) {
    const returnGlass = mat(0x8eb6c8, { metalness: 0.28, roughness: 0.08, transparent: true, opacity: 0.78 });
    placeBox(west, -west.len * 0.3, 0.28, gMid, west.len * 0.28, glassH * 0.9, 0.16, returnGlass);
    const returnN = 4;
    for (let i = 0; i < returnN; i++) {
      const u = -west.len * 0.3 + ((i + 0.5) / returnN - 0.5) * west.len * 0.26;
      placeBox(west, u, 0.4, gMid, 0.12, glassH * 0.86, 0.16, finMat);
    }
  }
  const finN = Math.max(8, Math.round(len / 4.6));
  const finSpan = len * 0.88;
  for (let i = 0; i < finN; i++) {
    const u = ((i + 0.5) / finN - 0.5) * finSpan;
    if (Math.abs(u - cornerU) < cornerW * 0.55) continue;
    placeBox(facade, u, 0.62, podiumTop + 0.35 + glassH / 2, 0.14, glassH * 0.96, 0.2, finMat);
  }
  for (const t of [0.22, 0.5, 0.78]) {
    placeBox(facade, 0, 0.6, podiumTop + 0.35 + glassH * t, len * 0.9, 0.12, 0.22, finMat);
  }
  placeBox(facade, 0, 0.7, podiumTop + 0.22, len * 0.92, 0.28, 0.7, mat(0xf2efe8, { roughness: 0.75 }));
  placeBox(facade, 0, 1.35, H + 0.22, len + 2.2, 0.7, 3.4, mat(0xeeeae3, { roughness: 0.8 }));
  for (const e of ringEdges(ring)) {
    if (e.nz > 0.65) continue;
    placeBox(e, 0, 0.2, H + 0.28, e.len, 0.7, 0.42, mat(0xe6e2da, { roughness: 0.82 }));
  }

  const pvGeo = new THREE.ShapeGeometry(shapeFromRing(scaleRing(ring, 0.84)));
  pvGeo.rotateX(-Math.PI / 2);
  const deck = new THREE.Mesh(pvGeo, mat(0xd9d6ce, { roughness: 0.9 }));
  deck.position.y = H + 0.36;
  scene.add(deck);
  const c = ringBounds(ring);
  const du = (c.cx - facade.mx) * facade.dx + (c.cz - facade.mz) * facade.dz;
  const dv = (c.cx - facade.mx) * facade.nx + (c.cz - facade.mz) * facade.nz;
  placeBox(
    facade,
    du,
    dv,
    H + 1.05,
    len * 0.56,
    0.7,
    Math.max(9, Math.abs(dv) * 0.62),
    mat(0xb7d4e2, { metalness: 0.05, roughness: 0.18, transparent: true, opacity: 0.78 })
  );
  placeBox(
    facade, du, dv, H + 1.72,
    len * 0.62, 0.16, Math.max(10, Math.abs(dv) * 0.7),
    mat(0xf3f1ea, { roughness: 0.65 })
  );
  const pvCols = 16;
  const pvRows = 7;
  const skyHalfU = len * 0.28;
  const skyHalfV = Math.max(4.5, Math.abs(dv) * 0.28);
  for (let r = 0; r < pvRows; r++) {
    for (let c = 0; c < pvCols; c++) {
      const u = ((c + 0.5) / pvCols - 0.5) * len * 0.9;
      const v = dv * 0.15 + (r - (pvRows - 1) / 2) * (Math.max(18, Math.abs(dv) * 0.85) / pvRows);
      if (Math.abs(u - du) < skyHalfU && Math.abs(v - dv) < skyHalfV) continue;
      placeBox(
        facade, u, v, H + 0.5,
        (len * 0.9) / pvCols * 0.86,
        0.07,
        Math.max(18, Math.abs(dv) * 0.85) / pvRows * 0.82,
        pvMaterial(1, 1)
      );
    }
  }
  const sign = new THREE.Mesh(
    new THREE.PlaneGeometry(Math.min(36, len * 0.5), 3.4),
    new THREE.MeshStandardMaterial({
      map: makeTextTexture('贺田图书馆', {
        w: 1280,
        h: 256,
        color: '#ffffff',
        font: 'bold 168px "WenQuanYi Micro Hei", "Droid Sans Fallback", sans-serif',
      }),
      transparent: true,
      alphaTest: 0.2,
      depthWrite: false,
      roughness: 0.45,
      metalness: 0.05,
    })
  );
  sign.position.copy(at(0, 0.95, podiumTop + glassH * 0.34));
  sign.quaternion.copy(edgeQuat(facade));
  scene.add(sign);

  const steps = 10;
  const stairW = len * 0.24;
  const gap = len * 0.18;
  for (let s = 0; s < steps; s++) {
    const v = 4.2 + (steps - 1 - s) * 1.05;
    const y = 0.22 + s * 0.34;
    for (const side of [-1, 1]) {
      const u = side * (gap / 2 + stairW / 2);
      const step = new THREE.Mesh(new THREE.BoxGeometry(stairW, 0.28, 1.12), mat(0xe6e2d8, { roughness: 0.88 }));
      step.position.copy(at(u, v, y));
      step.quaternion.copy(edgeQuat(facade));
      step.castShadow = true;
      scene.add(step);
    }
  }
  const inscrW = len * 0.16;
  const inscr = [
    at(-inscrW / 2, 12.6, 0.4),
    at(inscrW / 2, 12.6, 0.4),
    at(inscrW / 2, 3.5, 3.7),
    at(-inscrW / 2, 3.5, 3.7),
  ];
  const inscrMat = new THREE.MeshStandardMaterial({
    map: makeInscriptionTexture(),
    roughness: 0.9,
    side: THREE.DoubleSide,
  });
  addQuad(inscr, inscrMat);
  addQuad(inscr.map((p) => new THREE.Vector3(p.x, p.y - 0.18, p.z)), mat(0xc2beb6, { side: THREE.DoubleSide }));
  placeBox(facade, 0, 15.2, 0.42, len * 0.62, 0.55, 1.15, mat(0x2d6834, { roughness: 1 }));

  const umbN = 7;
  for (let i = 0; i < umbN; i++) {
    const u = (i - (umbN - 1) / 2) * (len * 0.105);
    const p = at(u, 2.15, 0);
    const table = new THREE.Mesh(new THREE.CylinderGeometry(0.48, 0.48, 0.08, 12), mat(0xd8d4cc));
    table.position.set(p.x, 4.35, p.z);
    scene.add(table);
    const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.045, 0.05, 2.15, 6), mat(0x8d7358));
    pole.position.set(p.x, 5.4, p.z);
    scene.add(pole);
    const umb = new THREE.Mesh(new THREE.ConeGeometry(1.85, 0.48, 12), mat(0x9a6840, { roughness: 0.7 }));
    umb.position.set(p.x, 6.55, p.z);
    umb.castShadow = true;
    scene.add(umb);
    for (const [ou, ov] of [[0.7, 0.45], [-0.7, 0.45], [0.7, -0.45], [-0.7, -0.45]]) {
      const chair = new THREE.Mesh(new THREE.BoxGeometry(0.38, 0.42, 0.38), mat(0x2f3338));
      const cp = at(u + ou, 2.15 + ov, 4.3);
      chair.position.copy(cp);
      scene.add(chair);
    }
  }

  addPunchedFacade(ring, H, 4, {
    skipSouth: true,
    skipEdge: (e) => e.nx < -0.55,
    y0: 5.2,
    fh: 3.5,
    spacing: 7.5,
    ww: 0.7,
    wh: 0.85,
    color: 0x5d7e96,
  });

  const lotusMap = textures().lotus;
  const lotus = new THREE.Mesh(
    new THREE.PlaneGeometry(len * 1.2, 26),
    new THREE.MeshStandardMaterial({ map: lotusMap, roughness: 1 })
  );
  const lp = at(0, 20, 0.12);
  lotus.position.set(lp.x, 0.12, lp.z);
  lotus.rotation.x = -Math.PI / 2;
  lotus.receiveShadow = true;
  scene.add(lotus);

  addTree(at(-len * 0.58, 9, 0).x, at(-len * 0.58, 9, 0).z, { h: 8 });
  addTree(at(len * 0.58, 8, 0).x, at(len * 0.58, 8, 0).z, { h: 7.2 });
  addTree(at(-len * 0.48, 16, 0).x, at(-len * 0.48, 16, 0).z, { h: 6.4 });
  addTree(at(len * 0.5, 15, 0).x, at(len * 0.5, 15, 0).z, { h: 6.8 });
  for (let i = 0; i < 5; i++) {
    const u = (i / 4 - 0.5) * len * 0.7;
    addTree(at(u, 22, 0).x, at(u, 22, 0).z, { h: 5.5 + (i % 3) * 0.8, color: 0x2f6a34 });
  }
  return glass;
}

function addGymHall(b) {
  const H = b.height || 14;
  const edge0 = southFacade(b.footprint);
  const facade = {
    mx: edge0.mx,
    mz: edge0.mz,
    dx: edge0.dx < 0 ? -edge0.dx : edge0.dx,
    dz: edge0.dx < 0 ? -edge0.dz : edge0.dz,
    nx: edge0.nx,
    nz: edge0.nz,
    len: edge0.len,
  };
  const body = addExtruded(b.footprint, H, 0xc5c6c2, b);
  const len = facade.len;
  const c = ringBounds(b.footprint);
  const dv = (c.cx - facade.mx) * facade.nx + (c.cz - facade.mz) * facade.nz;

  const stairW = Math.min(len * 0.28, 16);
  const steps = 20;
  const run = 0.55;
  const treadMat = mat(0xe4e0d6, { roughness: 0.86 });
  const riserMat = mat(0xb7b2a6, { roughness: 0.9 });
  for (let s = 0; s < steps; s++) {
    const out = 1.1 + s * run;
    const y = 0.12 + s * 0.16;
    placeBox(facade, 0, out, y, stairW, 0.14, run * 0.92, s % 2 ? riserMat : treadMat);
  }
  // 台阶两侧是灌木床，不是实心墙。红褐和黄绿来自体育馆正面航拍，株数没有数。
  for (const side of [-1, 1]) {
    const u = side * (stairW * 0.5 + 3.1);
    placeBox(facade, u, 7.2, 0.28, 4.2, 0.35, 16.5, mat(0xc8c4ba, { roughness: 0.9 }));
    placeBox(facade, u, 7.2, 0.72, 4.6, 0.7, 15.2, mat(0x5c2844, { roughness: 1 }));
    placeBox(facade, u, 7.6, 1.15, 3.6, 0.32, 8.4, mat(0xc6d24a, { roughness: 1 }));
    placeBox(facade, u + side * 3.6, 8.4, 0.38, 2.4, 0.45, 14, mat(0x3d6e3a, { roughness: 1 }));
  }
  placeBox(facade, 0, 0.2, H * 0.5, len * 0.96, 0.55, 0.7, mat(0xe7e9eb, { roughness: 0.86 }));

  const bandH = H * 0.34;
  const bandY = H * 0.68;
  placeBox(facade, 0, 0.28, bandY, len * 0.94, bandH, 0.16, glassMaterial(0x3e7590));
  const mullN = Math.max(10, Math.round(len / 4.8));
  const mullMat = mat(0xe7e4dc, { metalness: 0.12, roughness: 0.45 });
  for (let i = 0; i < mullN; i++) {
    const u = ((i + 0.5) / mullN - 0.5) * len * 0.92;
    placeBox(facade, u, 0.4, bandY, 0.1, bandH * 0.96, 0.2, mullMat);
  }
  for (const t of [0.28, 0.62]) {
    placeBox(facade, 0, 0.38, bandY + (t - 0.5) * bandH, len * 0.94, 0.1, 0.18, mullMat);
  }
  // frame-04：挑檐下面是通长玻璃门面，中间有几樘门挺，不是一排小窗。
  const lowY = H * 0.26;
  const lowH = H * 0.28;
  placeBox(facade, 0, 0.06, lowY, len * 0.9, lowH, 0.1, glassMaterial(0x314e68));
  for (let i = 0; i < 8; i++) {
    const u = ((i + 0.5) / 8 - 0.5) * len * 0.55;
    placeBox(facade, u, 0.16, lowY, 0.1, lowH * 0.96, 0.14, mullMat);
  }
  for (let i = 0; i < 4; i++) {
    placeBox(facade, (i - 1.5) * (len * 0.1), 0.55, H * 0.5, 1.15, 0.48, 0.38, mat(0xd8dce0, { roughness: 0.55 }));
  }

  for (const e of ringEdges(b.footprint)) {
    if (Math.abs(e.nz) > 0.75) continue;
    for (let s = 0; s < 8; s++) {
      placeBox(e, (s - 3.5) * 1.15, 1.15, 0.18 + s * 0.45, 2.2, 0.2, 0.95, mat(0xb7bec6));
    }
  }

  placeBox(facade, -len * 0.18, dv * 0.32, H + 0.22, len * 0.3, 0.12, Math.abs(dv) * 0.42, pvMaterial(3, 2));
  placeBox(facade, len * 0.18, dv * 0.32, H + 0.22, len * 0.3, 0.12, Math.abs(dv) * 0.42, pvMaterial(3, 2));
  placeBox(facade, 0, dv * 0.78, H + 0.1, len * 0.86, 0.08, Math.abs(dv) * 0.48, mat(0xb0ada6, { roughness: 0.94 }));
  placeBox(facade, 0, 1.15, H + 0.28, len + 1.2, 0.55, 2.4, mat(0xd5d8da));
  for (const e of ringEdges(b.footprint)) {
    if (e.nz > 0.72) continue;
    const nPier = Math.max(3, Math.round(e.len / 8));
    for (let i = 0; i < nPier; i++) {
      const u = ((i + 0.5) / nPier - 0.5) * e.len * 0.86;
      placeBox(e, u, 0.28, H * 0.52, 0.42, H * 0.9, 0.38, mat(0xd8dad6, { roughness: 0.8 }));
    }
  }

  addTree(facade.mx + facade.dx * (-len * 0.62) + facade.nx * 10, facade.mz + facade.dz * (-len * 0.62) + facade.nz * 10, { h: 8 });
  addTree(facade.mx + facade.dx * (len * 0.62) + facade.nx * 11, facade.mz + facade.dz * (len * 0.62) + facade.nz * 11, { h: 7 });
  return body;
}

function addLakeTower(b) {
  const bounds = ringBounds(b.footprint);
  const floors = b.levels || 12;
  const H = b.height || 43;
  const podiumH = 6.2;
  const crown = 4.2;
  const crownBase = H - crown;

  const podium = new THREE.Mesh(
    new THREE.BoxGeometry(bounds.w * 1.02, podiumH, bounds.d * 1.04),
    mat(0xe0e3e6, { roughness: 0.86 })
  );
  podium.position.set(bounds.cx, podiumH / 2, bounds.cz);
  podium.userData = b;
  podium.castShadow = true;
  scene.add(podium);
  pickables.push(podium);
  const awning = new THREE.Mesh(new THREE.BoxGeometry(bounds.w * 0.48, 0.22, 3.6), mat(0xd5dadf));
  awning.position.set(bounds.cx, 3.3, bounds.maxZ + 1.2);
  scene.add(awning);
  // frame-11：塔身没有占满轮廓，南侧留出一块混凝土屋面，上面是浅色分格，没有光伏。
  const shaftD = bounds.d * 0.72;
  const shaftZ = bounds.cz - bounds.d * 0.12;
  const apronNorth = shaftZ + shaftD / 2 + 0.2;
  const apronSouth = bounds.maxZ - 0.25;
  const apronD = Math.max(3.2, apronSouth - apronNorth);
  const apronZ = (apronNorth + apronSouth) / 2;
  const deck = new THREE.Mesh(
    new THREE.BoxGeometry(bounds.w * 0.94, 0.08, apronD),
    mat(0xb4b0a8, { roughness: 0.96 })
  );
  deck.position.set(bounds.cx, podiumH + 0.02, apronZ);
  scene.add(deck);
  const gridMat = mat(0xf4f5f2, { roughness: 0.85 });
  const gridN = 6;
  for (let i = 0; i < gridN; i++) {
    const t = i / (gridN - 1) - 0.5;
    const lineA = new THREE.Mesh(new THREE.BoxGeometry(bounds.w * 0.86, 0.04, 0.1), gridMat);
    lineA.position.set(bounds.cx, podiumH + 0.08, apronZ + t * apronD * 0.86);
    scene.add(lineA);
    const lineB = new THREE.Mesh(new THREE.BoxGeometry(0.1, 0.04, apronD * 0.9), gridMat);
    lineB.position.set(bounds.cx + t * bounds.w * 0.82, podiumH + 0.08, apronZ);
    scene.add(lineB);
  }
  for (const side of [-1, 1]) {
    const hedge = new THREE.Mesh(new THREE.BoxGeometry(bounds.w * 0.72, 0.75, 1.15), mat(0x8a2f3c, { roughness: 1 }));
    hedge.position.set(bounds.cx, 0.4, bounds.cz + side * (bounds.d * 0.58));
    scene.add(hedge);
  }
  // frame-11：裙房外墙也是浅色窗格，不是一整块素墙。列数按画面估。
  const podiumGlass = glassMaterial(0x7f9aab);
  const podiumFrame = mat(0xd8d6ce, { roughness: 0.74 });
  const addPodiumFace = (axis, face, span, cols) => {
    for (let r = 0; r < 2; r++) {
      const y = 1.4 + r * 2.3;
      for (let c = 0; c < cols; c++) {
        const t = ((c + 0.5) / cols - 0.5) * span * 0.84;
        const ww = (span * 0.84) / cols * 0.66;
        const win = new THREE.Mesh(
          new THREE.BoxGeometry(axis === 'z' ? ww : 0.1, 1.28, axis === 'z' ? 0.1 : ww),
          podiumGlass
        );
        if (axis === 'z') win.position.set(bounds.cx + t, y, face);
        else win.position.set(face, y, bounds.cz + t);
        scene.add(win);
      }
      const band = new THREE.Mesh(
        new THREE.BoxGeometry(axis === 'z' ? span * 0.88 : 0.1, 0.1, axis === 'z' ? 0.1 : span * 0.88),
        podiumFrame
      );
      if (axis === 'z') band.position.set(bounds.cx, y + 0.78, face);
      else band.position.set(face, y + 0.78, bounds.cz);
      scene.add(band);
    }
  };
  addPodiumFace('z', bounds.cz + bounds.d * 0.52 + 0.08, bounds.w, 6);
  addPodiumFace('x', bounds.cx + bounds.w * 0.51 + 0.08, bounds.d * 0.72, 4);
  addPodiumFace('x', bounds.cx - bounds.w * 0.51 - 0.08, bounds.d * 0.72, 4);

  const solidH = crownBase - podiumH;
  const leftW = bounds.w * 0.34;
  const left = new THREE.Mesh(
    new THREE.BoxGeometry(leftW, solidH, shaftD),
    mat(0xe6e4de, { roughness: 0.82 })
  );
  left.position.set(bounds.cx - bounds.w * 0.32, podiumH + solidH / 2, shaftZ);
  left.userData = b;
  left.castShadow = true;
  scene.add(left);
  pickables.push(left);

  const rows = Math.max(8, floors - 1);
  const cols = 4;
  const frontZ = shaftZ + shaftD / 2 + 0.06;
  const floorH = solidH / rows;
  // frame-10：浅色一侧是凹进的窗格，上段窗洞里有室外机，不是贴在墙面上的小窗。
  const recess = 0.48;
  const jambMat = mat(0xd2d0c8, { roughness: 0.78 });
  const bayW = leftW * 0.2;
  const winH = floorH * 0.58;
  const acMat = mat(0xe8eaec, { roughness: 0.5 });
  for (let f = 1; f < rows; f++) {
    const y = podiumH + (f + 0.5) * floorH;
    for (let i = 0; i < cols; i++) {
      const x = bounds.cx - bounds.w * 0.32 + (i - (cols - 1) / 2) * leftW * 0.22;
      const win = new THREE.Mesh(
        new THREE.BoxGeometry(bayW * 0.78, winH, 0.08),
        glassMaterial(0x6a849c)
      );
      win.position.set(x, y, frontZ - 0.04);
      scene.add(win);
      for (const s of [-1, 1]) {
        const cheek = new THREE.Mesh(new THREE.BoxGeometry(0.07, winH, recess), jambMat);
        cheek.position.set(x + s * bayW * 0.42, y, frontZ + recess * 0.32);
        scene.add(cheek);
      }
      const head = new THREE.Mesh(new THREE.BoxGeometry(bayW * 0.92, 0.07, recess), jambMat);
      head.position.set(x, y + winH / 2, frontZ + recess * 0.32);
      scene.add(head);
      const sill = head.clone();
      sill.position.y = y - winH / 2;
      scene.add(sill);
      if (f > rows * 0.4 && (i + f) % 3 === 0) {
        const unit = new THREE.Mesh(new THREE.BoxGeometry(bayW * 0.4, 0.34, 0.26), acMat);
        unit.position.set(x, y - winH * 0.16, frontZ + 0.1);
        scene.add(unit);
      }
    }
  }
  // frame-11：浅色塔身落到裙房屋面处是一樘玻璃门，不是又一排小窗。
  const lobby = new THREE.Mesh(
    new THREE.BoxGeometry(leftW * 0.7, floorH * 0.82, 0.08),
    glassMaterial(0x8eb4c4)
  );
  lobby.position.set(bounds.cx - bounds.w * 0.32, podiumH + floorH * 0.46, frontZ + 0.02);
  scene.add(lobby);
  const lobbyHead = new THREE.Mesh(new THREE.BoxGeometry(leftW * 0.74, 0.12, 0.36), jambMat);
  lobbyHead.position.set(bounds.cx - bounds.w * 0.32, podiumH + floorH * 0.9, frontZ + 0.12);
  scene.add(lobbyHead);

  const rightW = bounds.w * 0.64;
  const right = new THREE.Mesh(
    new THREE.BoxGeometry(rightW, solidH, shaftD),
    mat(0x5c656e, { roughness: 0.62, metalness: 0.06 })
  );
  right.position.set(bounds.cx + bounds.w * 0.16, podiumH + solidH / 2, shaftZ);
  right.userData = b;
  right.castShadow = true;
  scene.add(right);
  pickables.push(right);

  const rightGlass = mat(0x4d6270, { metalness: 0.28, roughness: 0.28 });
  const spandrel = mat(0xd5d8dc, { roughness: 0.7 });
  for (let f = 0; f < rows; f++) {
    const y = podiumH + (f + 0.42) * floorH;
    const win = new THREE.Mesh(new THREE.BoxGeometry(rightW * 0.9, floorH * 0.55, 0.12), rightGlass);
    win.position.set(bounds.cx + bounds.w * 0.16, y, frontZ - 0.45);
    scene.add(win);
    const band = new THREE.Mesh(new THREE.BoxGeometry(rightW * 0.94, floorH * 0.22, 0.2), spandrel);
    band.position.set(bounds.cx + bounds.w * 0.16, podiumH + (f + 0.92) * floorH, frontZ + 0.08);
    scene.add(band);
  }
  const ribs = 7;
  for (let i = 0; i < ribs; i++) {
    const u = (i + 0.5) / ribs - 0.5;
    const rib = new THREE.Mesh(
      new THREE.BoxGeometry(0.72, solidH * 0.98, 1.15),
      mat(0x3e4650, { roughness: 0.5, metalness: 0.1 })
    );
    rib.position.set(
      bounds.cx + bounds.w * 0.16 + u * rightW * 0.88,
      podiumH + solidH / 2,
      frontZ + 0.32
    );
    rib.castShadow = true;
    scene.add(rib);
  }
  for (let f = 2; f < rows; f += 3) {
    const unit = new THREE.Mesh(new THREE.BoxGeometry(0.85, 0.48, 0.42), mat(0xd8dce0, { roughness: 0.55 }));
    unit.position.set(
      bounds.cx + bounds.w * 0.34,
      podiumH + (f + 0.45) * floorH,
      frontZ + 0.15
    );
    scene.add(unit);
  }

  const joint = new THREE.Mesh(new THREE.BoxGeometry(0.28, solidH, 0.4), mat(0xd5d8dc));
  joint.position.set(bounds.cx - bounds.w * 0.15, podiumH + solidH / 2, frontZ);
  scene.add(joint);

  const postH = crown + 0.3;
  const postMatL = mat(0xe6e4de, { roughness: 0.75 });
  const postMatR = mat(0xc5ccd2, { roughness: 0.6, metalness: 0.06 });
  for (let i = 0; i < 8; i++) {
    const u = i / 7 - 0.5;
    const postMat = u < -0.12 ? postMatL : postMatR;
    for (const fz of [-0.46, 0.46]) {
      const post = new THREE.Mesh(new THREE.BoxGeometry(0.32, postH, 0.32), postMat);
      post.position.set(bounds.cx + u * bounds.w * 0.92, crownBase + postH / 2, bounds.cz + fz * bounds.d);
      post.castShadow = true;
      scene.add(post);
    }
  }
  for (let i = 1; i < 5; i++) {
    const v = i / 5 - 0.5;
    for (const fx of [-0.46, 0.46]) {
      const post = new THREE.Mesh(new THREE.BoxGeometry(0.32, postH, 0.32), fx < 0 ? postMatL : postMatR);
      post.position.set(bounds.cx + fx * bounds.w, crownBase + postH / 2, bounds.cz + v * bounds.d * 0.9);
      scene.add(post);
    }
  }
  const beamY = H + 0.15;
  const beamMat = mat(0xc8ced4, { roughness: 0.65 });
  const beamNS = (zOff, lenX) => {
    const beam = new THREE.Mesh(new THREE.BoxGeometry(lenX, 0.28, 0.28), beamMat);
    beam.position.set(bounds.cx, beamY, bounds.cz + zOff);
    scene.add(beam);
  };
  beamNS(bounds.d * 0.46, bounds.w * 0.96);
  beamNS(-bounds.d * 0.46, bounds.w * 0.96);
  for (const xOff of [-bounds.w * 0.46, bounds.w * 0.46]) {
    const beam = new THREE.Mesh(new THREE.BoxGeometry(0.28, 0.28, bounds.d * 0.96), beamMat);
    beam.position.set(bounds.cx + xOff, beamY, bounds.cz);
    scene.add(beam);
  }
  for (const u of [-0.22, 0.22]) {
    const rafter = new THREE.Mesh(new THREE.BoxGeometry(0.22, 0.18, bounds.d * 0.9), beamMat);
    rafter.position.set(bounds.cx + u * bounds.w, beamY - 0.02, bounds.cz);
    scene.add(rafter);
  }
  return right;
}

function offsetEdgeQuad(edge, d0, d1) {
  const p = (pt, d) => [pt[0] + edge.nx * d, pt[1] + edge.nz * d];
  const a0 = p(edge.a, d0);
  const b0 = p(edge.b, d0);
  const a1 = p(edge.a, d1);
  const b1 = p(edge.b, d1);
  return [a0, b0, b1, a1, a0];
}

function addShallowVault(ring, baseH) {
  const wingFrame = planFrame(ring);
  const heights = [0, 0.85, 2.15, 0.85, 0];
  const topMat = pvMaterial(3, 2);
  const underMat = mat(0xd7d9da, { roughness: 0.9, side: THREE.DoubleSide });
  const sA = wingFrame.minS - 0.8;
  const sB = wingFrame.maxS + 0.8;
  for (let i = 0; i < 4; i++) {
    const l0 = wingFrame.minL + (wingFrame.len * i) / 4;
    const l1 = wingFrame.minL + (wingFrame.len * (i + 1)) / 4;
    addRoofPair(
      wingFrame,
      l0, sA, baseH + heights[i],
      l1, sA, baseH + heights[i + 1],
      l1, sB, baseH + heights[i + 1],
      l0, sB, baseH + heights[i],
      topMat, underMat
    );
  }
}

function addPunchedRow(edge, y, fh, bay) {
  const frameMat = mat(0xe7e8e4, { roughness: 0.78 });
  const glass = glassMaterial(0x1a3040);
  const cols = Math.max(4, Math.round(edge.len / bay));
  const span = edge.len * 0.9;
  const cell = span / cols;
  for (let c = 0; c < cols; c++) {
    const along = ((c + 0.5) / cols - 0.5) * span;
    placeBox(edge, along, 0.05, y, cell * 0.78, fh * 0.72, 0.22, frameMat);
    placeBox(edge, along, -0.12, y, cell * 0.52, fh * 0.5, 0.16, glass);
  }
}

async function addShangde3(b) {
  const ring = b.footprint;
  const edges = ringEdges(ring);
  const east = edges.slice().sort((a, c) => c.nx - a.nx)[0];
  const endDepth = 11;
  const wing = moveEdge(ring, east, -endDepth);
  const wingEdges = ringEdges(wing);
  const wingSouth = wingEdges.slice().sort((a, c) => c.nz - a.nz)[0];

  const gltf = await new GLTFLoader().loadAsync('./models/shangde3.glb');
  gltf.scene.traverse((o) => {
    if (!o.isMesh) return;
    o.castShadow = true;
    o.receiveShadow = true;
    if (Array.isArray(o.material)) o.material = o.material.map((m) => m.clone());
    else if (o.material) o.material = o.material.clone();
    o.userData = b;
    pickables.push(o);
  });
  scene.add(gltf.scene);


  // 南侧发黄草坪和刷白树干来自照片 03。棵数、间距没有逐棵测量。
  addFlat(offsetEdgeQuad(wingSouth, 1.4, 26), 0.03, 0xc6bc78, null);
  const crown = [0x3d6a39, 0xb56a32, 0xc45a28, 0x8a6230];
  for (let i = 0; i < 10; i++) {
    const along = (i / 9 - 0.5) * wingSouth.len * 0.9;
    const out = 5.2 + (i % 3) * 2.1;
    addTree(
      wingSouth.mx + wingSouth.dx * along + wingSouth.nx * out,
      wingSouth.mz + wingSouth.dz * along + wingSouth.nz * out,
      { whiteTrunk: true, h: 5.4 + (i % 4) * 0.7, color: crown[i % crown.length] }
    );
  }
  const shrub = mat(0x4d6a38, { roughness: 1 });
  for (let i = 0; i < 7; i++) {
    const along = (i / 6 - 0.5) * wingSouth.len * 0.72;
    const out = 2.4;
    const bush = new THREE.Mesh(new THREE.SphereGeometry(0.7 + (i % 3) * 0.15, 7, 5), shrub);
    bush.position.set(
      wingSouth.mx + wingSouth.dx * along + wingSouth.nx * out,
      0.55,
      wingSouth.mz + wingSouth.dz * along + wingSouth.nz * out
    );
    bush.scale.y = 0.65;
    scene.add(bush);
  }
  // 东侧园路来自照片 06：浅色弯路、刷白树干、少量三角支架。中线没有测绘。
  for (let i = 0; i < 6; i++) {
    const along = (i < 3 ? -1 : 1) * east.len * (0.28 + (i % 3) * 0.22);
    const out = 8 + (i % 3) * 3.4;
    addTree(
      east.mx + east.dx * along + east.nx * out,
      east.mz + east.dz * along + east.nz * out,
      { whiteTrunk: true, h: 6.2 + (i % 3), color: i % 2 ? 0xc45a28 : 0x3d6a39 }
    );
    if (i % 2 === 0) {
      addStakeTripod(
        east.mx + east.dx * along + east.nx * (out + 0.7),
        east.mz + east.dz * along + east.nz * (out + 0.7)
      );
    }
  }
  const path = [];
  for (let i = 0; i <= 10; i++) {
    const t = i / 10;
    const along = (t - 0.5) * east.len * 1.15;
    const out = 9 + Math.sin(t * Math.PI) * 7.5 + Math.sin(t * Math.PI * 2) * 1.6;
    path.push([
      east.mx + east.dx * along + east.nx * out,
      east.mz + east.dz * along + east.nz * out,
    ]);
  }
  roadRibbon(path, 1.7, 0xe3d9c6, 0.06);
}

function addStakeTripod(x, z) {
  const wood = mat(0xc2a36a, { roughness: 0.9 });
  for (const yaw of [0.4, 2.2, 4.0]) {
    const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.035, 0.04, 2.3, 5), wood);
    pole.position.set(x + Math.cos(yaw) * 0.28, 1.05, z + Math.sin(yaw) * 0.28);
    pole.rotation.z = Math.cos(yaw) * 0.28;
    pole.rotation.x = Math.sin(yaw) * 0.28;
    scene.add(pole);
  }
}

function addShangdeNeighbor(b) {
  const ring = b.footprint;
  const longEdges = ringEdges(ring).slice().sort((a, c) => c.len - a.len).filter((e) => e.len > 18).slice(0, 2);
  const south = ringEdges(ring).slice().sort((a, c) => c.nz - a.nz)[0];
  const brickH = 3.3;
  const roofH = b.height || 16.5;
  const topH = Math.max(brickH + 6, roofH - 2.8);
  extrudeBetween(ring, 0.05, brickH, mat(0x4a4c52, { roughness: 0.9 }), b);
  extrudeBetween(ring, brickH, topH, mat(0xd5d7d3, { roughness: 0.84 }), b);
  const upper = moveEdge(ring, south, -0.9);
  extrudeBetween(upper, topH, roofH, mat(0xdcdedb, { roughness: 0.84 }), b);
  const pier = mat(0xe4e6e2, { roughness: 0.82 });
  for (const e of longEdges) {
    addPunchedRow(e, 1.65, 1.45, 4.4);
    const floors = Math.max(2, (b.levels || 5) - 2);
    for (let f = 0; f < floors; f++) {
      addPunchedRow(e, brickH + 1.5 + f * ((topH - brickH - 1.4) / floors), 1.65, 3.35);
    }
    // 壁柱间距按尚德园 3 南立面的窗节奏类推，不是这四栋各自量出来的。
    const n = Math.max(4, Math.round(e.len / 6.6));
    for (let i = 0; i <= n; i++) {
      const along = (i / n - 0.5) * e.len * 0.94;
      placeBox(e, along, 0.2, (brickH + roofH) * 0.48, 0.26, (roofH - brickH) * 0.86, 0.18, pier);
    }
  }
  const upperSouth = ringEdges(upper).slice().sort((a, c) => c.nz - a.nz)[0];
  if (upperSouth && upperSouth.len > 16) addPunchedRow(upperSouth, topH + 1.25, 1.55, 3.5);
  addShallowVault(ring, roofH);
}

function addLightHall(b) {
  const H = b.height || 11;
  const body = addExtruded(b.footprint, H, 0xe4e7eb, b);
  const c = ringBounds(b.footprint);
  const roof = new THREE.Mesh(
    new THREE.BoxGeometry(c.w * 1.03, 0.4, c.d * 1.03),
    mat(0xf3f5f7, { roughness: 0.5, metalness: 0.04 })
  );
  roof.position.set(c.cx, H + 0.18, c.cz);
  roof.castShadow = true;
  scene.add(roof);
  const glass = glassMaterial(0x3d5a70);
  for (const e of ringEdges(b.footprint)) {
    if (e.len < 18) continue;
    placeBox(e, 0, 0.18, H * 0.55, e.len * 0.7, H * 0.32, 0.14, glass);
  }
  return body;
}

function addMembraneArch(b) {
  const bounds = ringBounds(b.footprint);
  const group = new THREE.Group();
  const archLen = Math.max(bounds.w, bounds.d);
  const archWidth = Math.min(bounds.w, bounds.d);
  const alongX = bounds.w >= bounds.d;
  const radial = archWidth / 2;
  const height = b.height || 14;

  const segs = 32;
  for (let i = 0; i < segs; i++) {
    const t0 = i / segs;
    const t1 = (i + 1) / segs;
    const a0 = Math.PI * t0;
    const a1 = Math.PI * t1;
    const y0 = Math.sin(a0) * height;
    const y1 = Math.sin(a1) * height;
    const x0 = Math.cos(a0) * radial;
    const x1 = Math.cos(a1) * radial;
    const midY = (y0 + y1) / 2;
    const midX = (x0 + x1) / 2;
    const span = Math.hypot(x1 - x0, y1 - y0);
    const ang = Math.atan2(y1 - y0, x1 - x0);
    const panel = new THREE.Mesh(
      new THREE.BoxGeometry(alongX ? archLen * 0.96 : span, 0.45, alongX ? span : archLen * 0.96),
      mat(0xf7f8fa, { roughness: 0.42, metalness: 0.22 })
    );
    if (alongX) {
      panel.rotation.x = -ang;
      panel.position.set(bounds.cx, midY, bounds.cz + midX);
    } else {
      panel.rotation.z = ang;
      panel.position.set(bounds.cx + midX, midY, bounds.cz);
    }
    panel.castShadow = true;
    panel.userData = b;
    group.add(panel);
    pickables.push(panel);
  }
  for (const side of [-1, 1]) {
    const wall = new THREE.Mesh(
      new THREE.BoxGeometry(alongX ? 0.5 : archWidth * 0.95, height * 0.55, alongX ? archWidth * 0.95 : 0.5),
      mat(0xe8ecf0)
    );
    wall.position.set(
      bounds.cx + (alongX ? side * (archLen / 2 - 0.3) : 0),
      height * 0.28,
      bounds.cz + (alongX ? 0 : side * (archLen / 2 - 0.3))
    );
    wall.userData = b;
    group.add(wall);
    pickables.push(wall);
  }
  for (const side of [-1, 1]) {
    for (let k = -1; k <= 1; k++) {
      const mast = new THREE.Mesh(
        new THREE.CylinderGeometry(0.25, 0.3, height * 1.15, 8),
        mat(0xeceff2, { metalness: 0.3 })
      );
      if (alongX) {
        mast.position.set(bounds.cx + k * archLen * 0.35, height * 0.55, bounds.cz + side * (radial + 3));
      } else {
        mast.position.set(bounds.cx + side * (radial + 3), height * 0.55, bounds.cz + k * archLen * 0.35);
      }
      group.add(mast);
    }
  }
  scene.add(group);
  return group;
}

/** Dorm: extruded body + balcony ledge strips. */
function makeVerticalLabel(text) {
  const canvas = document.createElement('canvas');
  canvas.width = 256;
  canvas.height = 1024;
  const ctx = canvas.getContext('2d');
  ctx.fillStyle = '#e7e0d2';
  ctx.fillRect(0, 0, 256, 1024);
  ctx.fillStyle = '#243040';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.font = 'bold 132px "WenQuanYi Micro Hei", "Droid Sans Fallback", sans-serif';
  const chars = Array.from(text);
  const step = 860 / Math.max(chars.length, 1);
  chars.forEach((ch, i) => {
    ctx.fillText(ch, 128, 82 + step * (i + 0.5));
  });
  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.needsUpdate = true;
  return tex;
}

let _squareTile;
function squareTileTexture() {
  if (_squareTile) return _squareTile;
  const canvas = document.createElement('canvas');
  canvas.width = 256;
  canvas.height = 512;
  const ctx = canvas.getContext('2d');
  ctx.fillStyle = '#e6d8c4';
  ctx.fillRect(0, 0, 256, 512);
  ctx.strokeStyle = '#c9bba6';
  ctx.lineWidth = 3;
  for (let y = 0; y <= 512; y += 32) {
    ctx.beginPath();
    ctx.moveTo(0, y);
    ctx.lineTo(256, y);
    ctx.stroke();
  }
  for (let x = 0; x <= 256; x += 32) {
    ctx.beginPath();
    ctx.moveTo(x, 0);
    ctx.lineTo(x, 512);
    ctx.stroke();
  }
  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
  tex.needsUpdate = true;
  _squareTile = tex;
  return tex;
}

function addGardenDorm(b) {
  addDormMassing(b);
  const tile = new THREE.MeshStandardMaterial({ map: squareTileTexture(), roughness: 0.84, color: 0xffffff });
  const ends = ringEdges(b.footprint).slice().sort((a, c) => a.len - c.len).slice(0, 2);
  for (const e of ends) {
    if (e.len > 28) continue;
    placeBox(e, 0, 0.06, b.height / 2, Math.max(4, e.len - 2.6), b.height * 0.98, 0.08, tile);
    const sign = new THREE.MeshStandardMaterial({ map: makeVerticalLabel(b.name), roughness: 0.62 });
    const plate = placeBox(e, e.len * 0.2, 0.2, b.height * 0.58, 1.15, Math.min(8.2, b.height * 0.44), 0.06, sign);
    plate.userData = b;
    pickables.push(plate);
  }
  const brick = mat(0x6a4638, { roughness: 0.88 });
  const corners = ringOpen(b.footprint);
  for (const [x, z] of corners) {
    const tower = new THREE.Mesh(new THREE.BoxGeometry(2.7, b.height + 0.3, 2.7), brick);
    tower.position.set(x, (b.height + 0.3) / 2, z);
    tower.castShadow = true;
    tower.userData = b;
    scene.add(tower);
    pickables.push(tower);
  }
  // 百草园1 靠近店铺的那座砖塔，顶下一排小方洞。照片里只看见这一座。
  if (b.id === '978955533' && corners.length) {
    const shop = [-207.85, -316.93];
    let near = corners[0];
    let best = Infinity;
    for (const [x, z] of corners) {
      const d = Math.hypot(x - shop[0], z - shop[1]);
      if (d < best) {
        best = d;
        near = [x, z];
      }
    }
    const dx = shop[0] - near[0];
    const dz = shop[1] - near[1];
    const len = Math.hypot(dx, dz) || 1;
    const fx = dx / len;
    const fz = dz / len;
    const sx = -fz;
    const sz = fx;
    const hole = mat(0x243038, { roughness: 0.45 });
    const y = b.height - 1.55;
    for (let i = -2; i <= 2; i++) {
      const opening = new THREE.Mesh(new THREE.BoxGeometry(0.32, 0.32, 0.16), hole);
      opening.position.set(near[0] + fx * 1.42 + sx * i * 0.46, y, near[1] + fz * 1.42 + sz * i * 0.46);
      opening.lookAt(opening.position.x + fx, y, opening.position.z + fz);
      scene.add(opening);
    }
  }
}

function addBrickFoldedRoof(ring, baseH) {
  const frame = planFrame(ring);
  const bays = Math.max(2, Math.round(frame.len / 18));
  const bay = frame.len / bays;
  const rise = 1.25;
  const brick = mat(0x7d5340, { roughness: 0.88, side: THREE.DoubleSide });
  const s0 = frame.minS - 0.4;
  const s1 = frame.maxS + 0.4;
  for (let i = 0; i < bays; i++) {
    const lA = frame.minL + i * bay;
    const lB = lA + bay;
    const lM = (lA + lB) / 2;
    addQuad([
      framePoint(frame, lA, s0, baseH),
      framePoint(frame, lM, s0, baseH + rise),
      framePoint(frame, lM, s1, baseH + rise),
      framePoint(frame, lA, s1, baseH),
    ], brick);
    addQuad([
      framePoint(frame, lM, s0, baseH + rise),
      framePoint(frame, lB, s0, baseH),
      framePoint(frame, lB, s1, baseH),
      framePoint(frame, lM, s1, baseH + rise),
    ], brick);
  }
}

function addShopRow(b) {
  const H = b.height || 9.2;
  const brick = mat(0x8a5a3c, { roughness: 0.86 });
  const slab = mat(0xcfc3b2, { roughness: 0.8 });
  const glass = mat(0x8eb4c4, { roughness: 0.22, metalness: 0.12, transparent: true, opacity: 0.72 });
  const railMat = mat(0xd5dbe0, { metalness: 0.62, roughness: 0.32 });
  addExtruded(b.footprint, H, 0x8a5a3c, b);
  addBrickFoldedRoof(b.footprint, H);
  const front = ringEdges(b.footprint).slice().sort((a, c) => c.len - a.len)[0];
  if (!front) return;
  // 面对这条长立面时，照片从左到右是这四块牌子，楼梯在右侧。
  const facesRight = front.dx * front.nz - front.dz * front.nx;
  const toRight = facesRight >= 0 ? 1 : -1;
  placeBox(front, 0, 1.35, H * 0.62, front.len * 0.94, 0.16, 2.2, slab);
  const cols = Math.max(4, Math.round(front.len / 4.2));
  for (let i = 0; i < cols; i++) {
    const along = toRight * ((i / (cols - 1) - 0.5) * front.len * 0.9);
    placeBox(front, along, 1.35, H * 0.32, 0.34, H * 0.5, 0.34, brick);
    placeBox(front, along, 2.35, H * 0.5, 0.08, H * 0.28, 0.08, railMat);
  }
  placeBox(front, 0, 2.35, H * 0.7, front.len * 0.92, 0.06, 0.06, railMat);
  placeBox(front, 0, 2.35, H * 0.56, front.len * 0.92, 0.05, 0.05, railMat);
  const shopNames = ['鲜多多水果', '印象校联教育超市', '7-ELEVEN', 'Good me 古茗'];
  shopNames.forEach((label, i) => {
    const along = toRight * ((i + 0.5) / shopNames.length - 0.5) * front.len * 0.86;
    const fontPx = label.length > 8 ? 40 : 48;
    placeBox(front, along, 0.1, 1.65, Math.min(6.2, front.len / shopNames.length * 0.72), 2.35, 0.06, glass);
    const sign = new THREE.MeshStandardMaterial({
      map: makeTextTexture(label, {
        w: 640,
        h: 160,
        color: '#1c1c1c',
        bg: '#f6f3ec',
        font: `bold ${fontPx}px "WenQuanYi Micro Hei", "Droid Sans Fallback", sans-serif`,
      }),
      roughness: 0.6,
    });
    const plate = placeBox(front, along, 0.18, 3.28, Math.min(6.4, front.len / shopNames.length * 0.78), 0.55, 0.05, sign);
    plate.userData = b;
    pickables.push(plate);
  });
  const stepMat = mat(0xd5d0c6, { roughness: 0.9 });
  const steps = 11;
  for (let i = 0; i < steps; i++) {
    const along = toRight * (front.len * 0.36);
    const outset = 1.6 + i * 0.72;
    const step = placeBox(front, along, outset, 0.26 + i * 0.42, 3.6, 0.26, 0.78, stepMat);
    step.userData = b;
    pickables.push(step);
  }
  placeBox(front, toRight * (front.len * 0.36), 1.6 + (steps - 1) * 0.72, 0.4 + (steps - 1) * 0.42, 0.08, 1.05, 3.6, railMat);
}

function addMingdePavilion() {
  // Between 茂林园1 (978955522) and 茂林园2 (978955523). Not an OSM way.
  const x = -268;
  const z = -282.2;
  const meta = {
    name: '明德书院',
    clickable: true,
    nameStatus: '门前立牌读作明德书院。没有 OSM 轮廓',
    desc: '2026-12-09 地面照片里，茂林园1与茂林园2之间的曲屋顶玻璃亭。门前立牌是明德书院，紫色横幅是「愿你在明哲」，两行字不一样。亭落在这两栋既有轮廓之间的空地里，不是新的 OSM way。',
    sources: ['https://sdhq.zjsru.edu.cn/info/1096/9298.htm'],
  };
  const glass = mat(0xb7d0dc, { roughness: 0.16, metalness: 0.1, transparent: true, opacity: 0.62 });
  const pier = mat(0x4e463f, { roughness: 0.7 });
  const body = new THREE.Mesh(new THREE.BoxGeometry(10.5, 4.1, 15.5), glass);
  body.position.set(x, 2.15, z);
  body.userData = meta;
  body.castShadow = true;
  scene.add(body);
  pickables.push(body);
  for (const sx of [-4.6, 4.6]) {
    for (const sz of [-6.8, 6.8]) {
      const col = new THREE.Mesh(new THREE.CylinderGeometry(0.18, 0.22, 4.2, 8), pier);
      col.position.set(x + sx, 2.1, z + sz);
      col.userData = meta;
      scene.add(col);
      pickables.push(col);
    }
  }
  const roofMat = mat(0x3c3834, { roughness: 0.5, side: THREE.DoubleSide });
  const segs = 10;
  const span = 17;
  const depth = 12.4;
  for (let i = 0; i < segs; i++) {
    const t0 = i / segs;
    const t1 = (i + 1) / segs;
    const z0 = z - span / 2 + t0 * span;
    const z1 = z - span / 2 + t1 * span;
    const y0 = 4.35 + Math.sin(t0 * Math.PI) * 1.85;
    const y1 = 4.35 + Math.sin(t1 * Math.PI) * 1.85;
    addQuad([
      new THREE.Vector3(x - depth / 2, y0, z0),
      new THREE.Vector3(x + depth / 2, y0, z0),
      new THREE.Vector3(x + depth / 2, y1, z1),
      new THREE.Vector3(x - depth / 2, y1, z1),
    ], roofMat);
  }
  const plaque = new THREE.Mesh(
    new THREE.BoxGeometry(0.1, 2.5, 0.72),
    new THREE.MeshStandardMaterial({ map: makeVerticalLabel('明德书院'), roughness: 0.55 })
  );
  plaque.position.set(x + depth / 2 + 0.15, 2.4, z - 3.2);
  plaque.userData = meta;
  scene.add(plaque);
  pickables.push(plaque);
}

function addDormMassing(b) {
  const color = 0xc8b7a0;
  const mesh = addExtruded(b.footprint, b.height, color, b);
  const floors = b.levels || 6;
  const fh = b.height / floors;
  const ledgeMat = mat(0xd9d3c8, { roughness: 0.9 });
  // 航拍能看出长向外廊挑板。哪一侧是主廊没有逐栋核对，两条长边都做了窄挑板，短边不加。
  const longEdges = ringEdges(b.footprint).slice().sort((a, c) => c.len - a.len).filter((e) => e.len > 16).slice(0, 2);
  for (let f = 1; f < floors; f++) {
    for (const e of longEdges) {
      placeBox(e, 0, 0.62, f * fh, e.len * 0.97, 0.14, 1.05, ledgeMat);
    }
  }
  addPunchedFacade(b.footprint, b.height, floors, { spacing: 3.4, ww: 0.7, wh: 1.05, color: 0x5a7388 });
  addFlatPv(b.footprint, b.height, b.roof);
  return mesh;
}

function addSouthGate(feat) {
  const g = new THREE.Group();
  const x = feat.center[0];
  const z = feat.center[1];
  // frame-01 的入口是环岛弯路，看不见高石阙。弧线按静帧估，不是测绘。
  for (const side of [-1, 1]) {
    const curve = [];
    for (let i = 0; i <= 16; i++) {
      const t = i / 16;
      const ang = 0.4 + t * 1.5;
      curve.push([
        x + side * (6 + Math.cos(ang) * 22),
        z + 2 + Math.sin(ang) * 18,
      ]);
    }
    roadRibbon(curve, 7.2, 0x5c5f66, 0.045);
  }

  const plaza = new THREE.Mesh(new THREE.PlaneGeometry(46, 42), mat(0xc9c4b8, { roughness: 0.95 }));
  plaza.rotation.x = -Math.PI / 2;
  plaza.position.set(x, 0.02, z + 1);
  plaza.receiveShadow = true;
  g.add(plaza);

  const road = new THREE.Mesh(new THREE.PlaneGeometry(28, 18), mat(0x5c5f66));
  road.rotation.x = -Math.PI / 2;
  road.position.set(x, 0.03, z + 24);
  g.add(road);

  const lawn = new THREE.Mesh(new THREE.BoxGeometry(16.5, 0.16, 11.5), mat(0x3f8a46, { roughness: 1 }));
  lawn.position.set(x, 0.12, z + 8.2);
  lawn.receiveShadow = true;
  g.add(lawn);

  // frame-01：中岛是横向的绿、红、黄条。条数和宽度按静帧估。校名石仍用早先读清的「浙江树人大学」。
  const bands = [0x2f6a32, 0xc4472e, 0xd4a017, 0x3d7a34, 0xb4332a];
  for (let i = 0; i < bands.length; i++) {
    const bed = new THREE.Mesh(new THREE.BoxGeometry(13.2, 0.48, 1.55), mat(bands[i], { roughness: 1 }));
    bed.position.set(x, 0.34, z - 1.6 - i * 1.75);
    g.add(bed);
  }

  const stoneBody = new THREE.Mesh(new THREE.BoxGeometry(14.2, 1.55, 0.9), mat(0xe8e4dc, { roughness: 0.82 }));
  stoneBody.position.set(x, 1.05, z + 1.15);
  stoneBody.castShadow = true;
  g.add(stoneBody);
  const tex = new THREE.TextureLoader().load('./assets/name-stone-zhejiang-shuren.png');
  tex.colorSpace = THREE.SRGBColorSpace;
  const plate = new THREE.Mesh(
    new THREE.PlaneGeometry(11.4, 1.45),
    new THREE.MeshStandardMaterial({ map: tex, transparent: true, roughness: 0.72 })
  );
  plate.position.set(x, 1.08, z + 1.64);
  g.add(plate);

  for (const sx of [-8.4, 8.4]) {
    for (let i = 0; i < 16; i++) {
      const post = new THREE.Mesh(new THREE.BoxGeometry(0.08, 1.05, 0.08), mat(0x1c1f22));
      post.position.set(x + sx, 0.55, z - 8 + i * 1.45);
      g.add(post);
    }
    for (const hy of [0.42, 0.82]) {
      const rail = new THREE.Mesh(new THREE.BoxGeometry(0.05, 0.045, 23), mat(0x1c1f22));
      rail.position.set(x + sx, hy, z + 2.8);
      g.add(rail);
    }
    const walk = new THREE.Mesh(new THREE.PlaneGeometry(2.4, 28), mat(0xd2cfc6));
    walk.rotation.x = -Math.PI / 2;
    walk.position.set(x + sx * 1.35, 0.05, z + 4);
    g.add(walk);
  }

  for (const sx of [-14.2, 14.2]) {
    for (let i = 0; i < 5; i++) {
      addTree(x + sx, z - 1 + i * 4.2, { h: 6.2 + (i % 2) * 0.8, whiteTrunk: true, parent: g });
    }
  }

  if (feat.hasMedianHedge) {
    const hedge = new THREE.Mesh(new THREE.BoxGeometry(1.6, 0.85, 10), mat(0x3f6b3a));
    hedge.position.set(x, 0.45, z - 16);
    g.add(hedge);
  }

  if (feat.hasGlassCanopy) {
    // frame-01：右侧人行道是一串浅拱，不是一块平板。拱数和弯度按静帧估。
    const roof = mat(0xf4f7f8, {
      roughness: 0.32,
      metalness: 0.08,
      side: THREE.DoubleSide,
      transparent: true,
      opacity: 0.86,
    });
    const arches = 7;
    const spine = [];
    for (let i = 0; i <= arches; i++) {
      const t = i / arches;
      spine.push([x + 11 + t * 18, z + 6 + Math.sin(t * Math.PI) * 11]);
    }
    for (const [px, pz] of spine) {
      const post = new THREE.Mesh(new THREE.CylinderGeometry(0.07, 0.09, 2.55, 8), mat(0xd8dce0, { metalness: 0.25 }));
      post.position.set(px, 1.28, pz);
      g.add(post);
    }
    for (let i = 0; i < arches; i++) {
      const [x0, z0] = spine[i];
      const [x1, z1] = spine[i + 1];
      const dx = x1 - x0;
      const dz = z1 - z0;
      const len = Math.hypot(dx, dz) || 1;
      const nx = -dz / len;
      const nz = dx / len;
      const w = 1.65;
      const yE = 2.45;
      const yM = 3.15;
      const midX = (x0 + x1) / 2;
      const midZ = (z0 + z1) / 2;
      const corner = (px, pz, y, side) => new THREE.Vector3(px + nx * side * w, y, pz + nz * side * w);
      addQuad([
        corner(x0, z0, yE, -1), corner(x0, z0, yE, 1),
        corner(midX, midZ, yM, 1), corner(midX, midZ, yM, -1),
      ], roof);
      addQuad([
        corner(midX, midZ, yM, -1), corner(midX, midZ, yM, 1),
        corner(x1, z1, yE, 1), corner(x1, z1, yE, -1),
      ], roof);
    }
    const booth = new THREE.Mesh(new THREE.BoxGeometry(3.6, 2.8, 2.8), mat(0xc8ccd0, { roughness: 0.7 }));
    booth.position.set(x + 7.2, 1.45, z + 21);
    booth.castShadow = true;
    g.add(booth);
    const boothWin = new THREE.Mesh(
      new THREE.PlaneGeometry(2.3, 0.7),
      glassMaterial(0x9ec4d2)
    );
    boothWin.position.set(x + 7.2, 1.75, z + 22.45);
    g.add(boothWin);
  }

  if (feat.zebra) {
    for (let i = 0; i < 10; i++) {
      const stripe = new THREE.Mesh(new THREE.PlaneGeometry(1.05, 7.5), mat(0xf2f4f6));
      stripe.rotation.x = -Math.PI / 2;
      stripe.position.set(x - 9.5 + i * 2.1, 0.07, z + 22);
      g.add(stripe);
    }
    for (let i = 0; i < 7; i++) {
      const yel = new THREE.Mesh(new THREE.PlaneGeometry(0.16, 8), mat(0xe6c84a));
      yel.rotation.x = -Math.PI / 2;
      yel.position.set(x - 10 + i * 3.4, 0.085, z + 32);
      g.add(yel);
    }
  }
  if (feat.bollards !== false) {
    for (const sx of [-9, -4.5, 4.5, 9]) {
      const bollard = new THREE.Mesh(new THREE.CylinderGeometry(0.22, 0.26, 0.85, 10), mat(0xf4f4f2));
      bollard.position.set(x + sx, 0.42, z + 15.5);
      g.add(bollard);
    }
  }
  if (feat.lawnLamps !== false) {
    for (let i = 0; i < 5; i++) {
      for (const sx of [-6.2, 6.2]) {
        const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.06, 0.08, 0.7, 6), mat(0x222628));
        pole.position.set(x + sx, 0.4, z + 4 + i * 1.6);
        g.add(pole);
        const cap = new THREE.Mesh(new THREE.SphereGeometry(0.16, 8, 8), mat(0xfff2cc, { roughness: 0.4 }));
        cap.position.set(x + sx, 0.82, z + 4 + i * 1.6);
        g.add(cap);
      }
    }
  }
  if (feat.streetLamps !== false) {
    for (let i = 0; i < 3; i++) {
      for (const sx of [-18, 18]) {
        const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.1, 0.14, 6.5, 8), mat(0x4a5056));
        pole.position.set(x + sx, 3.25, z + 10 - i * 8);
        g.add(pole);
        const lamp = new THREE.Mesh(new THREE.SphereGeometry(0.32, 10, 8), mat(0xffe6a8, { roughness: 0.4 }));
        lamp.position.set(x + sx, 6.6, z + 10 - i * 8);
        g.add(lamp);
      }
    }
  }
  if (feat.roadSign !== false) {
    const post = new THREE.Mesh(new THREE.CylinderGeometry(0.08, 0.1, 2.8, 8), mat(0x888e94));
    post.position.set(x - 16, 1.4, z + 12);
    g.add(post);
    const green = new THREE.Mesh(new THREE.BoxGeometry(2.4, 0.55, 0.08), mat(0x2e7d4f));
    green.position.set(x - 16, 2.7, z + 12);
    g.add(green);
    const white = new THREE.Mesh(new THREE.BoxGeometry(2.4, 0.7, 0.08), mat(0xf7f7f5));
    white.position.set(x - 16, 2.05, z + 12);
    g.add(white);
  }
  if (feat.innerWaterPlinth) {
    const oz = z - (feat.innerWaterPlinth.offsetNorth || 22);
    const [sx, sz] = feat.innerWaterPlinth.size || [10, 8];
    const plinth = new THREE.Mesh(new THREE.BoxGeometry(sx + 1.5, 0.4, sz + 1.5), mat(0x9aa1a8));
    plinth.position.set(x, 0.22, oz);
    g.add(plinth);
    const water = new THREE.Mesh(new THREE.BoxGeometry(sx, 0.16, sz), mat(0x4a86b8, { metalness: 0.2, roughness: 0.3 }));
    water.position.set(x, 0.42, oz);
    g.add(water);
  }

  const proxy = new THREE.Mesh(
    new THREE.BoxGeometry(40, 14, 36),
    new THREE.MeshBasicMaterial({ visible: false })
  );
  proxy.position.set(x, 6, z - 2);
  proxy.userData = { ...feat, clickable: true, name: feat.name || '南大门' };
  g.add(proxy);
  pickables.push(proxy);
  scene.add(g);
  return g;
}

function stadiumPolyline(cx, cz, length, width, yawDeg, segsPerSemi = 24) {
  // Capsule in XZ: long axis along local +Z (south), short along local +X (east), then yaw.
  const r = width / 2;
  const straight = Math.max(0.1, length - width);
  const yaw = (yawDeg * Math.PI) / 180;
  const cos = Math.cos(yaw);
  const sin = Math.sin(yaw);
  const pts = [];
  const pushLocal = (lx, lz) => {
    const x = cx + lx * cos - lz * sin;
    const z = cz + lx * sin + lz * cos;
    pts.push([x, z]);
  };
  // go around CCW: start at SW of south semi, around south semi to SE, north along east straight,
  // north semi to NW, south along west straight.
  const halfS = straight / 2;
  // South semicircle (local z = +halfS), from west (pi) to east (0) via south (pi/2)? 
  // Local: +z south. South end center at (0, +halfS). Semicircle from west (-r, halfS) through south (0, halfS+r) to east (+r, halfS).
  for (let i = 0; i <= segsPerSemi; i++) {
    const a = Math.PI - (i / segsPerSemi) * Math.PI; // pi -> 0
    pushLocal(Math.cos(a) * r, halfS + Math.sin(a) * r);
  }
  // North semicircle center (0, -halfS), east to west via north: angle 0 -> -pi (or 0 to pi going north: cos positive east, sin negative north in local if +z south... 
  // north direction is -z. Semicircle: from east (+r,-halfS) through north (0, -halfS-r) to west (-r,-halfS).
  for (let i = 1; i <= segsPerSemi; i++) {
    const a = 0 - (i / segsPerSemi) * Math.PI; // 0 -> -pi
    pushLocal(Math.cos(a) * r, -halfS + Math.sin(a) * r);
  }
  return pts;
}

function addStadiumMesh(ring, y, color, meta, opacity = 1) {
  return addFlat(ring, y, color, meta, opacity);
}

function addTrackField(L) {
  const render = L.render || {};
  const shape = render.shape || 'stadium';

  // Legacy fallback only if no stadium params
  if (shape !== 'stadium' || render.center == null) {
    addFlat(L.footprint, 0.07, render.trackColor || '#c44932', { ...L, clickable: true });
    return;
  }

  const cx = render.center[0];
  const cz = render.center[1];
  const length = render.length || 176;
  const width = render.width || 92;
  const yawDeg = render.yawDeg || 0;
  const trackW = render.trackWidth || 9.5;
  const lanes = render.lanes || 8;
  const yaw = (yawDeg * Math.PI) / 180;
  const cos = Math.cos(yaw);
  const sin = Math.sin(yaw);

  const outer = stadiumPolyline(cx, cz, length, width, yawDeg, 28);
  const innerLen = Math.max(width - 2 * trackW, length - 2 * trackW);
  const innerWid = Math.max(8, width - 2 * trackW);
  // keep capsule: inner length = outer length - 2*trackW, inner width = outer width - 2*trackW
  const iLen = length - 2 * trackW;
  const iWid = width - 2 * trackW;
  const inner = stadiumPolyline(cx, cz, iLen, iWid, yawDeg, 28);

  // Track as shape with hole
  const trackShape = new THREE.Shape();
  outer.forEach(([x, z], i) => {
    if (i === 0) trackShape.moveTo(x, -z);
    else trackShape.lineTo(x, -z);
  });
  trackShape.closePath();
  const hole = new THREE.Path();
  // hole winding opposite
  for (let i = inner.length - 1; i >= 0; i--) {
    const [x, z] = inner[i];
    if (i === inner.length - 1) hole.moveTo(x, -z);
    else hole.lineTo(x, -z);
  }
  hole.closePath();
  trackShape.holes.push(hole);

  const trackGeo = new THREE.ShapeGeometry(trackShape, 48);
  trackGeo.rotateX(-Math.PI / 2);
  const trackMesh = new THREE.Mesh(
    trackGeo,
    new THREE.MeshStandardMaterial({ color: render.trackColor || '#c44932', roughness: 1 })
  );
  trackMesh.position.y = 0.07;
  trackMesh.receiveShadow = true;
  trackMesh.userData = { ...L, clickable: true };
  scene.add(trackMesh);
  pickables.push(trackMesh);

  // frame-05：跑道外侧还有一圈红铺装。宽度按静帧估。
  const apronOuter = stadiumPolyline(cx, cz, length + 8, width + 8, yawDeg, 24);
  const apronShape = new THREE.Shape();
  apronOuter.forEach(([px, pz], i) => {
    if (i === 0) apronShape.moveTo(px, -pz);
    else apronShape.lineTo(px, -pz);
  });
  apronShape.closePath();
  const apronHole = new THREE.Path();
  for (let i = outer.length - 1; i >= 0; i--) {
    const [px, pz] = outer[i];
    if (i === outer.length - 1) apronHole.moveTo(px, -pz);
    else apronHole.lineTo(px, -pz);
  }
  apronHole.closePath();
  apronShape.holes.push(apronHole);
  const apronGeo = new THREE.ShapeGeometry(apronShape, 24);
  apronGeo.rotateX(-Math.PI / 2);
  const apronMesh = new THREE.Mesh(
    apronGeo,
    new THREE.MeshStandardMaterial({ color: 0x9a3b30, roughness: 1 })
  );
  apronMesh.position.y = 0.05;
  apronMesh.receiveShadow = true;
  scene.add(apronMesh);

  // Inner grass field
  addStadiumMesh(inner, 0.08, render.fieldColor || '#4f8f45', { ...L, clickable: true });

  // Lane lines (concentric stadiums)
  const laneStep = trackW / lanes;
  for (let lane = 1; lane < lanes; lane++) {
    const inset = lane * laneStep;
    const ll = length - 2 * inset;
    const lw = width - 2 * inset;
    if (lw < 8 || ll <= lw) continue;
    const poly = stadiumPolyline(cx, cz, ll, lw, yawDeg, 36);
    for (let i = 0; i < poly.length; i++) {
      const [x1, z1] = poly[i];
      const [x2, z2] = poly[(i + 1) % poly.length];
      const dx = x2 - x1;
      const dz = z2 - z1;
      const len = Math.hypot(dx, dz);
      if (len < 0.15) continue;
      const line = new THREE.Mesh(
        new THREE.PlaneGeometry(0.12, len),
        new THREE.MeshStandardMaterial({ color: 0xf2f2f0, roughness: 1 })
      );
      line.rotation.x = -Math.PI / 2;
      line.position.set((x1 + x2) / 2, 0.085, (z1 + z2) / 2);
      line.rotation.z = -Math.atan2(dx, dz);
      scene.add(line);
    }
  }

  // Mowing stripes on infield (along local N-S = long axis)
  if (render.stripes) {
    const n = 12;
    const halfW = iWid * 0.42;
    const halfL = iLen * 0.42;
    for (let i = 0; i < n; i++) {
      if (i % 2 === 0) continue;
      const t0 = -0.5 + i / n;
      const t1 = -0.5 + (i + 1) / n;
      // stripe along length (local z), offset in local x
      const x0 = t0 * iWid * 0.9;
      const x1 = t1 * iWid * 0.9;
      const corners = [
        [x0, -halfL],
        [x1, -halfL],
        [x1, halfL],
        [x0, halfL],
      ].map(([lx, lz]) => [
        cx + lx * cos - lz * sin,
        cz + lx * sin + lz * cos,
      ]);
      addFlat(corners, 0.09, render.stripeColor || '#5fa352', { clickable: false });
    }
  }

  addPitchLines(cx, cz, cos, sin, iLen * 0.38, Math.min(34, iWid * 0.42));

  // Goal posts hint at N/S ends of pitch
  for (const side of [-1, 1]) {
    const lz = side * (iLen * 0.38);
    const postL = new THREE.Mesh(
      new THREE.CylinderGeometry(0.08, 0.08, 2.4, 6),
      new THREE.MeshStandardMaterial({ color: 0xf5f5f5 })
    );
    const postR = postL.clone();
    const lx = 3.66;
    postL.position.set(cx + (-lx) * cos - lz * sin, 1.2, cz + (-lx) * sin + lz * cos);
    postR.position.set(cx + (lx) * cos - lz * sin, 1.2, cz + (lx) * sin + lz * cos);
    scene.add(postL);
    scene.add(postR);
    const bar = new THREE.Mesh(
      new THREE.BoxGeometry(7.32, 0.1, 0.1),
      new THREE.MeshStandardMaterial({ color: 0xf5f5f5 })
    );
    bar.position.set(cx - lz * sin, 2.4, cz + lz * cos);
    bar.rotation.y = -yaw;
    scene.add(bar);
  }

  // Floodlight poles at four corners of outer stadium AABB
  const flPositions = [
    [width / 2 + 3, length / 2 + 3],
    [-(width / 2 + 3), length / 2 + 3],
    [width / 2 + 3, -(length / 2 + 3)],
    [-(width / 2 + 3), -(length / 2 + 3)],
  ];
  for (const [lx, lz] of flPositions) {
    const px = cx + lx * cos - lz * sin;
    const pz = cz + lx * sin + lz * cos;
    const pole = new THREE.Mesh(
      new THREE.CylinderGeometry(0.2, 0.25, 18, 8),
      new THREE.MeshStandardMaterial({ color: 0xd8dce0, metalness: 0.35 })
    );
    pole.position.set(px, 9, pz);
    scene.add(pole);
    const lamp = new THREE.Mesh(
      new THREE.BoxGeometry(2.2, 0.4, 0.8),
      new THREE.MeshStandardMaterial({ color: 0xf0f3f6 })
    );
    lamp.position.set(px, 18.2, pz);
    scene.add(lamp);
  }

  // 白天航拍里跑道外侧有一圈树。间距和棵数是估的，不是逐棵清点。
  const belt = stadiumPolyline(cx, cz, length + 18, width + 18, yawDeg, 16);
  for (let i = 0; i < belt.length; i += 2) {
    addTree(belt[i][0], belt[i][1], { h: 6.2 + (i % 4) * 0.55, color: i % 5 === 0 ? 0x3d6a39 : 0x2c6430 });
  }

  // Segmented bleachers on the west straight. White peaked canopy only over the center.
  if (render.grandstand === 'west_blue' || render.grandstand === 'west_blue_wave' || render.grandstand === 'west_blue_segmented') {
    const parts = [
      { len: 16, center: false },
      { len: 14, center: false },
      { len: 28, center: true },
      { len: 14, center: false },
      { len: 16, center: false },
    ];
    const gap = 3.4;
    const total = parts.reduce((s, p) => s + p.len, 0) + gap * (parts.length - 1);
    let zCursor = -total / 2;
    for (const part of parts) {
      const segLen = part.len;
      const isCenter = part.center;
      const lz = zCursor + segLen / 2;
      const lx = -(width / 2 + 8.2);
      // frame-05：中间罩棚下也是蓝座，每段中间有一条过道，不是一整块红座。
      for (let r = 0; r < 8; r++) {
        const sx = lx + r * 1.2;
        const seatY = Math.max(0.35, 2.55 - r * 0.32);
        for (const half of [-1, 1]) {
          const seat = new THREE.Mesh(
            new THREE.BoxGeometry(1.25, 0.38, segLen * 0.4),
            new THREE.MeshStandardMaterial({ color: 0x2f62a8, roughness: 0.85 })
          );
          const lzSeat = lz + half * segLen * 0.26;
          seat.position.set(cx + sx * cos - lzSeat * sin, seatY, cz + sx * sin + lzSeat * cos);
          seat.rotation.y = -yaw;
          seat.castShadow = true;
          scene.add(seat);
        }
      }
      const aisle = new THREE.Mesh(
        new THREE.BoxGeometry(8.6, 0.12, 1.15),
        new THREE.MeshStandardMaterial({ color: 0xd5d8dc, roughness: 0.9 })
      );
      aisle.position.set(cx + (lx + 4.2) * cos - lz * sin, 0.42, cz + (lx + 4.2) * sin + lz * cos);
      aisle.rotation.y = -yaw;
      scene.add(aisle);
      const backH = 3.1;
      const back = new THREE.Mesh(
        new THREE.BoxGeometry(0.45, backH, segLen * 0.96),
        new THREE.MeshStandardMaterial({ color: 0x234e86, roughness: 0.8 })
      );
      const bx = lx - 0.55;
      back.position.set(cx + bx * cos - lz * sin, 1.7, cz + bx * sin + lz * cos);
      back.rotation.y = -yaw;
      back.castShadow = true;
      back.userData = { ...L, name: (L.name || '') + (isCenter ? ' · 主看台' : ' · 蓝色看台'), clickable: true };
      scene.add(back);
      pickables.push(back);
      if (isCenter) addStandCanopy(cx, cz, cos, sin, yaw, lx + 2.3, lz, segLen);
      zCursor += segLen + gap;
    }
  }
  // Small peaked tents visible on the infield in the daylight stills. Temporary, not a permanent building.
  for (const [tlx, tlz, tcol] of [
    [iWid * 0.28, iLen * 0.24, 0xf7f7f7],
    [-iWid * 0.32, iLen * 0.16, 0xf48fb1],
    [iWid * 0.2, -iLen * 0.22, 0xf7f7f7],
    [-iWid * 0.18, -iLen * 0.3, 0xf48fb1],
  ]) {
    addEventTent(cx + tlx * cos - tlz * sin, cz + tlx * sin + tlz * cos, tcol);
  }
}

function addBlueCourts(L) {
  const render = L.render || {};
  const b = ringBounds(L.footprint);
  // base pad slightly darker
  addFlat(L.footprint, 0.055, render.padColor ?? 0x3a5f7a, { ...L, clickable: true });

  const cols = render.courtCols || 2;
  const rows = render.courtRows || 3;
  const padX = b.w * 0.04;
  const padZ = b.d * 0.04;
  const cellW = (b.w - padX * 2) / cols;
  const cellD = (b.d - padZ * 2) / rows;
  const gap = 1.2;
  const color = render.color || '#2f6db3';
  const lineColor = render.lineColor || '#e8eef5';

  for (let row = 0; row < rows; row++) {
    for (let col = 0; col < cols; col++) {
      const x0 = b.minX + padX + col * cellW + gap / 2;
      const z0 = b.minZ + padZ + row * cellD + gap / 2;
      const x1 = b.minX + padX + (col + 1) * cellW - gap / 2;
      const z1 = b.minZ + padZ + (row + 1) * cellD - gap / 2;
      const court = [
        [x0, z0],
        [x1, z0],
        [x1, z1],
        [x0, z1],
      ];
      addFlat(court, 0.07, color, { ...L, name: (L.name || '') + ` · 场地${row * cols + col + 1}`, clickable: true });

      // simple line markings
      const cx = (x0 + x1) / 2;
      const cz = (z0 + z1) / 2;
      const cw = x1 - x0;
      const cd = z1 - z0;
      // center line
      const mid = new THREE.Mesh(
        new THREE.PlaneGeometry(0.12, cd * 0.9),
        new THREE.MeshStandardMaterial({ color: lineColor })
      );
      mid.rotation.x = -Math.PI / 2;
      mid.position.set(cx, 0.08, cz);
      scene.add(mid);
      // sidelines already edge; key circle hint
      const circle = new THREE.Mesh(
        new THREE.RingGeometry(Math.min(cw, cd) * 0.12, Math.min(cw, cd) * 0.12 + 0.12, 24),
        new THREE.MeshStandardMaterial({ color: lineColor, side: THREE.DoubleSide })
      );
      circle.rotation.x = -Math.PI / 2;
      circle.position.set(cx, 0.081, cz);
      scene.add(circle);

      // per-court fence posts
      if (render.fence) {
        const h = 3.6;
        for (const [px, pz] of [
          [x0, z0], [x1, z0], [x0, z1], [x1, z1],
          [cx, z0], [cx, z1], [x0, cz], [x1, cz],
        ]) {
          const post = new THREE.Mesh(
            new THREE.CylinderGeometry(0.06, 0.07, h, 5),
            new THREE.MeshStandardMaterial({ color: 0x3a3f45, metalness: 0.4 })
          );
          post.position.set(px, h / 2, pz);
          scene.add(post);
        }
        // net plane translucent
        const netMat = new THREE.MeshStandardMaterial({
          color: 0x6a7a88, transparent: true, opacity: 0.18, side: THREE.DoubleSide,
        });
        for (const [w, d, px, pz, rotY] of [
          [cw, h, cx, z0, 0],
          [cw, h, cx, z1, 0],
          [cd, h, x0, cz, Math.PI / 2],
          [cd, h, x1, cz, Math.PI / 2],
        ]) {
          const net = new THREE.Mesh(new THREE.PlaneGeometry(w, d), netMat);
          net.position.set(px, h / 2, pz);
          net.rotation.y = rotY;
          scene.add(net);
        }
      }
    }
  }

  if (render.lights) {
    for (const [lx, lz] of [
      [b.minX - 2, b.minZ + b.d * 0.2],
      [b.minX - 2, b.minZ + b.d * 0.8],
      [b.maxX + 2, b.minZ + b.d * 0.2],
      [b.maxX + 2, b.minZ + b.d * 0.8],
    ]) {
      const pole = new THREE.Mesh(
        new THREE.CylinderGeometry(0.15, 0.2, 11, 8),
        new THREE.MeshStandardMaterial({ color: 0xd0d4d8 })
      );
      pole.position.set(lx, 5.5, lz);
      scene.add(pole);
      const lamp = new THREE.Mesh(
        new THREE.BoxGeometry(1.4, 0.35, 0.5),
        new THREE.MeshStandardMaterial({ color: 0xf0f3f6 })
      );
      lamp.position.set(lx, 11.1, lz);
      scene.add(lamp);
    }
  }
}

function yardSignTexture(text) {
  const c = document.createElement('canvas');
  c.width = 128;
  c.height = 96;
  const g = c.getContext('2d');
  g.fillStyle = '#c0392b';
  g.fillRect(0, 0, 128, 96);
  g.fillStyle = '#f4f1ea';
  g.font = 'bold 52px sans-serif';
  g.textAlign = 'center';
  g.textBaseline = 'middle';
  g.fillText(text, 64, 50);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function addGolfRange(L) {
  const ring = L.footprint;
  const b = ringBounds(ring);
  addFlat(ring, 0.055, 0x7ea24a, { ...L, clickable: true });
  const edgesAll = ringEdges(ring);
  const tee = (L.render?.teeSide === 'north'
    ? edgesAll.slice().sort((a, c) => a.nz - c.nz)[0]
    : edgesAll.slice().sort((a, c) => c.nz - a.nz)[0]);
  const netH = L.render?.netHeight || 18;
  const n = L.render?.stallCount || 11;
  const pitch = 4.15;
  const usable = Math.min(tee.len * 0.84, n * pitch);

  // North of the mats: dark pavement. Then the pale deck. Inward is negative outset.
  placeBox(tee, 0, -4.0, 0.07, usable + 6, 0.06, 7.2, mat(0x2e3238, { roughness: 0.96 }));
  placeBox(tee, 0, -9.4, 0.12, usable + 2, 0.1, 5.4, mat(0xe8e4da, { roughness: 0.9 }));

  const matGreen = mat(0x1f8a3a, { roughness: 0.8 });
  const roofWhite = mat(0xf7f8f8, { roughness: 0.5 });
  const roofIdx = new Set(L.render?.roofedStalls || [0, 1, 2, 7, 8, 9]);
  for (let i = 0; i < n; i++) {
    const along = ((i + 0.5) / n - 0.5) * usable;
    placeBox(tee, along, -9.4, 0.26, 2.05, 0.08, 2.6, matGreen);
    if (!roofIdx.has(i)) continue;
    for (const side of [-1.05, 1.05]) {
      const post = new THREE.Mesh(new THREE.CylinderGeometry(0.04, 0.05, 2.05, 6), mat(0xe4e7ea));
      post.position.set(
        tee.mx + tee.dx * (along + side) + tee.nx * -9.4,
        1.15,
        tee.mz + tee.dz * (along + side) + tee.nz * -9.4
      );
      scene.add(post);
    }
    placeBox(tee, along, -9.4, 2.22, 2.7, 0.1, 3.5, roofWhite);
    placeBox(tee, along, -11.05, 1.95, 2.7, 0.42, 0.08, roofWhite);
  }

  const basketAlong = usable / 2 - 1.4;
  for (let k = 0; k < 4; k++) {
    placeBox(tee, basketAlong, -8.6, 0.32 + k * 0.26, 1.5, 0.22, 1.15, mat(0x2f8a45));
  }
  placeBox(tee, -usable / 2 - 4.2, -5.5, 1.5, 5.2, 3.0, 3.6, mat(0xd7dad8, { roughness: 0.8 }));

  if (L.render?.southStreet) {
    const south = ringEdges(ring).slice().sort((a, c) => c.nz - a.nz)[0];
    placeBox(south, 0, 2.4, 0.05, south.len + 6, 0.05, 2.6, mat(0xcfcabe, { roughness: 0.95 }));
    placeBox(south, 0, 12, 0.04, south.len + 36, 0.05, 16, mat(0x4c5056, { roughness: 0.96 }));
  }

  for (const e of ringEdges(ring)) {
    const map = textures().net.clone();
    map.wrapS = map.wrapT = THREE.RepeatWrapping;
    map.repeat.set(Math.max(3, e.len / 6), Math.max(2, netH / 4));
    map.needsUpdate = true;
    const net = new THREE.Mesh(
      new THREE.PlaneGeometry(e.len, netH),
      new THREE.MeshStandardMaterial({
        map,
        color: 0xdfe4df,
        transparent: true,
        opacity: 0.45,
        side: THREE.DoubleSide,
        depthWrite: false,
        roughness: 1,
      })
    );
    net.position.set(e.mx, netH / 2, e.mz);
    net.quaternion.copy(new THREE.Quaternion().setFromUnitVectors(
      new THREE.Vector3(0, 0, 1),
      new THREE.Vector3(e.nx, 0, e.nz)
    ));
    scene.add(net);
    const poles = Math.max(2, Math.round(e.len / 14));
    for (let i = 0; i <= poles; i++) {
      const along = ((i / poles) - 0.5) * e.len;
      const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.08, 0.11, netH, 6), mat(0xf3f5f6));
      pole.position.set(e.mx + e.dx * along, netH / 2, e.mz + e.dz * along);
      scene.add(pole);
    }
  }

  if (L.render?.interiorPoles) {
    for (let row = 0; row < 4; row++) {
      const z = b.minZ + 5 + row * ((b.maxZ - b.minZ - 22) / 3);
      for (let i = 0; i < 8; i++) {
        const x = b.minX + 8 + i * ((b.maxX - b.minX - 16) / 7);
        if (!pointInRing(x, z, ring)) continue;
        const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.06, 0.08, netH * 0.92, 6), mat(0xf7f8f8));
        pole.position.set(x, netH * 0.46, z);
        scene.add(pole);
      }
    }
  }

  const depth = Math.hypot(b.w, b.d) > 0 ? Math.abs((b.maxZ - b.minZ) * Math.abs(tee.nz) + (b.maxX - b.minX) * Math.abs(tee.nx)) : 80;
  for (const dist of L.render?.markers || [50, 100]) {
    const travel = Math.min(dist, Math.max(18, depth - 14));
    const signMat = new THREE.MeshStandardMaterial({ map: yardSignTexture(String(dist)), roughness: 0.7 });
    for (const side of [-1, 1]) {
      const along = side * usable * 0.28;
      const marker = new THREE.Mesh(new THREE.BoxGeometry(1.7, 1.2, 0.1), signMat);
      marker.position.set(
        tee.mx + tee.dx * along + tee.nx * -travel,
        0.75,
        tee.mz + tee.dz * along + tee.nz * -travel
      );
      marker.quaternion.copy(edgeQuat(tee));
      scene.add(marker);
    }
  }
}

function showInfo(data) {
  if (!data) return;
  pTitle.textContent = data.name || '未命名';
  pMeta.textContent = [
    data.zone ? `分区：${data.zone}` : null,
    data.id ? `OSM/ID：${data.id}` : null,
    data.latlon ? `经纬（约）：${data.latlon[0].toFixed(6)}, ${data.latlon[1].toFixed(6)}` : null,
  ].filter(Boolean).join(' · ');
  pBadges.innerHTML = '';
  const badges = [];
  if (data.nameStatus) badges.push([data.nameStatus, /未|推定|估|对照/.test(data.nameStatus)]);
  if (data.levelsStatus) badges.push([`层高：${data.levelsStatus}`, true]);
  if (data.levels) badges.push([`${data.levels} 层 / 高约 ${data.height || data.levels * 3.3} m`, /估|航拍/.test(data.levelsStatus || '')]);
  if (data.roof?.pv) badges.push(['屋顶光伏（航拍可见）', false]);
  if (data.aerialNote) badges.push(['航拍对照形体', false]);
  if (data.massing === 'membrane_arch') badges.push(['膜结构拱顶（简化）', false]);
  for (const [text, warn] of badges) {
    const span = document.createElement('span');
    span.className = 'badge' + (warn ? '' : ' ok');
    span.textContent = text;
    pBadges.appendChild(span);
  }
  pDesc.textContent = [data.desc, data.aerialNote].filter(Boolean).join(' ');
  pSources.innerHTML = '';
  for (const s of data.sources || []) {
    const a = document.createElement('a');
    a.href = typeof s === 'string' ? s : '#';
    a.target = '_blank';
    a.rel = 'noopener';
    a.textContent = typeof s === 'string' ? s : JSON.stringify(s);
    pSources.appendChild(a);
    pSources.appendChild(document.createElement('br'));
  }
  panel.classList.add('visible');
}

function highlight(mesh) {
  if (selected && selected.material && selected.userData._baseColor != null) {
    selected.material.color.setHex(selected.userData._baseColor);
  }
  selected = mesh;
  if (!mesh || !mesh.material || !mesh.material.color) return;
  if (mesh.userData._baseColor == null) {
    mesh.userData._baseColor = mesh.material.color.getHex();
  }
  mesh.material.color.setHex(0xf0c36a);
}

renderer.domElement.addEventListener('pointerdown', (ev) => {
  if (!controls.isLocked && ev.button !== 0) return;
  const rect = renderer.domElement.getBoundingClientRect();
  pointer.x = ((ev.clientX - rect.left) / rect.width) * 2 - 1;
  pointer.y = -((ev.clientY - rect.top) / rect.height) * 2 + 1;
  raycaster.setFromCamera(pointer, camera);
  const hits = raycaster.intersectObjects(pickables, false);
  if (hits.length) {
    const obj = hits[0].object;
    highlight(obj);
    showInfo(obj.userData);
  }
});

addEventListener('resize', () => {
  camera.aspect = innerWidth / innerHeight;
  camera.updateProjectionMatrix();
  renderer.setSize(innerWidth, innerHeight);
});

const clock = new THREE.Clock();
const velocity = new THREE.Vector3();
const direction = new THREE.Vector3();

function animate() {
  requestAnimationFrame(animate);
  const dt = Math.min(clock.getDelta(), 0.05);
  velocity.x -= velocity.x * 8.0 * dt;
  velocity.z -= velocity.z * 8.0 * dt;
  direction.z = Number(key.w) - Number(key.s);
  direction.x = Number(key.d) - Number(key.a);
  direction.normalize();
  const speed = 28;
  if (controls.isLocked) {
    if (key.w || key.s) velocity.z -= direction.z * speed * dt;
    if (key.a || key.d) velocity.x -= direction.x * speed * dt;
    controls.moveRight(-velocity.x * dt);
    controls.moveForward(-velocity.z * dt);
    const obj = controls.getObject();
    if (key.up) obj.position.y += 12 * dt;
    if (key.down) obj.position.y -= 12 * dt;
    obj.position.y = Math.max(1.2, Math.min(120, obj.position.y));
  }
  renderer.render(scene, camera);
}

async function boot() {
  try {
    statusEl.textContent = '读取 campus.json…';
    const res = await fetch('./data/campus.json');
    if (!res.ok) throw new Error('campus.json HTTP ' + res.status);
    const data = await res.json();

    const ground = new THREE.Mesh(
      new THREE.CircleGeometry(480, 64),
      new THREE.MeshStandardMaterial({ color: 0x8faf7a, roughness: 1 })
    );
    ground.rotation.x = -Math.PI / 2;
    ground.receiveShadow = true;
    scene.add(ground);

    if (data.campus?.footprint) {
      addFlat(data.campus.footprint, 0.01, 0x9bbb82, {
        name: data.campus.name,
        desc: '校区范围（OSM）',
        sources: [`https://www.openstreetmap.org/way/${data.campus.osmId}`],
        clickable: true,
      }, 1);
    }

    // south lawn axis
    if (data.features?.southLawn?.polygon) {
      addFlat(data.features.southLawn.polygon, 0.02, 0x6f9e5c, {
        ...data.features.southLawn,
        clickable: true,
      });
    }
    if (data.features?.axisRoad?.path) {
      roadRibbon(data.features.axisRoad.path, data.features.axisRoad.width || 8, 0x5c5f66, 0.05);
    }

    for (const w of data.waters || []) {
      addFlat(w.footprint, 0.05, 0x4f90c8, { ...w, clickable: true }, 0.95);
      for (const e of ringEdges(w.footprint)) {
        addFlat(offsetEdgeQuad(e, 0.4, 2.6), 0.04, 0x6d8b56, { clickable: false });
        addFlat(offsetEdgeQuad(e, -0.2, 0.7), 0.065, 0xc9cdc6, { clickable: false });
      }
      if (w.name === '越湖') addLakeBoardwalk(w.footprint);
    }
    addFrame03Canopies();

    for (const p of data.leisure || []) {
      const kind = p.render?.kind;
      if (kind === 'track_field') addTrackField(p);
      else if (kind === 'blue_courts') addBlueCourts(p);
      else if (kind === 'golf_range') addGolfRange(p);
      else {
        const color = p.sport === 'basketball' ? 0xc45c3e : 0x5f9e5a;
        addFlat(p.footprint, 0.06, color, { ...p, clickable: true });
      }
    }

    for (const r of data.roads || []) {
      const col = r.highway === 'footway' || r.highway === 'path' ? 0xd9d2c5 : 0x5c5f66;
      roadRibbon(r.path, r.width, col);
    }

    if (data.features?.southGate) {
      addSouthGate(data.features.southGate);
    }

    const palette = {
      '推定': 0xd9d0c0,
      '区域已知/单栋未核对': 0xc8b7a0,
      '未核对': 0xb7b1a6,
      default: 0xcfc6b8,
    };

    for (const b of data.buildings || []) {
      const color = palette[b.nameStatus] || palette.default;
      if (b.massing === 'library_tiered' || b.massing === 'library_hetian' || (b.name || '').includes('图书馆')) {
        addLibraryMassing(b);
        continue;
      }
      if (b.massing === 'gym_hall') {
        addGymHall(b);
        continue;
      }
      if (b.massing === 'lake_tower') {
        addLakeTower(b);
        continue;
      }
      if (b.massing === 'membrane_arch') {
        addMembraneArch(b);
        continue;
      }
      if (b.massing === 'annex_punched') {
        addAnnexMassing(b);
        continue;
      }
      if (b.massing === 'light_hall') {
        addLightHall(b);
        continue;
      }
      if (b.massing === 'shangde_3') {
        await addShangde3(b);
        continue;
      }
      if (b.massing === 'shangde_neighbor') {
        addShangdeNeighbor(b);
        continue;
      }
      if (b.massing === 'garden_dorm') {
        addGardenDorm(b);
        continue;
      }
      if (b.massing === 'shop_row') {
        addShopRow(b);
        continue;
      }
      if (b.massing === 'dorm_gallery' || (b.name || '').includes('宿舍')) {
        addDormMassing({ ...b });
        continue;
      }
      const pale = b.roof?.type === 'folded_pitch' || b.roof?.type === 'pitched';
      const wall = b.id === '978955560'
        ? 0xd5d8dc
        : ((b.name || '').includes('食堂') ? 0xd6c3a8 : (pale ? 0xd7dad6 : color));
      const mesh = addExtruded(b.footprint, b.height, wall, b);
      // frame-09：图书馆南侧这一排是重复的折板光伏。544 和另外两栋尚学一样长，静帧里不是单独一条双坡。
      const southSawtooth = b.id === '978955544';
      if (b.roof?.type === 'folded_pitch' || southSawtooth) addFoldedRoof(b.footprint, b.height, b.roof);
      else if (b.roof?.type === 'pitched') addPitchedRoof(b.footprint, b.height, b.roof);
      else addFlatPv(b.footprint, b.height, b.roof);
      const ribbonRow = b.id === '978955542' || b.id === '978955543' || b.id === '978955544' || b.id === '978955549' || b.id === '978955550';
      if (ribbonRow) addRibbonBands(b.footprint, b.height, b.levels || 4);
      else if (pale || b.id === '978955560') addWindowBands(b.footprint, b.height, b.levels || 4);
      if (b.id === '978955552') addPunchedFacade(b.footprint, b.height, 2, { spacing: 4.4, ww: 1.7, wh: 1.25, color: 0x3a5164 });
      // 东北六栋没有近景。只加三层点窗和女儿墙，不挂园名，也不做外廊或光伏。
      if (!b.roof) {
        addPunchedFacade(b.footprint, b.height, b.levels || 3, { spacing: 3.4, ww: 1.25, wh: 1.15, color: 0x3a5164 });
        const parapet = mat(0xd5d8d4, { roughness: 0.86 });
        for (const e of ringEdges(b.footprint)) {
          if (e.len < 8) continue;
          placeBox(e, 0, 0.02, b.height + 0.32, e.len, 0.64, 0.28, parapet);
        }
      }
      void mesh;
    }

    addMingdePavilion();

    for (const lm of data.landmarks || []) {
      const [x, z] = lm.center;
      const post = new THREE.Mesh(
        new THREE.CylinderGeometry(0.35, 0.45, 3.2, 10),
        mat(0x2f9e8f)
      );
      post.position.set(x, 1.6, z);
      post.userData = { ...lm, clickable: true };
      scene.add(post);
      pickables.push(post);
      const label = lm.board || lm.name || '';
      const boardW = Math.min(7.4, 1.7 + label.length * 0.78);
      const board = new THREE.Mesh(
        new THREE.BoxGeometry(boardW, 1.35, 0.12),
        new THREE.MeshStandardMaterial({
          map: makeTextTexture(label, {
            w: 1024,
            h: 256,
            color: '#f4f7f4',
            bg: '#173038',
            font: 'bold 86px "WenQuanYi Micro Hei", "Droid Sans Fallback", sans-serif',
          }),
          roughness: 0.55,
        })
      );
      board.position.set(x, 4.15, z);
      board.userData = post.userData;
      scene.add(board);
      pickables.push(board);
    }

    // start near south gate looking north to lake/library
    controls.getObject().position.set(-18, 8, 380);
    camera.lookAt(-10, 4, 200);

    const params = new URLSearchParams(location.search);
    const view = params.get('view');
    const views = {
      gate: [-18, 22, 378, -18, 4, 320],
      aerial: [80, 160, 220, 0, 0, 0],
      track: [320, 90, 40, 201, 0, -45],
      trackTop: [186, 125, 28, 201, 0, -42],
      trackOblique: [280, 55, 20, 190, 4, -50],
      library: [-10, 28, -45, -14, 10, -110],
      dorm: [-250, 50, -300, -250, 10, -400],
      golf: [30, 55, 400, 90, 4, 280],
      libStairs: [-14, 10, -55, -14, 6, -95],
      libRoof: [10, 48, -70, -12, 20, -120],
      gymStand: [160, 22, 40, 190, 6, 90],
      tower: [-8, 32, -205, -25, 20, -272],
      standClose: [172, 12, -18, 150, 5, -52],
      libFront: [-12, 16, -52, -14, 8, -105],
      libWhole: [-8, 24, -40, -14, 9, -108],
      gymFront: [193, 24, 156, 193, 5, 108],
      nameStone: [-2, 22, 376, -18, 4, 324],
      golfStalls: [84, 18, 378, 84, 2, 255],
      northCourts: [200, 36, -70, 190, 3, -190],
      shangdeEnd: [-222.4, 1.8, 156, -248, 11.5, 153.6],
      shangdeLong: [-232, 7.5, 198, -305, 9, 142],
      shangdeCluster: [-155, 68, 248, -295, 8, 125],
      gateLow: [-18, 3.2, 362, -18, 2.2, 328],
      roofs: [-230, 55, 200, -340, 16, 80],
      annex: [28, 22, -48, 68, 8, -92],
    };
    if (view && views[view]) {
      const [x,y,z,lx,ly,lz] = views[view];
      controls.getObject().position.set(x,y,z);
      camera.lookAt(lx,ly,lz);
      overlay.classList.add('hidden');
    }
    if (params.get('shot') === '1') {
      overlay.classList.add('hidden');
      panel.classList.remove('visible');
      const hud = document.getElementById('hud');
      if (hud) hud.style.display = 'none';
      statusEl.style.display = 'none';
    }

    window.__campus = {
      scene, camera, controls, pickables, data, showInfo, highlight,
      setView(x, y, z, lx = 0, ly = 5, lz = 0) {
        controls.getObject().position.set(x, y, z);
        camera.lookAt(lx, ly, lz);
        camera.updateMatrixWorld(true);
      },
      pickName(substr) {
        const m = pickables.find((o) => (o.userData?.name || '').includes(substr));
        if (!m) return null;
        highlight(m); showInfo(m.userData);
        return m.userData.name;
      },
    };
    statusEl.textContent = `已加载 ${data.buildings.length} 栋体量 · ${data.roads.length} 条路 · 白天航拍对照细化 · 原点：越湖 OSM 中心`;
    animate();
  } catch (err) {
    console.error(err);
    statusEl.textContent = '加载失败：' + err.message;
  }
}

boot();

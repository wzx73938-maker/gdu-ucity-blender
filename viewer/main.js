// gdu_web_viewer — 广东工业大学大学城校区 1:1 场景 · Web 自由视角（阶段7.3 第十二轮 2026-12-19）
// 数据来源: scripts/gdu_export_web.py 导出的 viewer/campus.glb（Blender 世界 Z-up → three Y-up: (x, z, -y)）
// 相机: 自由飞行（yaw/pitch + WASD + Space/C），不使用任何轨道控制器 —— 世界不围绕单点旋转。
// 2026-12-19 第十六轮: 扁平 GLB 材质在视图片元里叠世界坐标程序化细节(砖缝/草地/颗粒/墙面微斑)。
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { DRACOLoader } from 'three/addons/loaders/DRACOLoader.js';

// Blender(x 东, y 北, z 上) → three(x, z, -y)。yaw=0 朝北(-Z), 右手为东(+X)
const P = (x, y, z) => new THREE.Vector3(x, z, -y);

// 预设机位（与 ref/ 参考截图机位同源; fov 为垂直视场角）
const PRESETS = [
  { key: '1', name: '南门',           eye: P(184, -548, 2.95 + 1.7),    tgt: P(184, -470, 9),      fov: 58 },
  { key: '2', name: '图书馆广场',     eye: P(74, -34, 14.44 - 0.55 + 1.7),   // 图书馆广场台地 14.44m 标高
    tgt: P(16, 0, 19.5), fov: 58 },
  { key: '3', name: '教学区',         eye: P(270, -252, 12.77 + 12),   tgt: P(250, -200, 15),     fov: 56 },
  { key: '4', name: '公共教学楼中楼', eye: P(208, 219, 14.01 + 10),    tgt: P(190, 196, 17.3),    fov: 60 },
  { key: '5', name: '田径场',         eye: P(-82, -297, 62),           tgt: P(-232, -157, 4),     fov: 56 },
  { key: '6', name: '宿舍区',         eye: P(-50, 360, 13.61 + 1.7),   tgt: P(-50, 540, 26),      fov: 62 },
  { key: '7', name: '文化活动中心',   eye: P(-322, 345, 13.01 + 18),   tgt: P(-262, 270, 10.8),    fov: 56 },
  { key: '8', name: '行政楼',         eye: P(152, -458, 0.74 + 28),    tgt: P(100, -386, 11),     fov: 56 },
  { key: '9', name: '体育区全景',     eye: P(-120, -520, 8.68 + 340),  tgt: P(-430, 40, 0),       fov: 55 },
  { key: '0', name: '校区全景',       eye: P(-197, -1720, 880),        tgt: P(-197, 205, 0),      fov: 52 },
];

const clamp = (v, a, b) => Math.max(a, Math.min(b, v));

// ---------------------------------------------------------------- renderer / scene
const app = document.getElementById('app');
const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' });
renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
renderer.setSize(window.innerWidth, window.innerHeight);
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.0;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
renderer.shadowMap.autoUpdate = false;            // 手动更新: 平移 > 半格才重渲阴影贴图
app.appendChild(renderer.domElement);

const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(56, window.innerWidth / window.innerHeight, 0.3, 8000);
camera.rotation.order = 'YXZ';

// 天空穹顶（渐变着色器）: 顶蓝 / 地平暖 / 底面暗绿
const skyUniforms = {
  topColor: { value: new THREE.Color(0x4f7fbe) },
  horizonColor: { value: new THREE.Color(0xecd9bc) },
  bottomColor: { value: new THREE.Color(0x8c9880) },
};
const skyMat = new THREE.ShaderMaterial({
  side: THREE.BackSide, depthWrite: false, fog: false, uniforms: skyUniforms,
  vertexShader: `varying vec3 vDir; void main(){ vDir = normalize(position); gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
  fragmentShader: `varying vec3 vDir; uniform vec3 topColor; uniform vec3 horizonColor; uniform vec3 bottomColor;
    void main(){ float h = normalize(vDir).y;
      vec3 c = mix(horizonColor, topColor, smoothstep(0.01, 0.46, h));
      c = mix(bottomColor, c, smoothstep(-0.26, 0.01, h));
      gl_FragColor = vec4(c, 1.0);
      #include <tonemapping_fragment>
      #include <colorspace_fragment>
    }`,
});
const sky = new THREE.Mesh(new THREE.SphereGeometry(5200, 48, 24), skyMat);
sky.frustumCulled = false;
scene.add(sky);
scene.fog = new THREE.Fog(0xecd9bc, 1500, 6800);

// 环境反射（玻璃/金属需要）: 用同一渐变球 + 亮"太阳"生成 PMREM
{
  const envScene = new THREE.Scene();
  const envMat = skyMat.clone();
  envMat.uniforms.topColor.value.set(0x9db2ca);     // 环境球比可见天空更柔: 避免水平面被蓝天染蓝
  envMat.uniforms.horizonColor.value.set(0xf3d9b2);
  envMat.uniforms.bottomColor.value.set(0x6f6b5a);
  envScene.add(new THREE.Mesh(new THREE.SphereGeometry(50, 32, 16), envMat));
  const ground = new THREE.Mesh(new THREE.CircleGeometry(49, 32), new THREE.MeshBasicMaterial({ color: 0x4d5847 }));
  ground.rotation.x = -Math.PI / 2; ground.position.y = -3; envScene.add(ground);
  const sunBall = new THREE.Mesh(new THREE.SphereGeometry(4.5, 16, 8), new THREE.MeshBasicMaterial({ color: new THREE.Color(6, 4.6, 2.8) }));
  sunBall.position.set(-26, 20, 22); envScene.add(sunBall);
  const pmrem = new THREE.PMREMGenerator(renderer);
  scene.environment = pmrem.fromScene(envScene, 0.03).texture;
  pmrem.dispose();
}

// 灯光: 半球环境光 + 低角度暖色太阳（西南偏西，与 Blender 黄昏管线同向）
const hemi = new THREE.HemisphereLight(0xffe6c8, 0x6b6a52, 0.62);
scene.add(hemi);
const SUN_DIR = new THREE.Vector3(-0.60, 0.47, 0.65).normalize();   // 指向太阳
const sun = new THREE.DirectionalLight(0xffd6a3, 2.7);
sun.castShadow = true;
sun.shadow.mapSize.set(2048, 2048);
sun.shadow.camera.left = -120; sun.shadow.camera.right = 120;
sun.shadow.camera.top = 120; sun.shadow.camera.bottom = -120;
sun.shadow.camera.near = 20; sun.shadow.camera.far = 950;
sun.shadow.bias = -0.0004;
sun.shadow.normalBias = 0.9;
scene.add(sun);
scene.add(sun.target);

// ---------------------------------------------------------------- 相机控制器（自由飞行）
let yaw = 0, pitch = 0;
let speed = 12;                 // m/s（滚轮可调）
let locked = false;
const keys = Object.create(null);
const shadowCell = new THREE.Vector2(1e9, 1e9);

function applyPreset(i, instant = true) {
  const p = PRESETS[clamp(i, 0, PRESETS.length - 1)];
  camera.position.copy(p.eye);
  const d = new THREE.Vector3().subVectors(p.tgt, p.eye).normalize();
  pitch = clamp(Math.asin(clamp(d.y, -1, 1)), -1.45, 1.45);
  yaw = Math.atan2(-d.x, -d.z);
  camera.fov = p.fov;
  camera.updateProjectionMatrix();
  shadowCell.set(1e9, 1e9);
  if (instant) renderOnce();
}

function renderOnce() {
  camera.rotation.set(pitch, yaw, 0, 'YXZ');
  sky.position.copy(camera.position);
  updateShadow(true);
  renderer.render(scene, camera);
}

function updateShadow(force) {
  const c = camera.position;
  const gx = Math.round(c.x / 40) * 40;
  const gz = Math.round(c.z / 40) * 40;
  if (!force && gx === shadowCell.x && gz === shadowCell.y) return;
  shadowCell.set(gx, gz);
  const gy = clamp(c.y, 10, 80);
  sun.target.position.set(gx, gy, gz);
  sun.position.copy(sun.target.position).addScaledVector(SUN_DIR, 420);
  sun.target.updateMatrixWorld();
  renderer.shadowMap.needsUpdate = true;
}

function updateMove(dt) {
  const sp = speed * ((keys.ShiftLeft || keys.ShiftRight) ? 3.2 : 1.0);
  const cp = Math.cos(pitch);
  const fx = -Math.sin(yaw) * cp, fy = Math.sin(pitch), fz = -Math.cos(yaw) * cp;   // 视线方向
  const rx = Math.cos(yaw), rz = -Math.sin(yaw);                                    // 右向(水平)
  let mx = 0, my = 0, mz = 0;
  if (keys.KeyW) { mx += fx; my += fy; mz += fz; }
  if (keys.KeyS) { mx -= fx; my -= fy; mz -= fz; }
  if (keys.KeyD) { mx += rx; mz += rz; }
  if (keys.KeyA) { mx -= rx; mz -= rz; }
  if (keys.Space) my += 1;
  if (keys.KeyC) my -= 1;
  const len = Math.hypot(mx, my, mz);
  if (len > 0) {
    const k = sp * dt / len;
    camera.position.x = clamp(camera.position.x + mx * k, -2200, 2200);
    camera.position.y = clamp(camera.position.y + my * k, 1.2, 1500);
    camera.position.z = clamp(camera.position.z + mz * k, -2200, 2200);
  }
}

// ---------------------------------------------------------------- 输入
const hint = document.getElementById('hint');
renderer.domElement.addEventListener('click', () => {
  if (renderer.domElement.requestPointerLock) renderer.domElement.requestPointerLock();
});
document.addEventListener('pointerlockchange', () => {
  locked = document.pointerLockElement === renderer.domElement;
  hint.style.opacity = locked ? '0' : '1';
});
document.addEventListener('mousemove', (e) => {
  if (!locked) return;
  yaw -= e.movementX * 0.0022;
  pitch = clamp(pitch - e.movementY * 0.0022, -1.45, 1.45);
});
window.addEventListener('keydown', (e) => {
  keys[e.code] = true;
  if (e.code === 'Space' || e.code.startsWith('Arrow')) e.preventDefault();
  if (e.code === 'KeyR') applyPreset(0);
  const m = e.code.match(/^(Digit|Numpad)([0-9])$/);
  if (m) {
    const n = parseInt(m[2], 10);
    applyPreset(n === 0 ? 9 : n - 1);
  }
});
window.addEventListener('keyup', (e) => { keys[e.code] = false; });
window.addEventListener('blur', () => { for (const k in keys) keys[k] = false; });
renderer.domElement.addEventListener('wheel', (e) => {
  e.preventDefault();
  speed = clamp(speed * (e.deltaY < 0 ? 1.15 : 0.87), 3, 300);
  document.getElementById('spd').textContent = speed < 10 ? speed.toFixed(1) : Math.round(speed);
}, { passive: false });
window.addEventListener('resize', () => {
  camera.aspect = window.innerWidth / window.innerHeight;
  camera.updateProjectionMatrix();
  renderer.setSize(window.innerWidth, window.innerHeight);
});

// 预设按钮
const presetBox = document.getElementById('presets');
PRESETS.forEach((p, i) => {
  const b = document.createElement('button');
  b.innerHTML = '<kbd>' + p.key + '</kbd>' + p.name;
  b.addEventListener('click', () => applyPreset(i));
  presetBox.appendChild(b);
});

// URL 参数（自动化截图/分享视角）: ?preset=5&hud=0
const q = new URLSearchParams(location.search);
if (q.get('hud') === '0') document.querySelectorAll('.hud').forEach(el => el.classList.add('hidden'));

// ---------------------------------------------------------------- 程序化细节（世界坐标着地）
// GLB 里材质是扁平色（Blender 程序化节点不随 glTF 导出）。这里在片元里按世界坐标叠一层
// 廉价图案：铺装砖缝、草地斑块、路面颗粒、墙面微斑驳 —— 不改几何/不重导 GLB，仅视图着色。
const GDU_PAT_GLSL = `
float gdu_h(vec2 p){ p = fract(p * vec2(127.1, 311.7)); p += dot(p, p + 34.7); return fract(p.x * p.y); }
float gdu_vn(vec2 p){ vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(gdu_h(i), gdu_h(i + vec2(1.0, 0.0)), f.x),
             mix(gdu_h(i + vec2(0.0, 1.0)), gdu_h(i + vec2(1.0, 1.0)), f.x), f.y); }
`;
const GDU_PAT_BODY = {
  1: `  // 铺装: 0.8x0.4m 错缝砖 + 砖间色差 + 勾缝暗线
  vec2 g = vGduW.xz / vec2(0.8, 0.4);
  g.x += 0.5 * floor(g.y);
  vec2 f = fract(g);
  float jd = min(min(f.x, 1.0 - f.x) * 0.8, min(f.y, 1.0 - f.y) * 0.4);
  float joint = smoothstep(0.012, 0.034, jd);
  float tid = gdu_h(floor(g) + 3.7);
  diffuseColor.rgb *= (0.80 + 0.34 * tid) * mix(0.50, 1.0, joint);
`,
  2: `  // 草地: 三尺度斑块(≈22m / 2.4m / 0.5m) + 深浅绿相间
  vec2 wp = vGduW.xz;
  float g1 = gdu_vn(wp * 0.045);
  float g2 = gdu_vn(wp * 0.42);
  float g3 = gdu_vn(wp * 1.90);
  diffuseColor.rgb *= (0.72 + 0.36 * g1 + 0.22 * g2 + 0.12 * g3);
  diffuseColor.rgb = mix(diffuseColor.rgb * vec3(0.84, 0.95, 0.82), diffuseColor.rgb, clamp(g1 * 1.5, 0.0, 1.0));
`,
  3: `  // 路面/硬化地: 细颗粒
  float rn = gdu_vn(vGduW.xz * 3.3) * 0.55 + gdu_vn(vGduW.xz * 10.0) * 0.45;
  diffuseColor.rgb *= 0.90 + 0.18 * rn;
`,
  4: `  // 墙面/石材/混凝土: 竖向展开的双频微斑驳
  vec2 wq = vec2(vGduW.x + vGduW.z, vGduW.y);
  float wn = gdu_vn(wq * 0.21);
  float wf = gdu_vn(wq * 1.35);
  diffuseColor.rgb *= 0.92 + 0.12 * wn + 0.05 * wf;
`,
};

function gduPatternMode(n) {
  if (n.includes('pave') || n.includes('paving')) return 1;
  if (n.includes('grass') || n.includes('far_ground')) return 2;   // 远景底板同色同质(消"绿板边界")
  if (n.includes('road') || n.includes('walk')) return 3;
  if (n.includes('wall') || n.includes('stone') || n.includes('concrete') ||
      n.includes('plinth') || n.includes('parapet') || n.includes('block') ||
      n.includes('sp_clay') || n.includes('sp_court')) return 4;
  return 0;
}

function applyPattern(m, n) {
  const mode = gduPatternMode(n);
  if (!mode) return;
  m.onBeforeCompile = (shader) => {
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', '#include <common>\nvarying vec3 vGduW;')
      .replace('#include <begin_vertex>',
               '#include <begin_vertex>\nvGduW = (modelMatrix * vec4(transformed, 1.0)).xyz;');
    shader.fragmentShader = shader.fragmentShader
      .replace('#include <common>', '#include <common>\nvarying vec3 vGduW;\n' + GDU_PAT_GLSL)
      .replace('#include <color_fragment>', '#include <color_fragment>\n' + GDU_PAT_BODY[mode]);
  };
  m.customProgramCacheKey = () => 'gdu_pat_' + mode;
}

// ---------------------------------------------------------------- 载入 GLB（Draco）
const loadEl = document.getElementById('load');
const barEl = document.querySelector('#bar i');
const txtEl = document.getElementById('loadtxt');
const draco = new DRACOLoader();
draco.setDecoderPath('./lib/draco/gltf/');
const loader = new GLTFLoader();
loader.setDRACOLoader(draco);
let loaded = false;

loader.load('./campus.glb', (gltf) => {
  const root = gltf.scene;
  const seen = new Set();
  let meshCount = 0, triCount = 0;
  let _grassCol = null;
  root.traverse((o) => {
    if (!o.isMesh) return;
    meshCount++;
    o.castShadow = true;
    o.receiveShadow = true;
    const g = o.geometry;
    if (g && g.index) triCount += g.index.count / 3;
    const _mm = o.material;
    if (_mm && _mm.name && _mm.name.toLowerCase().includes('grass') && !_grassCol) _grassCol = _mm.color.clone();
    if (_mm && _mm.name && _mm.name.toLowerCase().includes('far_ground')) _mm.userData.gduFar = true;
    else if (g && g.attributes.position) triCount += g.attributes.position.count / 3;
    const m = o.material;
    if (m && !seen.has(m.uuid)) {
      seen.add(m.uuid);
      m.envMapIntensity = 0.8;
      const n = (m.name || '').toLowerCase();
      if (n.includes('glass') || n.includes('water') || n.includes('pool')) {
        m.roughness = Math.min(m.roughness ?? 1, 0.16);
        m.envMapIntensity = 1.5;
      } else if (n.includes('metal') || n.includes('gold')) {
        m.envMapIntensity = 1.3;
      } else {
        applyPattern(m, n);
      }
    }
  });
  scene.add(root);
  loaded = true;
  console.log('[gdu-web] meshes=' + meshCount + ' tris=' + Math.round(triCount) + ' materials=' + seen.size);
  if (_grassCol) { root.traverse((o) => { const m = o.material; if (m && m.userData && m.userData.gduFar) m.color.copy(_grassCol); }); }
  loadEl.classList.add('done');
  const p = parseInt(q.get('preset') || '0', 10);
  applyPreset(isNaN(p) ? 0 : p);
  if (q.get('hud') === '0') hint.classList.add('hidden');
  window.__gdu = { scene, camera, renderer, applyPreset, ready: true };
}, (ev) => {
  if (ev.lengthComputable) {
    const pc = Math.round(ev.loaded / ev.total * 100);
    barEl.style.width = pc + '%';
    txtEl.textContent = 'campus.glb  ' + (ev.loaded / 1048576).toFixed(1) + ' / ' + (ev.total / 1048576).toFixed(1) + ' MB';
  }
}, (err) => {
  txtEl.textContent = '载入失败: ' + (err && err.message ? err.message : err) + ' —— 请确认通过 http://127.0.0.1 服务打开（启动Web查看器.bat）';
  console.error(err);
});

// ---------------------------------------------------------------- 主循环
const clock = new THREE.Clock();
let frames = 0, acc = 0;
const fpsEl = document.getElementById('fps');
function tick() {
  requestAnimationFrame(tick);
  const dt = Math.min(clock.getDelta(), 0.05);
  if (loaded) {
    updateMove(dt);
    camera.rotation.set(pitch, yaw, 0, 'YXZ');
    sky.position.copy(camera.position);
    updateShadow(false);
  }
  renderer.render(scene, camera);
  frames++; acc += dt;
  if (acc >= 0.5) { fpsEl.textContent = Math.round(frames / acc) + ' FPS'; frames = 0; acc = 0; }
}
tick();

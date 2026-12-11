/**
 * Model 3D Yuna (VRM) di kanvas kecil yang ikut berpindah bersama Yuna di layar.
 * Semua gerakan dibuat procedural dari rig humanoid VRM: idle (napas, goyang),
 * jalan, menggantung saat dipegang, mendarat, melambai, kepala & mata mengikuti
 * kursor, ekspresi, kedip, dan gerak mulut (lip sync).
 *
 * Gaya tampilan ("3d" | "2.5d"): 3D memakai kamera perspektif dan Yuna menoleh penuh ke arah
 * jalannya. 2.5D memakai kamera ortografis (tanpa perspektif, terlihat datar seperti karakter
 * anime), cahaya lebih rata, dan badannya tetap hampir menghadap ke depan saat berjalan.
 */
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { VRMLoaderPlugin, VRMUtils } from "@pixiv/three-vrm";
import { cleanWeights, limbOf, withoutBridges } from "./limbs.js";

/** Ukuran kanvas pada skala 100% (px CSS) per tampilan: seluruh badan atau setengah badan. */
export const VIEWS = Object.freeze({
  full: { w: 260, h: 420 },
  half: { w: 320, h: 340 },
});
export const MIN_SCALE = 0.6;
export const MAX_SCALE = 2.5;
const FOV = 22;
const FOOT_MARGIN = 0.03; // meter ruang di bawah kaki
const HEAD_MARGIN = 0.06; // meter ruang di atas kepala (setengah badan)
const WAIST_DROP = 0.06; // setengah badan dipotong sedikit di bawah pinggul (meter)
const SEAT_DROP = 0.09; // pantat ada segini di bawah sendi pinggul (meter)
const BEAT_HZ = 2; // ketukan goyangan saat musik diputar (120 BPM)

const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
/** Sudut ke rentang (-π, π], supaya putaran selalu lewat jalan terpendek. */
const wrapAngle = (r) => r - Math.PI * 2 * Math.ceil((r - Math.PI) / (Math.PI * 2));

/** Buang segitiga yang menyambung kaki kiri-kanan atau tangan ke badan/rok (lihat limbs.js). */
function separateLimbs(vrm) {
  const humanOf = new Map();
  for (const [name, hb] of Object.entries(vrm.humanoid.humanBones)) if (hb?.node) humanOf.set(hb.node, name);
  // Tulang tambahan (rok, rambut, lengan baju) ikut tulang humanoid terdekat di atasnya
  const groupOfBone = (bone) => {
    for (let o = bone; o; o = o.parent) if (humanOf.has(o)) return limbOf(humanOf.get(o));
    return null;
  };
  vrm.scene.traverse((mesh) => {
    const geo = mesh.isSkinnedMesh ? mesh.geometry : null;
    if (!geo?.index) return;
    const boneGroups = mesh.skeleton.bones.map(groupOfBone);
    const si = geo.getAttribute("skinIndex");
    const sw = geo.getAttribute("skinWeight");
    const groups = new Array(si.count); // kelompok tulang dominan per vertex
    for (let v = 0; v < si.count; v++) {
      const w = [0, 1, 2, 3].map((c) => sw.getComponent(v, c));
      const g = [0, 1, 2, 3].map((c) => boneGroups[si.getComponent(v, c)]);
      const clean = cleanWeights(w, g);
      if (clean) clean.forEach((x, c) => sw.setComponent(v, c, x));
      groups[v] = g[w.indexOf(Math.max(...w))];
    }
    sw.needsUpdate = true;
    const keep = withoutBridges(geo.index.array, groups);
    if (keep) geo.setIndex(keep);
  });
}
const approach = (cur, target, rate, dt) => cur + (target - cur) * Math.min(1, dt * rate);

export function createAvatar(container, modelPath) {
  const canvas = document.createElement("canvas");
  container.appendChild(canvas);
  const renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true, preserveDrawingBuffer: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  const view = { framing: "full", w: VIEWS.full.w, h: VIEWS.full.h, scale: 1 }; // kanvas sekarang
  renderer.setSize(view.w, view.h);
  renderer.setClearColor(0x000000, 0);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  const gl = renderer.getContext();

  const scene = new THREE.Scene();
  const perspCamera = new THREE.PerspectiveCamera(FOV, view.w / view.h, 0.05, 30);
  const orthoCamera = new THREE.OrthographicCamera(-1, 1, 1, -1, 0.05, 30);
  let camera = perspCamera;
  let style = "3d";
  const ambient = new THREE.AmbientLight(0xffffff, 0.95);
  scene.add(ambient);
  const key = new THREE.DirectionalLight(0xffffff, 2.1);
  key.position.set(1, 2.2, 2);
  scene.add(key);
  const fill = new THREE.DirectionalLight(0xfff1e0, 0.6);
  fill.position.set(-2, 1, -1);
  scene.add(fill);

  const lookTarget = new THREE.Object3D();
  scene.add(lookTarget);
  const rig = new THREE.Group(); // dipindah di dunia 3D supaya rambut (spring bone) ikut "terayun"
  scene.add(rig);

  let vrm = null;
  let baseYaw = 0;
  let viewYaw = 0; // sudut pandang pilihan (radian), dipakai saat tidak berjalan
  let hipsRestY = 0;
  let hipsWorldY = 0; // tinggi pinggul di dunia saat pose diam (batas bawah setengah badan)
  let metersPerPx = 0.003;
  let resized = false; // kanvas baru berubah ukuran: lompatan posisinya bukan gerakan Yuna
  const camBase = new THREE.Vector3();
  const camTarget = new THREE.Vector3();

  // Status animasi (semua dihaluskan supaya transisinya lembut)
  const anim = {
    walk: 0, drag: 0, land: 0, wave: 0, waveTimer: 0, phase: 0,
    yaw: 0, tilt: 0, headYaw: 0, headPitch: 0,
    expr: "neutral", exprWeight: 0, exprTarget: 0, exprTimer: 0,
    sit: 0, ledge: 0, sleep: 0, groove: 0, jump: 0,
    blinkTimer: 2 + Math.random() * 3, blinkPhase: -1,
  };
  const mouth = { aa: 0, ih: 0, ou: 0, ee: 0, oh: 0 };
  const VISEMES = Object.keys(mouth);

  const loader = new GLTFLoader();
  loader.register((parser) => new VRMLoaderPlugin(parser));
  let modelUrl = null;
  let loadId = 0;

  /** Muat model VRM lalu ganti model lama (kalau ada). Gerakan & ekspresi tetap jalan. */
  function loadModel(url) {
    const id = ++loadId;
    modelUrl = url;
    return loader.loadAsync(url).then((gltf) => {
      const next = gltf.userData.vrm;
      if (id !== loadId) {
        VRMUtils.deepDispose(next.scene); // sudah diganti pilihan yang lebih baru
        return;
      }
      VRMUtils.removeUnnecessaryVertices(gltf.scene);
      separateLimbs(next);
      // combineSkeletons sengaja tidak dipakai: pada model dengan banyak tulang dan
      // mesh yang memakai subset tulang berbeda (mis. model dari game), indeks tulang
      // bisa tertukar sehingga rambut ikut terseret tulang kaki saat berjalan.
      if (next.meta?.metaVersion === "0") VRMUtils.rotateVRM0(next);
      next.scene.traverse((o) => (o.frustumCulled = false));
      if (vrm) {
        rig.remove(vrm.scene);
        VRMUtils.deepDispose(vrm.scene);
      }
      vrm = next;
      rig.add(vrm.scene);
      baseYaw = vrm.scene.rotation.y;
      if (vrm.lookAt) vrm.lookAt.target = lookTarget;
      hipsRestY = bone("hips").position.y;
      vrm.scene.updateMatrixWorld(true);
      hipsWorldY = bone("hips").getWorldPosition(new THREE.Vector3()).y;
      frameCamera();
    });
  }
  const ready = loadModel(modelPath);

  function bone(name) {
    return vrm.humanoid.getNormalizedBoneNode(name);
  }
  function rot(name, x, y, z) {
    bone(name)?.rotation.set(x, y, z);
  }
  /** Geser rotasi tulang ke (x, y, z) sebanyak k (0..1). */
  function blend(name, x, y, z, k) {
    const r = bone(name)?.rotation;
    if (!r || k <= 0.001) return;
    r.set(THREE.MathUtils.lerp(r.x, x, k), THREE.MathUtils.lerp(r.y, y, k), THREE.MathUtils.lerp(r.z, z, k));
  }

  /**
   * Seluruh badan: kaki tepat di bawah kanvas. Setengah badan: dari kepala sampai sedikit
   * di bawah pinggul, jadi tepi bawah kanvas memotong badan (seperti VTuber).
   */
  function frameCamera() {
    const offset = rig.position.clone();
    rig.position.set(0, 0, 0);
    rig.updateMatrixWorld(true);
    const box = new THREE.Box3().setFromObject(vrm.scene);
    let bottom, viewH;
    if (view.framing === "half") {
      bottom = hipsWorldY - WAIST_DROP;
      viewH = box.max.y + HEAD_MARGIN - bottom;
    } else {
      viewH = (box.max.y - Math.min(0, box.min.y)) * 1.12;
      bottom = -FOOT_MARGIN;
    }
    rig.position.copy(offset);
    const dist = viewH / 2 / Math.tan(THREE.MathUtils.degToRad(FOV / 2));
    const centerY = bottom + viewH / 2;
    if (camera.isOrthographicCamera) {
      const halfW = (viewH / 2) * (view.w / view.h);
      Object.assign(camera, { left: -halfW, right: halfW, top: viewH / 2, bottom: -viewH / 2 });
    } else camera.aspect = view.w / view.h;
    camera.updateProjectionMatrix();
    camBase.set(0, centerY, dist);
    camTarget.set(0, centerY, 0);
    camera.position.set(camBase.x + offset.x, camBase.y + offset.y, camBase.z);
    camera.lookAt(camTarget.x + offset.x, camTarget.y + offset.y, camTarget.z);
    metersPerPx = viewH / view.h;
  }

  /** Geser rig & kamera bersama di dunia 3D: gambar sama, tapi rambut terasa inersianya. */
  function shiftWorld(dxPx, dyPx) {
    const dx = dxPx * metersPerPx;
    const dy = -dyPx * metersPerPx;
    rig.position.x += dx;
    rig.position.y += dy;
    // cegah angka membesar terus: kembalikan ke dekat nol tanpa mengubah gambar
    if (Math.abs(rig.position.x) > 50 || Math.abs(rig.position.y) > 50) rig.position.set(0, 0, 0);
    camera.position.set(camBase.x + rig.position.x, camBase.y + rig.position.y, camBase.z);
    camera.lookAt(camTarget.x + rig.position.x, camTarget.y + rig.position.y, camTarget.z);
  }

  // ------------------------------------------------------------------ pose
  function pose(t, dt, c) {
    const a = anim;
    a.walk = approach(a.walk, c.state === "walk" ? 1 : 0, 6, dt);
    // Setengah badan tidak pernah terangkat dari lantai, jadi tidak menggantung saat digeser
    const lifted = view.framing === "full" && (c.state === "drag" || c.state === "fall");
    a.drag = approach(a.drag, lifted ? 1 : 0, 9, dt);
    a.land = c.state === "land" ? 1 : approach(a.land, 0, 5, dt);
    a.waveTimer = Math.max(0, a.waveTimer - dt);
    a.wave = approach(a.wave, a.waveTimer > 0 ? 1 : 0, 7, dt);
    a.phase += dt * Math.PI * 2 * 1.75 * Math.sqrt(c.pace ?? 1); // langkah lebih cepat saat bergegas
    // Berjalan: menghadap arah jalan. Selain itu: sudut pandang pilihan di Pengaturan.
    // 2.5D: hanya sedikit menyerong supaya tetap terlihat seperti gambar yang menghadap kamu.
    const yawTarget = c.facing ? c.facing * (style === "2.5d" ? 0.35 : 1.15) : viewYaw;
    a.yaw = wrapAngle(a.yaw + wrapAngle(yawTarget - a.yaw) * Math.min(1, dt * 5));
    a.tilt = approach(a.tilt, c.state === "drag" ? clamp(-c.vx * 0.0005, -0.35, 0.35) : 0, 6, dt);

    const { walk: w, drag: d, land: l, wave: wv, phase: p } = a;
    const breathe = Math.sin(t * 1.6);
    const sway = Math.sin(t * 0.55) * (1 - w);
    const s = Math.sin(p);
    const cL = Math.cos(p);
    const cR = Math.cos(p + Math.PI);
    const dangle = Math.sin(t * 3.2);

    // Badan
    vrm.scene.rotation.y = baseYaw + a.yaw;
    bone("hips").position.y = hipsRestY - 0.022 * Math.abs(s) * w - 0.07 * l;
    rot("hips", 0.1 * l, 0.09 * s * w, -0.012 * sway + a.tilt + 0.03 * cL * w);
    rot("spine", 0.015 * breathe + 0.04 * w + 0.12 * l, -0.07 * s * w, 0.012 * sway);
    rot("chest", 0.02 * breathe, -0.03 * s * w, 0);

    // Kaki: siklus jalan + menggantung saat dipegang + jongkok saat mendarat
    const legs = [
      ["left", -1, cL],
      ["right", 1, cR],
    ];
    for (const [side, sign, c2] of legs) {
      const swing = sign * 0.42 * s * w; // negatif = ke depan
      const knee = w * (0.08 + 0.62 * Math.max(0, c2)) + d * (0.28 + 0.12 * sign * dangle) + 0.75 * l;
      const thigh = swing + d * (-0.18 + 0.1 * sign * dangle) - 0.55 * l;
      rot(`${side}UpperLeg`, thigh, 0, 0);
      rot(`${side}LowerLeg`, knee, 0, 0);
      rot(`${side}Foot`, -0.5 * (thigh + knee) * (w + l) - 0.2 * w * Math.max(0, c2) + 0.35 * d, 0, 0);
    }

    // Lengan: turun dari T-pose, berayun saat jalan, terangkat saat dipegang
    const armDown = 1.22 - 0.55 * d;
    const armSwing = 0.32 * s * w;
    rot("leftUpperArm", armSwing - 0.1 * d, 0, -armDown + 0.02 * breathe);
    rot("leftLowerArm", 0, -0.25 - 0.25 * w, -0.12 - 0.3 * d);
    rot("rightUpperArm", -armSwing - 0.1 * d, 0, armDown - 0.02 * breathe);
    rot("rightLowerArm", 0, 0.25 + 0.25 * w, 0.12 + 0.3 * d);
    rot("leftHand", 0, 0, -0.12);
    rot("rightHand", 0, 0, 0.12);

    // Melambai (lengan kanan)
    if (wv > 0.001) {
      const r = bone("rightUpperArm").rotation;
      r.z = THREE.MathUtils.lerp(r.z, -0.95, wv);
      r.x = THREE.MathUtils.lerp(r.x, -0.25, wv);
      const f = bone("rightLowerArm").rotation;
      f.set(0, THREE.MathUtils.lerp(f.y, 0.15, wv), THREE.MathUtils.lerp(f.z, -0.55 + 0.38 * Math.sin(t * 11), wv));
      bone("rightHand").rotation.z = THREE.MathUtils.lerp(0.12, -0.1, wv);
    }

    // Jari sedikit menekuk
    for (const side of ["left", "right"]) {
      const sg = side === "left" ? -1 : 1;
      for (const [finger, k] of [["Index", 0.15], ["Middle", 0.22], ["Ring", 0.28], ["Little", 0.34]])
        for (const seg of ["Proximal", "Intermediate", "Distal"]) bone(`${side}${finger}${seg}`)?.rotation.set(0, 0, sg * k);
    }

    // ---------------------------------------------------------- kegiatan saat idle
    const sitting = c.state === "sit";
    a.sit = approach(a.sit, sitting ? 1 : 0, 5, dt);
    if (sitting) a.ledge = c.perched ? 1 : 0; // duduk di tepi jendela (kaki menjuntai) atau di lantai
    a.sleep = approach(a.sleep, c.sleeping ? 1 : 0, 1.5, dt);
    a.groove = approach(a.groove, c.groove && (c.state === "idle" || sitting) ? 1 : 0, 3, dt);
    a.jump = approach(a.jump, c.state === "jump" ? 1 : 0, 10, dt);
    const { sit: k, ledge: L, sleep: sl, jump: j } = a;
    const beat = t * Math.PI * 2 * BEAT_HZ;
    const half = Math.sin(beat / 2);
    const bounce = Math.abs(Math.sin(beat));

    if (k > 0.001) {
      const floor = k * (1 - L);
      bone("hips").position.y = THREE.MathUtils.lerp(bone("hips").position.y, hipsRestY * 0.3, floor);
      blend("hips", -0.08 * (1 - L), 0, 0, k);
      blend("spine", 0.06 + 0.16 * (1 - L) + 0.2 * sl, 0, 0, k);
      blend("chest", 0.04 + 0.1 * sl, 0, 0, k);
      for (const [side, sign] of [["left", -1], ["right", 1]]) {
        // Di tepi jendela kaki menjuntai dan mengayun pelan (lebih cepat kalau ada musik)
        const kick = (0.16 * Math.sin(t * 1.7 + sign) + 0.22 * a.groove * Math.sin(beat + (sign * Math.PI) / 2)) * (1 - sl);
        blend(`${side}UpperLeg`, L ? -1.5 : -1.95, 0, sign * 0.06, k);
        blend(`${side}LowerLeg`, L ? 1.4 + kick : 2.45, 0, 0, k);
        blend(`${side}Foot`, L ? 0.15 : -0.35, 0, 0, k);
        // Tangan bertumpu di samping pinggul, atau memeluk lutut saat duduk di lantai
        blend(`${side}UpperArm`, L ? 0.25 : -0.85, 0, sign * (L ? 1.2 : 1.05), k);
        blend(`${side}LowerArm`, 0, sign * (L ? 0.35 : 1.25), 0, k);
      }
    }

    // Bergoyang mengikuti musik (berdiri)
    const g = a.groove * (1 - k);
    if (g > 0.001) {
      bone("hips").position.y -= 0.03 * bounce * g;
      bone("hips").rotation.z += 0.08 * half * g;
      bone("spine").rotation.z -= 0.06 * half * g;
      bone("chest").rotation.y += 0.08 * half * g;
      for (const [side, sign] of [["left", -1], ["right", 1]]) {
        bone(`${side}UpperLeg`).rotation.x -= 0.08 * bounce * g;
        bone(`${side}LowerLeg`).rotation.x += 0.16 * bounce * g;
        bone(`${side}Foot`).rotation.x -= 0.08 * bounce * g;
        bone(`${side}UpperArm`).rotation.x += sign * 0.3 * half * g;
        bone(`${side}UpperArm`).rotation.z -= sign * 0.25 * g;
        bone(`${side}LowerArm`).rotation.y += sign * 0.5 * g;
      }
    }

    // Meloncat: lutut ditekuk, tangan terangkat
    if (j > 0.001) {
      for (const [side, sign] of [["left", -1], ["right", 1]]) {
        bone(`${side}UpperLeg`).rotation.x -= 0.6 * j;
        bone(`${side}LowerLeg`).rotation.x += 1.0 * j;
        blend(`${side}UpperArm`, -0.3, 0, sign * 0.5, j);
      }
    }

    // Kepala mengikuti kursor (dibatasi), mengangguk kecil saat bicara
    let targetYaw = 0;
    let targetPitch = 0;
    // Saat membelakangi layar kepala tidak ikut kursor (lehernya tidak bisa memutar sejauh itu)
    const follow = clamp(Math.cos(a.yaw) / Math.cos(1.2), 0, 1);
    if (c.look && d < 0.5 && follow > 0) {
      const head = new THREE.Vector3();
      bone("head").getWorldPosition(head);
      head.project(camera);
      const hx = ((head.x + 1) / 2) * view.w;
      const hy = ((1 - head.y) / 2) * view.h;
      const dx = c.look.x - hx;
      const dy = c.look.y - hy;
      targetYaw = clamp((dx / (Math.abs(dx) + 350)) * 0.75 - a.yaw, -0.6, 0.6) * follow;
      targetPitch = clamp((dy / (Math.abs(dy) + 350)) * 0.4, -0.25, 0.3) * follow;
    }
    a.headYaw = approach(a.headYaw, targetYaw * (1 - w * 0.6) * (1 - sl), 5, dt);
    a.headPitch = approach(a.headPitch, targetPitch * (1 - sl), 5, dt);
    const nod = c.speaking ? 0.035 * Math.sin(t * 5.2) : 0;
    const bob = 0.07 * Math.sin(beat) * a.groove; // mengangguk mengikuti ketukan
    const doze = sl * (0.04 * Math.sin(t * 0.9)); // kepala terangguk-angguk pelan saat tidur
    rot("neck", 0.02 + a.headPitch * 0.35 + 0.28 * sl, a.headYaw * 0.4, 0.02 * sway + 0.05 * half * a.groove);
    rot("head", a.headPitch * 0.65 + nod + 0.15 * d + bob + 0.38 * sl + doze, a.headYaw * 0.6, 0.04 * (1 - w) + 0.16 * sl);
  }

  // ------------------------------------------------------------------ wajah
  function face(dt, c) {
    const em = vrm.expressionManager;
    const a = anim;
    if (a.exprTimer > 0) {
      a.exprTimer -= dt;
      if (a.exprTimer <= 0) a.exprTarget = 0;
    }
    a.exprWeight = approach(a.exprWeight, a.exprTarget, 7, dt);
    for (const name of ["happy", "angry", "sad", "relaxed", "surprised"])
      em.setValue(name, name === a.expr ? a.exprWeight : 0);

    let blink = 0;
    a.blinkTimer -= dt;
    if (a.blinkTimer <= 0 && a.blinkPhase < 0) {
      a.blinkPhase = 0;
      a.blinkTimer = 2.5 + Math.random() * 4;
    }
    if (a.blinkPhase >= 0) {
      a.blinkPhase += dt / 0.16;
      blink = Math.sin(Math.min(1, a.blinkPhase) * Math.PI);
      if (a.blinkPhase >= 1) a.blinkPhase = -1;
    }
    em.setValue("blink", Math.max(blink, a.sleep)); // tidur: mata terpejam

    const target = c.visemes ?? {};
    for (const v of VISEMES) {
      mouth[v] = approach(mouth[v], target[v] ?? 0, 18, dt);
      em.setValue(v, mouth[v]);
    }

    // Mata mengikuti kursor
    if (c.look && camera.isOrthographicCamera) {
      // Tanpa perspektif: titik di layar tepat di depan wajah, sejauh kamera
      lookTarget.position.set((c.look.x / view.w) * 2 - 1, -(c.look.y / view.h) * 2 + 1, 0).unproject(camera);
      lookTarget.position.z = camera.position.z;
    } else if (c.look) {
      const ndc = new THREE.Vector3((c.look.x / view.w) * 2 - 1, -(c.look.y / view.h) * 2 + 1, 0.5).unproject(camera);
      const dir = ndc.sub(camera.position).normalize();
      lookTarget.position.copy(camera.position).addScaledVector(dir, camera.position.z);
    } else lookTarget.position.copy(camera.position);
  }

  // ------------------------------------------------------------------ API
  return {
    ready,
    canvas,
    /** Ukuran kanvas sekarang (px CSS). */
    get width() {
      return view.w;
    },
    get height() {
      return view.h;
    },
    /**
     * Tampilan ("full" | "half") dan ukuran (1 = normal). maxHeight = tinggi layar yang
     * tersedia, supaya kanvas tidak lebih tinggi dari layar.
     */
    setView({ framing = view.framing, scale = view.scale, maxHeight = Infinity } = {}) {
      view.framing = framing === "half" ? "half" : "full";
      const base = VIEWS[view.framing];
      view.scale = clamp(Math.min(scale, maxHeight / base.h), MIN_SCALE, MAX_SCALE);
      view.w = Math.round(base.w * view.scale);
      view.h = Math.round(base.h * view.scale);
      renderer.setSize(view.w, view.h);
      if (vrm) frameCamera(); // metersPerPx ikut ukuran baru
      resized = true;
      return view.scale;
    },
    /** Sudut pandang dalam derajat (0 = menghadap depan, 180 = membelakangi). Diputar halus. */
    setAngle(degrees) {
      viewYaw = wrapAngle(THREE.MathUtils.degToRad(Number(degrees) || 0));
    },
    get framing() {
      return view.framing;
    },
    get loaded() {
      return vrm !== null;
    },
    /**
     * Ukuran badan dalam px kanvas: seat = dari tepi bawah kanvas ke pantat (Yuna duduk di
     * tepi jendela setinggi ini), body = sampai ujung kepala.
     */
    get body() {
      if (!vrm) return { seat: 0, body: 0 };
      return { seat: (hipsWorldY + FOOT_MARGIN - SEAT_DROP) / metersPerPx, body: view.h * 0.92 };
    },
    /** Model VRM yang dimuat (untuk debug lewat window.__yuna di mode dev). */
    get vrm() {
      return vrm;
    },
    /** Gaya tampilan: "3d" (perspektif) atau "2.5d" (ortografis, datar, tetap menghadap depan). */
    setStyle(kind) {
      const next = kind === "2.5d" ? "2.5d" : "3d";
      if (next === style) return;
      style = next;
      camera = style === "2.5d" ? orthoCamera : perspCamera;
      ambient.intensity = style === "2.5d" ? 1.3 : 0.95;
      key.intensity = style === "2.5d" ? 1.2 : 2.1;
      if (vrm) frameCamera();
    },
    get style() {
      return style;
    },
    /** Ganti model (mis. outfit lain). Tidak memuat ulang kalau sudah model yang sama. */
    setModel(url) {
      return url === modelUrl ? Promise.resolve() : loadModel(url);
    },

    /**
     * c = { state, facing, vx, look: {x,y} | null (koordinat kanvas), speaking, visemes,
     *       moved: {dx, dy} (perpindahan kanvas di layar sejak frame lalu),
     *       perched (duduk di tepi jendela), sleeping, groove (musik diputar) }
     */
    update(t, dt, c) {
      if (!vrm) return;
      if (c.moved && !resized) shiftWorld(c.moved.dx, c.moved.dy); // rambut & baju tidak tersentak saat ukuran diubah
      resized = false;
      pose(t, dt, c);
      face(dt, c);
      vrm.update(dt);
      renderer.render(scene, camera);
    },

    /** Apakah titik (px CSS di kanvas) mengenai tubuh Yuna (piksel tidak transparan). */
    hitTest(x, y, radius = 3) {
      if (!vrm || x < 0 || y < 0 || x >= view.w || y >= view.h) return false;
      const pr = renderer.getPixelRatio();
      const size = radius * 2 + 1;
      const px = Math.round(x * pr) - radius;
      const py = Math.round((view.h - y) * pr) - radius;
      const buf = new Uint8Array(size * size * 4);
      gl.readPixels(px, py, size, size, gl.RGBA, gl.UNSIGNED_BYTE, buf);
      for (let i = 3; i < buf.length; i += 4) if (buf[i] > 24) return true;
      return false;
    },

    /** Ekspresi: happy | angry | sad | relaxed | surprised | neutral, selama `seconds` detik. */
    setExpression(name, seconds = 3, weight = 1) {
      if (anim.expr !== name) anim.exprWeight = 0;
      anim.expr = name;
      anim.exprTarget = name === "neutral" ? 0 : weight;
      anim.exprTimer = seconds;
    },

    wave(seconds = 2) {
      anim.waveTimer = seconds;
    },
  };
}

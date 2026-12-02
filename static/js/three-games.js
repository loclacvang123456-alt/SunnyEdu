/* Three.js 3D mini-games for SINGLE_CHOICE questions: hurdle, archery, rocket. */
import {appendRichText} from './rich-text.js?v=1';
let threePromise = null;
function loadThree() {
  if (!threePromise) {
    threePromise = import('https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js').catch(() => null);
  }
  return threePromise;
}

const THEME_META = {
  hurdle: { badge: '🏃 Chạy nhảy xà 3D', subtitle: 'Chọn đáp án đúng để bật nhảy vượt qua thanh xà!' },
  archery: { badge: '🏹 Bắn cung 3D', subtitle: 'Chọn đáp án đúng để bắn trúng hồng tâm!' },
  rocket: { badge: '🚀 Tên lửa vũ trụ 3D', subtitle: 'Chọn đáp án đúng để vượt qua cổng sao!' },
};

function make(tag, className, text) {
  const el = document.createElement(tag);
  if (className) el.className = className;
  if (text !== undefined) el.textContent = text;
  return el;
}

function buildParticles(THREE, scene, origin, colors, count, spread, speed) {
  const list = [];
  const geo = new THREE.BoxGeometry(0.11, 0.11, 0.11);
  for (let i = 0; i < count; i++) {
    const mat = new THREE.MeshStandardMaterial({
      color: colors[i % colors.length],
      roughness: 0.35,
      emissive: colors[i % colors.length],
      emissiveIntensity: 0.35,
    });
    const m = new THREE.Mesh(geo, mat);
    m.position.copy(origin);
    scene.add(m);
    const angle = Math.random() * Math.PI * 2;
    const up = (0.4 + Math.random() * 0.9) * speed;
    const horiz = (0.3 + Math.random() * 0.8) * spread;
    list.push({
      mesh: m,
      vx: Math.cos(angle) * horiz,
      vy: up,
      vz: Math.sin(angle) * horiz,
      rx: (Math.random() - 0.5) * 10,
      ry: (Math.random() - 0.5) * 10,
      life: 1.0,
    });
  }
  return list;
}

function stepParticles(particles, dt, gravity = 9.5) {
  for (let i = particles.length - 1; i >= 0; i--) {
    const p = particles[i];
    p.vy -= gravity * dt;
    p.mesh.position.x += p.vx * dt;
    p.mesh.position.y += p.vy * dt;
    p.mesh.position.z += p.vz * dt;
    p.mesh.rotation.x += p.rx * dt;
    p.mesh.rotation.y += p.ry * dt;
    p.life -= dt * 0.85;
    const s = Math.max(0.01, p.life);
    p.mesh.scale.setScalar(s);
    if (p.life <= 0) {
      p.mesh.parent?.remove(p.mesh);
      particles.splice(i, 1);
    }
  }
}

function buildHurdleScene(THREE, scene, camera) {
  scene.background = new THREE.Color(0x87ceeb);
  scene.fog = new THREE.Fog(0x87ceeb, 14, 34);
  camera.position.set(0.8, 2.5, 6.2);
  camera.lookAt(0.4, 1.1, 0);

  // Track + grass
  const grass = new THREE.Mesh(new THREE.PlaneGeometry(40, 40), new THREE.MeshStandardMaterial({ color: 0x4ade80, roughness: 0.9 }));
  grass.rotation.x = -Math.PI / 2;
  grass.position.y = -0.02;
  scene.add(grass);

  const track = new THREE.Mesh(new THREE.BoxGeometry(30, 0.08, 3.2), new THREE.MeshStandardMaterial({ color: 0xd97757, roughness: 0.85 }));
  track.position.y = -0.04;
  scene.add(track);

  for (const z of [-1.45, 1.45]) {
    const line = new THREE.Mesh(new THREE.BoxGeometry(30, 0.09, 0.08), new THREE.MeshStandardMaterial({ color: 0xffffff }));
    line.position.set(0, -0.03, z);
    scene.add(line);
  }

  // Hurdle
  const hurdle = new THREE.Group();
  hurdle.position.set(1.6, 0, 0);
  const postMat = new THREE.MeshStandardMaterial({ color: 0xe2e8f0, metalness: 0.2, roughness: 0.5 });
  const barMat = new THREE.MeshStandardMaterial({ color: 0xef4444, roughness: 0.4 });
  const postL = new THREE.Mesh(new THREE.BoxGeometry(0.12, 1.15, 0.12), postMat);
  postL.position.set(0, 0.575, -1.1);
  const postR = postL.clone();
  postR.position.z = 1.1;
  const bar = new THREE.Mesh(new THREE.BoxGeometry(0.14, 0.18, 2.35), barMat);
  bar.position.set(0, 1.08, 0);
  const stripe = new THREE.Mesh(new THREE.BoxGeometry(0.15, 0.18, 0.75), new THREE.MeshStandardMaterial({ color: 0xffffff }));
  stripe.position.set(0, 1.08, 0);
  hurdle.add(postL, postR, bar, stripe);
  scene.add(hurdle);

  // Runner character
  const runner = new THREE.Group();
  runner.position.set(-2.8, 0, 0);
  const body = new THREE.Mesh(new THREE.BoxGeometry(0.42, 0.65, 0.34), new THREE.MeshStandardMaterial({ color: 0x2563eb, roughness: 0.45 }));
  body.position.y = 1.05;
  const head = new THREE.Mesh(new THREE.SphereGeometry(0.24, 16, 16), new THREE.MeshStandardMaterial({ color: 0xfde68a, roughness: 0.5 }));
  head.position.y = 1.6;
  const limbGeo = new THREE.BoxGeometry(0.15, 0.56, 0.15);
  const legMat = new THREE.MeshStandardMaterial({ color: 0x1e293b });
  const armMat = new THREE.MeshStandardMaterial({ color: 0x3b82f6 });
  const legL = new THREE.Mesh(limbGeo, legMat); legL.position.set(0, 0.44, -0.1);
  const legR = new THREE.Mesh(limbGeo, legMat); legR.position.set(0, 0.44, 0.1);
  const armL = new THREE.Mesh(limbGeo, armMat); armL.position.set(0, 1.02, -0.26);
  const armR = new THREE.Mesh(limbGeo, armMat); armR.position.set(0, 1.02, 0.26);
  runner.add(body, head, legL, legR, armL, armR);
  scene.add(runner);

  // Dizzy stars for fail
  const dizzyGroup = new THREE.Group();
  dizzyGroup.visible = false;
  const starGeo = new THREE.OctahedronGeometry(0.09);
  const starMat = new THREE.MeshStandardMaterial({ color: 0xfacc15, emissive: 0xfacc15, emissiveIntensity: 0.6 });
  for (let i = 0; i < 5; i++) {
    const s = new THREE.Mesh(starGeo, starMat);
    const a = (i / 5) * Math.PI * 2;
    s.position.set(Math.cos(a) * 0.42, 0, Math.sin(a) * 0.42);
    dizzyGroup.add(s);
  }
  scene.add(dizzyGroup);

  let mode = 'idle'; // idle | win | fail
  let t = 0;
  let animT = 0;
  let vfxSpawned = false;
  const particles = [];

  return {
    trigger(isCorrect) {
      mode = isCorrect ? 'win' : 'fail';
      animT = 0;
      vfxSpawned = false;
    },
    update(dt) {
      t += dt;
      stepParticles(particles, dt);
      if (mode === 'idle') {
        const stride = Math.sin(t * 10);
        runner.position.y = Math.abs(Math.sin(t * 10)) * 0.08;
        legL.rotation.z = stride * 0.65;
        legR.rotation.z = -stride * 0.65;
        armL.rotation.z = -stride * 0.55;
        armR.rotation.z = stride * 0.55;
        return;
      }
      animT += dt;
      if (mode === 'win') {
        const p = Math.min(1, animT / 1.35);
        runner.position.x = -2.8 + p * 6.8;
        if (p > 0.28 && p < 0.82) {
          const jp = (p - 0.28) / 0.54;
          runner.position.y = Math.sin(jp * Math.PI) * 1.65;
          runner.rotation.z = -Math.sin(jp * Math.PI) * 0.25;
          legL.rotation.z = 0.8;
          legR.rotation.z = -0.6;
          armL.rotation.z = 1.2;
          armR.rotation.z = 1.2;
        } else {
          runner.position.y = 0;
          runner.rotation.z = 0;
          const stride = Math.sin(t * 14);
          legL.rotation.z = stride * 0.6;
          legR.rotation.z = -stride * 0.6;
          if (p >= 1) {
            armL.rotation.z = 2.6;
            armR.rotation.z = 2.6;
            runner.position.y = Math.abs(Math.sin(t * 7)) * 0.25;
          }
        }
        if (p >= 0.65 && !vfxSpawned) {
          vfxSpawned = true;
          particles.push(...buildParticles(THREE, scene, new THREE.Vector3(2.2, 1.8, 0), [0x22c55e, 0xfacc15, 0x3b82f6, 0xec4899], 44, 3.2, 5.2));
        }
      } else if (mode === 'fail') {
        const p = Math.min(1, animT / 0.9);
        if (p < 0.55) {
          const rp = p / 0.55;
          runner.position.x = -2.8 + rp * 4.05;
          runner.position.y = Math.abs(Math.sin(t * 13)) * 0.08;
          const stride = Math.sin(t * 13);
          legL.rotation.z = stride * 0.7;
          legR.rotation.z = -stride * 0.7;
        } else {
          const fp = (p - 0.55) / 0.45;
          runner.position.x = 1.25 + fp * 1.15;
          runner.position.y = Math.max(0.25, Math.sin(fp * Math.PI) * 0.55);
          runner.rotation.z = -fp * (Math.PI / 2);
          hurdle.rotation.z = -fp * 1.35;
          hurdle.position.x = 1.6 + fp * 0.85;
          if (!vfxSpawned) {
            vfxSpawned = true;
            particles.push(...buildParticles(THREE, scene, new THREE.Vector3(1.6, 0.8, 0), [0xef4444, 0xd97706, 0x94a3b8], 32, 2.8, 3.6));
          }
          const shake = Math.max(0, 1 - fp) * 0.14;
          camera.position.x = 0.8 + (Math.random() - 0.5) * shake;
          camera.position.y = 2.5 + (Math.random() - 0.5) * shake;
          if (fp >= 0.95) {
            camera.position.set(0.8, 2.5, 6.2);
            dizzyGroup.visible = true;
            dizzyGroup.position.set(runner.position.x + 0.9, 0.85, 0);
            dizzyGroup.rotation.y = t * 5;
          }
        }
      }
    },
  };
}

function buildArcheryScene(THREE, scene, camera) {
  scene.background = new THREE.Color(0xbae6fd);
  camera.position.set(-1.5, 1.9, 5.4);
  camera.lookAt(1.6, 1.35, 0);

  const ground = new THREE.Mesh(new THREE.PlaneGeometry(36, 36), new THREE.MeshStandardMaterial({ color: 0x86efac, roughness: 0.9 }));
  ground.rotation.x = -Math.PI / 2;
  scene.add(ground);

  // Target board
  const target = new THREE.Group();
  target.position.set(3.4, 1.45, 0);
  const rings = [
    { r: 0.95, c: 0xffffff },
    { r: 0.72, c: 0x3b82f6 },
    { r: 0.48, c: 0xef4444 },
    { r: 0.24, c: 0xfacc15 },
  ];
  rings.forEach((ring, idx) => {
    const m = new THREE.Mesh(new THREE.CylinderGeometry(ring.r, ring.r, 0.14, 28), new THREE.MeshStandardMaterial({ color: ring.c, roughness: 0.5 }));
    m.rotation.z = Math.PI / 2;
    m.position.x = -idx * 0.012;
    target.add(m);
  });
  const stand = new THREE.Mesh(new THREE.BoxGeometry(0.14, 1.5, 0.14), new THREE.MeshStandardMaterial({ color: 0x78350f }));
  stand.position.set(0.15, -0.75, 0);
  target.add(stand);
  scene.add(target);

  // Bow + arrow
  const bow = new THREE.Mesh(new THREE.TorusGeometry(0.72, 0.055, 10, 24, Math.PI), new THREE.MeshStandardMaterial({ color: 0x92400e, roughness: 0.6 }));
  bow.position.set(-2.5, 1.45, 0);
  bow.rotation.z = -Math.PI / 2;
  scene.add(bow);

  const arrow = new THREE.Group();
  arrow.position.set(-2.2, 1.45, 0);
  const shaft = new THREE.Mesh(new THREE.CylinderGeometry(0.03, 0.03, 1.2, 10), new THREE.MeshStandardMaterial({ color: 0x78350f }));
  shaft.rotation.z = Math.PI / 2;
  const tip = new THREE.Mesh(new THREE.ConeGeometry(0.08, 0.22, 10), new THREE.MeshStandardMaterial({ color: 0x94a3b8, metalness: 0.6 }));
  tip.rotation.z = -Math.PI / 2;
  tip.position.x = 0.65;
  arrow.add(shaft, tip);
  scene.add(arrow);

  let mode = 'idle';
  let t = 0;
  let animT = 0;
  let vfxSpawned = false;
  const particles = [];

  return {
    trigger(isCorrect) {
      mode = isCorrect ? 'win' : 'fail';
      animT = 0;
      vfxSpawned = false;
    },
    update(dt) {
      t += dt;
      stepParticles(particles, dt);
      if (mode === 'idle') {
        bow.position.y = 1.45 + Math.sin(t * 2.5) * 0.07;
        arrow.position.y = bow.position.y;
        return;
      }
      animT += dt;
      const p = Math.min(1, animT / 0.55);
      if (mode === 'win') {
        arrow.position.x = -2.2 + p * 5.0;
        arrow.position.y = 1.45 + Math.sin(p * Math.PI) * 0.45;
        arrow.rotation.z = Math.cos(p * Math.PI) * 0.18;
        if (p >= 1) {
          if (!vfxSpawned) {
            vfxSpawned = true;
            particles.push(...buildParticles(THREE, scene, new THREE.Vector3(3.2, 1.45, 0), [0xfacc15, 0x22c55e, 0x38bdf8], 42, 2.5, 4.5));
          }
          target.rotation.z = Math.sin(animT * 28) * Math.max(0, 0.12 - (animT - 0.55) * 0.25);
        }
      } else {
        arrow.position.x = -2.2 + p * 4.2;
        arrow.position.y = Math.max(0.15, 1.45 - p * p * 1.4);
        arrow.rotation.z = -p * 0.65;
        if (p >= 1 && !vfxSpawned) {
          vfxSpawned = true;
          particles.push(...buildParticles(THREE, scene, new THREE.Vector3(2.0, 0.15, 0), [0xef4444, 0x92400e, 0x94a3b8], 26, 2.2, 3.0));
        }
      }
    },
  };
}

function buildRocketScene(THREE, scene, camera) {
  scene.background = new THREE.Color(0x0f172a);
  camera.position.set(0.4, 1.6, 6.2);
  camera.lookAt(0.5, 1.1, 0);

  // Starfield
  const starGeo = new THREE.SphereGeometry(0.05, 6, 6);
  const starMat = new THREE.MeshBasicMaterial({ color: 0xe2e8f0 });
  const stars = [];
  for (let i = 0; i < 45; i++) {
    const s = new THREE.Mesh(starGeo, starMat);
    s.position.set((Math.random() - 0.5) * 18, Math.random() * 5 - 1, -2 - Math.random() * 6);
    scene.add(s);
    stars.push(s);
  }

  // Gate & meteor
  const gate = new THREE.Mesh(new THREE.TorusGeometry(1.15, 0.1, 12, 30), new THREE.MeshStandardMaterial({ color: 0x22c55e, emissive: 0x16a34a, emissiveIntensity: 0.7 }));
  gate.position.set(2.4, 1.2, 0);
  gate.rotation.y = Math.PI / 2;
  scene.add(gate);

  const meteor = new THREE.Mesh(new THREE.DodecahedronGeometry(0.58), new THREE.MeshStandardMaterial({ color: 0x78716c, roughness: 0.9 }));
  meteor.position.set(5.0, 2.6, 0);
  meteor.visible = false;
  scene.add(meteor);

  // Rocket
  const rocket = new THREE.Group();
  rocket.position.set(-2.3, 1.2, 0);
  const hull = new THREE.Mesh(new THREE.CylinderGeometry(0.28, 0.34, 1.35, 16), new THREE.MeshStandardMaterial({ color: 0xf8fafc, roughness: 0.3 }));
  hull.rotation.z = -Math.PI / 2;
  const nose = new THREE.Mesh(new THREE.ConeGeometry(0.28, 0.5, 16), new THREE.MeshStandardMaterial({ color: 0xef4444, roughness: 0.35 }));
  nose.rotation.z = -Math.PI / 2;
  nose.position.x = 0.92;
  const flame = new THREE.Mesh(new THREE.ConeGeometry(0.22, 0.65, 12), new THREE.MeshStandardMaterial({ color: 0xf97316, emissive: 0xf59e0b, emissiveIntensity: 0.9 }));
  flame.rotation.z = Math.PI / 2;
  flame.position.x = -0.95;
  rocket.add(hull, nose, flame);
  scene.add(rocket);

  let mode = 'idle';
  let t = 0;
  let animT = 0;
  let vfxSpawned = false;
  const particles = [];

  return {
    trigger(isCorrect) {
      mode = isCorrect ? 'win' : 'fail';
      animT = 0;
      vfxSpawned = false;
      if (!isCorrect) meteor.visible = true;
    },
    update(dt) {
      t += dt;
      stars.forEach(s => {
        s.position.x -= dt * (mode === 'win' ? 9 : 2.5);
        if (s.position.x < -9) s.position.x = 9;
      });
      gate.rotation.x += dt * 1.4;
      flame.scale.set(1, 0.8 + Math.sin(t * 25) * 0.25, 1);
      stepParticles(particles, dt, 1.5);

      if (mode === 'idle') {
        rocket.position.y = 1.2 + Math.sin(t * 3) * 0.14;
        return;
      }
      animT += dt;
      if (mode === 'win') {
        const p = Math.min(1, animT / 1.0);
        rocket.position.x = -2.3 + p * 6.8;
        rocket.rotation.x = p * Math.PI * 2;
        flame.material.color.setHex(0x38bdf8);
        flame.scale.set(1.3, 1.8, 1.3);
        if (p >= 0.55 && !vfxSpawned) {
          vfxSpawned = true;
          particles.push(...buildParticles(THREE, scene, new THREE.Vector3(2.4, 1.2, 0), [0x22c55e, 0x38bdf8, 0xfacc15], 48, 3.2, 3.2));
        }
      } else {
        const p = Math.min(1, animT / 0.85);
        if (p < 0.5) {
          const mp = p / 0.5;
          meteor.position.set(3.2 - mp * 3.8, 2.2 - mp * 1.0, 0);
          meteor.rotation.z += dt * 6;
          rocket.position.x = -2.3 + mp * 1.3;
        } else {
          const ep = (p - 0.5) / 0.5;
          rocket.rotation.z = -ep * 0.9;
          rocket.position.y = 1.2 - ep * 0.7;
          meteor.position.x -= dt * 3;
          meteor.position.y -= dt * 2;
          if (!vfxSpawned) {
            vfxSpawned = true;
            particles.push(...buildParticles(THREE, scene, new THREE.Vector3(-0.6, 1.2, 0), [0xef4444, 0xf97316, 0xfacc15], 40, 3.4, 3.4));
          }
          const shake = Math.max(0, 1 - ep) * 0.18;
          camera.position.x = 0.4 + (Math.random() - 0.5) * shake;
          camera.position.y = 1.6 + (Math.random() - 0.5) * shake;
          if (ep >= 0.95) camera.position.set(0.4, 1.6, 6.2);
        }
      }
    },
  };
}

export async function createThreeGame({
  theme = 'hurdle',
  question,
  editable = true,
  questionIndex = 0,
  totalQuestions = 1,
  onCheck,
  onNext,
  onFinish,
  playCorrect,
  playWrong,
}) {
  const meta = THEME_META[theme] || THEME_META.hurdle;
  const wrap = make('div', 'three-game-card');

  const header = make('div', 'three-game-header');
  header.append(
    make('span', 'three-game-badge', `${meta.badge} · Câu ${question.position}`),
    make('span', 'three-game-sub', meta.subtitle),
  );
  const promptEl = make('h3', 'three-game-prompt');
  appendRichText(promptEl, question.prompt);

  const canvasWrap = make('div', 'three-game-canvas-wrap');
  const stageStatus = make('div', 'three-game-stage-status', '');
  stageStatus.hidden = true;
  canvasWrap.append(stageStatus);

  const optionsGrid = make('div', 'three-game-options');
  const optionButtons = new Map();
  let selectedId = question.selected_options?.[0] || null;
  let checked = Boolean(question.feedback);
  let busy = false;
  let autoNextTimer = null;

  const actionBar = make('div', 'instant-action-bar');
  const detailBox = make('div', 'instant-detail-box');
  detailBox.hidden = true;

  function clearAutoNext() {
    if (autoNextTimer) {
      clearInterval(autoNextTimer);
      autoNextTimer = null;
    }
  }

  function syncSelectionUI() {
    for (const [id, btn] of optionButtons) {
      btn.classList.toggle('is-selected', id === selectedId);
    }
  }

  for (const [idx, opt] of (question.options || []).entries()) {
    const letter = String.fromCharCode(65 + idx);
    const btn = make('button', 'three-game-opt');
    btn.type = 'button';
    btn.disabled = !editable || checked;
    const optText = make('span', 'three-game-opt-text');
    appendRichText(optText, opt.content);
    btn.append(make('span', 'three-game-opt-key', letter), optText);
    btn.addEventListener('click', async () => {
      if (!editable || checked || busy) return;
      selectedId = opt.id;
      syncSelectionUI();
      busy = true;
      for (const b of optionButtons.values()) b.disabled = true;
      try {
        const fb = await onCheck(selectedId);
        if (fb) applyResult(fb, true);
        else {
          for (const b of optionButtons.values()) b.disabled = false;
        }
      } finally {
        busy = false;
      }
    });
    optionButtons.set(opt.id, btn);
    optionsGrid.append(btn);
  }
  syncSelectionUI();

  wrap.append(header, promptEl);
  if (question.image_url) {
    const media = make('div', 'question-media-wrap');
    if (question.image_url.includes('_audio') || /\.(mp3|wav|ogg|m4a)($|\?)/i.test(question.image_url)) {
      const audio = document.createElement('audio');
      audio.controls = true;
      audio.preload = 'none';
      audio.src = question.image_url;
      media.append(audio);
    } else {
      const img = document.createElement('img');
      img.src = question.image_url;
      img.alt = `Hình minh họa câu ${question.position}`;
      img.className = 'question-illustration';
      img.style.maxHeight = '220px';
      media.append(img);
    }
    wrap.append(media);
  }
  wrap.append(canvasWrap, optionsGrid, detailBox, actionBar);

  // Lazy Three.js renderer (only runs while this question is active)
  let active = false;
  let renderer = null;
  let rafId = null;
  let sceneCtrl = null;
  let lastTime = 0;

  async function mountRenderer() {
    if (renderer || !active) return;
    const THREE = await loadThree();
    if (!THREE || !active) return;
    const width = Math.max(320, canvasWrap.clientWidth || 640);
    const height = Math.max(220, Math.round(width * 0.4));
    renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'low-power' });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
    renderer.setSize(width, height, false);
    renderer.domElement.className = 'three-game-canvas';
    canvasWrap.prepend(renderer.domElement);

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(45, width / height, 0.1, 100);
    scene.add(new THREE.AmbientLight(0xffffff, 0.78));
    const dir = new THREE.DirectionalLight(0xffffff, 0.9);
    dir.position.set(5, 8, 6);
    scene.add(dir);

    sceneCtrl = theme === 'archery'
      ? buildArcheryScene(THREE, scene, camera)
      : theme === 'rocket'
        ? buildRocketScene(THREE, scene, camera)
        : buildHurdleScene(THREE, scene, camera);

    if (checked && question.feedback) {
      sceneCtrl.trigger(Boolean(question.feedback.correct));
    }

    lastTime = performance.now();
    const loop = now => {
      if (!active || !renderer) return;
      const dt = Math.min(0.05, (now - lastTime) / 1000);
      lastTime = now;
      sceneCtrl.update(dt);
      renderer.render(scene, camera);
      rafId = requestAnimationFrame(loop);
    };
    rafId = requestAnimationFrame(loop);
  }

  function unmountRenderer() {
    if (rafId !== null) {
      cancelAnimationFrame(rafId);
      rafId = null;
    }
    if (renderer) {
      renderer.domElement.remove();
      renderer.dispose();
      renderer = null;
      sceneCtrl = null;
    }
  }

  function applyResult(fb, animate) {
    checked = true;
    const correctSet = new Set(fb.correct_option_ids || []);
    for (const [id, btn] of optionButtons) {
      btn.disabled = true;
      btn.classList.remove('option--instant-correct', 'option--instant-wrong', 'option--instant-highlight-target');
      btn.querySelectorAll('.instant-feedback-badge').forEach(b => b.remove());
      if (id === selectedId && fb.correct) {
        btn.classList.add('option--instant-correct');
      } else if (id === selectedId && !fb.correct) {
        btn.classList.add('option--instant-wrong');
      } else if (!fb.correct && correctSet.has(id)) {
        btn.classList.add('option--instant-highlight-target');
      }
    }
    detailBox.replaceChildren();
    if (fb.explanation && fb.explanation.trim()) {
      const exp = make('div', 'instant-explanation-box');
      const strong = make('strong', '', '💡 Giải thích chi tiết: ');
      exp.append(strong, document.createTextNode(fb.explanation.trim()));
      detailBox.append(exp);
      detailBox.hidden = false;
    } else {
      detailBox.hidden = true;
    }
    stageStatus.hidden = false;
    stageStatus.className = `three-game-stage-status ${fb.correct ? 'is-win' : 'is-fail'}`;
    stageStatus.textContent = fb.correct
      ? (theme === 'hurdle' ? '🎉 Nhảy qua xà xuất sắc!' : theme === 'archery' ? '🎯 Bắn trúng hồng tâm!' : '🚀 Vượt cổng sao thành công!')
      : (theme === 'hurdle' ? '💥 Vấp xà rồi! Xem đáp án đúng màu xanh nhé.' : theme === 'archery' ? '💨 Bắn trượt rồi! Xem đáp án đúng màu xanh nhé.' : '☄️ Va thiên thạch rồi! Xem đáp án đúng màu xanh nhé.');

    if (animate) {
      sceneCtrl?.trigger(Boolean(fb.correct));
      if (fb.correct) playCorrect?.();
      else playWrong?.();
    }

    clearAutoNext();
    actionBar.replaceChildren();
    if (questionIndex < totalQuestions - 1) {
      const goNext = () => {
        clearAutoNext();
        onNext?.();
      };
      const nextBtn = make('button', 'button primary instant-next-btn', 'Câu tiếp →');
      nextBtn.type = 'button';
      nextBtn.addEventListener('click', goNext);
      actionBar.append(nextBtn);
      if (animate) {
        let secs = 5;
        nextBtn.textContent = `Câu tiếp → (${secs}s)`;
        autoNextTimer = setInterval(() => {
          secs -= 1;
          if (secs <= 0) goNext();
          else nextBtn.textContent = `Câu tiếp → (${secs}s)`;
        }, 1000);
      }
    } else if (editable) {
      const finBtn = make('button', 'button primary instant-next-btn', 'Nộp bài');
      finBtn.type = 'button';
      finBtn.addEventListener('click', () => onFinish?.());
      actionBar.append(finBtn);
    }
  }

  if (question.feedback) {
    applyResult(question.feedback, false);
  }

  return {
    element: wrap,
    setActive(isNowActive) {
      if (!isNowActive) clearAutoNext();
      if (active === isNowActive) return;
      active = isNowActive;
      if (active) mountRenderer();
      else unmountRenderer();
    },
    hasSelection: () => Boolean(selectedId),
    isChecked: () => checked,
  };
}

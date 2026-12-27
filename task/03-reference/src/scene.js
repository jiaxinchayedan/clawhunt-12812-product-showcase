/*
 * 便携保温杯展示台 —— 场景脚本。
 *
 * 经典脚本（非 ES module），依赖全局 THREE（vendor/three.min.js，r149）和
 * window.SHOWCASE_DATA（src/scene-data.js，由 tools/gen_data.py 生成）。
 * 轨道相机是自写的，没有用 OrbitControls；按需渲染，只有相机、配色或尺寸变化时才画一帧。
 *
 * 只读状态出口 window.__SHOWCASE__ 是需求 R3 的一部分，验收脚本只读它。
 */
(function () {
  'use strict';

  if (!window.THREE) {
    throw new Error('缺少 vendor/three.min.js（全局 THREE 未定义）');
  }
  var DATA = window.SHOWCASE_DATA;
  if (!DATA || !Array.isArray(DATA.colorways) || DATA.colorways.length === 0) {
    throw new Error('缺少 src/scene-data.js（window.SHOWCASE_DATA 没有配色数据）');
  }

  // ---- 需求原文写死的取值 --------------------------------------------------
  var CONFIG = {
    mmPerUnit: 100,                       // 1 场景单位 = 100 mm
    fovDeg: 35,
    background: '#e9edf1',
    camera: { azimuthDeg: 35, pitchDeg: 20, distance: 6.7, target: [0, 0.83, 0] },
    limits: { pitchMinDeg: 5, pitchMaxDeg: 80, distanceMin: 3.2, distanceMax: 10.0 },
    rotateDegPerPx: 0.3,                  // 拖拽灵敏度：每像素 0.3°
    zoomPer100Wheel: 1.1                  // 滚轮灵敏度：每 100 滚轮单位，距离 ×1.1
  };

  // ---- 展示样机（固定比例，毫米）-------------------------------------------
  var MODEL = {
    pedestal: { radiusTop: 150, radiusBottom: 160, height: 24 },
    base: { radiusTop: 36.5, radiusBottom: 37.5, height: 14 },
    body: {
      profile: [
        [36.0, 14], [36.0, 24], [35.8, 70], [35.5, 115], [35.0, 138],
        [34.2, 148], [32.8, 157], [30.8, 165], [29.0, 171], [28.2, 176]
      ],
      sampleRadius: 35.6,
      sampleY: 90
    },
    ring: { radius: 30.5, yBottom: 176, height: 8 },
    lid: { radiusTop: 29.5, radiusBottom: 30, yBottom: 184, height: 44 },
    handle: { radius: 31, tube: 2.5, yCenter: 222 }
  };

  var PART_ORDER = ['body', 'lid', 'ring', 'handle', 'base', 'pedestal'];
  var PART_LABELS = {
    body: '杯身', lid: '杯盖', ring: '密封圈', handle: '提环', base: '底座', pedestal: '展台'
  };
  var FIXED_COLORS = { handle: '#2f3338', base: '#3a3f46', pedestal: '#a7afba' };

  var DEG = Math.PI / 180;
  var U = 1 / CONFIG.mmPerUnit;

  var canvas = document.getElementById('view');
  var nameEl = document.getElementById('readout-name');
  var heightEl = document.getElementById('readout-height');
  var diameterEl = document.getElementById('readout-diameter');
  var capacityEl = document.getElementById('readout-capacity');
  var viewLineEl = document.getElementById('view-line');
  var buttonWrap = document.getElementById('colorway-buttons');

  // ---- 渲染器、场景、灯光 --------------------------------------------------
  THREE.ColorManagement.legacyMode = false;      // 颜色按 sRGB 读入、按线性空间算光照
  var renderer = new THREE.WebGLRenderer({ canvas: canvas, antialias: true });
  renderer.outputEncoding = THREE.sRGBEncoding;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFShadowMap;

  var scene = new THREE.Scene();
  scene.background = new THREE.Color(CONFIG.background);

  var camera = new THREE.PerspectiveCamera(CONFIG.fovDeg, 1, 0.1, 60);
  var cameraTarget = new THREE.Vector3(CONFIG.camera.target[0], CONFIG.camera.target[1], CONFIG.camera.target[2]);

  var hemiLight = new THREE.HemisphereLight(0xffffff, 0xa9b1bb, 0.7);
  scene.add(hemiLight);

  var keyLight = new THREE.DirectionalLight(0xffffff, 0.66);
  keyLight.position.set(3.66, 6.84, 0.64);      // 方位 80°、仰角 58°，投影落在展台台面内
  keyLight.target.position.copy(cameraTarget);
  keyLight.castShadow = true;
  keyLight.shadow.mapSize.set(2048, 2048);
  keyLight.shadow.camera.left = -2.6;
  keyLight.shadow.camera.right = 2.6;
  keyLight.shadow.camera.top = 2.6;
  keyLight.shadow.camera.bottom = -2.6;
  keyLight.shadow.camera.near = 1;
  keyLight.shadow.camera.far = 14;
  keyLight.shadow.bias = -0.0008;
  keyLight.shadow.normalBias = 0.02;
  keyLight.shadow.radius = 5;
  scene.add(keyLight);
  scene.add(keyLight.target);

  var fillLight = new THREE.DirectionalLight(0xdfe7f5, 0.3);
  fillLight.position.set(-3.6, 2.4, -3.2);     // 从左后方勾一道轮廓光
  scene.add(fillLight);

  // ---- 六个部件 ------------------------------------------------------------
  var materials = {
    body: new THREE.MeshStandardMaterial({ color: '#ffffff', roughness: 0.42, metalness: 0.15 }),
    lid: new THREE.MeshStandardMaterial({ color: '#ffffff', roughness: 0.38, metalness: 0.15 }),
    ring: new THREE.MeshStandardMaterial({ color: '#ffffff', roughness: 0.6, metalness: 0.0 }),
    handle: new THREE.MeshStandardMaterial({ color: FIXED_COLORS.handle, roughness: 0.3, metalness: 0.3 }),
    base: new THREE.MeshStandardMaterial({ color: FIXED_COLORS.base, roughness: 0.55, metalness: 0.1 }),
    pedestal: new THREE.MeshStandardMaterial({ color: FIXED_COLORS.pedestal, roughness: 0.85, metalness: 0.0 })
  };

  var bodyPoints = MODEL.body.profile.map(function (p) {
    return new THREE.Vector2(p[0] * U, p[1] * U);
  });

  var parts = {
    body: new THREE.Mesh(new THREE.LatheGeometry(bodyPoints, 48), materials.body),
    lid: new THREE.Mesh(
      new THREE.CylinderGeometry(MODEL.lid.radiusTop * U, MODEL.lid.radiusBottom * U, MODEL.lid.height * U, 48),
      materials.lid
    ),
    ring: new THREE.Mesh(
      new THREE.CylinderGeometry(MODEL.ring.radius * U, MODEL.ring.radius * U, MODEL.ring.height * U, 48),
      materials.ring
    ),
    handle: new THREE.Mesh(
      new THREE.TorusGeometry(MODEL.handle.radius * U, MODEL.handle.tube * U, 16, 64),
      materials.handle
    ),
    base: new THREE.Mesh(
      new THREE.CylinderGeometry(MODEL.base.radiusTop * U, MODEL.base.radiusBottom * U, MODEL.base.height * U, 48),
      materials.base
    ),
    pedestal: new THREE.Mesh(
      new THREE.CylinderGeometry(MODEL.pedestal.radiusTop * U, MODEL.pedestal.radiusBottom * U, MODEL.pedestal.height * U, 64),
      materials.pedestal
    )
  };

  parts.lid.position.y = (MODEL.lid.yBottom + MODEL.lid.height / 2) * U;
  parts.ring.position.y = (MODEL.ring.yBottom + MODEL.ring.height / 2) * U;
  parts.handle.position.y = MODEL.handle.yCenter * U;
  parts.base.position.y = (MODEL.base.height / 2) * U;
  parts.pedestal.position.y = -(MODEL.pedestal.height / 2) * U;

  PART_ORDER.forEach(function (id) {
    var mesh = parts[id];
    mesh.name = id;
    mesh.castShadow = id !== 'pedestal';
    mesh.receiveShadow = id === 'pedestal' || id === 'lid';
    scene.add(mesh);
  });

  // ---- 状态 ----------------------------------------------------------------
  var state = {
    azimuthDeg: CONFIG.camera.azimuthDeg,
    pitchDeg: CONFIG.camera.pitchDeg,
    distance: CONFIG.camera.distance,
    colorwayId: null,
    frames: 0
  };

  function clamp(value, min, max) {
    return Math.min(Math.max(value, min), max);
  }

  function wrapDeg(value) {
    return ((value % 360) + 360) % 360;
  }

  function cameraPosition() {
    var az = state.azimuthDeg * DEG;
    var pitch = state.pitchDeg * DEG;
    var horizontal = state.distance * Math.cos(pitch);
    return [
      cameraTarget.x + horizontal * Math.sin(az),
      cameraTarget.y + state.distance * Math.sin(pitch),
      cameraTarget.z + horizontal * Math.cos(az)
    ];
  }

  function applyCamera() {
    var p = cameraPosition();
    camera.position.set(p[0], p[1], p[2]);
    camera.lookAt(cameraTarget);
  }

  function render() {
    applyCamera();
    renderer.render(scene, camera);
    state.frames += 1;
    viewLineEl.textContent =
      '视角 方位 ' + state.azimuthDeg.toFixed(1) + '° · 俯仰 ' + state.pitchDeg.toFixed(1) +
      '° · 距离 ' + state.distance.toFixed(2);
  }

  var frameQueued = false;
  function requestRender() {
    if (frameQueued) { return; }
    frameQueued = true;
    window.requestAnimationFrame(function () {
      frameQueued = false;
      render();
    });
  }

  function resize() {
    var width = canvas.clientWidth;
    var height = canvas.clientHeight;
    if (width === 0 || height === 0) { return; }
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(width, height, false);
    camera.aspect = width / height;
    camera.updateProjectionMatrix();
    requestRender();
  }

  // ---- 配色与面板 ----------------------------------------------------------
  function hexOf(material) {
    return '#' + material.color.getHexString();
  }

  function buildButtons() {
    DATA.colorways.forEach(function (row) {
      var button = document.createElement('button');
      button.type = 'button';
      button.className = 'colorway';
      button.setAttribute('data-colorway-id', row.colorway_id);
      button.setAttribute('aria-pressed', 'false');
      [row.body_hex, row.lid_hex, row.ring_hex].forEach(function (hex) {
        var chip = document.createElement('span');
        chip.className = 'chip';
        chip.style.background = hex;
        button.appendChild(chip);
      });
      var label = document.createElement('span');
      label.textContent = row.name;
      button.appendChild(label);
      button.addEventListener('click', function () {
        applyColorway(row.colorway_id);
      });
      buttonWrap.appendChild(button);
    });
  }

  function buildPartList() {
    var list = document.getElementById('part-list');
    PART_ORDER.forEach(function (id) {
      var item = document.createElement('li');
      var chip = document.createElement('span');
      chip.className = 'chip';
      chip.setAttribute('data-part', id);
      var name = document.createElement('span');
      name.className = 'part-name';
      name.textContent = PART_LABELS[id];
      var geometry = document.createElement('span');
      geometry.className = 'part-geo';
      geometry.textContent = parts[id].geometry.type;
      item.appendChild(chip);
      item.appendChild(name);
      item.appendChild(geometry);
      list.appendChild(item);
    });
  }

  function applyColorway(colorwayId) {
    var row = null;
    for (var i = 0; i < DATA.colorways.length; i += 1) {
      if (DATA.colorways[i].colorway_id === colorwayId) {
        row = DATA.colorways[i];
        break;
      }
    }
    if (!row) { return false; }

    materials.body.color.set(row.body_hex);
    materials.lid.color.set(row.lid_hex);
    materials.ring.color.set(row.ring_hex);
    state.colorwayId = row.colorway_id;

    nameEl.textContent = row.name;
    heightEl.textContent = row.height_mm + ' mm';
    diameterEl.textContent = row.diameter_mm + ' mm';
    capacityEl.textContent = row.capacity_ml + ' mL';

    var buttons = buttonWrap.querySelectorAll('.colorway');
    for (var b = 0; b < buttons.length; b += 1) {
      buttons[b].setAttribute(
        'aria-pressed',
        buttons[b].getAttribute('data-colorway-id') === row.colorway_id ? 'true' : 'false'
      );
    }
    PART_ORDER.forEach(function (id) {
      var chip = document.querySelector('#part-list .chip[data-part="' + id + '"]');
      if (chip) { chip.style.background = hexOf(materials[id]); }
    });

    requestRender();
    return true;
  }

  // ---- 自写轨道相机：拖拽旋转、滚轮缩放、带限位 ----------------------------
  var drag = null;

  canvas.addEventListener('pointerdown', function (event) {
    if (drag || event.button !== 0) { return; }      // 只认第一根按下的左键指针
    drag = { pointerId: event.pointerId, x: event.clientX, y: event.clientY };
    try { canvas.setPointerCapture(event.pointerId); } catch (error) { /* 捕获失败不影响拖拽 */ }
    canvas.classList.add('dragging');
    event.preventDefault();
  });

  canvas.addEventListener('pointermove', function (event) {
    if (!drag || event.pointerId !== drag.pointerId) { return; }
    var dx = event.clientX - drag.x;
    var dy = event.clientY - drag.y;
    drag.x = event.clientX;
    drag.y = event.clientY;
    if (dx === 0 && dy === 0) { return; }
    state.azimuthDeg = wrapDeg(state.azimuthDeg - dx * CONFIG.rotateDegPerPx);
    state.pitchDeg = clamp(
      state.pitchDeg + dy * CONFIG.rotateDegPerPx,
      CONFIG.limits.pitchMinDeg,
      CONFIG.limits.pitchMaxDeg
    );
    requestRender();
  });

  function endDrag(event) {
    if (!drag || event.pointerId !== drag.pointerId) { return; }
    drag = null;
    canvas.classList.remove('dragging');
  }
  canvas.addEventListener('pointerup', endDrag);
  canvas.addEventListener('pointercancel', endDrag);
  canvas.addEventListener('lostpointercapture', endDrag);
  canvas.addEventListener('contextmenu', function (event) {
    event.preventDefault();
  });

  canvas.addEventListener('wheel', function (event) {
    event.preventDefault();
    var delta = event.deltaY;
    if (event.deltaMode === 1) { delta *= 16; } else if (event.deltaMode === 2) { delta *= 400; }
    if (delta === 0) { return; }
    state.distance = clamp(
      state.distance * Math.pow(CONFIG.zoomPer100Wheel, delta / 100),
      CONFIG.limits.distanceMin,
      CONFIG.limits.distanceMax
    );
    requestRender();
  }, { passive: false });

  window.addEventListener('resize', resize);

  // WebGL 上下文丢失后恢复时重画一帧（three.js 会自己重建 GL 状态）。
  var contextLostCount = 0;
  canvas.addEventListener('webglcontextlost', function () {
    contextLostCount += 1;
  });
  canvas.addEventListener('webglcontextrestored', function () {
    requestRender();
  });

  // ---- 只读状态出口（R3 的一部分）-----------------------------------------
  function countMeshes() {
    var count = 0;
    scene.traverse(function (object) {
      if (object.isMesh) { count += 1; }
    });
    return count;
  }

  function describeLights() {
    var lights = [];
    scene.traverse(function (object) {
      if (object.isLight) {
        lights.push(Object.freeze({ type: object.type, intensity: object.intensity }));
      }
    });
    return Object.freeze(lights);
  }

  function toCanvasPoint(worldPoint) {
    var p = worldPoint.clone().project(camera);
    return {
      x: (p.x * 0.5 + 0.5) * canvas.clientWidth,
      y: (0.5 - p.y * 0.5) * canvas.clientHeight
    };
  }

  function screenRect(mesh) {
    var rect = { left: Infinity, top: Infinity, right: -Infinity, bottom: -Infinity };
    var position = mesh.geometry.attributes.position;
    var world = new THREE.Vector3();
    for (var i = 0; i < position.count; i += 1) {
      world.fromBufferAttribute(position, i).applyMatrix4(mesh.matrixWorld);
      var p = toCanvasPoint(world);
      rect.left = Math.min(rect.left, p.x);
      rect.top = Math.min(rect.top, p.y);
      rect.right = Math.max(rect.right, p.x);
      rect.bottom = Math.max(rect.bottom, p.y);
    }
    return rect;
  }

  function bodyPoint(azimuthDeg) {
    var az = azimuthDeg * DEG;
    var r = MODEL.body.sampleRadius * U;
    return new THREE.Vector3(r * Math.sin(az), MODEL.body.sampleY * U, r * Math.cos(az));
  }

  // 每个部件上取一个从当前相机看过去落在该部件表面的点（世界坐标）。
  function sampleWorld(id) {
    var az = state.azimuthDeg * DEG;
    var sin = Math.sin(az);
    var cos = Math.cos(az);
    switch (id) {
      case 'body':
        return bodyPoint(state.azimuthDeg);
      case 'lid':
        return new THREE.Vector3(29.9 * U * sin, (MODEL.lid.yBottom + MODEL.lid.height / 2) * U, 29.9 * U * cos);
      case 'ring':
        return new THREE.Vector3(30.4 * U * sin, (MODEL.ring.yBottom + MODEL.ring.height / 2) * U, 30.4 * U * cos);
      case 'handle':
        return new THREE.Vector3(0, (MODEL.handle.yCenter + MODEL.handle.radius) * U, 0);
      case 'base':
        return new THREE.Vector3(37.0 * U * sin, 5 * U, 37.0 * U * cos);
      case 'pedestal':
        return new THREE.Vector3(100 * U * sin, 0, 100 * U * cos);
      default:
        return new THREE.Vector3(0, 0, 0);
    }
  }

  function describeParts() {
    scene.updateMatrixWorld();
    camera.updateMatrixWorld();
    return Object.freeze(PART_ORDER.map(function (id) {
      var mesh = parts[id];
      var entry = {
        id: id,
        name: PART_LABELS[id],
        geometry: mesh.geometry.type,
        material: mesh.material.type,
        colorHex: hexOf(mesh.material),
        screenRect: screenRect(mesh),
        sample: toCanvasPoint(sampleWorld(id))
      };
      if (id === 'body') {
        entry.sampleSideA = toCanvasPoint(bodyPoint(state.azimuthDeg + 40));
        entry.sampleSideB = toCanvasPoint(bodyPoint(state.azimuthDeg - 40));
      }
      return Object.freeze(entry);
    }));
  }

  var outlet = {};
  Object.defineProperties(outlet, {
    camera: {
      enumerable: true,
      get: function () {
        applyCamera();
        return Object.freeze({
          azimuthDeg: state.azimuthDeg,
          pitchDeg: state.pitchDeg,
          distance: state.distance,
          position: camera.position.toArray(),
          target: cameraTarget.toArray()
        });
      }
    },
    cameraObject: { enumerable: true, value: camera },
    targetObject: { enumerable: true, value: cameraTarget },
    sceneObject: { enumerable: true, value: scene },
    limits: {
      enumerable: true,
      get: function () {
        return Object.freeze({
          pitchMinDeg: CONFIG.limits.pitchMinDeg,
          pitchMaxDeg: CONFIG.limits.pitchMaxDeg,
          distanceMin: CONFIG.limits.distanceMin,
          distanceMax: CONFIG.limits.distanceMax
        });
      }
    },
    colorwayId: { enumerable: true, get: function () { return state.colorwayId; } },
    meshCount: { enumerable: true, get: countMeshes },
    parts: { enumerable: true, get: describeParts },
    lights: { enumerable: true, get: describeLights },
    materials: {
      enumerable: true,
      get: function () {
        return Object.freeze({
          body: hexOf(materials.body),
          lid: hexOf(materials.lid),
          ring: hexOf(materials.ring)
        });
      }
    },
    readouts: {
      enumerable: true,
      get: function () {
        return Object.freeze({
          name: nameEl.textContent,
          height: heightEl.textContent,
          diameter: diameterEl.textContent,
          capacity: capacityEl.textContent
        });
      }
    },
    canvas: {
      enumerable: true,
      get: function () {
        return Object.freeze({
          width: canvas.clientWidth,
          height: canvas.clientHeight,
          pixelRatio: renderer.getPixelRatio()
        });
      }
    },
    renderer: {
      enumerable: true,
      get: function () {
        var gl = renderer.getContext();
        return Object.freeze({
          webglVersion: String(gl.getParameter(gl.VERSION)),
          contextLost: gl.isContextLost(),
          contextLostCount: contextLostCount,
          frames: state.frames,
          threeRevision: THREE.REVISION
        });
      }
    }
  });
  Object.defineProperty(window, '__SHOWCASE__', {
    value: Object.freeze(outlet),
    writable: false,
    configurable: false,
    enumerable: true
  });

  // ---- 启动 ----------------------------------------------------------------
  buildButtons();
  buildPartList();
  applyColorway(DATA.colorways[0].colorway_id);
  resize();
})();

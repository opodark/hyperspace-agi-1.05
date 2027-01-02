// SPDX-License-Identifier: Apache-2.0
// 00MESH · Synesthesia WebXR / Web3D Stereoscopic Audio-Reactive Engine
// Zero-dependency native WebGL2 + WebXR (Meta Quest 3, Vision Pro, Pico, SteamVR)
// Includes:
//   - 360° audio-reactive 3D worlds (Hyper-Tunnel, Nebula, Geodesic Dome)
//   - Floating 3D VR Mini-Player HUD rendered natively inside WebGL2 (visible inside Quest headset!)
//   - Quest Touch Plus controller bindings:
//       * A (single press)  -> Play / Pause
//       * A (double press)  -> Next Track
//       * B                 -> Exit VR
//       * Trigger (select)  -> Next 3D Scene
(() => {
  const SCENE_NAMES = ["Hyper-Tunnel 360°", "Synesthetic Nebula 360°", "Geodesic Audio Dome"];

  const VS_POINTS = `#version 300 es
    precision highp float;
    layout(location=0) in vec3 aPos;
    layout(location=1) in vec3 aSeed;
    uniform mat4 uProj;
    uniform mat4 uView;
    uniform float uTime;
    uniform float uSub;
    uniform float uBass;
    uniform float uMid;
    uniform float uHigh;
    uniform float uKick;
    uniform float uSnare;
    uniform int uScene;
    uniform float uWave[64];
    out vec3 vColor;
    out float vAlpha;

    vec3 hsv2rgb(vec3 c) {
      vec4 K = vec4(1.0, 2.0/3.0, 1.0/3.0, 3.0);
      vec3 p = abs(fract(c.xxx + K.xyz) * 6.0 - K.www);
      return c.z * mix(K.xxx, clamp(p - K.xxx, 0.0, 1.0), c.y);
    }

    void main() {
      vec3 p = aPos;
      int wIdx = int(mod(abs(aSeed.x) * 64.0, 64.0));
      float wv = uWave[wIdx];

      if (uScene == 0) {
        float z = mod(p.z + uTime * (1.8 + uSub * 2.4 + uKick * 1.4), 28.0) - 18.0;
        float twist = z * 0.22 + uTime * 0.35;
        float cs = cos(twist), sn = sin(twist);
        float rad = length(p.xy) * (1.0 + uSub * 0.38 + uKick * 0.28 + wv * 0.45);
        vec2 dir = normalize(p.xy + 0.0001);
        vec2 rot = vec2(dir.x * cs - dir.y * sn, dir.x * sn + dir.y * cs);
        p = vec3(rot * rad, z);
        float hue = fract(uTime * 0.04 + z * 0.035 + uMid * 0.25);
        vColor = hsv2rgb(vec3(hue, 0.88, 0.65 + uHigh * 0.35 + uKick * 0.25));
        vAlpha = smoothstep(-18.0, -12.0, z) * smoothstep(10.0, 4.0, z);
      } else if (uScene == 1) {
        float ang = uTime * (0.18 + aSeed.y * 0.14) + aSeed.x * 6.2831;
        float r0 = length(p);
        float pulse = 1.0 + uSub * 0.42 + uKick * 0.35 + wv * 0.55;
        float ca = cos(ang), sa = sin(ang);
        p = vec3(p.x * ca - p.z * sa, p.y + sin(uTime * 0.7 + aSeed.x * 12.0) * (0.3 + uMid * 1.2), p.x * sa + p.z * ca) * pulse;
        float hue = fract(0.55 + aSeed.x * 0.45 + uTime * 0.03 + uHigh * 0.2);
        vColor = hsv2rgb(vec3(hue, 0.9, 0.6 + uSnare * 0.35 + uHigh * 0.3));
        vAlpha = clamp(1.0 - r0 / 20.0, 0.25, 0.98);
      } else {
        vec3 dir = normalize(p + 0.0001);
        float lat = asin(clamp(dir.y, -1.0, 1.0));
        float lon = atan(dir.z, dir.x);
        float disp = 1.0 + 0.35 * sin(lon * 6.0 + uTime * 1.4) * (0.2 + uMid * 0.9)
                         + 0.35 * cos(lat * 5.0 - uTime * 1.1) * (0.2 + uBass * 0.9)
                         + wv * (0.65 + uKick * 0.55);
        p = dir * (5.2 * disp);
        float hue = fract(0.22 + (lon / 6.2831) + uTime * 0.05 + uHigh * 0.18);
        vColor = hsv2rgb(vec3(hue, 0.92, 0.62 + uKick * 0.32 + uSnare * 0.2));
        vAlpha = 0.92;
      }

      vec4 mv = uView * vec4(p, 1.0);
      gl_Position = uProj * mv;
      float dist = max(0.6, -mv.z);
      gl_PointSize = clamp((aSeed.z * (26.0 + uSub * 22.0 + uKick * 24.0)) / dist, 2.0, 42.0);
    }
  `;

  const FS_POINTS = `#version 300 es
    precision highp float;
    in vec3 vColor;
    in float vAlpha;
    out vec4 fragColor;
    void main() {
      vec2 uv = gl_PointCoord - vec2(0.5);
      float d = length(uv);
      if (d > 0.5) discard;
      float glow = pow(1.0 - d * 2.0, 1.8);
      fragColor = vec4(vColor * (1.1 + glow * 0.6), glow * vAlpha);
    }
  `;

  const VS_LINES = `#version 300 es
    precision highp float;
    layout(location=0) in vec3 aPos;
    uniform mat4 uProj;
    uniform mat4 uView;
    uniform float uTime;
    uniform float uSub;
    uniform float uMid;
    uniform float uHigh;
    uniform float uKick;
    uniform int uScene;
    uniform float uWave[64];
    out vec3 vColor;
    out float vAlpha;

    vec3 hsv2rgb(vec3 c) {
      vec4 K = vec4(1.0, 2.0/3.0, 1.0/3.0, 3.0);
      vec3 p = abs(fract(c.xxx + K.xyz) * 6.0 - K.www);
      return c.z * mix(K.xxx, clamp(p - K.xxx, 0.0, 1.0), c.y);
    }

    void main() {
      float ringIdx = aPos.x;
      float u = aPos.y;
      float ang = u * 6.2831853;
      int wIdx = int(mod(u * 64.0, 64.0));
      float wv = uWave[wIdx];

      vec3 p;
      if (uScene == 0) {
        float z = mod(ringIdx * 1.4 + uTime * (2.2 + uSub * 2.8 + uKick * 1.5), 28.0) - 20.0;
        float r = (3.2 + sin(ang * 3.0 + uTime + ringIdx * 0.4) * (0.25 + uMid * 0.8)) * (1.0 + uSub * 0.25 + wv * 0.42);
        p = vec3(cos(ang + z * 0.08) * r, sin(ang + z * 0.08) * r, z);
        vAlpha = smoothstep(-20.0, -14.0, z) * smoothstep(8.0, 2.5, z) * 0.85;
      } else if (uScene == 1) {
        float r = 2.6 + ringIdx * 0.42 + wv * (0.85 + uKick * 0.65);
        float tilt = ringIdx * 0.31 + uTime * 0.16;
        float x = cos(ang) * r;
        float y = sin(ang) * r * cos(tilt) + sin(ang * 2.0 + uTime) * uMid * 0.4;
        float z = sin(ang) * r * sin(tilt);
        p = vec3(x, y, z);
        vAlpha = 0.65;
      } else {
        float lat = (ringIdx / 19.0 - 0.5) * 2.6;
        float r = cos(lat) * (5.2 + wv * (1.2 + uSub * 0.9));
        float y = sin(lat) * 4.8 + wv * 0.5;
        p = vec3(cos(ang + uTime * 0.12) * r, y, sin(ang + uTime * 0.12) * r);
        vAlpha = 0.72;
      }

      float hue = fract(0.26 + ringIdx * 0.045 + uTime * 0.04 + uHigh * 0.22);
      vColor = hsv2rgb(vec3(hue, 0.92, 0.72 + uKick * 0.25));
      gl_Position = uProj * uView * vec4(p, 1.0);
    }
  `;

  const FS_LINES = `#version 300 es
    precision highp float;
    in vec3 vColor;
    in float vAlpha;
    out vec4 fragColor;
    void main() {
      fragColor = vec4(vColor, vAlpha);
    }
  `;

  // Floating 3D Mini-Player HUD Quad (camera-space in lower FOV so it's always readable in VR)
  const VS_HUD = `#version 300 es
    precision highp float;
    layout(location=0) in vec3 aPos;
    layout(location=1) in vec2 aUV;
    uniform mat4 uProj;
    out vec2 vUV;
    void main() {
      vUV = aUV;
      // Gently tilted upward in lower center of view (y = -0.62, z = -1.85)
      float tilt = 0.26;
      float cy = cos(tilt), sy = sin(tilt);
      vec3 p = vec3(aPos.x, aPos.y * cy - aPos.z * sy, aPos.y * sy + aPos.z * cy);
      p += vec3(0.0, -0.58, -1.85);
      gl_Position = uProj * vec4(p, 1.0);
    }
  `;

  const FS_HUD = `#version 300 es
    precision highp float;
    in vec2 vUV;
    uniform sampler2D uTex;
    out vec4 fragColor;
    void main() {
      vec4 col = texture(uTex, vUV);
      if (col.a < 0.02) discard;
      fragColor = col;
    }
  `;

  function mat4Perspective(fovRad, aspect, near, far) {
    const f = 1.0 / Math.tan(fovRad / 2);
    const nf = 1 / (near - far);
    return new Float32Array([
      f / aspect, 0, 0, 0,
      0, f, 0, 0,
      0, 0, (far + near) * nf, -1,
      0, 0, 2 * far * near * nf, 0,
    ]);
  }

  function mat4Look(eyeX, eyeY, eyeZ, yaw, pitch) {
    const cy = Math.cos(yaw), sy = Math.sin(yaw);
    const cp = Math.cos(pitch), sp = Math.sin(pitch);
    const rx = cy, ry = 0, rz = -sy;
    const ux = sy * sp, uy = cp, uz = cy * sp;
    const fx = sy * cp, fy = -sp, fz = cy * cp;
    return new Float32Array([
      rx, ux, fx, 0,
      ry, uy, fy, 0,
      rz, uz, fz, 0,
      -(rx * eyeX + ry * eyeY + rz * eyeZ),
      -(ux * eyeX + uy * eyeY + uz * eyeZ),
      -(fx * eyeX + fy * eyeY + fz * eyeZ),
      1,
    ]);
  }

  function compile(gl, type, src) {
    const sh = gl.createShader(type);
    gl.shaderSource(sh, src);
    gl.compileShader(sh);
    if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) {
      console.error("WebXR shader error:", gl.getShaderInfoLog(sh));
      return null;
    }
    return sh;
  }

  function link(gl, vsSrc, fsSrc) {
    const p = gl.createProgram();
    const vs = compile(gl, gl.VERTEX_SHADER, vsSrc);
    const fs = compile(gl, gl.FRAGMENT_SHADER, fsSrc);
    if (!vs || !fs) return null;
    gl.attachShader(p, vs);
    gl.attachShader(p, fs);
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) {
      console.error("WebXR link error:", gl.getProgramInfoLog(p));
      return null;
    }
    return p;
  }

  class SynesthesiaVREngine {
    constructor(canvas, callbacks = {}) {
      this.canvas = canvas;
      this.callbacks = callbacks;
      this.gl = null;
      this.xrSession = null;
      this.xrRefSpace = null;
      this.sceneIdx = 0;
      this.stereoMode = "mono";
      this.ipd = 0.064;
      this.yaw = 0;
      this.pitch = 0;
      this.dragging = false;
      this.lastX = 0;
      this.lastY = 0;
      this.ready = false;
      this.wave64 = new Float32Array(64);

      // Quest A/B button state machine (single A = play/pause, double A = next track, B = exit VR)
      this._prevA = false;
      this._prevB = false;
      this._aTapTimer = null;
      this._lastATapMs = 0;

      // Offscreen canvas for 3D VR Mini-Player HUD texture
      this.hudCanvas = document.createElement("canvas");
      this.hudCanvas.width = 640;
      this.hudCanvas.height = 160;
      this.hudCtx = this.hudCanvas.getContext("2d");
      this.hudTex = null;
      this._lastHudPaint = 0;

      this._bindPointerLook();
    }

    _bindPointerLook() {
      const c = this.canvas;
      c.addEventListener("pointerdown", (e) => {
        this.dragging = true; this.lastX = e.clientX; this.lastY = e.clientY;
      });
      window.addEventListener("pointerup", () => { this.dragging = false; });
      window.addEventListener("pointermove", (e) => {
        if (!this.dragging || this.xrSession) return;
        this.yaw += (e.clientX - this.lastX) * 0.005;
        this.pitch = Math.max(-1.2, Math.min(1.2, this.pitch + (e.clientY - this.lastY) * 0.005));
        this.lastX = e.clientX; this.lastY = e.clientY;
      });
    }

    initGL() {
      if (this.ready) return true;
      const gl = this.canvas.getContext("webgl2", { antialias: true, alpha: false, xrCompatible: true });
      if (!gl) return false;
      this.gl = gl;

      this.progPts = link(gl, VS_POINTS, FS_POINTS);
      this.progLin = link(gl, VS_LINES, FS_LINES);
      this.progHud = link(gl, VS_HUD, FS_HUD);
      if (!this.progPts || !this.progLin || !this.progHud) return false;

      // 3,600 3D particles
      const N = 3600;
      const pos = new Float32Array(N * 3);
      const seed = new Float32Array(N * 3);
      for (let i = 0; i < N; i++) {
        const u = Math.random() * Math.PI * 2;
        const v = Math.acos(2 * Math.random() - 1);
        const r = 2.6 + Math.random() * 11.5;
        pos[i * 3] = Math.sin(v) * Math.cos(u) * r;
        pos[i * 3 + 1] = Math.cos(v) * r;
        pos[i * 3 + 2] = Math.sin(v) * Math.sin(u) * r;
        seed[i * 3] = Math.random();
        seed[i * 3 + 1] = (Math.random() - 0.5) * 2.0;
        seed[i * 3 + 2] = 0.6 + Math.random() * 1.9;
      }
      this.ptCount = N;
      this.vaoPts = gl.createVertexArray();
      gl.bindVertexArray(this.vaoPts);
      const bPos = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, bPos);
      gl.bufferData(gl.ARRAY_BUFFER, pos, gl.STATIC_DRAW);
      gl.enableVertexAttribArray(0);
      gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 0, 0);

      const bSeed = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, bSeed);
      gl.bufferData(gl.ARRAY_BUFFER, seed, gl.STATIC_DRAW);
      gl.enableVertexAttribArray(1);
      gl.vertexAttribPointer(1, 3, gl.FLOAT, false, 0, 0);

      // 20 harmonic rings x 96 segments
      const RINGS = 20, SEGS = 96;
      const lData = new Float32Array(RINGS * SEGS * 3);
      let ptr = 0;
      for (let r = 0; r < RINGS; r++) {
        for (let s = 0; s < SEGS; s++) {
          lData[ptr++] = r;
          lData[ptr++] = s / SEGS;
          lData[ptr++] = 1.0;
        }
      }
      this.ringCount = RINGS;
      this.ringSegs = SEGS;
      this.vaoLin = gl.createVertexArray();
      gl.bindVertexArray(this.vaoLin);
      const bLin = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, bLin);
      gl.bufferData(gl.ARRAY_BUFFER, lData, gl.STATIC_DRAW);
      gl.enableVertexAttribArray(0);
      gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 0, 0);

      // 3D Mini-Player HUD Quad (aspect 4:1 -> width 0.92m, height 0.23m)
      const hw = 0.46, hh = 0.115;
      const hudVerts = new Float32Array([
        -hw, -hh, 0, 0, 1,
         hw, -hh, 0, 1, 1,
        -hw,  hh, 0, 0, 0,
         hw,  hh, 0, 1, 0,
      ]);
      this.vaoHud = gl.createVertexArray();
      gl.bindVertexArray(this.vaoHud);
      const bHud = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, bHud);
      gl.bufferData(gl.ARRAY_BUFFER, hudVerts, gl.STATIC_DRAW);
      gl.enableVertexAttribArray(0);
      gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 20, 0);
      gl.enableVertexAttribArray(1);
      gl.vertexAttribPointer(1, 2, gl.FLOAT, false, 20, 12);
      gl.bindVertexArray(null);

      this.hudTex = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, this.hudTex);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);

      this.uPts = this._locMap(gl, this.progPts, ["uProj","uView","uTime","uSub","uBass","uMid","uHigh","uKick","uSnare","uScene","uWave"]);
      this.uLin = this._locMap(gl, this.progLin, ["uProj","uView","uTime","uSub","uMid","uHigh","uKick","uScene","uWave"]);
      this.uHud = this._locMap(gl, this.progHud, ["uProj","uTex"]);

      this.ready = true;
      return true;
    }

    _locMap(gl, prog, names) {
      const m = {};
      for (const n of names) m[n] = gl.getUniformLocation(prog, n);
      return m;
    }

    _updateHudTexture(nowMs) {
      // Refresh HUD canvas at ~6 Hz (zero overhead, crisp text & progress bar)
      if (nowMs - this._lastHudPaint < 160) return;
      this._lastHudPaint = nowMs;
      const info = this.callbacks.getPlayerInfo?.() || {
        title: "00MESH Synesthesia VR",
        meta: "WebRadio 24/7",
        playing: false,
        progress: 0,
        timeText: "0:00 / 0:00",
      };
      const c = this.hudCtx;
      const W = this.hudCanvas.width, H = this.hudCanvas.height;
      c.clearRect(0, 0, W, H);

      // Rounded translucent dark glass panel
      c.fillStyle = "rgba(8, 10, 16, 0.78)";
      c.strokeStyle = info.playing ? "rgba(198, 244, 50, 0.65)" : "rgba(152, 160, 176, 0.45)";
      c.lineWidth = 3;
      c.beginPath();
      c.roundRect(6, 6, W - 12, H - 12, 22);
      c.fill();
      c.stroke();

      // Play/Pause badge
      c.fillStyle = info.playing ? "#c6f432" : "#ff9e44";
      c.font = "bold 28px monospace";
      c.fillText(info.playing ? "▶" : "⏸", 26, 56);

      // Track Title
      c.fillStyle = "#eef0ea";
      c.font = "bold 24px sans-serif";
      const title = (info.title || "").slice(0, 36);
      c.fillText(title, 64, 52);

      // Meta + Scene name
      c.fillStyle = "#98a0b0";
      c.font = "17px monospace";
      const subTxt = `${(info.meta || "").slice(0, 34)}  ·  ${SCENE_NAMES[this.sceneIdx]}`;
      c.fillText(subTxt, 64, 82);

      // Progress bar
      const bx = 26, by = 100, bw = W - 52, bh = 8;
      c.fillStyle = "rgba(255,255,255,0.14)";
      c.fillRect(bx, by, bw, bh);
      c.fillStyle = "#c6f432";
      c.fillRect(bx, by, Math.max(4, bw * Math.max(0, Math.min(1, info.progress || 0))), bh);

      // Controls legend + time
      c.fillStyle = "#c6f432";
      c.font = "bold 16px monospace";
      c.fillText("[A] Play/Stop   [AA] Avanti   [B] Esci VR   [Trig] Scena", 26, 136);
      c.fillStyle = "#eef0ea";
      c.textAlign = "right";
      c.fillText(info.timeText || "", W - 26, 136);
      c.textAlign = "left";

      const gl = this.gl;
      gl.bindTexture(gl.TEXTURE_2D, this.hudTex);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, this.hudCanvas);
    }

    _pollQuestButtons(nowMs) {
      if (!this.xrSession) return;
      let aDown = false;
      let bDown = false;
      for (const src of this.xrSession.inputSources) {
        const gp = src.gamepad;
        if (!gp || !gp.buttons) continue;
        // Meta Quest Touch Plus xr-standard mapping:
        // buttons[4] = A (right) / X (left), buttons[5] = B (right) / Y (left)
        if (gp.buttons[4] && gp.buttons[4].pressed) aDown = true;
        if (gp.buttons[5] && gp.buttons[5].pressed) bDown = true;
      }

      // Edge-triggered A (single press = play/stop, double press within 340ms = next track)
      if (aDown && !this._prevA) {
        if (nowMs - this._lastATapMs < 340) {
          clearTimeout(this._aTapTimer);
          this._aTapTimer = null;
          this._lastATapMs = 0;
          this.callbacks.onNextTrack?.();
        } else {
          this._lastATapMs = nowMs;
          clearTimeout(this._aTapTimer);
          this._aTapTimer = setTimeout(() => {
            this._aTapTimer = null;
            this.callbacks.onTogglePlay?.();
          }, 340);
        }
      }
      // Edge-triggered B -> Exit VR immediately
      if (bDown && !this._prevB) {
        this.xrSession.end().catch(() => {});
      }
      this._prevA = aDown;
      this._prevB = bDown;
    }

    async isXRSupported() {
      if (!navigator.xr) return false;
      try { return await navigator.xr.isSessionSupported("immersive-vr"); } catch (_) { return false; }
    }

    async enterVR() {
      if (!navigator.xr) throw new Error("WebXR non supportato su questo browser (apri su Meta Quest Browser via HTTPS)");
      if (!this.initGL()) throw new Error("WebGL2 non disponibile");
      if (this.xrSession) {
        await this.xrSession.end();
        return false;
      }
      await this.gl.makeXRCompatible?.();
      const session = await navigator.xr.requestSession("immersive-vr", {
        optionalFeatures: ["local-floor", "bounded-floor"],
      });
      this.xrSession = session;
      this._prevA = false;
      this._prevB = false;

      session.addEventListener("end", () => {
        this.xrSession = null;
        this.xrRefSpace = null;
        clearTimeout(this._aTapTimer);
        this.callbacks.onVRStateChange?.(false);
      });
      // Trigger changes 3D scene
      session.addEventListener("select", () => {
        this.sceneIdx = (this.sceneIdx + 1) % 3;
        this.callbacks.onSceneChange?.(this.sceneIdx);
      });

      const layer = new XRWebGLLayer(session, this.gl);
      session.updateRenderState({ baseLayer: layer });
      try {
        this.xrRefSpace = await session.requestReferenceSpace("local-floor");
      } catch (_) {
        this.xrRefSpace = await session.requestReferenceSpace("local");
      }

      this.callbacks.onVRStateChange?.(true);
      let lastXRTime = 0;
      const onXRFrame = (timeMs, frame) => {
        if (!this.xrSession) return;
        this.xrSession.requestAnimationFrame(onXRFrame);
        const dtSec = lastXRTime ? Math.min(0.05, Math.max(0.004, (timeMs - lastXRTime) / 1000)) : 0.011;
        lastXRTime = timeMs;
        this._pollQuestButtons(timeMs);
        const state = this.callbacks.getAudioState?.(dtSec);
        if (!state) return;
        this._renderXRFrame(frame, state, timeMs);
      };
      session.requestAnimationFrame(onXRFrame);
      return true;
    }

    _drawScene(proj, view, st, drawHud) {
      const gl = this.gl;
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.SRC_ALPHA, gl.ONE);
      gl.disable(gl.DEPTH_TEST);

      // 1. Harmonic 3D Rings
      gl.useProgram(this.progLin);
      gl.uniformMatrix4fv(this.uLin.uProj, false, proj);
      gl.uniformMatrix4fv(this.uLin.uView, false, view);
      gl.uniform1f(this.uLin.uTime, st.t);
      gl.uniform1f(this.uLin.uSub, st.sub);
      gl.uniform1f(this.uLin.uMid, st.mid);
      gl.uniform1f(this.uLin.uHigh, st.high);
      gl.uniform1f(this.uLin.uKick, st.kickHit);
      gl.uniform1i(this.uLin.uScene, this.sceneIdx);
      gl.uniform1fv(this.uLin.uWave, this.wave64);
      gl.bindVertexArray(this.vaoLin);
      for (let r = 0; r < this.ringCount; r++) {
        gl.drawArrays(gl.LINE_LOOP, r * this.ringSegs, this.ringSegs);
      }

      // 2. Volumetric 3D Audio Particles
      gl.useProgram(this.progPts);
      gl.uniformMatrix4fv(this.uPts.uProj, false, proj);
      gl.uniformMatrix4fv(this.uPts.uView, false, view);
      gl.uniform1f(this.uPts.uTime, st.t);
      gl.uniform1f(this.uPts.uSub, st.sub);
      gl.uniform1f(this.uPts.uBass, st.bass);
      gl.uniform1f(this.uPts.uMid, st.mid);
      gl.uniform1f(this.uPts.uHigh, st.high);
      gl.uniform1f(this.uPts.uKick, st.kickHit);
      gl.uniform1f(this.uPts.uSnare, st.snareHit);
      gl.uniform1i(this.uPts.uScene, this.sceneIdx);
      gl.uniform1fv(this.uPts.uWave, this.wave64);
      gl.bindVertexArray(this.vaoPts);
      gl.drawArrays(gl.POINTS, 0, this.ptCount);

      // 3. Floating 3D VR Mini-Player HUD (standard alpha blend)
      if (drawHud && this.hudTex) {
        gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
        gl.useProgram(this.progHud);
        gl.uniformMatrix4fv(this.uHud.uProj, false, proj);
        gl.activeTexture(gl.TEXTURE0);
        gl.bindTexture(gl.TEXTURE_2D, this.hudTex);
        gl.uniform1i(this.uHud.uTex, 0);
        gl.bindVertexArray(this.vaoHud);
        gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
      }
      gl.bindVertexArray(null);
    }

    _syncWave(waveIn) {
      if (!waveIn || !waveIn.length) {
        this.wave64.fill(0);
        return;
      }
      const step = waveIn.length / 64;
      for (let i = 0; i < 64; i++) {
        this.wave64[i] = waveIn[Math.floor(i * step)] || 0;
      }
    }

    _renderXRFrame(frame, st, nowMs) {
      const gl = this.gl;
      const pose = frame.getViewerPose(this.xrRefSpace);
      if (!pose) return;
      this._syncWave(st.wave);
      this._updateHudTexture(nowMs);
      const layer = this.xrSession.renderState.baseLayer;
      gl.bindFramebuffer(gl.FRAMEBUFFER, layer.framebuffer);
      gl.colorMask(true, true, true, true);
      gl.clearColor(0.015, 0.018, 0.032, 1.0);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);

      for (const view of pose.views) {
        const vp = layer.getViewport(view);
        gl.viewport(vp.x, vp.y, vp.width, vp.height);
        this._drawScene(view.projectionMatrix, view.transform.inverse.matrix, st, true);
      }
    }

    renderDesktop(st) {
      if (this.xrSession) return;
      if (!this.initGL()) return;
      const gl = this.gl;
      const w = this.canvas.width, h = this.canvas.height;
      this._syncWave(st.wave);

      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.colorMask(true, true, true, true);
      gl.viewport(0, 0, w, h);
      gl.clearColor(0.015, 0.018, 0.032, 1.0);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);

      const autoYaw = this.yaw + Math.sin(st.t * 0.14) * 0.18;
      const autoPitch = this.pitch + Math.cos(st.t * 0.11) * 0.08;
      const halfIpd = this.ipd * 1.8;

      if (this.stereoMode === "sbs") {
        const hw = Math.floor(w / 2);
        const proj = mat4Perspective(1.18, hw / Math.max(1, h), 0.1, 80.0);
        gl.viewport(0, 0, hw, h);
        this._drawScene(proj, mat4Look(-halfIpd, 0, 0, autoYaw, autoPitch), st, false);
        gl.viewport(hw, 0, w - hw, h);
        this._drawScene(proj, mat4Look(halfIpd, 0, 0, autoYaw, autoPitch), st, false);
      } else if (this.stereoMode === "anaglyph") {
        const proj = mat4Perspective(1.15, w / Math.max(1, h), 0.1, 80.0);
        gl.viewport(0, 0, w, h);
        gl.colorMask(true, false, false, true);
        this._drawScene(proj, mat4Look(-halfIpd * 1.4, 0, 0, autoYaw, autoPitch), st, false);
        gl.colorMask(false, true, true, true);
        this._drawScene(proj, mat4Look(halfIpd * 1.4, 0, 0, autoYaw, autoPitch), st, false);
        gl.colorMask(true, true, true, true);
      } else {
        const proj = mat4Perspective(1.15, w / Math.max(1, h), 0.1, 80.0);
        gl.viewport(0, 0, w, h);
        this._drawScene(proj, mat4Look(0, 0, 0, autoYaw, autoPitch), st, false);
      }
    }
  }

  window.SynesthesiaVREngine = SynesthesiaVREngine;
})();

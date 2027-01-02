// SPDX-License-Identifier: Apache-2.0
// 00MESH · Synesthesia WebXR / Web3D Stereoscopic Audio-Reactive Engine
// Zero-dependency native WebGL2 + WebXR (Meta Quest, Vision Pro, Pico, SteamVR)
// + Desktop 3D Mono, Side-by-Side (SBS), and Red/Cyan Anaglyph Stereo preview.
(() => {
  const VS_POINTS = `#version 300 es
    precision highp float;
    layout(location=0) in vec3 aPos;
    layout(location=1) in vec3 aSeed; // (phase, bandIdx, size)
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
        // 0: 360° Hyper-Tunnel Vortex surrounding viewer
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
        // 1: 360° Synesthetic Nebula & Cosmic Pulse
        float ang = uTime * (0.18 + aSeed.y * 0.14) + aSeed.x * 6.2831;
        float r0 = length(p);
        float pulse = 1.0 + uSub * 0.42 + uKick * 0.35 + wv * 0.55;
        float ca = cos(ang), sa = sin(ang);
        p = vec3(p.x * ca - p.z * sa, p.y + sin(uTime * 0.7 + aSeed.x * 12.0) * (0.3 + uMid * 1.2), p.x * sa + p.z * ca) * pulse;
        float hue = fract(0.55 + aSeed.x * 0.45 + uTime * 0.03 + uHigh * 0.2);
        vColor = hsv2rgb(vec3(hue, 0.9, 0.6 + uSnare * 0.35 + uHigh * 0.3));
        vAlpha = clamp(1.0 - r0 / 20.0, 0.25, 0.98);
      } else {
        // 2: 360° Geodesic Audio Wave Dome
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
      gl_PointSize = clamp((aSeed.z * (18.0 + uSub * 14.0 + uKick * 16.0)) / dist, 1.5, 28.0);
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
    layout(location=0) in vec3 aPos; // (ringIdx, segNorm, radius)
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
      float u = aPos.y; // 0..1 around circle
      float ang = u * 6.2831853;
      int wIdx = int(mod(u * 64.0, 64.0));
      float wv = uWave[wIdx];

      vec3 p;
      if (uScene == 0) {
        // Tunnel rings flying past viewer
        float z = mod(ringIdx * 1.4 + uTime * (2.2 + uSub * 2.8 + uKick * 1.5), 28.0) - 20.0;
        float r = (3.2 + sin(ang * 3.0 + uTime + ringIdx * 0.4) * (0.25 + uMid * 0.8)) * (1.0 + uSub * 0.25 + wv * 0.42);
        p = vec3(cos(ang + z * 0.08) * r, sin(ang + z * 0.08) * r, z);
        vAlpha = smoothstep(-20.0, -14.0, z) * smoothstep(8.0, 2.5, z) * 0.85;
      } else if (uScene == 1) {
        // Concentric 3D orbital wave rings around listener
        float r = 2.6 + ringIdx * 0.42 + wv * (0.85 + uKick * 0.65);
        float tilt = ringIdx * 0.31 + uTime * 0.16;
        float x = cos(ang) * r;
        float y = sin(ang) * r * cos(tilt) + sin(ang * 2.0 + uTime) * uMid * 0.4;
        float z = sin(ang) * r * sin(tilt);
        p = vec3(x, y, z);
        vAlpha = 0.65;
      } else {
        // Audio-reactive 360° Horizon Latitude Rings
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

  // Minimal Mat4 helpers (column-major WebGL)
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
    // Rotation inverse (camera view matrix)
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
      this.sceneIdx = 0; // 0: Hyper-Tunnel, 1: Nebula 360, 2: Geodesic Dome
      this.stereoMode = "mono"; // "mono" | "sbs" | "anaglyph"
      this.ipd = 0.064; // 64mm interpupillary distance
      this.yaw = 0;
      this.pitch = 0;
      this.dragging = false;
      this.lastX = 0;
      this.lastY = 0;
      this.ready = false;
      this.wave64 = new Float32Array(64);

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
      if (!this.progPts || !this.progLin) return false;

      // Build 3,600 3D particles distributed in 360° volume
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

      // Build 20 harmonic rings x 96 segments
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
      gl.bindVertexArray(null);

      // Uniform caches
      this.uPts = this._locMap(gl, this.progPts, ["uProj","uView","uTime","uSub","uBass","uMid","uHigh","uKick","uSnare","uScene","uWave"]);
      this.uLin = this._locMap(gl, this.progLin, ["uProj","uView","uTime","uSub","uMid","uHigh","uKick","uScene","uWave"]);

      this.ready = true;
      return true;
    }

    _locMap(gl, prog, names) {
      const m = {};
      for (const n of names) m[n] = gl.getUniformLocation(prog, n);
      return m;
    }

    async isXRSupported() {
      if (!navigator.xr) return false;
      try {
        return await navigator.xr.isSessionSupported("immersive-vr");
      } catch (_) {
        return false;
      }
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

      session.addEventListener("end", () => {
        this.xrSession = null;
        this.xrRefSpace = null;
        this.callbacks.onVRStateChange?.(false);
      });
      // Quest controller triggers: Select -> next 3D scene, Squeeze -> next song!
      session.addEventListener("select", () => {
        this.sceneIdx = (this.sceneIdx + 1) % 3;
        this.callbacks.onSceneChange?.(this.sceneIdx);
      });
      session.addEventListener("squeeze", () => {
        this.callbacks.onNextTrack?.();
      });

      const layer = new XRWebGLLayer(session, this.gl);
      session.updateRenderState({ baseLayer: layer });
      try {
        this.xrRefSpace = await session.requestReferenceSpace("local-floor");
      } catch (_) {
        this.xrRefSpace = await session.requestReferenceSpace("local");
      }

      this.callbacks.onVRStateChange?.(true);
      const onXRFrame = (timeMs, frame) => {
        if (!this.xrSession) return;
        this.xrSession.requestAnimationFrame(onXRFrame);
        const state = this.callbacks.getAudioState?.();
        if (!state) return;
        this._renderXRFrame(frame, state);
      };
      session.requestAnimationFrame(onXRFrame);
      return true;
    }

    _drawScene(proj, view, st) {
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

    _renderXRFrame(frame, st) {
      const gl = this.gl;
      const pose = frame.getViewerPose(this.xrRefSpace);
      if (!pose) return;
      this._syncWave(st.wave);
      const layer = this.xrSession.renderState.baseLayer;
      gl.bindFramebuffer(gl.FRAMEBUFFER, layer.framebuffer);
      gl.colorMask(true, true, true, true);
      gl.clearColor(0.015, 0.018, 0.032, 1.0);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);

      for (const view of pose.views) {
        const vp = layer.getViewport(view);
        gl.viewport(vp.x, vp.y, vp.width, vp.height);
        this._drawScene(view.projectionMatrix, view.transform.inverse.matrix, st);
      }
    }

    renderDesktop(st) {
      if (this.xrSession) return; // XR session drives its own stereo 90/120Hz loop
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
      const halfIpd = this.ipd * 1.8; // Enhanced stereo pop on desktop screens

      if (this.stereoMode === "sbs") {
        const hw = Math.floor(w / 2);
        const proj = mat4Perspective(1.18, hw / Math.max(1, h), 0.1, 80.0);
        // Left eye
        gl.viewport(0, 0, hw, h);
        this._drawScene(proj, mat4Look(-halfIpd, 0, 0, autoYaw, autoPitch), st);
        // Right eye
        gl.viewport(hw, 0, w - hw, h);
        this._drawScene(proj, mat4Look(halfIpd, 0, 0, autoYaw, autoPitch), st);
      } else if (this.stereoMode === "anaglyph") {
        const proj = mat4Perspective(1.15, w / Math.max(1, h), 0.1, 80.0);
        gl.viewport(0, 0, w, h);
        // Left eye -> Red channel
        gl.colorMask(true, false, false, true);
        this._drawScene(proj, mat4Look(-halfIpd * 1.4, 0, 0, autoYaw, autoPitch), st);
        // Right eye -> Cyan (Green + Blue)
        gl.colorMask(false, true, true, true);
        this._drawScene(proj, mat4Look(halfIpd * 1.4, 0, 0, autoYaw, autoPitch), st);
        gl.colorMask(true, true, true, true);
      } else {
        const proj = mat4Perspective(1.15, w / Math.max(1, h), 0.1, 80.0);
        gl.viewport(0, 0, w, h);
        this._drawScene(proj, mat4Look(0, 0, 0, autoYaw, autoPitch), st);
      }
    }
  }

  window.SynesthesiaVREngine = SynesthesiaVREngine;
})();

// SPDX-License-Identifier: Apache-2.0
// 00MESH · Synesthesia Stereoscopic WebXR / Web3D Compositor
// Renders the REAL active visualizer engine (MilkDrop WebGL2, G-Force PCM, Acid 2D, or Mix A+B)
// stereoscopically in Meta Quest 3 (WebXR immersive-vr) AND on Desktop (SBS / Anaglyph).
//
// Quality & Anti-Flicker Design for Quest 3 Pancake Lenses:
//   - Native supersampled eye buffer via XRWebGLLayer.getNativeFramebufferScaleFactor(session)
//   - Max supported refresh rate via session.supportedFrameRates / updateTargetFrameRate(maxHz)
//   - Mipmapped + Anisotropic filtered textures (LINEAR_MIPMAP_LINEAR) -> zero sub-pixel shimmering
//   - Smooth mip-sampled luma depth-map stereo disparity (true 3D binocular pop-out with zero flicker)
//   - Curved wrap-around panoramic screens: IMAX 180° | Wrap 240° | Full Dome 360°
//   - World-anchored (FIXED in space, NO head-following!) fading 1024x256 VR Mini-Player HUD:
//       * A (single)  -> Play / Stop (refreshes HUD fade timer)
//       * A (double)  -> Next Track (refreshes HUD fade timer)
//       * B (single)  -> Show HUD fixed in front of current gaze (auto-fades out after ~4.5s)
//       * B (double)  -> Exit VR
//       * Trigger     -> Next Preset / WaveShape / Mode
//       * Grip        -> Cycle VR Screen Shape (180° / 240° / 360°)
(() => {
  const SCREEN_NAMES = ["IMAX 180°", "Wrap 240°", "Full Dome 360°"];

  const VS_DOME = `#version 300 es
    precision highp float;
    layout(location=0) in vec3 aPos;
    layout(location=1) in vec2 aUV;
    uniform mat4 uProj;
    uniform mat4 uView;
    out vec2 vUV;
    void main() {
      vUV = aUV;
      gl_Position = uProj * uView * vec4(aPos, 1.0);
    }
  `;

  // Smooth Luma-Disparity Stereoscopic Depth Fragment Shader
  // Uses mipmap LOD bias for smooth low-frequency depth extraction -> silky 3D pop with zero flicker!
  const FS_DOME = `#version 300 es
    precision highp float;
    in vec2 vUV;
    uniform sampler2D uTexA;
    uniform sampler2D uTexB;
    uniform float uHasB;
    uniform float uMix;
    uniform float uEyeSign;      // -1.0 = Left Eye, +1.0 = Right Eye, 0.0 = Mono
    uniform float uDepthPop;     // 0.0 .. 1.0 stereo pop intensity
    uniform float uDomeWrap;     // 0 = 180, 1 = 240, 2 = 360 (seamless wrap on 360)
    uniform float uSub;
    uniform float uKick;
    out vec4 fragColor;

    float sampleLuma(vec2 uv) {
      // Sample blurred mip level (LOD 3.2) so stereo depth map is smooth & flicker-free!
      vec3 cA = texture(uTexA, uv, 3.2).rgb;
      if (uHasB > 0.5) {
        vec3 cB = texture(uTexB, uv, 3.2).rgb;
        cA = mix(cA, max(cA, cB), uMix);
      }
      return dot(cA, vec3(0.299, 0.587, 0.114));
    }

    vec3 sampleColor(vec2 uv) {
      vec3 cA = texture(uTexA, uv).rgb;
      if (uHasB > 0.5) {
        vec3 cB = texture(uTexB, uv).rgb;
        return clamp(cA * (1.0 - uMix * 0.55) + cB * (0.45 + uMix * 0.75), 0.0, 1.0);
      }
      return cA;
    }

    void main() {
      vec2 uv = vUV;
      // Compute smooth binocular disparity from blurred luminance + radial dome depth
      float depth = sampleLuma(uv);
      // Slight gentle edge-taper so screen borders never tear in stereo
      float edgeX = uDomeWrap > 1.5 ? 1.0 : smoothstep(0.0, 0.06, uv.x) * smoothstep(1.0, 0.94, uv.x);
      float edgeY = smoothstep(0.0, 0.05, uv.y) * smoothstep(1.0, 0.95, uv.y);

      float maxShift = uDepthPop * (0.022 + uSub * 0.004 + uKick * 0.004) * edgeX * edgeY;
      // Iterative 2-step parallax refinement (reduces stereo ghosting!)
      float d1 = depth;
      vec2 uv1 = vec2(uv.x - uEyeSign * (d1 - 0.35) * maxShift * 0.5, uv.y);
      float d2 = sampleLuma(uDomeWrap > 1.5 ? vec2(fract(uv1.x), uv1.y) : clamp(uv1, 0.001, 0.999));
      vec2 dispUV = vec2(uv.x - uEyeSign * (mix(d1, d2, 0.6) - 0.35) * maxShift, uv.y);
      dispUV = uDomeWrap > 1.5 ? vec2(fract(dispUV.x), clamp(dispUV.y, 0.001, 0.999)) : clamp(dispUV, 0.001, 0.999);

      vec3 col = sampleColor(dispUV);

      // Subtle micro-contrast boost + gentle vignette for cinematic VR clarity
      col = pow(max(col, vec3(0.0)), vec3(0.95)) * (1.02 + uKick * 0.06);
      float vig = uDomeWrap > 1.5 ? 1.0 : (0.86 + 0.14 * edgeX * edgeY);
      fragColor = vec4(col * vig, 1.0);
    }
  `;

  // World-Anchored 3D Mini-Player HUD Quad (FIXED in space — never chases head!)
  const VS_HUD = `#version 300 es
    precision highp float;
    layout(location=0) in vec3 aPos;
    layout(location=1) in vec2 aUV;
    uniform mat4 uProj;
    uniform mat4 uView;
    uniform mat4 uModel;
    out vec2 vUV;
    void main() {
      vUV = aUV;
      gl_Position = uProj * uView * uModel * vec4(aPos, 1.0);
    }
  `;

  const FS_HUD = `#version 300 es
    precision highp float;
    in vec2 vUV;
    uniform sampler2D uTex;
    uniform float uOpacity;
    out vec4 fragColor;
    void main() {
      vec4 col = texture(uTex, vUV);
      float a = col.a * uOpacity;
      if (a < 0.01) discard;
      fragColor = vec4(col.rgb, a);
    }
  `;

  // Curved cylindrical/spherical panoramic screen builder
  function buildScreenMesh(gl, arcDeg, radius, heightSpan, segX, segY) {
    const arcRad = (arcDeg * Math.PI) / 180;
    const verts = [];
    const indices = [];
    const isFull = arcDeg >= 359;

    for (let iy = 0; iy <= segY; iy++) {
      const v = iy / segY; // 0 = top, 1 = bottom
      const phi = (v - 0.5) * heightSpan; // vertical curvature in radians
      const y = radius * Math.sin(phi);
      const rRing = radius * Math.cos(phi);

      for (let ix = 0; ix <= segX; ix++) {
        const u = ix / segX;
        const theta = (u - 0.5) * arcRad; // 0 faces -Z directly in front of viewer
        const x = rRing * Math.sin(theta);
        const z = -rRing * Math.cos(theta);
        // Flip V for WebGL image orientation (texture top = y=0 of canvas)
        verts.push(x, y, z, isFull ? u : u, 1.0 - v);
      }
    }

    const row = segX + 1;
    for (let iy = 0; iy < segY; iy++) {
      for (let ix = 0; ix < segX; ix++) {
        const a = iy * row + ix;
        const b = a + 1;
        const c = a + row;
        const d = c + 1;
        indices.push(a, c, b, b, c, d);
      }
    }

    const vao = gl.createVertexArray();
    gl.bindVertexArray(vao);
    const vbo = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, vbo);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(verts), gl.STATIC_DRAW);
    const ebo = gl.createBuffer();
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, ebo);
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint32Array(indices), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 20, 0);
    gl.enableVertexAttribArray(1);
    gl.vertexAttribPointer(1, 2, gl.FLOAT, false, 20, 12);
    gl.bindVertexArray(null);
    return { vao, count: indices.length };
  }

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

  function mat4Look(yaw, pitch) {
    const cy = Math.cos(yaw), sy = Math.sin(yaw);
    const cp = Math.cos(pitch), sp = Math.sin(pitch);
    const rx = cy, ry = 0, rz = -sy;
    const ux = sy * sp, uy = cp, uz = cy * sp;
    const fx = sy * cp, fy = -sp, fz = cy * cp;
    return new Float32Array([
      rx, ux, fx, 0,
      ry, uy, fy, 0,
      rz, uz, fz, 0,
      0, 0, 0, 1,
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
      this.screenMode = 1; // 0: IMAX 180°, 1: Wrap 240°, 2: Full Dome 360°
      this.stereoMode = "off"; // Desktop: "off" | "sbs" | "anaglyph"
      this.depthPop = 0.65; // 0..1 smooth stereoscopic depth pop
      this.yaw = 0;
      this.pitch = 0;
      this.dragging = false;
      this.lastX = 0;
      this.lastY = 0;
      this.ready = false;
      this.anisoExt = null;
      this.activeHz = 0;
      this.activeScale = 1.0;

      // Quest A/B button state machine (single/double tap)
      this._prevA = false;
      this._prevB = false;
      this._aTapTimer = null;
      this._lastATapMs = 0;
      this._bTapTimer = null;
      this._lastBTapMs = 0;

      // World-anchored fading HUD state (hidden by default; B summons it in front of gaze!)
      this._hudOpacity = 0.0;
      this._hudHideAtMs = 0;
      this._hudNeedsAnchor = false;
      this._hudModel = new Float32Array([
        1, 0, 0, 0,
        0, 1, 0, 0,
        0, 0, 1, 0,
        0, -0.35, -2.1, 1,
      ]);

      // High-res 1024x256 offscreen canvas for razor-sharp 3D VR Mini-Player HUD
      this.hudCanvas = document.createElement("canvas");
      this.hudCanvas.width = 1024;
      this.hudCanvas.height = 256;
      this.hudCtx = this.hudCanvas.getContext("2d");
      this.hudTex = null;
      this._lastHudPaint = 0;

      this._bindPointerLook();
    }

    _bindPointerLook() {
      const c = this.canvas;
      c.addEventListener("pointerdown", (e) => {
        if (this.stereoMode === "off" || this.xrSession) return;
        this.dragging = true; this.lastX = e.clientX; this.lastY = e.clientY;
      });
      window.addEventListener("pointerup", () => { this.dragging = false; });
      window.addEventListener("pointermove", (e) => {
        if (!this.dragging || this.xrSession) return;
        this.yaw += (e.clientX - this.lastX) * 0.005;
        this.pitch = Math.max(-0.9, Math.min(0.9, this.pitch + (e.clientY - this.lastY) * 0.005));
        this.lastX = e.clientX; this.lastY = e.clientY;
      });
    }

    _createVideoTex(gl, isRepeat) {
      const tex = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, tex);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, isRepeat ? gl.REPEAT : gl.CLAMP_TO_EDGE);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      if (this.anisoExt) {
        const maxA = gl.getParameter(this.anisoExt.MAX_TEXTURE_MAX_ANISOTROPY_EXT);
        gl.texParameterf(gl.TEXTURE_2D, this.anisoExt.TEXTURE_MAX_ANISOTROPY_EXT, Math.min(8, maxA));
      }
      // 1x1 black seed pixel so shader never complains before first frame
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array([5, 6, 9, 255]));
      gl.generateMipmap(gl.TEXTURE_2D);
      return tex;
    }

    initGL() {
      if (this.ready) return true;
      const gl = this.canvas.getContext("webgl2", {
        antialias: true,
        alpha: false,
        powerPreference: "high-performance",
        xrCompatible: true,
      });
      if (!gl) return false;
      this.gl = gl;
      this.anisoExt = gl.getExtension("EXT_texture_filter_anisotropic");

      this.progDome = link(gl, VS_DOME, FS_DOME);
      this.progHud = link(gl, VS_HUD, FS_HUD);
      if (!this.progDome || !this.progHud) return false;

      // Build 3 crisp curved panoramic meshes
      this.meshes = [
        buildScreenMesh(gl, 180, 4.2, 1.18, 96, 48),  // 0: IMAX 180°
        buildScreenMesh(gl, 240, 4.0, 1.38, 120, 56), // 1: Wrap 240°
        buildScreenMesh(gl, 360, 4.6, 1.95, 128, 64), // 2: Full Dome 360°
      ];

      this.texA = this._createVideoTex(gl, false);
      this.texB = this._createVideoTex(gl, false);

      // 3D Mini-Player HUD Quad (aspect 4:1)
      const hw = 0.48, hh = 0.12;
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

      this.hudTex = this._createVideoTex(gl, false);

      this.uDome = {};
      for (const n of ["uProj","uView","uTexA","uTexB","uHasB","uMix","uEyeSign","uDepthPop","uDomeWrap","uSub","uKick"]) {
        this.uDome[n] = gl.getUniformLocation(this.progDome, n);
      }
      this.uHud = {
        uProj: gl.getUniformLocation(this.progHud, "uProj"),
        uView: gl.getUniformLocation(this.progHud, "uView"),
        uModel: gl.getUniformLocation(this.progHud, "uModel"),
        uTex: gl.getUniformLocation(this.progHud, "uTex"),
        uOpacity: gl.getUniformLocation(this.progHud, "uOpacity"),
      };

      this.ready = true;
      return true;
    }

    _uploadCanvasTex(tex, srcCanvas, wrapRepeat) {
      if (!srcCanvas || !srcCanvas.width || !srcCanvas.height) return;
      const gl = this.gl;
      gl.bindTexture(gl.TEXTURE_2D, tex);
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, wrapRepeat ? gl.REPEAT : gl.CLAMP_TO_EDGE);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, srcCanvas);
      // Mipmaps power BOTH anti-flicker filtering AND smooth stereo depth parallax!
      gl.generateMipmap(gl.TEXTURE_2D);
    }

    _updateHudTexture(nowMs) {
      if (nowMs - this._lastHudPaint < 160) return;
      this._lastHudPaint = nowMs;
      const info = this.callbacks.getPlayerInfo?.() || {
        title: "00MESH Synesthesia VR",
        meta: "WebRadio 24/7",
        engine: "MILKDROP",
        playing: false,
        progress: 0,
        timeText: "0:00 / 0:00",
      };
      const c = this.hudCtx;
      const W = this.hudCanvas.width, H = this.hudCanvas.height;
      c.clearRect(0, 0, W, H);

      c.fillStyle = "rgba(8, 10, 16, 0.84)";
      c.strokeStyle = info.playing ? "rgba(198, 244, 50, 0.72)" : "rgba(152, 160, 176, 0.45)";
      c.lineWidth = 4;
      c.beginPath();
      c.roundRect(8, 8, W - 16, H - 16, 30);
      c.fill();
      c.stroke();

      c.fillStyle = info.playing ? "#c6f432" : "#ff9e44";
      c.font = "bold 46px monospace";
      c.fillText(info.playing ? "▶" : "⏸", 40, 88);

      c.fillStyle = "#eef0ea";
      c.font = "bold 36px sans-serif";
      c.fillText((info.title || "").slice(0, 38), 102, 82);

      c.fillStyle = "#98a0b0";
      c.font = "24px monospace";
      const hzLabel = this.activeHz ? ` · ${Math.round(this.activeHz)}Hz` : "";
      c.fillText(`${info.engine} · ${SCREEN_NAMES[this.screenMode]}${hzLabel} · ${(info.meta || "").slice(0, 26)}`, 102, 126);

      const bx = 40, by = 156, bw = W - 80, bh = 12;
      c.fillStyle = "rgba(255,255,255,0.16)";
      c.fillRect(bx, by, bw, bh);
      c.fillStyle = "#c6f432";
      c.fillRect(bx, by, Math.max(6, bw * Math.max(0, Math.min(1, info.progress || 0))), bh);

      c.fillStyle = "#c6f432";
      c.font = "bold 21px monospace";
      c.fillText("[A] Play/Stop  [AA] Next  [B] HUD  [BB] Exit VR  [Trig] Preset", 40, 214);
      c.fillStyle = "#eef0ea";
      c.textAlign = "right";
      c.fillText(info.timeText || "", W - 40, 214);
      c.textAlign = "left";

      const gl = this.gl;
      gl.bindTexture(gl.TEXTURE_2D, this.hudTex);
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, this.hudCanvas);
      gl.generateMipmap(gl.TEXTURE_2D);
    }

    _anchorHudToPose(pose) {
      // Lock the mini-player in WORLD space 2.1m ahead along the viewer's horizontal gaze (yaw only, zero tilt wobble!)
      const m = pose.transform.matrix; // column-major
      const headX = m[12], headY = m[13], headZ = m[14];
      // Viewer's forward vector is -Z column in WebXR: (-m[8], -m[9], -m[10])
      let fx = -m[8], fz = -m[10];
      const len = Math.hypot(fx, fz) || 1.0;
      fx /= len; fz /= len;
      // Right vector on horizontal plane = cross(forward, up(0,1,0)) = (-fz, 0, fx)
      const rx = -fz, rz = fx;
      const dist = 2.1;
      const px = headX + fx * dist;
      const py = headY - 0.36;
      const pz = headZ + fz * dist;
      // Slight gentle upward-facing tilt (-14 deg, like a car HUD) directly perpendicular to gaze looking slightly down
      const tilt = -0.24;
      const ct = Math.cos(tilt), st = Math.sin(tilt);
      // Forward axis points from viewer toward panel, so local +Z points back toward viewer: (-fx, 0, -fz)
      const bx = -fx, bz = -fz;
      // Column 0: right (rx, 0, rz)
      // Column 1: tilted up (bx * st, ct, bz * st)
      // Column 2: tilted back (bx * ct, -st, bz * ct)
      // Column 3: translation (px, py, pz)
      this._hudModel.set([
        rx,      0,    rz,      0,
        bx * st, ct,   bz * st, 0,
        bx * ct, -st,  bz * ct, 0,
        px,      py,   pz,      1,
      ]);
      this._hudNeedsAnchor = false;
    }

    summonHud(durationMs = 4500, reanchor = false) {
      if (reanchor) this._hudNeedsAnchor = true;
      this._hudHideAtMs = performance.now() + durationMs;
      this._lastHudPaint = 0; // force crisp instant refresh
    }

    _pollQuestButtons(nowMs) {
      if (!this.xrSession) return;
      let aDown = false, bDown = false;
      for (const src of this.xrSession.inputSources) {
        const gp = src.gamepad;
        if (!gp || !gp.buttons) continue;
        if (gp.buttons[4] && gp.buttons[4].pressed) aDown = true;
        if (gp.buttons[5] && gp.buttons[5].pressed) bDown = true;
      }
      // Single A = Play/Stop | Double A = Next Track
      if (aDown && !this._prevA) {
        if (nowMs - this._lastATapMs < 340) {
          clearTimeout(this._aTapTimer); this._aTapTimer = null; this._lastATapMs = 0;
          this.callbacks.onNextTrack?.();
          if (this._hudOpacity > 0.05) this.summonHud(4500, false);
        } else {
          this._lastATapMs = nowMs;
          clearTimeout(this._aTapTimer);
          this._aTapTimer = setTimeout(() => {
            this._aTapTimer = null;
            this.callbacks.onTogglePlay?.();
            if (this._hudOpacity > 0.05) this.summonHud(4500, false);
          }, 340);
        }
      }
      // Single B = Show world-locked HUD (auto-fades after 4.5s) | Double B = Exit VR
      if (bDown && !this._prevB) {
        if (nowMs - this._lastBTapMs < 360) {
          clearTimeout(this._bTapTimer); this._bTapTimer = null; this._lastBTapMs = 0;
          this.xrSession.end().catch(() => {});
        } else {
          this._lastBTapMs = nowMs;
          clearTimeout(this._bTapTimer);
          this._bTapTimer = setTimeout(() => {
            this._bTapTimer = null;
            this.summonHud(4500, true);
          }, 360);
        }
      }
      this._prevA = aDown;
      this._prevB = bDown;
    }

    async isXRSupported() {
      if (!navigator.xr) return false;
      try { return await navigator.xr.isSessionSupported("immersive-vr"); } catch (_) { return false; }
    }

    async enterVR() {
      if (!navigator.xr) throw new Error("WebXR non supportato (apri nel browser del Meta Quest via HTTPS)");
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

      // Request MAXIMUM refresh rate supported by Quest 3 (90 Hz / 120 Hz)!
      try {
        if (session.supportedFrameRates && session.supportedFrameRates.length && session.updateTargetFrameRate) {
          let maxRate = 0;
          for (const r of session.supportedFrameRates) {
            if (r > maxRate) maxRate = r;
          }
          if (maxRate >= 72) {
            await session.updateTargetFrameRate(maxRate);
            this.activeHz = maxRate;
          }
        }
      } catch (_) {}

      // Request NATIVE supersampled framebuffer resolution (sharp Pancake-lens clarity!)
      let scale = 1.0;
      try {
        if (typeof XRWebGLLayer.getNativeFramebufferScaleFactor === "function") {
          scale = Math.min(1.6, Math.max(1.0, XRWebGLLayer.getNativeFramebufferScaleFactor(session)));
        }
      } catch (_) {}
      this.activeScale = scale;

      const layer = new XRWebGLLayer(session, this.gl, {
        antialias: true,
        alpha: false,
        framebufferScaleFactor: scale,
      });
      session.updateRenderState({ baseLayer: layer });

      try {
        this.xrRefSpace = await session.requestReferenceSpace("local-floor");
      } catch (_) {
        this.xrRefSpace = await session.requestReferenceSpace("local");
      }

      session.addEventListener("end", () => {
        this.xrSession = null;
        this.xrRefSpace = null;
        clearTimeout(this._aTapTimer);
        clearTimeout(this._bTapTimer);
        this.callbacks.onVRStateChange?.(false, 0, 1.0);
      });
      // Briefly show HUD anchored in front of user on entry so they immediately see the controls
      this.summonHud(4800, true);
      // Trigger changes active preset / WaveShape / mode!
      session.addEventListener("select", () => {
        this.callbacks.onNextVisual?.();
      });
      // Grip cycles panoramic screen shape (180° -> 240° -> 360°)!
      session.addEventListener("squeeze", () => {
        this.screenMode = (this.screenMode + 1) % 3;
        this.callbacks.onScreenChange?.(this.screenMode);
        if (this._hudOpacity > 0.05) this.summonHud(4500, false);
      });

      this.callbacks.onVRStateChange?.(true, this.activeHz, this.activeScale);
      let lastXRTime = 0;
      const onXRFrame = (timeMs, frame) => {
        if (!this.xrSession) return;
        this.xrSession.requestAnimationFrame(onXRFrame);
        const dtSec = lastXRTime ? Math.min(0.05, Math.max(0.004, (timeMs - lastXRTime) / 1000)) : 0.011;
        lastXRTime = timeMs;
        this._pollQuestButtons(timeMs);
        const frameData = this.callbacks.onXRRenderStep?.(dtSec);
        if (!frameData) return;
        this._renderXRFrame(frame, frameData, timeMs);
      };
      session.requestAnimationFrame(onXRFrame);
      return true;
    }

    _drawDome(proj, view, eyeSign, fd, drawHud) {
      const gl = this.gl;
      const mesh = this.meshes[this.screenMode] || this.meshes[1];
      gl.disable(gl.DEPTH_TEST);
      gl.disable(gl.BLEND);

      gl.useProgram(this.progDome);
      gl.uniformMatrix4fv(this.uDome.uProj, false, proj);
      gl.uniformMatrix4fv(this.uDome.uView, false, view);
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, this.texA);
      gl.uniform1i(this.uDome.uTexA, 0);
      gl.activeTexture(gl.TEXTURE1);
      gl.bindTexture(gl.TEXTURE_2D, this.texB);
      gl.uniform1i(this.uDome.uTexB, 1);
      gl.uniform1f(this.uDome.uHasB, fd.canvasB ? 1.0 : 0.0);
      gl.uniform1f(this.uDome.uMix, fd.mix || 0.5);
      gl.uniform1f(this.uDome.uEyeSign, eyeSign);
      gl.uniform1f(this.uDome.uDepthPop, this.depthPop);
      gl.uniform1f(this.uDome.uDomeWrap, this.screenMode);
      gl.uniform1f(this.uDome.uSub, fd.sub || 0);
      gl.uniform1f(this.uDome.uKick, fd.kickHit || 0);

      gl.bindVertexArray(mesh.vao);
      gl.drawElements(gl.TRIANGLES, mesh.count, gl.UNSIGNED_INT, 0);

      if (drawHud && this.hudTex && this._hudOpacity > 0.01) {
        gl.enable(gl.BLEND);
        gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
        gl.useProgram(this.progHud);
        gl.uniformMatrix4fv(this.uHud.uProj, false, proj);
        gl.uniformMatrix4fv(this.uHud.uView, false, view);
        gl.uniformMatrix4fv(this.uHud.uModel, false, this._hudModel);
        gl.uniform1f(this.uHud.uOpacity, this._hudOpacity);
        gl.activeTexture(gl.TEXTURE0);
        gl.bindTexture(gl.TEXTURE_2D, this.hudTex);
        gl.uniform1i(this.uHud.uTex, 0);
        gl.bindVertexArray(this.vaoHud);
        gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
        gl.disable(gl.BLEND);
      }
      gl.bindVertexArray(null);
    }

    _renderXRFrame(frame, fd, nowMs) {
      const gl = this.gl;
      const pose = frame.getViewerPose(this.xrRefSpace);
      if (!pose) return;

      // Anchor HUD in fixed world space only when freshly summoned (no head-chasing!)
      if (this._hudNeedsAnchor) {
        this._anchorHudToPose(pose);
      }

      // Compute smooth fade-in / hold / fade-out opacity (monotonic performance.now())
      const pNow = performance.now();
      const rem = this._hudHideAtMs - pNow;
      if (rem > 0) {
        const target = rem < 1200 ? Math.max(0, rem / 1200) : 1.0;
        this._hudOpacity += (target - this._hudOpacity) * 0.22;
      } else {
        this._hudOpacity = Math.max(0, this._hudOpacity * 0.85);
        if (this._hudOpacity < 0.008) this._hudOpacity = 0;
      }

      const repeat = this.screenMode === 2;
      if (fd.canvasA) this._uploadCanvasTex(this.texA, fd.canvasA, repeat);
      if (fd.canvasB) this._uploadCanvasTex(this.texB, fd.canvasB, repeat);
      if (this._hudOpacity > 0.01) this._updateHudTexture(nowMs);

      const layer = this.xrSession.renderState.baseLayer;
      gl.bindFramebuffer(gl.FRAMEBUFFER, layer.framebuffer);
      gl.colorMask(true, true, true, true);
      gl.clearColor(0.015, 0.018, 0.032, 1.0);
      gl.clear(gl.COLOR_BUFFER_BIT);

      for (const view of pose.views) {
        const vp = layer.getViewport(view);
        gl.viewport(vp.x, vp.y, vp.width, vp.height);
        const eyeSign = view.eye === "left" ? -1.0 : (view.eye === "right" ? 1.0 : 0.0);
        this._drawDome(view.projectionMatrix, view.transform.inverse.matrix, eyeSign, fd, true);
      }
    }

    renderDesktopStereo(fd) {
      if (this.xrSession || this.stereoMode === "off") return;
      if (!this.initGL()) return;
      const gl = this.gl;
      const w = this.canvas.width, h = this.canvas.height;
      const repeat = this.screenMode === 2;

      if (fd.canvasA) this._uploadCanvasTex(this.texA, fd.canvasA, repeat);
      if (fd.canvasB) this._uploadCanvasTex(this.texB, fd.canvasB, repeat);

      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.colorMask(true, true, true, true);
      gl.viewport(0, 0, w, h);
      gl.clearColor(0.015, 0.018, 0.032, 1.0);
      gl.clear(gl.COLOR_BUFFER_BIT);

      const view = mat4Look(this.yaw, this.pitch);
      if (this.stereoMode === "sbs") {
        const hw = Math.floor(w / 2);
        const proj = mat4Perspective(1.18, hw / Math.max(1, h), 0.1, 40.0);
        gl.viewport(0, 0, hw, h);
        this._drawDome(proj, view, -1.0, fd, false);
        gl.viewport(hw, 0, w - hw, h);
        this._drawDome(proj, view, 1.0, fd, false);
      } else if (this.stereoMode === "anaglyph") {
        const proj = mat4Perspective(1.15, w / Math.max(1, h), 0.1, 40.0);
        gl.viewport(0, 0, w, h);
        gl.colorMask(true, false, false, true);
        this._drawDome(proj, view, -1.25, fd, false);
        gl.colorMask(false, true, true, true);
        this._drawDome(proj, view, 1.25, fd, false);
        gl.colorMask(true, true, true, true);
      }
    }
  }

  window.SynesthesiaVREngine = SynesthesiaVREngine;
})();

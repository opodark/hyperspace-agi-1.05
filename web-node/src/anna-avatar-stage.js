// SPDX-License-Identifier: Apache-2.0
// web-node/src/anna-avatar-stage.js
// Controller WebGL e Lip-Sync/TTS per l'avatar mesh 2D di Anna (.mavatar).
//
// Integra il runtime MIT `mesh-avatar` (vendor/mesh-avatar) con:
// - Stati conversazionali (idle, listening, thinking, speaking, error) conformi a docs/web-node-voice.md
// - Tracking morbido dello sguardo verso il cursore e verso il pannello CoT durante <think>
// - Parsing tag emozionali [emo:...] + inferenza contestuale italiana -> espressioni & overlay (cyber_hud, blush)
// - Lip-sync reale via Web Audio AnalyserNode su Kokoro TTS locale (:8880, voce if_sara)
//   con fallback automatico a Web Speech API (it-IT) e inviluppo sillabico sullo streaming testo
// - Bridge BroadcastChannel ('hyperspace.anna.avatar') per sincronizzare anna-live.html (OBS / Desktop Guide)

const RUNTIME_CANDIDATES = [
  "/vendor/mesh-avatar/dist/mesh-avatar.js",
  "../vendor/mesh-avatar/dist/mesh-avatar.js",
  "https://cdn.jsdelivr.net/npm/mesh-avatar@0.9.0/+esm",
];

export const ANNA_EXPRESSIONS = [
  { id: "neutral", label: "Neutra", icon: "✨", emotion: null },
  { id: "smile", label: "Sorriso", icon: "😊", emotion: "happy" },
  { id: "shy", label: "Timida", icon: "😳", emotion: "relaxed" },
  { id: "surprise", label: "Sorpresa", icon: "😮", emotion: "surprised" },
  { id: "halfLidded", label: "Intima", icon: "💜", emotion: "relaxed" },
  { id: "wink", label: "Occhiolino", icon: "😉", emotion: "happy" },
  { id: "sad", label: "Riflessiva", icon: "🥺", emotion: "sad" },
];

export const CYBER_NEON_LIGHTING = {
  enabled: true,
  x: -0.34,
  y: 0.24,
  z: 0.52,
  color: 0x57e6d9,
  ambientColor: 0xa855f7,
  strength: 0.58,
  intensity: 0.78,
  ambient: 0.52,
  mode: "soft",
  shadow: false,
  reach: 1.25,
  softness: 0.5,
  specular: 0.16,
  rim: 0.48,
  detail: 0.35,
};

let cachedRuntimePromise = null;

export async function importMeshAvatarRuntime() {
  if (cachedRuntimePromise) return cachedRuntimePromise;
  cachedRuntimePromise = (async () => {
    let lastErr = null;
    for (const url of RUNTIME_CANDIDATES) {
      try {
        return await import(url);
      } catch (err) {
        lastErr = err;
      }
    }
    cachedRuntimePromise = null;
    throw lastErr || new Error("Runtime mesh-avatar non raggiungibile");
  })();
  return cachedRuntimePromise;
}

/**
 * Pulisce il testo Markdown/LaTeX/codice per una lettura vocale naturale in italiano.
 */
export function cleanTextForSpeech(rawText) {
  if (!rawText) return "";
  return String(rawText)
    .replace(/<think>[\s\S]*?<\/think>/gi, " ")
    .replace(/\[emo:[a-zA-Z_]+\]/gi, " ")
    .replace(/```[\s\S]*?```/g, " Ho preparato il blocco di codice qui sotto. ")
    .replace(/\$\$[\s\S]*?\$\$/g, " ")
    .replace(/\$[^$\n]+\$/g, " ")
    .replace(/`([^`]+)`/g, "$1")
    .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
    .replace(/[*_#~>•]+/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

/**
 * Estrae eventuale tag [emo:...] o deduce l'espressione di Anna dal contenuto della risposta.
 */
export function inferAnnaExpression(rawText) {
  const text = String(rawText || "");
  const tagMatch = text.match(/^\s*\[emo:(neutral|smile|shy|surprise|halfLidded|wink|sad|angry)\]\s*/i);
  const cleanText = tagMatch ? text.slice(tagMatch[0].length).trim() : text.trim();

  let expression = "neutral";
  if (tagMatch) {
    const rawId = tagMatch[1];
    expression = rawId.toLowerCase() === "halflidded" ? "halfLidded" : rawId.toLowerCase();
  } else {
    const lower = cleanText.toLowerCase();
    if (/(imbarazz|timid|arrossisc|compliment|grazie di cuore|mi fai sorridere|affetto|tenera)/i.test(lower)) {
      expression = "shy";
    } else if (/(scherz|occhiolino|psst|segreto|indovina|battuta)/i.test(lower)) {
      expression = "wink";
    } else if (/(incredibile|sorprendent|wow|attenzione!|allerta|errore critico)/i.test(lower)) {
      expression = "surprise";
    } else if (/(notte|sussurr|intimo|vicino|calma|respira|aurora ed io)/i.test(lower)) {
      expression = "halfLidded";
    } else if (/(mi dispiace|purtroppo|non so|limite|fallit)/i.test(lower)) {
      expression = "sad";
    } else if (/(ciao|benvenut|ottimo|perfetto|pronta|felice|piacere|eccellente)/i.test(lower)) {
      expression = "smile";
    }
  }

  const entry = ANNA_EXPRESSIONS.find((e) => e.id === expression) || ANNA_EXPRESSIONS[0];
  return {
    cleanText,
    expression: entry.id,
    emotion: entry.emotion,
    suggestBlush: entry.id === "shy" || entry.id === "halfLidded",
  };
}

/**
 * Stima l'apertura vocale (0..1) da un frammento di testo italiano per il lip-sync senza audio.
 */
export function syllableEnergyFromText(chunk) {
  const s = String(chunk || "").toLowerCase();
  if (!s.trim()) return 0.08;
  if (/[aàá]/.test(s)) return 0.82;
  if (/[oòóeèé]/.test(s)) return 0.66;
  if (/[iìíuùú]/.test(s)) return 0.44;
  if (/[.,;:!?…]/.test(s)) return 0.04;
  return 0.28;
}

/**
 * Calcola una posa conversazionale organica multi-armonica (zero effetto manichino rigido).
 * Combina oscillazioni lente non periodiche (contrapposto fianchi/peso, respiro avambracci,
 * micro-inclinazioni curiose della testa) con gestualità prosodica accoppiata alla voce.
 */
export function computeConversationalPose(timeSec, voiceLevel = 0, gazeX = 0, gazeY = 0, hasBlush = false) {
  const t = Number(timeSec) || 0;
  const v = Math.max(0, Math.min(1, Number(voiceLevel) || 0));

  // 1. Deriva posturale lenta a frequenze incommensurabili (contrapposto naturale)
  const weightShift = Math.sin(t * 0.78) * 0.46 + Math.sin(t * 0.33 + 1.2) * 0.22;
  const idleTiltZ = Math.sin(t * 0.51 + 0.4) * 2.6 + Math.sin(t * 1.17) * 0.9;
  const idleBodyX = Math.sin(t * 0.63 + 0.7) * 2.4 - weightShift * 2.2;
  const idleBodyZ = -weightShift * 2.1 + Math.sin(t * 0.44) * 1.0;

  // 2. Prosodia parlata: cenni d'assenso, sopracciglia espressive e accompagnamento morbido avambracci
  const talkNodY = v * (-3.6 + Math.sin(t * 5.8) * 2.8);
  const talkTurnX = v * Math.sin(t * 2.4 + 0.5) * 4.2;
  const talkTiltZ = v * Math.cos(t * 1.9) * 2.6;

  // Braccia rilassate vicine al corpo (leggero bias negativo armSwing = raccolte lungo i fianchi,
  // con micro-flessione viva dei gomiti durante respiro e parlato)
  const elbowBendL = Math.min(0.65, 0.14 + 0.05 * Math.sin(t * 0.73) + v * (0.20 + 0.10 * Math.sin(t * 3.2)));
  const elbowBendR = Math.min(0.65, 0.16 + 0.05 * Math.sin(t * 0.67 + 1.5) + v * (0.18 + 0.10 * Math.cos(t * 2.8)));
  const armSwingL = -0.14 + 0.04 * Math.sin(t * 0.69) + v * (0.07 * Math.sin(t * 2.5));
  const armSwingR = -0.14 + 0.04 * Math.cos(t * 0.61) + v * (0.07 * Math.cos(t * 2.3));

  const microGazeX = Math.sin(t * 0.89) * 0.08;
  const microGazeY = Math.cos(t * 0.71) * 0.05;

  const params = {
    angleX: Math.max(-28, Math.min(28, gazeX * 14 + talkTurnX + Math.sin(t * 0.41) * 1.8)),
    angleY: Math.max(-24, Math.min(24, gazeY * 10 + talkNodY + Math.cos(t * 0.57) * 1.2)),
    angleZ: Math.max(-22, Math.min(22, idleTiltZ + talkTiltZ)),
    bodyAngleX: Math.max(-9, Math.min(9, gazeX * 3.2 + idleBodyX + v * Math.sin(t * 1.8) * 1.4)),
    bodyAngleZ: Math.max(-9, Math.min(9, idleBodyZ)),
    gazeX: Math.max(-1, Math.min(1, gazeX * 0.85 + microGazeX)),
    gazeY: Math.max(-1, Math.min(1, gazeY * 0.75 + microGazeY)),
    weightShift: Math.max(-1, Math.min(1, weightShift)),
    armSwingL: Math.max(-1, Math.min(1, armSwingL)),
    armSwingR: Math.max(-1, Math.min(1, armSwingR)),
    elbowBendL,
    elbowBendR,
    browY: Math.min(1, v * 0.36 + Math.max(0, Math.sin(t * 0.9)) * 0.06),
  };

  if (v > 0.12) {
    params.eyeSmile = Math.min(0.45, v * 0.24);
  }
  if (hasBlush) {
    params.blush = 0.85;
  }
  return params;
}

export const CAMERA_PRESETS = {
  full: { scale: 1.0, translateY: "0%" },
  bust: { scale: 1.85, translateY: "23%" },
  closeup: { scale: 2.55, translateY: "34%" },
};

export async function createAnnaAvatarController(options = {}) {
  const {
    canvas,
    fallbackElement = null,
    mavatarUrl = "./assets/anna/anna.mavatar",
    kokoroUrl = "http://127.0.0.1:8880/v1/audio/speech",
    kokoroVoice = "anna",
    enablePointerFollow = true,
    enableBroadcast = true,
    initialLighting = false,
    onStateChange = null,
    onReady = null,
  } = options;

  if (!canvas) {
    throw new Error("Canvas mancante per AnnaAvatarController");
  }

  const prefersReducedMotion = Boolean(
    globalThis.matchMedia && globalThis.matchMedia("(prefers-reduced-motion: reduce)").matches
  );

  const channel =
    enableBroadcast && typeof BroadcastChannel !== "undefined"
      ? new BroadcastChannel("hyperspace.anna.avatar")
      : null;

  const runtime = await importMeshAvatarRuntime();
  let currentMavatarUrl = mavatarUrl;
  let avatar = await runtime.loadMeshAvatar(canvas, currentMavatarUrl, {
    fit: "contain",
    padTop: 0.02,
    padSide: 0.04,
  });

  canvas.style.display = "block";
  if (fallbackElement) {
    fallbackElement.style.display = "none";
  }

  let currentState = "idle";
  let currentExpression = "neutral";
  const activeOverlays = new Set();
  let lightingOn = Boolean(initialLighting);
  let destroyed = false;

  // Pointer & gaze smoothing
  let targetGazeX = 0;
  let targetGazeY = 0;
  let curGazeX = 0;
  let curGazeY = 0;
  let pointerRaf = null;

  // Audio & Lip-sync state
  let audioCtx = null;
  let activeSource = null;
  let analyser = null;
  let audioRaf = null;
  let synthTimer = null;
  let streamDecayTimer = null;

  avatar.setAutoIdle(!prefersReducedMotion);
  if (lightingOn) {
    avatar.setLighting(CYBER_NEON_LIGHTING);
  }

  function broadcast(payload) {
    if (!channel) return;
    try {
      channel.postMessage({ ts: Date.now(), ...payload });
    } catch (_) {}
  }

  function syncOverlays() {
    const list = Array.from(activeOverlays);
    avatar.setOverlays(list);
    broadcast({ type: "overlays", overlays: list });
  }

  function setOverlay(name, enabled) {
    if (enabled) activeOverlays.add(name);
    else activeOverlays.delete(name);
    syncOverlays();
    return activeOverlays.has(name);
  }

  function toggleOverlay(name) {
    return setOverlay(name, !activeOverlays.has(name));
  }

  function setNeonLighting(enabled) {
    lightingOn = Boolean(enabled);
    avatar.setLighting(lightingOn ? CYBER_NEON_LIGHTING : { enabled: false });
    broadcast({ type: "lighting", enabled: lightingOn, settings: lightingOn ? CYBER_NEON_LIGHTING : { enabled: false } });
    return lightingOn;
  }

  function setExpression(name, emotionOverride = undefined) {
    const entry = ANNA_EXPRESSIONS.find((e) => e.id === name) || ANNA_EXPRESSIONS[0];
    currentExpression = entry.id;
    const emo = emotionOverride !== undefined ? emotionOverride : entry.emotion;
    avatar.setExpression(entry.id);
    avatar.setEmotion(emo, { playMotion: !prefersReducedMotion });

    if (entry.id === "shy") {
      activeOverlays.add("blush");
      syncOverlays();
    } else if (entry.id === "neutral") {
      activeOverlays.delete("blush");
      syncOverlays();
    }

    broadcast({ type: "expression", expression: entry.id, emotion: emo });
    return entry;
  }

  function setState(nextState) {
    currentState = nextState;
    if (nextState === "thinking") {
      targetGazeX = -0.32;
      targetGazeY = 0.28;
      activeOverlays.add("cyber_hud");
      syncOverlays();
      avatar.setExpression("halfLidded");
    } else if (nextState === "listening") {
      targetGazeX = 0;
      targetGazeY = 0.08;
      avatar.setExpression("surprise", { parameters: false });
    } else if (nextState === "error") {
      avatar.setExpression("sad");
      avatar.setEmotion("sad", { playMotion: false });
    } else if (nextState === "idle") {
      targetGazeX = 0;
      targetGazeY = 0;
    }

    if (typeof onStateChange === "function") {
      onStateChange(nextState);
    }
    broadcast({ type: "state", state: nextState });
  }

  // Loop morbido per sguardo, contrapposto organico e gestualità parlata (senza sovrascrivere blink/respiro)
  let smoothVoice = 0;
  const startClock = performance.now();

  function tickPointer() {
    if (destroyed) return;
    curGazeX += (targetGazeX - curGazeX) * 0.09;
    curGazeY += (targetGazeY - curGazeY) * 0.09;

    const rawVoice = avatar.getLipSyncState ? avatar.getLipSyncState().open : 0;
    smoothVoice += (rawVoice - smoothVoice) * 0.22;
    const elapsedSec = (performance.now() - startClock) / 1000;

    const params = computeConversationalPose(
      elapsedSec,
      smoothVoice,
      curGazeX,
      curGazeY,
      activeOverlays.has("blush")
    );
    avatar.setParameters(params, prefersReducedMotion ? 0.2 : 0.78);
    pointerRaf = requestAnimationFrame(tickPointer);
  }

  function onPointerMove(ev) {
    if (prefersReducedMotion || currentState === "thinking") return;
    const rect = canvas.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    const cx = rect.left + rect.width * 0.5;
    const cy = rect.top + rect.height * 0.36;
    const nx = Math.max(-1, Math.min(1, (ev.clientX - cx) / (window.innerWidth * 0.42)));
    const ny = Math.max(-1, Math.min(1, (cy - ev.clientY) / (window.innerHeight * 0.42)));
    targetGazeX = nx;
    targetGazeY = ny;
  }

  if (enablePointerFollow && typeof window !== "undefined") {
    window.addEventListener("pointermove", onPointerMove, { passive: true });
    pointerRaf = requestAnimationFrame(tickPointer);
  }

  function stopSpeech() {
    if (audioRaf) {
      cancelAnimationFrame(audioRaf);
      audioRaf = null;
    }
    if (synthTimer) {
      clearInterval(synthTimer);
      synthTimer = null;
    }
    if (streamDecayTimer) {
      clearTimeout(streamDecayTimer);
      streamDecayTimer = null;
    }
    if (activeSource) {
      try {
        activeSource.stop();
        activeSource.disconnect();
      } catch (_) {}
      activeSource = null;
    }
    if (typeof window !== "undefined" && window.speechSynthesis) {
      try {
        window.speechSynthesis.cancel();
      } catch (_) {}
    }
    avatar.setVoiceLevel(0);
    avatar.setSpeaking(false);
    broadcast({ type: "voice", speaking: false, level: 0 });
    if (currentState === "speaking") {
      setState("idle");
    }
  }

  /**
   * Impulso lip-sync durante lo streaming SSE o typewriter (anche a voce spenta).
   */
  function pulseStreamChunk(chunkText) {
    if (activeSource || synthTimer) return; // L'audio reale ha priorità
    const level = syllableEnergyFromText(chunkText);
    avatar.setSpeaking(true);
    avatar.setVoiceLevel(level);
    broadcast({ type: "voice", speaking: true, level });

    if (streamDecayTimer) clearTimeout(streamDecayTimer);
    streamDecayTimer = setTimeout(() => {
      avatar.setVoiceLevel(0);
      avatar.setSpeaking(false);
      broadcast({ type: "voice", speaking: false, level: 0 });
    }, 190);
  }

  /**
   * Avvia un inviluppo sillabico sincronizzato al testo (usato con speechSynthesis o modalità silenziosa).
   */
  function runCadenceLipSync(cleanSpeech, durationMs) {
    let idx = 0;
    const stepMs = 65;
    const charsPerStep = Math.max(1, Math.round(cleanSpeech.length / Math.max(1, durationMs / stepMs)));
    avatar.setSpeaking(true);
    setState("speaking");

    synthTimer = setInterval(() => {
      if (idx >= cleanSpeech.length) {
        stopSpeech();
        return;
      }
      const slice = cleanSpeech.slice(idx, idx + charsPerStep);
      idx += charsPerStep;
      const jitter = 0.85 + Math.random() * 0.25;
      const level = Math.min(1, syllableEnergyFromText(slice) * jitter);
      avatar.setVoiceLevel(level);
      broadcast({ type: "voice", speaking: true, level });
    }, stepMs);
  }

  /**
   * Pronuncia il testo con Kokoro TTS locale (:8880, Web Audio AnalyserNode) o fallback Web Speech it-IT.
   */
  async function speakText(rawText, speakOpts = {}) {
    stopSpeech();
    const speechText = cleanTextForSpeech(rawText).slice(0, 900);
    if (!speechText) return { engine: "none" };

    // 1. Tenta Kokoro TTS locale con analisi RMS real-time su Web Audio API
    try {
      const ctrl = new AbortController();
      const timer = setTimeout(() => ctrl.abort(), 4500);
      const res = await fetch(speakOpts.kokoroUrl || kokoroUrl, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        signal: ctrl.signal,
        body: JSON.stringify({
          model: "kokoro",
          input: speechText,
          voice: speakOpts.voice || kokoroVoice,
          response_format: "wav",
          speed: 1.0,
        }),
      });
      clearTimeout(timer);

      if (res.ok) {
        const arrayBuf = await res.arrayBuffer();
        const Ctx = window.AudioContext || window.webkitAudioContext;
        if (!audioCtx) audioCtx = new Ctx();
        if (audioCtx.state === "suspended") await audioCtx.resume();

        const audioBuffer = await audioCtx.decodeAudioData(arrayBuf);
        const source = audioCtx.createBufferSource();
        source.buffer = audioBuffer;

        analyser = audioCtx.createAnalyser();
        analyser.fftSize = 512;
        analyser.smoothingTimeConstant = 0.55;

        source.connect(analyser);
        analyser.connect(audioCtx.destination);
        activeSource = source;

        const samples = new Uint8Array(analyser.fftSize);
        avatar.setSpeaking(true);
        setState("speaking");

        const updateMeter = () => {
          if (!activeSource || destroyed) return;
          analyser.getByteTimeDomainData(samples);
          let sumSq = 0;
          for (let i = 0; i < samples.length; i++) {
            const norm = (samples[i] - 128) / 128;
            sumSq += norm * norm;
          }
          const rms = Math.sqrt(sumSq / samples.length);
          const level = Math.min(1, Math.max(0, (rms - 0.012) * 4.2));
          avatar.setVoiceLevel(level);
          broadcast({ type: "voice", speaking: true, level });
          audioRaf = requestAnimationFrame(updateMeter);
        };

        source.onended = () => {
          if (activeSource === source) {
            activeSource = null;
            stopSpeech();
          }
        };

        source.start(0);
        audioRaf = requestAnimationFrame(updateMeter);
        return { engine: "kokoro-local" };
      }
    } catch (_) {
      // Kokoro locale non attivo: passa al fallback Web Speech italiano
    }

    // 2. Fallback Web Speech API nativa (it-IT) + cadenza sillabica sincronizzata
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      try {
        const utter = new SpeechSynthesisUtterance(speechText);
        utter.lang = "it-IT";
        utter.rate = 1.02;
        utter.pitch = 1.06;
        const voices = window.speechSynthesis.getVoices?.() || [];
        const itVoice =
          voices.find((v) => /it[-_]IT/i.test(v.lang) && /alice|federica|elsa|sara|female/i.test(v.name)) ||
          voices.find((v) => /^it/i.test(v.lang));
        if (itVoice) utter.voice = itVoice;

        const estMs = Math.max(1200, speechText.length * 58);
        utter.onend = () => stopSpeech();
        utter.onerror = () => stopSpeech();

        runCadenceLipSync(speechText, estMs);
        window.speechSynthesis.speak(utter);
        return { engine: "web-speech-it" };
      } catch (_) {}
    }

    // 3. Fallback solo animazione labiale
    runCadenceLipSync(speechText, Math.max(1200, speechText.length * 55));
    return { engine: "cadence-only" };
  }

  function applyReplyReaction(rawText, opts = {}) {
    const parsed = inferAnnaExpression(rawText);
    setExpression(parsed.expression, parsed.emotion);
    if (opts.keepHud !== true) {
      activeOverlays.delete("cyber_hud");
      syncOverlays();
    }
    return parsed;
  }

  let currentCamera = "full";

  function setCameraFraming(preset = "full") {
    const cfg = CAMERA_PRESETS[preset] || CAMERA_PRESETS.full;
    currentCamera = CAMERA_PRESETS[preset] ? preset : "full";
    canvas.style.transformOrigin = "50% 18%";
    canvas.style.transition = "transform 0.45s cubic-bezier(0.22, 1, 0.36, 1)";
    canvas.style.transform = `translateY(${cfg.translateY}) scale(${cfg.scale})`;
    broadcast({ type: "camera", preset: currentCamera });
    return currentCamera;
  }

  async function switchAvatarArchive(nextUrl, defaultCamera = "full") {
    if (!nextUrl || destroyed) return;
    stopSpeech();
    const prevLighting = lightingOn;
    const prevExpr = currentExpression;
    const prevOverlays = Array.from(activeOverlays);
    avatar.destroy();
    currentMavatarUrl = nextUrl;
    avatar = await runtime.loadMeshAvatar(canvas, currentMavatarUrl, {
      fit: "contain",
      padTop: 0.02,
      padSide: 0.04,
    });
    avatar.setAutoIdle(!prefersReducedMotion);
    if (prevLighting) avatar.setLighting(CYBER_NEON_LIGHTING);
    avatar.setExpression(prevExpr);
    if (prevOverlays.length) avatar.setOverlays(prevOverlays);
    setCameraFraming(defaultCamera);
    broadcast({ type: "avatar", mavatarUrl: currentMavatarUrl, camera: defaultCamera });
  }

  function destroy() {
    destroyed = true;
    stopSpeech();
    if (pointerRaf) cancelAnimationFrame(pointerRaf);
    if (typeof window !== "undefined") {
      window.removeEventListener("pointermove", onPointerMove);
    }
    if (channel) {
      try {
        channel.close();
      } catch (_) {}
    }
    avatar.destroy();
  }

  const api = {
    get avatar() {
      return avatar;
    },
    expressions: ANNA_EXPRESSIONS,
    getMavatarUrl: () => currentMavatarUrl,
    getCameraFraming: () => currentCamera,
    getState: () => currentState,
    getExpression: () => currentExpression,
    hasOverlay: (n) => activeOverlays.has(n),
    isLightingOn: () => lightingOn,
    setState,
    setExpression,
    setOverlay,
    toggleOverlay,
    setNeonLighting,
    setCameraFraming,
    switchAvatarArchive,
    pulseStreamChunk,
    speakText,
    stopSpeech,
    applyReplyReaction,
    destroy,
  };

  if (typeof onReady === "function") {
    onReady(api);
  }
  return api;
}

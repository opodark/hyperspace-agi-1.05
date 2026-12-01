// SPDX-License-Identifier: Apache-2.0
// web-node/src/anna-voice-ptt.js
// Modulo Push-to-Talk locale per Anna (conforme a docs/web-node-voice.md).
//
// Regole di privacy:
// - Nessun audio grezzo viene mai inviato alla mesh pubblica né salvato su disco.
// - Usa SpeechRecognition locale del browser (it-IT) con trascrizione parziale in tempo reale,
//   oppure fallback MediaRecorder -> loopback locale http://127.0.0.1:8880/v1/audio/transcriptions (Whisper).
// - Rilascia sempre il microfono appena concluso l'ascolto o dopo il timeout di sicurezza.

export const PTT_STATES = ["fermo", "ascolto", "trascrivo", "errore"];

export function createAnnaPushToTalk(options = {}) {
  const {
    lang = "it-IT",
    localWhisperUrl = "http://127.0.0.1:8880/v1/audio/transcriptions",
    maxListenMs = 22000,
    onState = null,
    onTranscript = null,
    onError = null,
  } = options;

  let state = "fermo";
  let recognition = null;
  let mediaStream = null;
  let recorder = null;
  let chunks = [];
  let safetyTimer = null;

  function emitState(next) {
    state = next;
    if (typeof onState === "function") {
      onState(next);
    }
  }

  function clearSafetyTimer() {
    if (safetyTimer) {
      clearTimeout(safetyTimer);
      safetyTimer = null;
    }
  }

  function releaseMedia() {
    clearSafetyTimer();
    if (recorder && recorder.state !== "inactive") {
      try {
        recorder.stop();
      } catch (_) {}
    }
    recorder = null;
    if (mediaStream) {
      mediaStream.getTracks().forEach((t) => t.stop());
      mediaStream = null;
    }
  }

  function stop() {
    clearSafetyTimer();
    if (recognition) {
      try {
        recognition.stop();
      } catch (_) {}
      recognition = null;
    }
    if (recorder && recorder.state === "recording") {
      try {
        recorder.stop();
      } catch (_) {
        releaseMedia();
        emitState("fermo");
      }
      return;
    }
    releaseMedia();
    if (state !== "fermo") {
      emitState("fermo");
    }
  }

  async function start() {
    if (state === "ascolto" || state === "trascrivo") {
      stop();
      return;
    }

    const SpeechRec =
      typeof window !== "undefined" &&
      (window.SpeechRecognition || window.webkitSpeechRecognition);

    // 1. Percorso primario: SpeechRecognition nativo del browser (zero rete verso la mesh)
    if (SpeechRec) {
      try {
        const rec = new SpeechRec();
        rec.lang = lang;
        rec.continuous = false;
        rec.interimResults = true;
        rec.maxAlternatives = 1;
        recognition = rec;

        let finalTranscript = "";
        emitState("ascolto");

        safetyTimer = setTimeout(() => {
          stop();
        }, maxListenMs);

        rec.onresult = (ev) => {
          let interim = "";
          for (let i = ev.resultIndex; i < ev.results.length; i++) {
            const txt = ev.results[i][0]?.transcript || "";
            if (ev.results[i].isFinal) {
              finalTranscript += txt + " ";
            } else {
              interim += txt;
            }
          }
          const combined = (finalTranscript + interim).trim();
          if (combined && typeof onTranscript === "function") {
            onTranscript(combined, Boolean(finalTranscript.trim() && !interim));
          }
        };

        rec.onerror = (ev) => {
          clearSafetyTimer();
          recognition = null;
          if (ev.error === "aborted" || ev.error === "no-speech") {
            emitState("fermo");
            return;
          }
          emitState("errore");
          if (typeof onError === "function") {
            onError(`Riconoscimento vocale non riuscito (${ev.error})`);
          }
          setTimeout(() => {
            if (state === "errore") emitState("fermo");
          }, 1800);
        };

        rec.onend = () => {
          clearSafetyTimer();
          recognition = null;
          if (state === "ascolto" || state === "trascrivo") {
            emitState("fermo");
          }
        };

        rec.start();
        return;
      } catch (_) {
        recognition = null;
      }
    }

    // 2. Fallback MediaRecorder -> Whisper locale in loopback (:8880)
    if (typeof navigator === "undefined" || !navigator.mediaDevices?.getUserMedia) {
      emitState("errore");
      if (typeof onError === "function") {
        onError("Microfono non supportato in questo browser.");
      }
      return;
    }

    try {
      mediaStream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true },
      });
      chunks = [];
      recorder = new MediaRecorder(mediaStream);
      emitState("ascolto");

      safetyTimer = setTimeout(() => {
        stop();
      }, maxListenMs);

      recorder.ondataavailable = (e) => {
        if (e.data && e.data.size > 0) chunks.push(e.data);
      };

      recorder.onstop = async () => {
        const blob = new Blob(chunks, { type: recorder?.mimeType || "audio/webm" });
        chunks = [];
        releaseMedia();

        if (blob.size < 200) {
          emitState("fermo");
          return;
        }

        emitState("trascrivo");
        try {
          const form = new FormData();
          form.append("file", blob, "ptt.webm");
          form.append("language", "it");
          const ctrl = new AbortController();
          const tId = setTimeout(() => ctrl.abort(), 12000);
          const res = await fetch(localWhisperUrl, {
            method: "POST",
            body: form,
            signal: ctrl.signal,
          });
          clearTimeout(tId);
          if (!res.ok) throw new Error(`HTTP ${res.status}`);
          const data = await res.json();
          const txt = String(data.text || "").trim();
          if (txt && typeof onTranscript === "function") {
            onTranscript(txt, true);
          }
          emitState("fermo");
        } catch (err) {
          emitState("errore");
          if (typeof onError === "function") {
            onError("Whisper locale (:8880) non raggiungibile per la trascrizione.");
          }
          setTimeout(() => {
            if (state === "errore") emitState("fermo");
          }, 2000);
        }
      };

      recorder.start();
    } catch (err) {
      releaseMedia();
      emitState("errore");
      if (typeof onError === "function") {
        onError("Permesso microfono negato.");
      }
    }
  }

  return {
    getState: () => state,
    start,
    stop,
    toggle: () => (state === "ascolto" ? stop() : start()),
  };
}

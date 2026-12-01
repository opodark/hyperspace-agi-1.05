#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Anna Desktop Companion & Screen Context Guide per macOS (docs/anna-desktop-guide.md).

Funzionalità:
1. Avvia l'avatar trasparente nativo macOS Metal (`mesh-avatar-desktop`) con
   `anna.mavatar`, `anna-fullbody.mavatar` o `aurora.mavatar` (trascinabile,
   scalabile e click-through col tasto `C`).
2. Legge su richiesta esplicita il `ScreenContext` accessibile della finestra
   attiva su macOS (applicazione, titolo finestra, controlli principali visibili)
   applicando la denylist privacy obbligatoria (password manager, portachiavi,
   finestre private/incognito) e senza salvare mai contenuti dello schermo nei log.
3. Risponde localmente (Ollama su loopback o sintesi strutturata locale) e può
   pronunciare la spiegazione con la voce italiana di Anna (Kokoro TTS / Alice).

Uso:
  .venv/bin/python scripts/anna_desktop_companion.py --launch --avatar fullbody
  .venv/bin/python scripts/anna_desktop_companion.py --context
  .venv/bin/python scripts/anna_desktop_companion.py --ask "Cosa sto guardando?" --speak
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass, field
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from typing import List, Optional
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
ASSETS_DIR = ROOT / "web-node" / "assets" / "anna"
DEFAULT_METAL_BIN = (
    Path.home()
    / ".local"
    / "share"
    / "hyperspace-tools"
    / "mesh-avatar-studio"
    / "native"
    / "target"
    / "release"
    / "mesh-avatar-desktop"
)

AVATAR_FILES = {
    "bust": ASSETS_DIR / "anna.mavatar",
    "fullbody": ASSETS_DIR / "anna-fullbody.mavatar",
    "aurora": ASSETS_DIR / "aurora.mavatar",
}

# Denylist privacy predefinita (docs/anna-desktop-guide.md)
DENYLIST_APPS = frozenset(
    {
        "1password",
        "bitwarden",
        "keychain access",
        "accesso portachiavi",
        "passwords",
        "password",
        "keepassxc",
        "lastpass",
        "dashlane",
        "proton pass",
    }
)

DENYLIST_TITLE_TOKENS = (
    "incognito",
    "navigazione in incognito",
    "private browsing",
    "finestra privata",
    "inprivate",
    "password",
    "secret",
    "token",
    ".env",
)


@dataclass(frozen=True)
class ScreenContext:
    platform: str
    app_name: str
    window_title: str
    controls: List[str] = field(default_factory=list)
    blocked_by_privacy: bool = False
    reason: str = ""


def is_context_sensitive(app_name: str, window_title: str) -> Optional[str]:
    """Verifica se l'app o il titolo rientrano nella denylist privacy."""
    app_norm = (app_name or "").strip().lower()
    title_norm = (window_title or "").strip().lower()
    if app_norm in DENYLIST_APPS:
        return f"Applicazione protetta esclusa per privacy ({app_name})"
    for tok in DENYLIST_TITLE_TOKENS:
        if tok in title_norm:
            return "Finestra privata o sensibile esclusa per privacy"
    return None


def read_macos_screen_context() -> ScreenContext:
    """Legge app, titolo e controlli principali della finestra attiva via System Events."""
    if sys.platform != "darwin":
        return ScreenContext(
            platform=sys.platform,
            app_name="",
            window_title="",
            blocked_by_privacy=True,
            reason="Adattatore AX nativo disponibile solo su macOS",
        )

    jxa_script = """
    const se = Application('System Events');
    const procs = se.applicationProcesses.whose({ frontmost: true });
    if (procs.length === 0) {
      JSON.stringify({ app: '', title: '', controls: [] });
    } else {
      const p = procs[0];
      const appName = p.name() || '';
      let winTitle = '';
      const ctrls = [];
      try {
        if (p.windows.length > 0) {
          const w = p.windows[0];
          winTitle = w.name() || '';
          const elems = w.uiElements();
          for (let i = 0; i < Math.min(elems.length, 18); i++) {
            const role = elems[i].role ? elems[i].role() : '';
            const desc = elems[i].title ? (elems[i].title() || elems[i].description()) : '';
            if (role && role !== 'AXScrollBar') {
              ctrls.push(desc ? `${role}: ${String(desc).slice(0, 40)}` : role);
            }
          }
        }
      } catch (e) {}
      JSON.stringify({ app: appName, title: winTitle, controls: ctrls.slice(0, 10) });
    }
    """
    try:
        res = subprocess.run(
            ["osascript", "-l", "JavaScript", "-e", jxa_script],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        raw = (res.stdout or "").strip()
        data = json.loads(raw) if raw.startswith("{") else {}
    except Exception:
        data = {}

    app_name = str(data.get("app", "")).strip()
    win_title = str(data.get("title", "")).strip()
    controls = [str(c) for c in (data.get("controls") or [])[:10]]

    block_reason = is_context_sensitive(app_name, win_title)
    if block_reason:
        return ScreenContext(
            platform="macos",
            app_name=app_name,
            window_title="[ESCLUSO]",
            controls=[],
            blocked_by_privacy=True,
            reason=block_reason,
        )

    return ScreenContext(
        platform="macos",
        app_name=app_name or "Desktop macOS",
        window_title=win_title,
        controls=controls,
    )


def explain_context_locally(
    ctx: ScreenContext,
    question: str = "Cosa sto guardando e qual è il prossimo passo utile?",
    ollama_url: str = "http://127.0.0.1:11434",
) -> str:
    """Genera una guida contestuale breve senza inviare nulla fuori dalla macchina."""
    if ctx.blocked_by_privacy:
        return f"Ho messo in pausa la lettura per proteggere la tua privacy: {ctx.reason}."

    prompt = (
        "Sei Anna, guida desktop locale di HyperSpace. Rispondi in italiano in massimo 3 frasi chiare e pratiche, "
        "senza inventare azioni automatiche.\n"
        f"Applicazione attiva: {ctx.app_name}\n"
        f"Titolo finestra: {ctx.window_title or '(nessun titolo esposto)'}\n"
        f"Controlli accessibili rilevati: {', '.join(ctx.controls) if ctx.controls else '(solo struttura base)'}\n"
        f"Domanda utente: {question}"
    )

    try:
        tags_req = urllib.request.urlopen(f"{ollama_url}/api/tags", timeout=1.8)
        tags_data = json.loads(tags_req.read().decode("utf-8"))
        models = [m.get("name", "") for m in tags_data.get("models", []) if m.get("name")]
        preferred = next(
            (m for m in models if any(k in m.lower() for k in ("qwen", "llama", "gemma", "granite"))),
            models[0] if models else "",
        )
        if preferred:
            req = urllib.request.Request(
                f"{ollama_url}/api/generate",
                data=json.dumps({"model": preferred, "prompt": prompt, "stream": False}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=12) as resp:
                out = json.loads(resp.read().decode("utf-8"))
                reply = str(out.get("response", "")).strip()
                # Rimuovi eventuale blocco <think>
                if "</think>" in reply:
                    reply = reply.split("</think>", 1)[1].strip()
                if reply:
                    return reply
    except Exception:
        pass

    ctrl_hint = (
        f" Vedo {len(ctx.controls)} elementi principali ({', '.join(ctx.controls[:3])})."
        if ctx.controls
        else ""
    )
    title_part = f" nella finestra «{ctx.window_title}»" if ctx.window_title else ""
    return (
        f"Sei su {ctx.app_name}{title_part}.{ctrl_hint} "
        "Dimmi pure quale operazione vuoi compiere qui e ti indico il passo successivo."
    )


def speak_local_italian(text: str, voice: str = "anna", kokoro_port: int = 8880) -> None:
    """Pronuncia localmente la risposta tramite Kokoro TTS (:8880) o fallback macOS Alice."""
    clean = " ".join(text.split())[:500]
    if not clean:
        return
    try:
        req = urllib.request.Request(
            f"http://127.0.0.1:{kokoro_port}/v1/audio/speech",
            data=json.dumps(
                {"model": "kokoro", "input": clean, "voice": voice, "response_format": "wav"}
            ).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=4.0) as resp:
            wav_bytes = resp.read()
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
            tf.write(wav_bytes)
            wav_path = tf.name
        try:
            subprocess.run(["afplay", wav_path], check=False, timeout=30)
        finally:
            if os.path.exists(wav_path):
                os.remove(wav_path)
        return
    except Exception:
        pass

    if sys.platform == "darwin":
        subprocess.run(["say", "-v", "Alice", clean], check=False, timeout=25)


def launch_metal_desktop_avatar(avatar_key: str = "fullbody", metal_bin: Path = DEFAULT_METAL_BIN) -> int:
    """Avvia in background la finestra trasparente Metal macOS (`mesh-avatar-desktop`)."""
    mavatar = AVATAR_FILES.get(avatar_key, AVATAR_FILES["fullbody"])
    if not mavatar.exists():
        print(f"Errore: file avatar non trovato: {mavatar}", file=sys.stderr)
        return 1
    if not metal_bin.exists():
        print(
            f"Errore: binario Metal non trovato in {metal_bin}. "
            "Compilalo con `cargo build --release -p mesh-avatar-desktop` in mesh-avatar-studio/native.",
            file=sys.stderr,
        )
        return 1

    proc = subprocess.Popen(
        [str(metal_bin), str(mavatar)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    print(
        json.dumps(
            {
                "status": "launched",
                "pid": proc.pid,
                "avatar": avatar_key,
                "mavatar": str(mavatar),
                "controls": "Drag: sposta | Scroll: scala | E: espressioni | C: click-through | Esc: chiudi",
            },
            ensure_ascii=False,
        )
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Anna Desktop Companion & Screen Context Guide (local-first)")
    parser.add_argument("--avatar", choices=("bust", "fullbody", "aurora"), default="fullbody")
    parser.add_argument("--launch", action="store_true", help="Avvia l'overlay trasparente Metal su macOS")
    parser.add_argument("--context", action="store_true", help="Stampa il ScreenContext accessibile corrente (JSON)")
    parser.add_argument("--ask", type=str, default="", help="Chiedi ad Anna cosa stai guardando o il prossimo passo")
    parser.add_argument("--speak", action="store_true", help="Pronuncia ad alta voce la risposta in italiano")
    args = parser.parse_args()

    if args.launch:
        rc = launch_metal_desktop_avatar(args.avatar)
        if rc != 0 and not (args.context or args.ask):
            return rc

    if args.context or args.ask:
        print("[Anna Desktop Guide · Lettura locale finestra attiva in corso…]")
        ctx = read_macos_screen_context()
        if args.context and not args.ask:
            print(json.dumps(asdict(ctx), indent=2, ensure_ascii=False))
            return 0
        answer = explain_context_locally(ctx, question=args.ask)
        print(f"\nAnna ({ctx.app_name}): {answer}")
        if args.speak:
            voice = "aurora" if args.avatar == "aurora" else "anna"
            speak_local_italian(answer, voice=voice)
        return 0

    if not args.launch:
        parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())

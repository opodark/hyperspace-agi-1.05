# SPDX-License-Identifier: Apache-2.0
"""Real-time EEG Digital Signal Processing (DSP) and Neuro-Biomarker Engine.

Computes Biquad Notch/Bandpass filtering, Hann-windowed FFT PSD, Mu/Alpha/SMR/Beta/Gamma
band powers, Individual Alpha Frequency (IAF), Frontal Alpha Asymmetry, and normalized
neuro-motor indices (mu_alpha_entrainment, motor_urge_index, focus_index, calm_index).
"""
from __future__ import annotations

import json
import math
import os
import statistics
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Mapping, Sequence

try:
    import numpy as np
except ImportError:  # pragma: no cover - fallback when numpy is absent
    np = None  # type: ignore[assignment]

EEG_BANDS: dict[str, tuple[float, float]] = {
    "delta": (1.0, 4.0),
    "theta": (4.0, 8.0),
    "alpha_mu": (8.0, 12.0),
    "smr": (12.0, 15.0),
    "beta": (13.0, 30.0),
    "high_beta": (20.0, 30.0),
    "gamma": (30.0, 45.0),
}

PRIMARY_TOTAL_BANDS = ("delta", "theta", "alpha_mu", "beta", "gamma")


@dataclass
class BiquadFilter:
    """Direct Form II Transposed IIR Biquad filter (zero external dependencies)."""

    b0: float
    b1: float
    b2: float
    a1: float
    a2: float

    @classmethod
    def notch(cls, fs: float = 256.0, freq: float = 50.0, q: float = 30.0) -> "BiquadFilter":
        w0 = 2.0 * math.pi * (freq / fs)
        alpha = math.sin(w0) / (2.0 * q)
        cos_w0 = math.cos(w0)
        a0 = 1.0 + alpha
        return cls(
            b0=1.0 / a0,
            b1=(-2.0 * cos_w0) / a0,
            b2=1.0 / a0,
            a1=(-2.0 * cos_w0) / a0,
            a2=(1.0 - alpha) / a0,
        )

    @classmethod
    def lowpass(cls, fs: float = 256.0, freq: float = 50.0, q: float = 0.7071) -> "BiquadFilter":
        w0 = 2.0 * math.pi * (freq / fs)
        alpha = math.sin(w0) / (2.0 * q)
        cos_w0 = math.cos(w0)
        a0 = 1.0 + alpha
        b1 = 1.0 - cos_w0
        b0 = b1 / 2.0
        return cls(
            b0=b0 / a0,
            b1=b1 / a0,
            b2=b0 / a0,
            a1=(-2.0 * cos_w0) / a0,
            a2=(1.0 - alpha) / a0,
        )

    @classmethod
    def highpass(cls, fs: float = 256.0, freq: float = 1.0, q: float = 0.7071) -> "BiquadFilter":
        w0 = 2.0 * math.pi * (freq / fs)
        alpha = math.sin(w0) / (2.0 * q)
        cos_w0 = math.cos(w0)
        a0 = 1.0 + alpha
        b1 = -(1.0 + cos_w0)
        b0 = (1.0 + cos_w0) / 2.0
        return cls(
            b0=b0 / a0,
            b1=b1 / a0,
            b2=b0 / a0,
            a1=(-2.0 * cos_w0) / a0,
            a2=(1.0 - alpha) / a0,
        )

    def process(self, samples: Sequence[float]) -> list[float]:
        z1 = 0.0
        z2 = 0.0
        out: list[float] = []
        b0, b1, b2, a1, a2 = self.b0, self.b1, self.b2, self.a1, self.a2
        for x in samples:
            xf = float(x)
            y = b0 * xf + z1
            z1 = b1 * xf - a1 * y + z2
            z2 = b2 * xf - a2 * y
            out.append(y)
        return out


def _compute_psd_numpy(signal: list[float], fs: float) -> tuple[list[float], list[float]]:
    assert np is not None
    arr = np.asarray(signal, dtype=np.float64)
    n = len(arr)
    if n < 16:
        return [], []
    # Remove DC and linear drift
    arr = arr - np.mean(arr)
    window = np.hanning(n)
    win_norm = np.sum(window ** 2) * fs
    if win_norm <= 0:
        win_norm = 1.0
    spectrum = np.fft.rfft(arr * window)
    psd = (np.abs(spectrum) ** 2) / win_norm
    if n > 2:
        psd[1:-1] *= 2.0
    freqs = np.fft.rfftfreq(n, d=1.0 / fs)
    return freqs.tolist(), psd.tolist()


def _compute_psd_pure(signal: list[float], fs: float) -> tuple[list[float], list[float]]:
    n = len(signal)
    if n < 16:
        return [], []
    mean_v = sum(signal) / n
    win = [0.5 * (1.0 - math.cos((2.0 * math.pi * i) / (n - 1))) for i in range(n)]
    win_norm = sum(w * w for w in win) * fs
    if win_norm <= 0:
        win_norm = 1.0
    xw = [(signal[i] - mean_v) * win[i] for i in range(n)]
    half = n // 2
    freqs: list[float] = []
    psd: list[float] = []
    for k in range(half + 1):
        re = 0.0
        im = 0.0
        ang_step = 2.0 * math.pi * k / n
        for t in range(n):
            ang = ang_step * t
            re += xw[t] * math.cos(ang)
            im -= xw[t] * math.sin(ang)
        p = (re * re + im * im) / win_norm
        if 0 < k < half:
            p *= 2.0
        freqs.append(k * fs / n)
        psd.append(p)
    return freqs, psd


def compute_psd(signal: Sequence[float], fs: float = 256.0, notch_hz: float = 50.0) -> tuple[list[float], list[float]]:
    """Preprocess an EEG channel (DC removal + notch filter) and return (freqs_hz, psd)."""
    n = len(signal)
    if n < 16:
        return [], []
    mean_val = sum(signal) / n
    centered = [float(v) - mean_val for v in signal]
    # Reflect-pad prefix to eliminate edge ringing on short blocks
    pad = min(32, n)
    padded = centered[:pad][::-1] + centered
    notch = BiquadFilter.notch(fs=fs, freq=notch_hz, q=25.0)
    filtered = notch.process(padded)[pad:]
    if np is not None:
        return _compute_psd_numpy(filtered, fs)
    return _compute_psd_pure(filtered, fs)


def _integrate_band(freqs: Sequence[float], psd: Sequence[float], low: float, high: float) -> float:
    if len(freqs) < 2:
        return 0.0
    df = freqs[1] - freqs[0]
    total = 0.0
    for f, p in zip(freqs, psd):
        if low <= f <= high:
            total += p * df
    return max(0.0, total)


def _peak_frequency(freqs: Sequence[float], psd: Sequence[float], low: float, high: float) -> float:
    best_idx = -1
    best_val = -1.0
    for idx, (f, p) in enumerate(zip(freqs, psd)):
        if low <= f <= high and p > best_val:
            best_val = p
            best_idx = idx
    if best_idx < 0:
        return (low + high) / 2.0
    # Parabolic sub-bin interpolation when interior bin
    if 0 < best_idx < len(psd) - 1:
        y0, y1, y2 = psd[best_idx - 1], psd[best_idx], psd[best_idx + 1]
        denom = y0 - 2.0 * y1 + y2
        if abs(denom) > 1e-12:
            delta = 0.5 * (y0 - y2) / denom
            delta = max(-0.5, min(0.5, delta))
            df = freqs[1] - freqs[0]
            return round(freqs[best_idx] + delta * df, 2)
    return round(freqs[best_idx], 2)


LAYA_CHOICES: tuple[str, ...] = (
    "artifact_noise",
    "motor_urge_tic",
    "speech_block_smr",
    "autonomic_anxiety",
    "drowsy_focus_drop",
    "entrained_calm",
)


def _assess_channel_artifacts(signal: Sequence[float]) -> dict[str, float]:
    """Measure raw RMS, extreme-spike ratio, and flatline status before filtering."""
    n = len(signal)
    if n < 16:
        return {"raw_rms": 0.0, "spike_ratio": 1.0, "is_flatline": 1.0}
    vals = [float(v) for v in signal]
    mean_v = sum(vals) / n
    centered = [v - mean_v for v in vals]
    raw_rms = math.sqrt(sum(x * x for x in centered) / n)
    med = statistics.median(centered)
    abs_devs = [abs(x - med) for x in centered]
    mad = statistics.median(abs_devs) * 1.4826
    spike_thresh = max(95.0, min(220.0, 4.5 * mad)) if mad > 1e-6 else 200.0
    spikes = sum(1 for x in centered if abs(x - med) > spike_thresh or abs(x) > 220.0)
    return {
        "raw_rms": raw_rms,
        "spike_ratio": spikes / float(n),
        "is_flatline": 1.0 if raw_rms < 1e-3 else 0.0,
    }


def denoise_eeg_channel(
    signal: Sequence[float],
    fs: float = 256.0,
    notch_hz: float = 50.0,
) -> list[float]:
    """Two-stage EEG denoiser: Median/MAD soft-clamp + DC removal + 50 Hz notch + 1.5-42 Hz bandpass."""
    n = len(signal)
    if n < 16:
        return [float(v) for v in signal]

    mean_val = sum(signal) / n
    centered = [float(v) - mean_val for v in signal]
    med = statistics.median(centered)
    abs_devs = [abs(x - med) for x in centered]
    mad = statistics.median(abs_devs) * 1.4826
    spike_thresh = max(95.0, min(220.0, 4.5 * mad)) if mad > 1e-6 else 200.0

    despiked: list[float] = []
    for x in centered:
        dx = x - med
        if abs(dx) > spike_thresh:
            despiked.append(med + spike_thresh * math.tanh(dx / spike_thresh))
        else:
            despiked.append(x)

    pad = min(32, n)
    work = despiked[:pad][::-1] + despiked

    if fs > 4.0:
        work = BiquadFilter.highpass(fs=fs, freq=1.5, q=0.7071).process(work)
    if fs > (2.0 * notch_hz + 4.0) and notch_hz > 1.0:
        work = BiquadFilter.notch(fs=fs, freq=notch_hz, q=25.0).process(work)
    if fs > 90.0:
        work = BiquadFilter.lowpass(fs=fs, freq=42.0, q=0.7071).process(work)

    return work[pad:]


class LayaNeuroArbiter:
    """Laya System 1 neuro-decision arbiter with Noul validity gate and EMA hysteresis."""

    _PRESET_BY_VERDICT: dict[str, str] = {
        "artifact_noise": "hold_standby",
        "motor_urge_tic": "neupulse_mns_10hz",
        "speech_block_smr": "adaptive_iaf_lock",
        "autonomic_anxiety": "neupulse_mns_10hz",
        "drowsy_focus_drop": "adaptive_iaf_lock",
        "entrained_calm": "neupulse_mns_10hz",
    }

    def __init__(
        self,
        *,
        ema_alpha: float = 0.25,
        min_confidence: float = 0.35,
        min_valid_signal: float = 0.40,
        laya_url: str | None = None,
    ) -> None:
        self.ema_alpha = max(0.05, min(1.0, float(ema_alpha)))
        self.min_confidence = float(min_confidence)
        self.min_valid_signal = float(min_valid_signal)
        self.laya_url = (laya_url or os.environ.get("LAYA_URL") or "http://127.0.0.1:8097").rstrip("/")
        self.laya_enabled = os.environ.get("LAYA_ENABLED", "0") == "1"
        self._initialized = False
        self._ema_probs: dict[str, float] = {k: 1.0 / len(LAYA_CHOICES) for k in LAYA_CHOICES}
        self._ema_valid: float = 0.0
        self._last_verdict: str = "entrained_calm"

    def reset(self) -> None:
        """Reset EMA smoothing and hysteresis state when input stream resets or switches."""
        self._initialized = False
        self._ema_probs = {k: 1.0 / len(LAYA_CHOICES) for k in LAYA_CHOICES}
        self._ema_valid = 0.0
        self._last_verdict = "entrained_calm"

    def _query_external_laya(self, state_payload: dict[str, Any]) -> dict[str, Any] | None:
        if not self.laya_enabled:
            return None
        req = urllib.request.Request(
            f"{self.laya_url}/predict",
            data=json.dumps({"state": state_payload, "choices": list(LAYA_CHOICES)}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=0.08) as resp:
                if resp.status == 200:
                    parsed = json.loads(resp.read().decode("utf-8"))
                    if isinstance(parsed, dict):
                        return parsed
        except (OSError, urllib.error.URLError, ValueError, TimeoutError):
            return None
        return None

    def decide(
        self,
        features: Mapping[str, Any],
        hrv: Mapping[str, Any] | None = None,
        artifact_stats: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Classify EEG + autonomic state into System 1 probabilities, Noul gate, and gated verdict."""
        sig_q = float(features.get("signal_quality", 0.0))
        hs = features.get("horseshoe") or [1.0, 1.0, 1.0, 1.0]
        hs_scores = [1.0 if float(h) <= 1.5 else (0.6 if float(h) <= 2.5 else 0.15) for h in hs[:4]]
        hs_q = (sum(hs_scores) / len(hs_scores)) if hs_scores else 1.0
        effective_q = min(sig_q, 0.55 * sig_q + 0.45 * hs_q)

        bands_rel = features.get("bands_rel", {})
        delta_rel = float(bands_rel.get("delta", 0.0))
        theta_rel = float(bands_rel.get("theta", 0.0))
        alpha_rel = float(bands_rel.get("alpha_mu", 0.0))
        smr_rel = float(bands_rel.get("smr", 0.0))
        beta_rel = float(bands_rel.get("beta", 0.0))
        high_beta_rel = float(bands_rel.get("high_beta", 0.0))
        gamma_rel = float(bands_rel.get("gamma", 0.0))

        mu_ent = float(features.get("mu_alpha_entrainment", 0.0))
        urge = float(features.get("motor_urge_index", 0.0))
        focus = float(features.get("focus_index", 0.0))
        calm = float(features.get("calm_index", 0.0))

        stress = float((hrv or {}).get("sympathetic_stress_index", 0.0))
        hr_bpm = float((hrv or {}).get("hr_bpm", 0.0))

        spike_ratio = float((artifact_stats or {}).get("spike_ratio", 0.0))
        max_raw_rms = float((artifact_stats or {}).get("max_raw_rms", 0.0))

        valid_logit = (
            3.2 * (effective_q - 0.42)
            - 5.5 * spike_ratio
            - 2.8 * max(0.0, gamma_rel - 0.35)
            - (2.6 if max_raw_rms > 220.0 else 0.0)
        )
        p_valid_raw = 1.0 / (1.0 + math.exp(-max(-8.0, min(8.0, valid_logit))))

        logits: dict[str, float] = {
            "artifact_noise": (
                3.4 * (1.0 - p_valid_raw)
                + 4.2 * spike_ratio
                + 2.2 * max(0.0, gamma_rel - 0.32)
                + (2.0 if max_raw_rms > 220.0 else 0.0)
            ),
            "motor_urge_tic": 2.4 * urge + 1.5 * high_beta_rel + 0.6 * beta_rel - 1.1 * mu_ent,
            "speech_block_smr": 1.6 * focus + 1.4 * smr_rel + 0.7 * max(0.0, 0.30 - mu_ent) + 0.4 * stress,
            "autonomic_anxiety": 2.4 * stress + (0.85 if hr_bpm >= 95.0 else 0.0) + 0.9 * high_beta_rel - 0.8 * calm,
            "drowsy_focus_drop": 2.2 * theta_rel + 1.1 * delta_rel + 1.0 * max(0.0, 0.5 - focus) - 0.7 * beta_rel,
            "entrained_calm": 2.3 * mu_ent + 1.9 * calm + 1.1 * alpha_rel + 0.7 * smr_rel - 1.3 * urge - 0.9 * stress,
        }

        ext = self._query_external_laya(
            {
                "signal_quality": effective_q,
                "mu_alpha_entrainment": mu_ent,
                "motor_urge_index": urge,
                "calm_index": calm,
                "focus_index": focus,
                "stress_index": stress,
                "hr_bpm": hr_bpm,
                "spike_ratio": spike_ratio,
                "gamma_rel": gamma_rel,
            }
        )
        if ext and isinstance(ext.get("probabilities"), Mapping):
            raw_probs = {k: max(1e-6, float(ext["probabilities"].get(k, 1e-6))) for k in LAYA_CHOICES}
            z = sum(raw_probs.values())
            raw_probs = {k: v / z for k, v in raw_probs.items()}
            if "p_valid_signal" in ext:
                p_valid_raw = max(0.0, min(1.0, float(ext["p_valid_signal"])))
        else:
            scaled = {k: v * 2.2 for k, v in logits.items()}
            max_l = max(scaled.values())
            exps = {k: math.exp(min(20.0, v - max_l)) for k, v in scaled.items()}
            sum_e = sum(exps.values()) or 1.0
            raw_probs = {k: v / sum_e for k, v in exps.items()}

        if not self._initialized:
            self._ema_probs = dict(raw_probs)
            self._ema_valid = p_valid_raw
            self._initialized = True
        elif p_valid_raw < self.min_valid_signal:
            # Asymmetric fast-trip Noul safety attack: severe artifact drops validity immediately
            a_art = max(self.ema_alpha, 0.75)
            b_art = 1.0 - a_art
            self._ema_probs = {k: a_art * raw_probs[k] + b_art * self._ema_probs[k] for k in LAYA_CHOICES}
            self._ema_valid = p_valid_raw
        else:
            a = self.ema_alpha
            b = 1.0 - a
            self._ema_probs = {k: a * raw_probs[k] + b * self._ema_probs[k] for k in LAYA_CHOICES}
            self._ema_valid = a * p_valid_raw + b * self._ema_valid

        norm = sum(self._ema_probs.values()) or 1.0
        probs = {k: round(v / norm, 4) for k, v in self._ema_probs.items()}
        p_valid = round(max(0.0, min(1.0, self._ema_valid)), 4)

        best_choice = max(probs.items(), key=lambda item: item[1])[0]
        if (
            self._last_verdict in probs
            and best_choice != self._last_verdict
            and best_choice != "artifact_noise"
            and self._last_verdict != "artifact_noise"
            and (probs[best_choice] - probs[self._last_verdict]) < 0.06
        ):
            best_choice = self._last_verdict

        entropy = -sum(p * math.log(max(1e-12, p)) for p in probs.values())
        max_ent = math.log(len(LAYA_CHOICES))
        norm_ent_conf = max(0.0, min(1.0, 1.0 - (entropy / max_ent)))
        confidence = round(0.55 * norm_ent_conf + 0.45 * probs[best_choice], 4)

        abstention = (p_valid < self.min_valid_signal) or (confidence < self.min_confidence)
        verdict = "artifact_noise" if (best_choice == "artifact_noise" or p_valid < self.min_valid_signal) else best_choice
        if verdict == "artifact_noise":
            abstention = True
        self._last_verdict = verdict

        return {
            "verdict": verdict,
            "confidence": confidence,
            "p_valid_signal": p_valid,
            "abstention": bool(abstention),
            "recommended_preset": self._PRESET_BY_VERDICT.get(verdict, "neupulse_mns_10hz"),
            "probabilities": probs,
        }


def compute_eeg_features(
    samples_by_channel: Mapping[str, Sequence[float]],
    fs: float = 256.0,
    hrv: Mapping[str, Any] | None = None,
    horseshoe: Sequence[float] | None = None,
    notch_hz: float = 50.0,
    denoise: bool = True,
    arbiter: LayaNeuroArbiter | None = None,
) -> dict[str, Any]:
    """Extract EEG spectral bands, IAF, asymmetry, and closed-loop neuro-motor biomarkers."""
    per_channel_bands: dict[str, dict[str, float]] = {}
    channel_quality: list[float] = []
    agg_psd: list[float] | None = None
    ref_freqs: list[float] = []
    spike_ratios: list[float] = []
    raw_rms_list: list[float] = []

    for ch, raw in samples_by_channel.items():
        if len(raw) < 32:
            continue
        art = _assess_channel_artifacts(raw)
        spike_ratios.append(art["spike_ratio"])
        raw_rms_list.append(art["raw_rms"])

        proc = denoise_eeg_channel(raw, fs=fs, notch_hz=notch_hz) if denoise else raw
        freqs, psd = compute_psd(proc, fs=fs, notch_hz=notch_hz)
        if not freqs:
            continue
        ref_freqs = freqs
        if agg_psd is None:
            agg_psd = list(psd)
        else:
            for i in range(min(len(agg_psd), len(psd))):
                agg_psd[i] += psd[i]

        ch_bands = {
            name: round(_integrate_band(freqs, psd, lo, hi), 4)
            for name, (lo, hi) in EEG_BANDS.items()
        }
        per_channel_bands[ch] = ch_bands

        # Basic artifact/saturation quality check (typical clean scalp EEG RMS ~ 5-120 uV)
        rms = art["raw_rms"]
        if 1.0 <= rms <= 150.0 and art["spike_ratio"] < 0.08:
            channel_quality.append(1.0)
        elif 0.2 <= rms <= 350.0 and art["spike_ratio"] < 0.20:
            channel_quality.append(0.6)
        else:
            channel_quality.append(0.15)

    n_ch = max(1, len(per_channel_bands))
    if agg_psd is not None and ref_freqs:
        mean_psd = [p / n_ch for p in agg_psd]
        abs_bands = {
            name: round(_integrate_band(ref_freqs, mean_psd, lo, hi), 4)
            for name, (lo, hi) in EEG_BANDS.items()
        }
        iaf_hz = _peak_frequency(ref_freqs, mean_psd, 8.0, 12.5)
    else:
        abs_bands = {name: 0.0 for name in EEG_BANDS}
        iaf_hz = 10.0

    total_power = sum(abs_bands[b] for b in PRIMARY_TOTAL_BANDS)
    denom = total_power if total_power > 1e-9 else 1.0
    rel_bands = {
        name: round(min(1.0, abs_bands[name] / denom), 4)
        for name in EEG_BANDS
    }

    alpha_mu_rel = rel_bands["alpha_mu"]
    smr_rel = rel_bands["smr"]
    high_beta_rel = rel_bands["high_beta"]
    beta_rel = rel_bands["beta"]
    theta_rel = rel_bands["theta"]

    # Frontal Alpha Asymmetry: ln(P_alpha(AF8)) - ln(P_alpha(AF7))
    af8_alpha = per_channel_bands.get("AF8", {}).get("alpha_mu", 0.0)
    af7_alpha = per_channel_bands.get("AF7", {}).get("alpha_mu", 0.0)
    faa = math.log(max(af8_alpha, 1e-6)) - math.log(max(af7_alpha, 1e-6))

    # Normalized biomarkers (0..1)
    # 1. Mu/Alpha entrainment rises cleanly with sensorimotor 8-12 Hz + SMR dominance
    mu_alpha_entrainment = max(0.0, min(1.0, (alpha_mu_rel * 1.45) + (smr_rel * 0.55)))

    # 2. Motor Urge Index rises when High-Beta (20-30 Hz) dominates over Mu/SMR stabilization
    urge_ratio = (high_beta_rel + 0.35 * beta_rel) / (alpha_mu_rel + smr_rel + 0.12)
    motor_urge_index = max(0.0, min(1.0, urge_ratio / (1.0 + urge_ratio)))

    # 3. Focus Index: Beta / (Theta + Alpha)
    focus_ratio = (beta_rel + 0.5 * smr_rel) / (theta_rel + alpha_mu_rel + 0.15)
    focus_index = max(0.0, min(1.0, focus_ratio / (1.0 + focus_ratio)))

    # 4. Calm Index: (Alpha + SMR) vs High-Beta, blended with smartwatch/PPG vagal tone if available
    eeg_calm_ratio = (alpha_mu_rel + 0.8 * smr_rel) / (high_beta_rel + 0.14)
    eeg_calm = max(0.0, min(1.0, eeg_calm_ratio / (1.2 + eeg_calm_ratio)))
    if hrv and "vagal_tone_index" in hrv:
        vagal = float(hrv["vagal_tone_index"])
        calm_index = max(0.0, min(1.0, 0.72 * eeg_calm + 0.28 * vagal))
    else:
        calm_index = eeg_calm

    if horseshoe is not None and len(horseshoe) >= 4:
        hs = [float(x) for x in horseshoe[:4]]
    else:
        hs = [1.0 if q >= 0.85 else (2.0 if q >= 0.5 else 4.0) for q in channel_quality]
        while len(hs) < 4:
            hs.append(4.0)

    signal_quality = round(sum(channel_quality) / len(channel_quality), 3) if channel_quality else 0.0

    features: dict[str, Any] = {
        "bands_abs_uv2": abs_bands,
        "bands_rel": rel_bands,
        "per_channel_bands": per_channel_bands,
        "individual_alpha_freq_hz": iaf_hz,
        "frontal_alpha_asymmetry": round(faa, 4),
        "mu_alpha_entrainment": round(mu_alpha_entrainment, 4),
        "motor_urge_index": round(motor_urge_index, 4),
        "focus_index": round(focus_index, 4),
        "calm_index": round(calm_index, 4),
        "signal_quality": signal_quality,
        "horseshoe": hs,
    }
    artifact_summary = {
        "spike_ratio": round(max(spike_ratios), 4) if spike_ratios else 0.0,
        "max_raw_rms": round(max(raw_rms_list), 2) if raw_rms_list else 0.0,
    }
    local_arbiter = arbiter if arbiter is not None else LayaNeuroArbiter(ema_alpha=1.0)
    features["laya_decision"] = local_arbiter.decide(features, hrv=hrv, artifact_stats=artifact_summary)
    return features

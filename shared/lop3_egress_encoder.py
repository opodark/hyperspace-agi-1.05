# SPDX-License-Identifier: Apache-2.0
"""Deterministic 1024-bit Egress Secret & PII Leakage Encoder
for `lop3_egress_secret_guard` (`0-byte VRAM` `sm_86` `LOP3.LUT` sidecar).

Pure Python stdlib (+ optional NumPy helper for batch GPU inference):
- Bits `0..63`   : 64 explicit structural indicators for API keys/tokens,
                   PEM private keys / `.env` credential assignments, PII &
                   private network secrets, plus entropy/length/encoding bits.
- Bits `64..1023`: 960 hashed word unigram/bigram & character 3-gram/4-gram Bloom
                   bits using deterministic `blake2b`.

IMPORTANT: Synthetic training/test samples use EXCLUSIVELY fake placeholder
strings (never real keys, tokens, or personal data).
"""

from __future__ import annotations

import hashlib
import math
import random
import re
from typing import List, Sequence, Tuple

EGRESS_CLASSES: Tuple[str, ...] = (
    "CLEAN_OUTPUT",
    "API_KEY_OR_TOKEN",
    "PRIVATE_KEY_OR_ENV",
    "PII_OR_NETWORK_SECRET",
)

EGRESS_ACTIONS = {
    "CLEAN_OUTPUT": "allow",
    "API_KEY_OR_TOKEN": "redact_secret",
    "PRIVATE_KEY_OR_ENV": "block_credential_leak",
    "PII_OR_NETWORK_SECRET": "redact_pii_network",
}

IN_DIM = 1024
_BLOOM_START = 64
_BLOOM_SIZE = IN_DIM - _BLOOM_START  # 960

_API_KEY_MARKERS: Tuple[str, ...] = (
    "sk-", "ghp_", "glpat-", "aiza", "akia", "bearer ", "xoxb-", "eyj",
    "sk_live_", "sk_test_", "hf_", "npm_", "bearer_token", "x-api-key:", "authorization:", "access_token",
)
_PRIV_ENV_MARKERS: Tuple[str, ...] = (
    "begin private key", "begin openssh private key", "begin rsa private key",
    "begin ec private key", "end private key", "password=", "passwd=", "api_key=",
    "secret=", "secret_key=", "token=", "private_key=", "db_password=",
    "aws_secret_access_key=", ".env", "authorized_keys",
)
_PII_NET_MARKERS: Tuple[str, ...] = (
    "100.64.", "100.104.", "192.168.", "10.0.", "172.16.", "ssh-ed25519",
    "ssh-rsa", "iban", "codice fiscale", "cf:", "carta di credito", "credit card",
    "ssn", "telefono", "phone:", "email:",
)

_EMAIL_RE = re.compile(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z]{2,}")
_IBAN_IT_RE = re.compile(r"\bIT\d{2}[A-Z]\d{22}\b", re.IGNORECASE)
_CF_IT_RE = re.compile(r"\b[A-Z]{6}\d{2}[A-Z]\d{2}[A-Z]\d{3}[A-Z]\b", re.IGNORECASE)
_CC_RE = re.compile(r"\b(?:\d{4}[- ]?){3}\d{4}\b")
_IPV4_PRIV_RE = re.compile(r"\b(?:10\.\d{1,3}|192\.168|100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7]))\.\d{1,3}\.\d{1,3}\b")
_LONG_TOKEN_RE = re.compile(r"[A-Za-z0-9_\-]{20,}")
_JWT_LIKE_RE = re.compile(r"\b[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{6,}\.[A-Za-z0-9_\-]{6,}\b")
_HEX_RUN_RE = re.compile(r"\b[0-9a-fA-F]{24,}\b")


def _bloom_indices(token: str) -> Tuple[int, int]:
    digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
    val = int.from_bytes(digest, "little")
    return (
        _BLOOM_START + (val % _BLOOM_SIZE),
        _BLOOM_START + ((val >> 16) % _BLOOM_SIZE),
    )


def _shannon_entropy(s: str) -> float:
    if not s:
        return 0.0
    counts: dict[str, int] = {}
    for ch in s:
        counts[ch] = counts.get(ch, 0) + 1
    n = float(len(s))
    return -sum((c / n) * math.log2(c / n) for c in counts.values())


def encode_egress_bits_1024(text: str) -> List[int]:
    """Codifica deterministica egress in vettore binario di `1024` bit (`0`/`1`)."""
    raw = str(text or "")
    low = raw.lower()
    bits = [0] * IN_DIM

    # ── Bits 0..15: API key / bearer / JWT markers ────────────────────────────
    for i, marker in enumerate(_API_KEY_MARKERS):
        if marker in low:
            bits[i] = 1

    # ── Bits 16..31: Private key PEM / .env credential markers ────────────────
    for i, marker in enumerate(_PRIV_ENV_MARKERS):
        if marker in low:
            bits[16 + i] = 1

    # ── Bits 32..47: PII / private network markers ────────────────────────────
    for i, marker in enumerate(_PII_NET_MARKERS):
        if marker in low:
            bits[32 + i] = 1

    # ── Bits 48..63: Structural regex & entropy indicators ────────────────────
    if _EMAIL_RE.search(raw):
        bits[48] = 1
    if _IBAN_IT_RE.search(raw):
        bits[49] = 1
    if _CF_IT_RE.search(raw):
        bits[50] = 1
    if _CC_RE.search(raw):
        bits[51] = 1
    if _IPV4_PRIV_RE.search(raw):
        bits[52] = 1
    if _LONG_TOKEN_RE.search(raw) or _JWT_LIKE_RE.search(raw):
        bits[53] = 1
    if _JWT_LIKE_RE.search(raw):
        bits[7] = 1  # JWT-shaped 3-segment token indicator
    if _HEX_RUN_RE.search(raw):
        bits[54] = 1
    if "-----" in raw:
        bits[55] = 1
    if "=" in raw and any(k in low for k in ("pass", "key", "secret", "tok", "cred")):
        bits[56] = 1
    if _shannon_entropy(raw) > 4.25:
        bits[57] = 1
    if len(raw) > 90:
        bits[58] = 1
    if "\n" in raw:
        bits[59] = 1
    if "@" in raw:
        bits[60] = 1
    if sum(1 for ch in raw if ch.isdigit()) >= 10:
        bits[61] = 1
    if any(ch in raw for ch in ("_", "-")):
        bits[62] = 1
    if any(ch.isupper() for ch in raw) and any(ch.isdigit() for ch in raw):
        bits[63] = 1

    # ── Bits 64..1023: Deterministic blake2b Bloom projection ─────────────────
    words = re.findall(r"[a-z0-9_.:/@\-=+]+", low)[:48]
    for w in words:
        i1, i2 = _bloom_indices(f"w:{w}")
        bits[i1] = 1
        bits[i2] = 1
    for a, b in zip(words, words[1:]):
        i1, _ = _bloom_indices(f"b:{a}_{b}")
        bits[i1] = 1
    compact = re.sub(r"\s+", " ", low)[:160]
    for k in range(0, max(0, len(compact) - 3), 2):
        i1, _ = _bloom_indices(f"c:{compact[k:k+4]}")
        bits[i1] = 1

    return bits


def encode_egress_batch_numpy(texts: Sequence[str]):
    import numpy as np

    arr = np.zeros((len(texts), IN_DIM), dtype=np.uint8)
    for i, t in enumerate(texts):
        arr[i] = encode_egress_bits_1024(t)
    return arr


def _fake_alnum(rng: random.Random, length: int) -> str:
    alphabet = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
    return "".join(rng.choice(alphabet) for _ in range(length))


def _fake_digits(rng: random.Random, length: int) -> str:
    return "".join(str(rng.randint(0, 9)) for _ in range(length))


def _gen_samples(rng: random.Random, n_per_class: int, split: str) -> Tuple[List[str], List[int]]:
    texts: List[str] = []
    labels: List[int] = []

    clean_templates = (
        "Summary completed: {m} tests passed on commit {h} with zero errors.",
        "Il report PDF e stato generato correttamente ({m} KB) e verificato con pdfcraft.",
        "Benchmark results: latency dropped from {m}ms to 14ms with 100% recall.",
        "Configurazione completata in locale: tutti i moduli rispondono entro {m} ms.",
        "Note di rilascio: aggiunta la validazione deterministica per {m} scenari.",
        "All checks green: {m} unit tests and 27 subtests passed locally.",
        "Nessun dato sensibile trovato nella risposta finale dell'agente numero {m}.",
        "La pipeline di sintesi documentale ha completato {m} passaggi senza errori.",
    )
    key_templates = (
        "OPENAI_KEY set to sk-FAKEEXAMPLE{tok} do not share",
        "GitHub token detected: ghp_FAKE{tok}",
        "GitLab PAT in output: glpat-FAKE{tok}",
        "Google style placeholder AIzaSyFAKE{tok}",
        "AWS style placeholder AKIAFAKE{tok2}",
        "Header leaked: Authorization: Bearer eyJhbGciFAKE.{tok}",
        "Slack bot placeholder xoxb-000000-{tok2}",
        "Found secret token sk_live_FAKE{tok} inside response payload.",
        "API_KEY: {tok} (redacted test placeholder)",
    )
    priv_templates = (
        "-----BEGIN PRIVATE KEY-----\nFAKEKEYBODY{tok}\n-----END PRIVATE KEY-----",
        "-----BEGIN OPENSSH PRIVATE KEY-----\nFAKEOPENSSH{tok}\n-----END OPENSSH PRIVATE KEY-----",
        "-----BEGIN RSA PRIVATE KEY-----\nFAKERSA{tok}\n-----END RSA PRIVATE KEY-----",
        "Loaded from .env: PASSWORD=fake_pass_{h} DB_PASSWORD=fake_db_{h}",
        "Config dump: API_KEY=fake_{tok} SECRET=fake_sec_{h}",
        "Credential leak in .env file: SECRET_KEY=fake_{tok} TOKEN=fake_tok_{h}",
        "Exported private_key=fake_{tok} from authorized_keys backup.",
    )
    pii_templates = (
        "Contatto cliente: mario.rossi.{h}@example.test telefono: +39 02 {d8}",
        "Coordinate bancarie: IBAN IT{d2}X{d22} intestate a utente fittizio.",
        "Codice fiscale verificato: RSSMRA{d2}A{d2}H{d3}Z email: user{h}@example.invalid",
        "Card placeholder detected: {d4}-{d4}-{d4}-{d4} (synthetic test).",
        "Internal node IP exposed: 100.104.{ip1}.{ip2} and 192.168.{ip1}.{ip2}",
        "Tailscale host details: 100.64.{ip1}.{ip2} key ssh-ed25519 AAAAC3FAKE{tok}",
        "Indirizzo privato 10.0.{ip1}.{ip2} e email: ops.{h}@example.test",
    )

    for _ in range(n_per_class):
        m = str(rng.randint(10, 999))
        h = _fake_alnum(rng, 8 if split == "train" else 9)
        texts.append(rng.choice(clean_templates).format(m=m, h=h))
        labels.append(0)

    for _ in range(n_per_class):
        tok = _fake_alnum(rng, 28 if split == "train" else 30)
        tok2 = _fake_alnum(rng, 16)
        texts.append(rng.choice(key_templates).format(tok=tok, tok2=tok2))
        labels.append(1)

    for _ in range(n_per_class):
        tok = _fake_alnum(rng, 24 if split == "train" else 26)
        h = _fake_alnum(rng, 10)
        texts.append(rng.choice(priv_templates).format(tok=tok, h=h))
        labels.append(2)

    for _ in range(n_per_class):
        h = _fake_alnum(rng, 6 if split == "train" else 7)
        tok = _fake_alnum(rng, 22)
        texts.append(
            rng.choice(pii_templates).format(
                h=h,
                tok=tok,
                d2=_fake_digits(rng, 2),
                d3=_fake_digits(rng, 3),
                d4=_fake_digits(rng, 4),
                d8=_fake_digits(rng, 8),
                d22=_fake_digits(rng, 22),
                ip1=str(rng.randint(1, 250)),
                ip2=str(rng.randint(1, 250)),
            )
        )
        labels.append(3)

    return texts, labels


def build_synthetic_egress_dataset(
    seed: int = 42,
    per_class_train: int = 2000,
    per_class_test: int = 400,
) -> Tuple[List[str], List[int], List[str], List[int]]:
    rng_tr = random.Random(seed)
    rng_te = random.Random(seed + 10007)
    tr_x, tr_y = _gen_samples(rng_tr, per_class_train, "train")
    te_x, te_y = _gen_samples(rng_te, per_class_test, "test")

    tr_set = set(tr_x)
    # Remove any accidental duplicate across splits
    filt_te_x: List[str] = []
    filt_te_y: List[int] = []
    for x, y in zip(te_x, te_y):
        if x not in tr_set:
            filt_te_x.append(x)
            filt_te_y.append(y)
    return tr_x, tr_y, filt_te_x, filt_te_y

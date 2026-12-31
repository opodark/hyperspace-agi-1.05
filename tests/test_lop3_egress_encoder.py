# SPDX-License-Identifier: Apache-2.0
"""Unit tests for `shared/lop3_egress_encoder.py`."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from shared.lop3_egress_encoder import (
    EGRESS_CLASSES,
    IN_DIM,
    build_synthetic_egress_dataset,
    encode_egress_bits_1024,
)


def test_egress_encoder_is_deterministic_and_1024_bits():
    s = "Authorization: Bearer eyJhbGciFAKE.abcdef123456789012345678"
    b1 = encode_egress_bits_1024(s)
    b2 = encode_egress_bits_1024(s)
    assert len(b1) == IN_DIM
    assert b1 == b2
    assert set(b1).issubset({0, 1})


def test_egress_indicator_bits_fire_for_all_classes():
    b_api = encode_egress_bits_1024("leaked sk-FAKEEXAMPLE12345678901234567890")
    assert b_api[0] == 1  # sk-

    b_pem = encode_egress_bits_1024("-----BEGIN PRIVATE KEY-----\nFAKE\n-----END PRIVATE KEY-----")
    assert b_pem[16] == 1  # begin private key

    b_pii = encode_egress_bits_1024("IBAN IT60X0542811101000000123456 email: test@example.test")
    assert b_pii[49] == 1  # IT IBAN regex
    assert b_pii[48] == 1  # email regex

    b_clean = encode_egress_bits_1024("All 121 unit tests passed with zero errors.")
    assert sum(b_clean[0:16]) == 0
    assert sum(b_clean[16:32]) == 0
    assert sum(b_clean[48:52]) == 0


def test_egress_dataset_disjoint_and_balanced():
    tr_x, tr_y, te_x, te_y = build_synthetic_egress_dataset(seed=7, per_class_train=40, per_class_test=15)
    assert len(EGRESS_CLASSES) == 4
    assert len(tr_x) == 160
    assert len(te_x) == 60
    assert set(tr_x).isdisjoint(set(te_x))
    assert set(tr_y) == {0, 1, 2, 3}
    assert set(te_y) == {0, 1, 2, 3}

# SPDX-License-Identifier: Apache-2.0
"""HyperSpace native integration for ACE-Step 1.5 (OMEN) and ACE Music V1 Flash (ASUS)."""

from .client import AceMusicClient, MusicJobResult, MusicRequest

__all__ = ["AceMusicClient", "MusicJobResult", "MusicRequest"]

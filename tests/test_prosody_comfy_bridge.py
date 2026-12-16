# SPDX-License-Identifier: Apache-2.0
import unittest

from shared.prosody_comfy_bridge import ProsodyComfyBridge


class ProsodyComfyBridgeTests(unittest.TestCase):
    def setUp(self):
        self.bridge = ProsodyComfyBridge()

    def test_build_is_deterministic_and_extracts_motifs(self):
        verses = [
            "Sorge l'alba sul mare quieto",
            "Nel silenzio la notte resta",
            "Luce d'oro sul cielo aperto",
            "Un fiore nel vento si desta",
        ]
        spec1 = self.bridge.build(verses)
        spec2 = self.bridge.build(verses)
        self.assertEqual(spec1, spec2)
        self.assertEqual(spec1.syllable_source, "heuristic")
        self.assertIn("dawn", spec1.prompt_comfyui)
        self.assertIn("still sea", spec1.prompt_comfyui)
        self.assertIn("quiet negative space", spec1.prompt_comfyui)
        self.assertEqual(len(spec1.measures), 4)
        self.assertTrue(all(m.rhyme_is_heuristic for m in spec1.measures))

    def test_build_fallback_motif_when_none_matched(self):
        spec = self.bridge.build(["Un passo breve sulla pietra fredda"])
        self.assertIn("dreamlike atmosphere", spec.prompt_comfyui)
        self.assertEqual(spec.palette_rgb, ((150, 145, 165),))

    def test_explicit_annotations_override_heuristics_and_as_job(self):
        verses = ["Verso uno", "Verso due", "Verso tre", "Verso quattro"]
        spec = self.bridge.build(
            verses,
            syllable_counts=[4, 4, 4, 5],
            stress_positions=[[2, 4], [2, 4], [2, 4], [2, 5]],
            rhyme_keys=["A", "B", "A", "B"],
        )
        self.assertEqual(spec.syllable_source, "provided")
        self.assertEqual(spec.rhyme_groups, ("A", "B", "A", "B"))
        self.assertIn("accent pattern annotated", spec.prompt_comfyui)
        self.assertIn("stanza-aware layout", spec.prompt_comfyui)
        self.assertTrue(all(not m.rhyme_is_heuristic for m in spec.measures))

        job = spec.as_job()
        self.assertIsInstance(job, dict)
        self.assertEqual(job.get("prompt"), spec.prompt_comfyui)

    def test_validation_guards(self):
        with self.assertRaises(ValueError):
            self.bridge.build([])
        with self.assertRaises(ValueError):
            self.bridge.analyze(["Uno due"], syllable_counts=[3], stress_positions=[[4]])
        with self.assertRaises(ValueError):
            self.bridge.analyze(["Uno due"], syllable_counts=[3], stress_positions=[[2, 2]])
        with self.assertRaises(ValueError):
            self.bridge.analyze(["Uno due", "Tre quattro"], rhyme_keys=["A"])


if __name__ == "__main__":
    unittest.main()

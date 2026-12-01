// SPDX-License-Identifier: Apache-2.0
// web-node/tests/anna-avatar-stage.test.mjs
import assert from "node:assert/strict";
import { statSync } from "node:fs";
import { resolve, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import {
  ANNA_EXPRESSIONS,
  CAMERA_PRESETS,
  cleanTextForSpeech,
  computeConversationalPose,
  inferAnnaExpression,
  syllableEnergyFromText,
} from "../src/anna-avatar-stage.js";
import { PTT_STATES } from "../src/anna-voice-ptt.js";

const __dirname = dirname(fileURLToPath(import.meta.url));
const webNodeRoot = resolve(__dirname, "..");
const repoRoot = resolve(webNodeRoot, "..");

// 1. Verifica presenza e consistenza di anna.mavatar, anna-fullbody.mavatar, aurora.mavatar e del runtime
const mavatarStat = statSync(resolve(webNodeRoot, "assets/anna/anna.mavatar"));
assert.ok(mavatarStat.size > 100_000, "anna.mavatar deve esistere ed essere popolato");

const fullBodyStat = statSync(resolve(webNodeRoot, "assets/anna/anna-fullbody.mavatar"));
assert.ok(fullBodyStat.size > 100_000, "anna-fullbody.mavatar deve esistere ed essere popolato");

const auroraStat = statSync(resolve(webNodeRoot, "assets/anna/aurora.mavatar"));
assert.ok(auroraStat.size > 100_000, "aurora.mavatar deve esistere ed essere popolato");

assert.ok(CAMERA_PRESETS.full && CAMERA_PRESETS.bust && CAMERA_PRESETS.closeup);
assert.deepEqual(PTT_STATES, ["fermo", "ascolto", "trascrivo", "errore"]);

const runtimeStat = statSync(resolve(repoRoot, "vendor/mesh-avatar/dist/mesh-avatar.js"));
assert.ok(runtimeStat.size > 50_000, "vendor/mesh-avatar/dist/mesh-avatar.js deve esistere");

// 2. Verifica parsing tag [emo:...] ed euristica italiana
const tagged = inferAnnaExpression("[emo:wink] Ehi, indovina quale nodo ha risposto per primo!");
assert.equal(tagged.expression, "wink");
assert.equal(tagged.emotion, "happy");
assert.equal(tagged.cleanText, "Ehi, indovina quale nodo ha risposto per primo!");

const shyDetected = inferAnnaExpression("Così mi fai arrossire, grazie di cuore!");
assert.equal(shyDetected.expression, "shy");
assert.equal(shyDetected.suggestBlush, true);

const greetingDetected = inferAnnaExpression("Ciao! Benvenuto nel flusso sovrano di HyperSpace.");
assert.equal(greetingDetected.expression, "smile");

// 3. Verifica pulizia testo per TTS (rimozione <think>, tag emo, blocchi codice e formule LaTeX)
const cleaned = cleanTextForSpeech(
  "<think>passo interno</think>[emo:smile] Valore $V_i + 1$ pronto:\n```python\nprint(1)\n```\nOttimo!"
);
assert.ok(!cleaned.includes("passo interno"), "il blocco <think> non deve essere letto dal TTS");
assert.ok(!cleaned.includes("[emo:"), "il tag [emo:...] non deve essere letto dal TTS");
assert.ok(!cleaned.includes("print(1)"), "il codice sorgente grezzo va sintetizzato con avviso");
assert.ok(cleaned.includes("Ottimo"), "il testo discorsivo deve restare intatto");

// 4. Verifica stima energia vocale e posa conversazionale organica (zero manichino)
assert.ok(syllableEnergyFromText("a") > syllableEnergyFromText("i"));
assert.ok(syllableEnergyFromText("i") > syllableEnergyFromText("."));
assert.ok(ANNA_EXPRESSIONS.length >= 6);

const poseIdle = computeConversationalPose(1.5, 0.0, 0, 0, false);
const poseSpeak = computeConversationalPose(1.5, 0.75, 0.1, 0.1, true);
assert.ok(typeof poseIdle.weightShift === "number" && Math.abs(poseIdle.weightShift) <= 1);
assert.ok(poseSpeak.browY > poseIdle.browY, "il parlato deve accompagnare le sopracciglia");
assert.equal(poseSpeak.blush, 0.85);

console.log("anna-avatar-stage.test.mjs: OK");

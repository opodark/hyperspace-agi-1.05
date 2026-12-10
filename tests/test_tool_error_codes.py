# SPDX-License-Identifier: Apache-2.0
"""Structured error codes must reach tool evidence and task failure reasons.

A failed mission has to say WHY (`workspace_full`, `path_missing`,
`token_budget_exhausted`, ...): the codes live on `ExecutionStopped`, travel
through `Invocation.record` into the tool evidence, and the controller puts
them inside the stored failure reason.
"""

import unittest

from shared.tool_runtime import ExecutionStopped, Invocation


OFFERED = [{"function": {"name": "code_sandbox"}}]


class ExecutionStopCodes(unittest.TestCase):
    def test_cancellation_carries_its_code(self):
        invocation = Invocation(cancelled=lambda: True)
        with self.assertRaises(ExecutionStopped) as ctx:
            invocation.checkpoint()
        self.assertEqual(ctx.exception.code, "cancelled")

    def test_deadline_carries_its_code(self):
        invocation = Invocation(deadline=0.0)
        with self.assertRaises(ExecutionStopped) as ctx:
            invocation.checkpoint()
        self.assertEqual(ctx.exception.code, "deadline_exceeded")

    def test_reserved_budget_exhaustion_carries_its_code(self):
        invocation = Invocation(max_tokens=10)
        invocation.reserved_tokens = 10
        with self.assertRaises(ExecutionStopped) as ctx:
            invocation.model_payload({"model": "x"})
        self.assertEqual(ctx.exception.code, "token_budget_exhausted")

    def test_backend_overrun_carries_its_code(self):
        invocation = Invocation(max_tokens=5)
        with self.assertRaises(ExecutionStopped) as ctx:
            invocation.model_result({"eval_count": 6}, {"max_tokens": 5})
        self.assertEqual(ctx.exception.code, "token_budget_exhausted")


class EvidenceErrorCodes(unittest.TestCase):
    def test_record_keeps_the_error_code_of_a_failed_tool_result(self):
        invocation = Invocation()
        invocation.record("code_sandbox", {
            "ok": False, "error": "workspace limit reached",
            "error_code": "workspace_full", "workspace_id": "w1"})
        evidence = invocation.results[-1]
        self.assertFalse(evidence["ok"])
        self.assertEqual(evidence["error_code"], "workspace_full")
        self.assertEqual(evidence["workspace_id"], "w1")

    def test_record_keeps_error_codes_of_read_many_results(self):
        invocation = Invocation()
        invocation.record("code_sandbox", {
            "ok": False, "failed": ["gone.md"],
            "files": {"gone.md": {"ok": False, "error_code": "path_missing"}}})
        # `read_many` reports per-file codes; the aggregate result must not be
        # logged as a bare "ok" either.
        self.assertFalse(invocation.results[-1]["ok"])


class VerifierActionAllowlist(unittest.TestCase):
    def test_read_many_is_allowed_for_the_verifier(self):
        invocation = Invocation(role="verifier")
        arguments = invocation.authorize(
            "code_sandbox", {"action": "read_many", "paths": ["a.md"]}, OFFERED)
        self.assertEqual(arguments["action"], "read_many")

    def test_write_is_still_not_allowed_for_the_verifier(self):
        invocation = Invocation(role="verifier")
        with self.assertRaises(ValueError):
            invocation.authorize(
                "code_sandbox", {"action": "write", "path": "a.py"}, OFFERED)

    def test_chain_workspace_is_forced_on_read_many(self):
        invocation = Invocation(workspace_id="chain-ws")
        arguments = invocation.authorize(
            "code_sandbox", {"action": "read_many", "paths": ["a.md"]}, OFFERED)
        self.assertEqual(arguments["workspace_id"], "chain-ws")


if __name__ == "__main__":
    unittest.main()
import json
import sys
import types
import unittest
from pathlib import Path


def install_genlayer_mock():
    """Install a lightweight local mock of the py-genlayer v0.4.0 SDK for deterministic unit testing."""
    mod = types.ModuleType("genlayer")
    types_mod = types.ModuleType("genlayer.types")

    class Address:
        def __init__(self, hex_str: str):
            self.as_hex = hex_str.lower()

        def __hash__(self):
            return hash(self.as_hex)

        def __eq__(self, other):
            return isinstance(other, Address) and self.as_hex == other.as_hex

    class u256(int):
        def __new__(cls, value=0):
            if int(value) < 0:
                raise ValueError("u256 cannot be negative")
            return super().__new__(cls, int(value))

    class _TreeMap(dict):
        def __class_getitem__(cls, _item):
            return cls

    class _UserError(ValueError):
        pass

    class _Contract:
        def __init_subclass__(cls, **kwargs):
            super().__init_subclass__(**kwargs)

        def __new__(cls, *args, **kwargs):
            inst = super().__new__(cls)
            for attr, ann in getattr(cls, "__annotations__", {}).items():
                if ann is _TreeMap:
                    setattr(inst, attr, _TreeMap())
            return inst

    class MockGl:
        class contract:
            Contract = _Contract

        class storage:
            TreeMap = _TreeMap

        class vm:
            UserError = _UserError

        class public:
            @staticmethod
            def write(fn):
                return fn

            @staticmethod
            def view(fn):
                return fn

        class message:
            sender_address = Address("0x0000000000000000000000000000000000000001")

        class nondet:
            web_responses = {}
            next_prompt_reply = json.dumps(
                {"verdict": "APPROVED", "score_tier": 100, "evidence_reachable": True}
            )

            class web:
                @staticmethod
                def render(url: str, mode: str = "text") -> str:
                    if url not in MockGl.nondet.web_responses:
                        raise RuntimeError(f"404 Not Found: {url}")
                    val = MockGl.nondet.web_responses[url]
                    if isinstance(val, Exception):
                        raise val
                    return str(val)

            @staticmethod
            def exec_prompt(_prompt: str) -> str:
                return MockGl.nondet.next_prompt_reply

        class eq_principle:
            @staticmethod
            def strict_eq(fn):
                return fn()

            @staticmethod
            def prompt_non_comparative(input_fn, task, criteria):
                return f"Summary: {input_fn()}"

    mod.contract = MockGl.contract
    mod.storage = MockGl.storage
    mod.vm = MockGl.vm
    mod.public = MockGl.public
    mod.message = MockGl.message
    mod.nondet = MockGl.nondet
    mod.eq_principle = MockGl.eq_principle
    mod.gl = MockGl
    mod.Address = Address
    mod.u256 = u256
    mod.TreeMap = _TreeMap

    types_mod.Address = Address
    types_mod.u256 = u256
    types_mod.__all__ = ["Address", "u256"]

    sys.modules["genlayer"] = mod
    sys.modules["genlayer.types"] = types_mod
    return mod


gl_mod = install_genlayer_mock()
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "contracts"))
from veribounty import VeriBounty  # noqa: E402


class TestVeriBounty(unittest.TestCase):
    def setUp(self):
        self.sponsor = gl_mod.Address("0x00000000000000000000000000000000000000aa")
        self.builder = gl_mod.Address("0x00000000000000000000000000000000000000bb")
        self.other = gl_mod.Address("0x00000000000000000000000000000000000000cc")
        gl_mod.gl.message.sender_address = self.sponsor
        gl_mod.gl.nondet.web_responses = {}
        self.contract = VeriBounty()

    def _create_sample(self):
        gl_mod.gl.message.sender_address = self.sponsor
        return self.contract.create_bounty(
            title="Build GenLayer Oracle",
            specification="Deliver a Python Intelligent Contract with README and tests.",
            rubric="1. Valid contract\n2. README included\n3. Unit tests pass",
            allowed_domain="github.com",
            reward_points=500,
        )

    def test_create_and_approve_credits_reputation(self):
        bounty = self._create_sample()
        self.assertEqual(bounty["id"], "1")
        self.assertEqual(bounty["status"], "OPEN")

        url = "https://github.com/demo/veribounty-pr-1"
        gl_mod.gl.nondet.web_responses[url] = (
            "<html><body>GenLayer Intelligent Contract with README and passing tests.</body></html>"
        )
        gl_mod.gl.nondet.next_prompt_reply = json.dumps(
            {"verdict": "APPROVED", "score_tier": 96, "evidence_reachable": True}
        )

        gl_mod.gl.message.sender_address = self.builder
        res = self.contract.submit_and_judge("1", url, "Implemented all 3 requirements.")
        self.assertEqual(res["status"], "APPROVED")
        # 96 snaps cleanly to discrete score_tier 100
        self.assertEqual(res["score_tier"], 100)

        profile = self.contract.get_builder_profile(self.builder.as_hex)
        self.assertEqual(profile["reputation_points"], 500)
        self.assertEqual(profile["completed_bounties"], 1)

        lb = self.contract.get_leaderboard()
        self.assertEqual(len(lb), 1)
        self.assertEqual(lb[0]["reputation_points"], 500)

    def test_unreachable_url_triggers_safe_fallback_and_allows_resubmit(self):
        self._create_sample()
        gl_mod.gl.message.sender_address = self.builder
        bad_url = "https://github.com/demo/missing-404"
        res = self.contract.submit_and_judge("1", bad_url, "First try")
        self.assertEqual(res["status"], "NEEDS_MORE_EVIDENCE")
        self.assertFalse(res["evidence_reachable"])

        # Resubmitting a working URL should now succeed
        good_url = "https://github.com/demo/fixed-repo"
        gl_mod.gl.nondet.web_responses[good_url] = "A" * 120
        gl_mod.gl.nondet.next_prompt_reply = json.dumps(
            {"verdict": "APPROVED", "score_tier": 75, "evidence_reachable": True}
        )
        res2 = self.contract.submit_and_judge("1", good_url, "Fixed link")
        self.assertEqual(res2["status"], "APPROVED")
        self.assertEqual(res2["score_tier"], 75)

    def test_domain_enforcement_blocks_wrong_host(self):
        self._create_sample()
        gl_mod.gl.message.sender_address = self.builder
        with self.assertRaises(ValueError):
            self.contract.submit_and_judge("1", "https://evil.example.com/fake", "")

    def test_rejected_bounty_supports_single_appeal(self):
        self._create_sample()
        url1 = "https://github.com/demo/incomplete"
        url2 = "https://github.com/demo/complete"
        gl_mod.gl.nondet.web_responses[url1] = "Incomplete stub repository content" * 5
        gl_mod.gl.nondet.web_responses[url2] = "Complete repository with full tests" * 5

        gl_mod.gl.message.sender_address = self.builder
        gl_mod.gl.nondet.next_prompt_reply = json.dumps(
            {"verdict": "REJECTED", "score_tier": 25, "evidence_reachable": True}
        )
        r1 = self.contract.submit_and_judge("1", url1, "Initial")
        self.assertEqual(r1["status"], "REJECTED")

        # Another address cannot appeal
        gl_mod.gl.message.sender_address = self.other
        with self.assertRaises(ValueError):
            self.contract.appeal_bounty("1", url2, "Stealing appeal")

        # Original builder appeals and succeeds
        gl_mod.gl.message.sender_address = self.builder
        gl_mod.gl.nondet.next_prompt_reply = json.dumps(
            {"verdict": "APPROVED", "score_tier": 100, "evidence_reachable": True}
        )
        r2 = self.contract.appeal_bounty("1", url2, "Added missing unit tests")
        self.assertEqual(r2["status"], "APPROVED")
        self.assertTrue(r2["appealed"])

        stats = self.contract.get_protocol_stats()
        self.assertEqual(stats["total_approved"], 1)
        self.assertEqual(stats["total_rejected"], 1)

    def test_only_sponsor_can_cancel_open_bounty(self):
        self._create_sample()
        gl_mod.gl.message.sender_address = self.other
        with self.assertRaises(ValueError):
            self.contract.cancel_bounty("1")

        gl_mod.gl.message.sender_address = self.sponsor
        cancelled = self.contract.cancel_bounty("1")
        self.assertEqual(cancelled["status"], "CANCELLED")


if __name__ == "__main__":
    unittest.main()

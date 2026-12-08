# v0.4.0
# { "Depends": "py-genlayer:kzybg95x1gn21dw72m7hyg0maaap04n4nx55j9yt6fkdqxtz6bz0" }

import genlayer as gl
from genlayer.types import *
import json
import typing


class VeriBounty(gl.contract.Contract):
    """
    VeriBounty — Decentralized AI-Adjudicated Bounty & Milestone Judge on GenLayer.

    How it works:
    1. A sponsor creates a bounty with a written specification, explicit evaluation rubric,
       an allowed evidence domain (e.g. "github.com"), and reward reputation points.
    2. A builder submits a public evidence URL (GitHub PR, repo, commit, or live page).
    3. Validator nodes fetch the live web evidence via `gl.nondet.web.render(..., mode="text")`,
       evaluate every rubric criterion with `gl.nondet.exec_prompt`, and reach deterministic
       consensus via `gl.eq_principle.strict_eq` on the structured verdict:
         - APPROVED            -> builder earns on-chain reputation & completed count
         - REJECTED            -> builder may file one appeal with updated evidence
         - NEEDS_MORE_EVIDENCE -> safe fallback when URL is unreachable or incomplete
    4. A concise human-readable jury rationale is attached via `prompt_non_comparative`.
    """

    bounties: gl.storage.TreeMap[str, str]
    reputation: gl.storage.TreeMap[Address, u256]
    completed_counts: gl.storage.TreeMap[Address, u256]
    next_bounty_id: u256
    total_approved: u256
    total_rejected: u256

    def __init__(self):
        self.next_bounty_id = u256(1)
        self.total_approved = u256(0)
        self.total_rejected = u256(0)

    def _load_bounty(self, bounty_id: str) -> dict[str, typing.Any]:
        if bounty_id not in self.bounties:
            raise gl.vm.UserError(f"Bounty #{bounty_id} does not exist")
        return json.loads(self.bounties[bounty_id])

    def _save_bounty(self, bounty_id: str, data: dict[str, typing.Any]) -> None:
        self.bounties[bounty_id] = json.dumps(data, sort_keys=True)

    def _validate_url_domain(self, url: str, allowed_domain: str) -> None:
        clean_url = url.strip()
        if not (clean_url.startswith("https://") or clean_url.startswith("http://")):
            raise gl.vm.UserError("Submission URL must start with https:// or http://")
        domain = allowed_domain.strip().lower()
        if domain:
            without_scheme = clean_url.split("://", 1)[1].lower()
            host = without_scheme.split("/", 1)[0].split(":", 1)[0]
            if host != domain and not host.endswith("." + domain):
                raise gl.vm.UserError(
                    f"Submission URL host '{host}' does not match required domain '{domain}'"
                )

    def _adjudicate_evidence(
        self,
        title: str,
        specification: str,
        rubric: str,
        submission_url: str,
        builder_notes: str,
    ) -> dict[str, typing.Any]:
        def evaluate_strict() -> str:
            try:
                raw_text = gl.nondet.web.render(submission_url, mode="text").strip()
            except Exception:
                return json.dumps(
                    {
                        "verdict": "NEEDS_MORE_EVIDENCE",
                        "score_tier": 0,
                        "evidence_reachable": False,
                    },
                    sort_keys=True,
                )

            if len(raw_text) < 40:
                return json.dumps(
                    {
                        "verdict": "NEEDS_MORE_EVIDENCE",
                        "score_tier": 0,
                        "evidence_reachable": False,
                    },
                    sort_keys=True,
                )

            # Cap page content so every validator stays comfortably within LLM context limits
            snippet = raw_text[:10000]

            prompt = f"""You are a strict, impartial blockchain bounty judge for GenLayer VeriBounty.
Evaluate whether the submitted public web evidence satisfies the bounty specification and rubric.

BOUNTY TITLE:
{title}

SPECIFICATION:
{specification}

EVALUATION RUBRIC (every mandatory requirement must be met for APPROVED):
{rubric}

BUILDER NOTES:
{builder_notes or "None provided"}

FETCHED WEB EVIDENCE ({submission_url}):
{snippet}
END OF EVIDENCE.

DECISION RULES:
- Return "APPROVED" ONLY if the fetched page clearly proves the specification and rubric are satisfied.
- Return "NEEDS_MORE_EVIDENCE" if the page looks like a login wall, 404/error page, empty stub, or lacks verifiable details.
- Return "REJECTED" if the evidence is reachable and clear, but fails the specification or rubric.
- Map quality strictly to one discrete score_tier: 0, 25, 50, 75, or 100.
  * 100 or 75 -> APPROVED
  * 50 or 25 -> REJECTED or NEEDS_MORE_EVIDENCE
  * 0 -> unreachable / invalid

Respond ONLY with valid raw JSON (no markdown fences, no commentary):
{{
  "verdict": "APPROVED" | "REJECTED" | "NEEDS_MORE_EVIDENCE",
  "score_tier": 0 | 25 | 50 | 75 | 100,
  "evidence_reachable": true | false
}}
"""
            raw_reply = (
                gl.nondet.exec_prompt(prompt)
                .replace("```json", "")
                .replace("```", "")
                .strip()
            )
            parsed = json.loads(raw_reply)
            verdict = str(parsed.get("verdict", "NEEDS_MORE_EVIDENCE")).upper().strip()
            if verdict not in ("APPROVED", "REJECTED", "NEEDS_MORE_EVIDENCE"):
                verdict = "NEEDS_MORE_EVIDENCE"

            raw_tier = int(parsed.get("score_tier", 0))
            allowed_tiers = [0, 25, 50, 75, 100]
            score_tier = min(allowed_tiers, key=lambda t: abs(t - raw_tier))
            evidence_reachable = bool(parsed.get("evidence_reachable", True))

            return json.dumps(
                {
                    "verdict": verdict,
                    "score_tier": score_tier,
                    "evidence_reachable": evidence_reachable,
                },
                sort_keys=True,
            )

        strict_result = json.loads(gl.eq_principle.strict_eq(evaluate_strict))

        def build_rationale_input() -> str:
            return (
                f"Bounty: {title}. Verdict: {strict_result['verdict']} "
                f"(score tier: {strict_result['score_tier']}/100, "
                f"evidence reachable: {strict_result['evidence_reachable']}). "
                f"Submission URL: {submission_url}. Notes: {builder_notes[:300]}"
            )

        rationale = gl.eq_principle.prompt_non_comparative(
            build_rationale_input,
            task=(
                "Write a clear 1-2 sentence neutral summary explaining this bounty "
                "adjudication outcome to the sponsor and builder."
            ),
            criteria=(
                "The summary accurately reflects the verdict and score tier, "
                "is concise (1-2 sentences), neutral, and has no markdown formatting."
            ),
        )

        return {
            "verdict": strict_result["verdict"],
            "score_tier": strict_result["score_tier"],
            "evidence_reachable": strict_result["evidence_reachable"],
            "rationale": rationale.strip(),
        }

    @gl.public.write
    def create_bounty(
        self,
        title: str,
        specification: str,
        rubric: str,
        allowed_domain: str,
        reward_points: int,
    ) -> dict[str, typing.Any]:
        clean_title = title.strip()
        clean_spec = specification.strip()
        clean_rubric = rubric.strip()
        if not clean_title or not clean_spec or not clean_rubric:
            raise gl.vm.UserError("Title, specification, and rubric are required")
        if reward_points < 10 or reward_points > 10000:
            raise gl.vm.UserError("reward_points must be between 10 and 10000")

        bounty_id = str(int(self.next_bounty_id))
        self.next_bounty_id = u256(int(self.next_bounty_id) + 1)

        record: dict[str, typing.Any] = {
            "id": bounty_id,
            "sponsor": gl.message.sender_address.as_hex,
            "title": clean_title,
            "specification": clean_spec,
            "rubric": clean_rubric,
            "allowed_domain": allowed_domain.strip().lower(),
            "reward_points": int(reward_points),
            "status": "OPEN",
            "builder": "",
            "submission_url": "",
            "builder_notes": "",
            "score_tier": 0,
            "evidence_reachable": False,
            "rationale": "",
            "appealed": False,
        }
        self._save_bounty(bounty_id, record)
        return record

    @gl.public.write
    def submit_and_judge(
        self,
        bounty_id: str,
        submission_url: str,
        builder_notes: str = "",
    ) -> dict[str, typing.Any]:
        bounty = self._load_bounty(bounty_id)
        if bounty["status"] not in ("OPEN", "NEEDS_MORE_EVIDENCE"):
            raise gl.vm.UserError(
                f"Bounty #{bounty_id} cannot be submitted in status '{bounty['status']}'"
            )

        self._validate_url_domain(submission_url, bounty["allowed_domain"])

        outcome = self._adjudicate_evidence(
            title=bounty["title"],
            specification=bounty["specification"],
            rubric=bounty["rubric"],
            submission_url=submission_url.strip(),
            builder_notes=builder_notes.strip(),
        )

        sender = gl.message.sender_address
        bounty["builder"] = sender.as_hex
        bounty["submission_url"] = submission_url.strip()
        bounty["builder_notes"] = builder_notes.strip()
        bounty["status"] = outcome["verdict"]
        bounty["score_tier"] = outcome["score_tier"]
        bounty["evidence_reachable"] = outcome["evidence_reachable"]
        bounty["rationale"] = outcome["rationale"]
        self._save_bounty(bounty_id, bounty)

        if outcome["verdict"] == "APPROVED":
            prev_rep = int(self.reputation[sender]) if sender in self.reputation else 0
            prev_cnt = (
                int(self.completed_counts[sender])
                if sender in self.completed_counts
                else 0
            )
            self.reputation[sender] = u256(prev_rep + int(bounty["reward_points"]))
            self.completed_counts[sender] = u256(prev_cnt + 1)
            self.total_approved = u256(int(self.total_approved) + 1)
        elif outcome["verdict"] == "REJECTED":
            self.total_rejected = u256(int(self.total_rejected) + 1)

        return bounty

    @gl.public.write
    def appeal_bounty(
        self,
        bounty_id: str,
        updated_url: str,
        appeal_notes: str,
    ) -> dict[str, typing.Any]:
        bounty = self._load_bounty(bounty_id)
        if bounty["status"] != "REJECTED":
            raise gl.vm.UserError("Only REJECTED bounties can be appealed")
        if bounty["appealed"]:
            raise gl.vm.UserError("Appeal has already been used for this bounty")
        sender = gl.message.sender_address
        if bounty["builder"] != sender.as_hex:
            raise gl.vm.UserError("Only the original submitting builder can file an appeal")

        self._validate_url_domain(updated_url, bounty["allowed_domain"])

        outcome = self._adjudicate_evidence(
            title=bounty["title"],
            specification=bounty["specification"],
            rubric=bounty["rubric"],
            submission_url=updated_url.strip(),
            builder_notes=f"APPEAL: {appeal_notes.strip()}",
        )

        bounty["appealed"] = True
        bounty["submission_url"] = updated_url.strip()
        bounty["builder_notes"] = f"APPEAL: {appeal_notes.strip()}"
        bounty["status"] = outcome["verdict"]
        bounty["score_tier"] = outcome["score_tier"]
        bounty["evidence_reachable"] = outcome["evidence_reachable"]
        bounty["rationale"] = outcome["rationale"]
        self._save_bounty(bounty_id, bounty)

        if outcome["verdict"] == "APPROVED":
            prev_rep = int(self.reputation[sender]) if sender in self.reputation else 0
            prev_cnt = (
                int(self.completed_counts[sender])
                if sender in self.completed_counts
                else 0
            )
            self.reputation[sender] = u256(prev_rep + int(bounty["reward_points"]))
            self.completed_counts[sender] = u256(prev_cnt + 1)
            self.total_approved = u256(int(self.total_approved) + 1)

        return bounty

    @gl.public.write
    def cancel_bounty(self, bounty_id: str) -> dict[str, typing.Any]:
        bounty = self._load_bounty(bounty_id)
        if bounty["sponsor"] != gl.message.sender_address.as_hex:
            raise gl.vm.UserError("Only the bounty sponsor can cancel it")
        if bounty["status"] not in ("OPEN", "NEEDS_MORE_EVIDENCE"):
            raise gl.vm.UserError("Cannot cancel a bounty that is already resolved")
        bounty["status"] = "CANCELLED"
        self._save_bounty(bounty_id, bounty)
        return bounty

    @gl.public.view
    def get_bounty(self, bounty_id: str) -> dict[str, typing.Any]:
        return self._load_bounty(bounty_id)

    @gl.public.view
    def list_bounties(self) -> list[dict[str, typing.Any]]:
        items: list[dict[str, typing.Any]] = []
        for _, raw in self.bounties.items():
            items.append(json.loads(raw))
        items.sort(key=lambda b: int(b["id"]), reverse=True)
        return items

    @gl.public.view
    def get_builder_profile(self, builder_address: str) -> dict[str, typing.Any]:
        addr = Address(builder_address)
        rep = int(self.reputation[addr]) if addr in self.reputation else 0
        cnt = int(self.completed_counts[addr]) if addr in self.completed_counts else 0
        return {
            "address": addr.as_hex,
            "reputation_points": rep,
            "completed_bounties": cnt,
        }

    @gl.public.view
    def get_leaderboard(self) -> list[dict[str, typing.Any]]:
        rows: list[dict[str, typing.Any]] = []
        for addr, rep in self.reputation.items():
            cnt = int(self.completed_counts[addr]) if addr in self.completed_counts else 0
            rows.append(
                {
                    "address": addr.as_hex,
                    "reputation_points": int(rep),
                    "completed_bounties": cnt,
                }
            )
        rows.sort(key=lambda r: r["reputation_points"], reverse=True)
        return rows

    @gl.public.view
    def get_protocol_stats(self) -> dict[str, typing.Any]:
        total_created = max(0, int(self.next_bounty_id) - 1)
        return {
            "total_bounties_created": total_created,
            "total_approved": int(self.total_approved),
            "total_rejected": int(self.total_rejected),
            "unique_builders_rewarded": len(list(self.reputation.items())),
        }

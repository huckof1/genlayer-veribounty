# VeriBounty — Decentralized AI-Adjudicated Bounty & Milestone Judge on GenLayer

**VeriBounty** is an Intelligent Contract and dApp built for **GenLayer** that automates qualitative bounty, grant-milestone, and freelance-deliverable verification directly on-chain.

Instead of relying on centralized human committees or brittle deterministic scripts, VeriBounty uses GenLayer's **Equivalence Principle** to fetch live public web evidence (such as a GitHub repository, PR, or live webpage), evaluate every requirement against an explicit natural-language rubric using validator LLMs, and settle on-chain state & builder reputation automatically.

---

## Why Only GenLayer Can Run VeriBounty

Traditional EVM smart contracts cannot open a GitHub URL, read a README or pull request, and judge whether qualitative criteria were satisfied. VeriBounty demonstrates GenLayer's unique capabilities:

1. **Live Web Evidence Retrieval (`gl.nondet.web.render(..., mode="text")`)** — Validators fetch and extract clean text from the builder's submitted URL directly inside the non-deterministic block with host-domain validation and safe context capping (`10,000` chars).
2. **Two-Stage Equivalence Principle Pattern**:
   - **Stage 1 (`gl.eq_principle.strict_eq`)** — Enforces exact multi-validator agreement on the binding outcome:
     - `verdict`: `"APPROVED"` | `"REJECTED"` | `"NEEDS_MORE_EVIDENCE"`
     - `score_tier`: snapped to discrete buckets (`0 | 25 | 50 | 75 | 100`) so different LLM validators reliably converge instead of disagreeing on arbitrary integers like `86` vs `88`.
     - `evidence_reachable`: boolean.
   - **Stage 2 (`gl.eq_principle.prompt_non_comparative`)** — Generates a concise, neutral 1–2 sentence jury rationale explaining the verdict to both sponsor and builder.
3. **Graceful Unreachable-Evidence Fallback** — If the submitted URL returns HTTP 404, times out, or returns an empty stub (`< 40` bytes), the contract transitions safely to `NEEDS_MORE_EVIDENCE` instead of bricking the bounty, letting the builder resubmit a working link.
4. **Structured Appeal Flow & On-Chain Consequences**:
   - `APPROVED` permanently credits on-chain reputation (`TreeMap[Address, u256]`) and increments completed counts, driving a live on-chain leaderboard.
   - `REJECTED` grants the original submitting builder **one** structured appeal (`appeal_bounty`) with updated evidence.
   - Only the original sponsor can cancel an unresolved bounty (`cancel_bounty`).

---

## Project Structure

```text
genlayer-veribounty/
├── contracts/
│   └── veribounty.py          # GenLayer Python Intelligent Contract
├── frontend/
│   └── index.html             # Zero-dependency Web3 dApp UI (Live Config + Interactive Sandbox)
├── tests/
│   └── test_veribounty.py     # Unit tests covering all state transitions & fallbacks
└── README.md
```

---

## Live Deployment (GenLayer Studio v0.123.7 / `py-genlayer v0.4.0`)

- **Contract Address:** `0x7E411701B9D4a22F900dc2FBb85B4Ae47e1f4006`
- **Studio Explorer:** https://explorer-studio.genlayer.com/address/0x7E411701B9D4a22F900dc2FBb85B4Ae47e1f4006
- **Deploy Transaction (`ACCEPTED`, Full Consensus):** `0x7aa739f455ea07da2dc1ebdbca4a21e71bd590f1efc9ccfb4a624fd20e5fd1b9`

---

## Quick Deploy in GenLayer Studio (2 Minutes)

1. Open [GenLayer Studio](https://studio.genlayer.com/).
2. Create a new contract file named `veribounty.py` and paste the contents of `contracts/veribounty.py`.
3. Click **Deploy** (no constructor arguments required).
4. Test the full flow in the Studio **Write / Read** panel:
   - Call `create_bounty`:
     - `title`: `"Build a GenLayer Intelligent Contract"`
     - `specification`: `"Publish a public GitHub repo with a GenLayer contract and README."`
     - `rubric`: `"1. Contains Python contract using genlayer\n2. Explains Equivalence Principle\n3. Has clear README"`
     - `allowed_domain`: `"github.com"`
     - `reward_points`: `500`
   - Call `submit_and_judge`:
     - `bounty_id`: `"1"`
     - `submission_url`: `"https://github.com/genlayerlabs/genlayer-project-boilerplate"`
     - `builder_notes`: `"Public boilerplate repo with contract & README"`
   - Call `get_bounty("1")`, `get_leaderboard()`, and `get_protocol_stats()` to inspect the consensus verdict, jury rationale, and credited reputation.

---

## Running Unit Tests Locally

```bash
python3 -m unittest -v tests/test_veribounty.py
```

All 5 test suites verify:
- Bounty creation, `APPROVED` consensus, score-tier snapping, and on-chain reputation crediting.
- Safe `NEEDS_MORE_EVIDENCE` fallback on unreachable URLs + resubmission recovery.
- Domain allowlist enforcement rejecting spoofed hosts.
- Single-appeal enforcement (original builder only) after `REJECTED`.
- Sponsor-only `cancel_bounty` access control.

---

## Running the Frontend dApp

Open `frontend/index.html` directly in any modern browser (no build step required):
- Paste your deployed contract address from GenLayer Studio / Testnet Clarke (`Chain ID 4221`) in the top bar, or test immediately using the built-in Interactive Sandbox mode.

---

## License

MIT

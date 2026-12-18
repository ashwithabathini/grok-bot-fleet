# Grok Bot Fleet: a tiny rebuild of the specialist-bots-plus-ops-bot pattern

Built by Ashwitha Bathini. Collaborator: Shajahan Mohammed — engineering review and validation.

**Synthetic simulation.** Every number in this repo comes from a seeded,
deterministic simulator with invented task and cost parameters. No live
LLMs, no real agents, no SpaceXAI data. SpaceXAI's production claims
below are theirs and are not reproduced here.

## The original

Lingxi Li, a SpaceXAI engineer building Grok Bot, described the system in
"Grok Bot for Engineering" (X essay, Aug 31–Sep 1, 2026; guide at
https://grok.com/guides/bot/grok-bot-for-engineering). Verified claims
from the original, attributed to Li and SpaceXAI:

- Five engineer bots with narrow ownership: Baltata (mobile shared layer
  and iOS), Shaoruru (Desktop client and CI/CD), Hogan (infrastructure
  and unclear-ownership issues), Craig (Android), Quill (the harness).
  They perform best focused on a single domain.
- Every bot can create Cursor cloud agents, read transcripts, review
  proofs attached to PRs, and send follow-ups or interrupt runs. The key
  to keeping the team running is a complete feedback loop (screenshots
  verified multimodally, pushback when the result does not match).
- A shared Notion database acts as memory beyond the context limit.
  Every 30 minutes each bot reviews it and checks every PR for Bugbot or
  security findings, failing CI, and merge conflicts.
- Before Grok Bot, Li could manually manage 15 cloud agents at a time;
  the fleet now manages more than 200 simultaneously (their figure).
- Jenny, the head of operations and the only bot that does not write
  code, meets 1:1 with every bot at 5 a.m. daily. When a bot makes a
  mistake, Jenny runs root-cause analysis and a postmortem, updates the
  playbook, and announces the change so the same mistake does not happen
  twice. She also onboards new bots.
- Nightly 3 a.m. audits, and a P0 mode that polls transcripts every
  five minutes and, in Li's words, burns tokens much faster.

## The tiny version

A seeded simulation of the mechanism, at toy scale:

- 5 domains, each with 3 recurring pitfall mistake modes. One pitfall is
  fleet-wide (the same lesson applies in every domain), the rest are
  domain-specific. 30 rounds, 40 tasks per round, 20 seeds.
- Six fleet configurations, pre-registered before running:
  generalists with no memory; specialists with no postmortem;
  specialists whose lessons are written but never retrieved
  (write-only ablation); specialists with private lessons (only the bot
  that erred learns); specialists with shared memory (every bot
  retrieves lessons before a task, budgeted and domain-targeted);
  generalists with shared memory.
- A consulted lesson prevents a repeat with probability 0.75. Failures
  retry once (the feedback loop); a second failure needs a human
  supervisor intervention, which is the throughput bottleneck.
- Costs are synthetic token units: specialists cheaper per task
  (focused context), retrieval costs a little per lesson, postmortems
  cost per lesson, and the ops loop has a fixed daily cost (the 5 a.m.
  1:1s).

## Results (synthetic, 20 seeds, mean ± 95% CI half-width)

| Fleet | Success rate | Repeated-mistake rate | Supervisor interventions / 1,000 tasks | Cost / completed task |
|---|---|---|---|---|
| Generalists, no memory | 0.9324 ± 0.0039 | 0.9665 | 67.6 | 1898 |
| Specialists, no postmortem | 0.9789 ± 0.0014 | 0.9396 | 21.1 | 1048 |
| Specialists, lessons written, never retrieved | 0.9789 ± 0.0014 | 0.9396 | 21.1 | 1089 |
| Specialists, private lessons | 0.9969 ± 0.0006 | 0.5000 | 3.1 | 1095 |
| Specialists, shared memory | 0.9979 ± 0.0006 | 0.3433 | 2.1 | 1094 |
| Generalists, shared memory | 0.9933 ± 0.0007 | 0.6047 | 6.7 | 1667 |

![Supervisor interventions per 1,000 tasks](results/interventions_chart.svg)

What the run showed, in this synthetic model:

- Specialization alone cut supervisor interventions about 3x versus
  generalists (21.1 vs 67.6 per 1,000 tasks) and nearly halved cost per
  completed task, because focused agents fail less and cost less per
  attempt. But without a postmortem loop, 94% of the failures that
  remained were repeats of pitfalls the fleet had already hit.
- Writing lessons down changed nothing by itself. The write-only
  ablation is identical to no postmortem on success and repeats, at
  slightly higher cost. The value is in retrieval, not in the writing.
- Private lessons (each bot learns only from its own mistakes) cut
  interventions to 3.1 per 1,000 tasks. Shared memory cut them further
  to 2.1 and dropped the repeated-mistake rate from 0.50 to 0.34,
  because the fleet-wide pitfall's lesson propagates to bots that have
  not hit it yet. That gap is the measurable form of Jenny's
  "announce the change to the team" step.
- Shared memory also rescued the generalist fleet (interventions 67.6
  to 6.7), but generalists stayed far more expensive per completed
  task (1667 vs 1094): memory fixes repeats, not unfocused context.
- Retrieval budget mattered up to the size of a domain's lesson set.
  Success rose 0.9789 (budget 0) to 0.9858 (1), 0.9918 (2), 0.9979 (3),
  then flattened at 5, while cost per completed task moved only from
  1089 to 1094. A small, targeted retrieval budget captured nearly all
  of the benefit in this model.
- By the last 5 rounds, the shared-memory specialist fleet succeeded on
  99.9% of tasks with a repeated-mistake rate of 0.04, versus 97.7%
  and 0.60 with no postmortem loop.

## Honest limits

- This is a mechanism toy. Base success rates, pitfall structure, the
  0.75 lesson-prevention probability, and all token costs are invented
  parameters, chosen so the mechanisms are visible. The direction of
  the effects follows from those parameters; the sizes do not transfer
  to real fleets.
- Nothing here measures real LLM agents, real code quality, or
  SpaceXAI's system. Their 200+ agent figure and PR counts are their
  internal claims, not reproduced.
- The model has no task difficulty drift, no lesson staleness, no
  conflicting lessons, and no cost for wrong lessons. A real playbook
  can mislead; this one cannot.
- One specialist per domain makes private and shared memory closer than
  they would be in a fleet with several bots per domain, where shared
  memory should help more.

## How to run

```bash
pip install -r requirements.txt
python run_experiment.py   # writes results/summary.json
python -m pytest -q        # 6 tests
```

Full numbers: `results/summary.json`. Simulation code: `src/fleet.py`.

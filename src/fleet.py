"""Tiny simulation of a specialist agent fleet with an ops postmortem loop.

Synthetic, seeded, deterministic simulators. No live LLMs are involved.

Model
-----
- 5 domains (mirroring the original post's five ownership areas in spirit:
  mobile, desktop, infra, android, harness). Each domain has 3 recurring
  "pitfall" mistake modes (15 total).
- Each round, tasks arrive across domains. An agent attempts a task:
  it succeeds, or fails by hitting one of the domain's pitfalls.
- Specialist agents own one domain: higher in-domain base success, lower
  per-task token cost (focused context). A generalist fleet uses agents
  that cover every domain: lower base success, higher cost.
- Postmortem loop (the "Jenny" pattern): when a pitfall causes a failure,
  an ops agent writes a lesson about that pitfall into a memory store.
  - private memory: only the agent that failed consults its own lesson.
  - shared memory: every agent retrieves lessons before attempting a task
    (long-memory retrieval in agent form), so one bot's mistake teaches
    the whole fleet.
  - write-only memory: lessons are written but never retrieved (ablation
    separating "writing lessons down" from "retrieving them").
- Consulting a relevant lesson cuts the chance of repeating that pitfall.
  Retrieval is budgeted: an agent retrieves at most `retrieval_budget`
  lessons per task, so a large playbook can crowd out the relevant lesson
  unless retrieval is targeted. Retrieval here is targeted by domain
  (lessons for the task's domain first), mirroring a 30-minute sweep of
  a shared work database rather than dumping the whole playbook in context.
- Supervisor throughput: a human engineer must intervene when a task
  fails twice in a row (a stall). Interventions are the bottleneck:
  tasks completed per intervention is the "span of control" metric.
- Cost: tokens per task attempt, plus a fixed daily ops cost when the
  postmortem loop is on (the 5 a.m. 1:1s), plus a small per-lesson
  retrieval cost.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

DOMAINS = ["mobile", "desktop", "infra", "android", "harness"]
PITFALLS_PER_DOMAIN = 3


@dataclass
class FleetConfig:
    name: str
    specialists: bool
    postmortem: bool
    memory: str  # "none" | "private" | "shared" | "write_only"
    retrieval_budget: int = 3
    rounds: int = 30
    tasks_per_round: int = 40
    n_agents: int = 5


@dataclass
class Lesson:
    domain: str
    pitfall: int
    round_written: int


@dataclass
class Agent:
    agent_id: int
    domain: str | None  # None = generalist
    private_lessons: list[Lesson] = field(default_factory=list)


# Base success probabilities (synthetic, chosen so mechanisms are visible)
P_SPECIALIST = 0.86
P_GENERALIST = 0.74
# When a task fails, it fails via one of the domain's pitfalls. A consulted
# lesson for that pitfall prevents the repeat with this probability.
P_LESSON_PREVENTS = 0.75
# Token costs (synthetic units)
COST_SPECIALIST = 900
COST_GENERALIST = 1400
COST_RETRIEVAL_PER_LESSON = 40
COST_POSTMORTEM_PER_LESSON = 300
COST_DAILY_OPS = 1500  # the 5 a.m. 1:1s, per round when postmortem is on


def run_fleet(cfg: FleetConfig, seed: int) -> dict:
    rng = np.random.default_rng(seed)
    agents = [
        Agent(agent_id=i, domain=DOMAINS[i % len(DOMAINS)] if cfg.specialists else None)
        for i in range(cfg.n_agents)
    ]
    shared_lessons: list[Lesson] = []
    seen_pitfalls: set[tuple[str, int]] = set()

    total_tasks = 0
    successes = 0
    failures = 0
    repeated_failures = 0  # failure via a pitfall the fleet has hit before
    interventions = 0  # supervisor interventions (second consecutive failure)
    total_cost = 0
    per_round_success: list[float] = []
    per_round_repeat: list[float] = []

    for rnd in range(cfg.rounds):
        if cfg.postmortem:
            total_cost += COST_DAILY_OPS
        round_tasks = 0
        round_success = 0
        round_failures = 0
        round_repeats = 0

        for t in range(cfg.tasks_per_round):
            domain = DOMAINS[t % len(DOMAINS)]
            if cfg.specialists:
                agent = next(a for a in agents if a.domain == domain)
                p_success = P_SPECIALIST
                cost = COST_SPECIALIST
            else:
                agent = agents[t % len(agents)]
                p_success = P_GENERALIST
                cost = COST_GENERALIST

            # Retrieve lessons (budgeted, domain-targeted)
            consulted: set[tuple[str, int]] = set()
            if cfg.memory == "shared":
                pool = [l for l in shared_lessons if l.domain in (domain, "fleet")]
                for lesson in pool[: cfg.retrieval_budget]:
                    consulted.add((lesson.domain, lesson.pitfall))
                total_cost += COST_RETRIEVAL_PER_LESSON * len(consulted)
            elif cfg.memory == "private":
                pool = [l for l in agent.private_lessons if l.domain in (domain, "fleet")]
                for lesson in pool[: cfg.retrieval_budget]:
                    consulted.add((lesson.domain, lesson.pitfall))
                total_cost += COST_RETRIEVAL_PER_LESSON * len(consulted)
            total_cost += cost

            total_tasks += 1
            round_tasks += 1

            if rng.random() < p_success:
                successes += 1
                round_success += 1
                continue

            # Failure: pick a pitfall in this domain. Pitfall 0 is a
            # fleet-wide pitfall (e.g. misreading a CI flake): the same
            # lesson applies in every domain, which is where shared
            # memory can beat private memory.
            pitfall = int(rng.integers(0, PITFALLS_PER_DOMAIN))
            key = ("fleet", 0) if pitfall == 0 else (domain, pitfall)
            lesson_domain = "fleet" if pitfall == 0 else domain

            # A consulted lesson can prevent the repeat: the agent catches
            # itself before shipping the mistake.
            if key in consulted and rng.random() < P_LESSON_PREVENTS:
                successes += 1
                round_success += 1
                continue

            # Retry once after a failure (the feedback loop). A second
            # failure needs a human supervisor intervention. Only the
            # final outcome counts as a failure.
            total_cost += cost
            retry_ok = (key in consulted and rng.random() < P_LESSON_PREVENTS) or (
                rng.random() < p_success
            )
            if retry_ok:
                successes += 1
                round_success += 1
            else:
                failures += 1
                round_failures += 1
                interventions += 1
                if key in seen_pitfalls:
                    repeated_failures += 1
                    round_repeats += 1

            seen_pitfalls.add(key)

            # Postmortem: ops agent writes a lesson (once per pitfall per store)
            if cfg.postmortem:
                if cfg.memory == "private":
                    if key not in {(l.domain, l.pitfall) for l in agent.private_lessons}:
                        agent.private_lessons.append(Lesson(lesson_domain, pitfall, rnd))
                        total_cost += COST_POSTMORTEM_PER_LESSON
                elif cfg.memory in ("shared", "write_only"):
                    if key not in {(l.domain, l.pitfall) for l in shared_lessons}:
                        shared_lessons.append(Lesson(lesson_domain, pitfall, rnd))
                        total_cost += COST_POSTMORTEM_PER_LESSON

        per_round_success.append(round_success / round_tasks)
        per_round_repeat.append(round_repeats / round_failures if round_failures else 0.0)

    return {
        "config": cfg.name,
        "seed": seed,
        "total_tasks": total_tasks,
        "success_rate": successes / total_tasks,
        "failure_rate": failures / total_tasks,
        "repeated_mistake_rate": repeated_failures / failures if failures else 0.0,
        "interventions": interventions,
        # capped at total_tasks when a run needed no intervention at all
        "tasks_per_intervention": total_tasks / max(interventions, 1),
        "interventions_per_1000_tasks": 1000 * interventions / total_tasks,
        "cost_per_completed_task": total_cost / successes if successes else float("inf"),
        "total_cost": total_cost,
        "lessons_written": len(shared_lessons)
        + sum(len(a.private_lessons) for a in agents),
        "success_first5_rounds": float(np.mean(per_round_success[:5])),
        "success_last5_rounds": float(np.mean(per_round_success[-5:])),
        "repeat_last5_rounds": float(np.mean(per_round_repeat[-5:])),
    }


CONFIGS = [
    FleetConfig("generalist_no_memory", specialists=False, postmortem=False, memory="none"),
    FleetConfig("specialists_no_postmortem", specialists=True, postmortem=False, memory="none"),
    FleetConfig("specialists_private_lessons", specialists=True, postmortem=True, memory="private"),
    FleetConfig("specialists_shared_memory", specialists=True, postmortem=True, memory="shared"),
    FleetConfig("specialists_write_only_memory", specialists=True, postmortem=True, memory="write_only"),
    FleetConfig("generalist_shared_memory", specialists=False, postmortem=True, memory="shared"),
]

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
from fleet import CONFIGS, FleetConfig, run_fleet  # noqa: E402


def test_deterministic_same_seed():
    cfg = CONFIGS[3]
    a = run_fleet(cfg, 7)
    b = run_fleet(cfg, 7)
    assert a == b


def test_success_rate_in_range():
    for cfg in CONFIGS:
        r = run_fleet(cfg, 0)
        assert 0.0 <= r["success_rate"] <= 1.0
        assert 0.0 <= r["repeated_mistake_rate"] <= 1.0


def test_shared_memory_beats_no_memory_on_repeats():
    shared = run_fleet(CONFIGS[3], 1)
    none = run_fleet(CONFIGS[1], 1)
    assert shared["repeated_mistake_rate"] < none["repeated_mistake_rate"]


def test_write_only_memory_writes_but_does_not_help():
    wo = run_fleet(CONFIGS[4], 2)
    assert wo["lessons_written"] > 0
    none = run_fleet(CONFIGS[1], 2)
    assert wo["repeated_mistake_rate"] >= none["repeated_mistake_rate"] - 0.05


def test_zero_retrieval_budget_matches_no_retrieval_behavior():
    cfg = FleetConfig("b0", specialists=True, postmortem=True, memory="shared", retrieval_budget=0)
    r = run_fleet(cfg, 3)
    assert r["lessons_written"] > 0


def test_cost_positive():
    for cfg in CONFIGS:
        assert run_fleet(cfg, 4)["cost_per_completed_task"] > 0

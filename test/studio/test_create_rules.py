"""Rules of the Home page: pure, no engine needed."""

from app.studio.create.rules import Readiness, make_plan, round_seconds

ALL_READY = {
    "local": Readiness(True, True),
    "review": Readiness(True, True),
    "creative": Readiness(True, True),
    "sitcom": Readiness(True, False),
    "stock": Readiness(True, False),
}


def test_auto_prefers_creative_when_ready():
    plan = make_plan("auto", 30, "9:16", 1, ALL_READY)
    assert plan.style == "creative"
    assert plan.engine == "creative"
    assert "Phim hoạt hình AI" in plan.reason
    assert plan.problems == []


def test_auto_falls_back_to_local_when_creative_is_not_ready():
    ready = dict(ALL_READY, creative=Readiness(False, True, "Chưa có bộ viết."))
    plan = make_plan("auto", 30, "9:16", 1, ready)
    assert plan.style == "local"
    assert "Studio Việt" in plan.reason


def test_auto_with_nothing_ready_blocks_with_a_problem():
    ready = {k: Readiness(False, v.wired, "thiếu") for k, v in ALL_READY.items()}
    plan = make_plan("auto", 30, "9:16", 1, ready)
    assert plan.engine == "none"
    assert plan.problems


def test_unwired_style_is_a_blocking_problem_not_a_fake_start():
    plan = make_plan("sitcom", 30, "9:16", 1, ALL_READY)
    assert plan.problems and "chưa được nối" in plan.problems[0]


def test_studio_viet_cannot_do_square_and_says_so():
    plan = make_plan("local", 30, "1:1", 1, ALL_READY)
    assert plan.ratio == "9:16"
    assert any("9:16" in line for line in plan.adjustments)


def test_seconds_round_to_the_step_and_are_reported():
    plan = make_plan("creative", 32, "9:16", 1, ALL_READY)
    assert plan.seconds == 30
    assert plan.adjustments and "30 giây" in plan.adjustments[0]


def test_round_seconds_clamps_to_range():
    assert round_seconds(5) == 15
    assert round_seconds(200) == 90
    assert round_seconds(45) == 45


def test_several_videos_only_natively_for_creative():
    plan = make_plan("local", 30, "9:16", 3, ALL_READY)
    assert plan.count == 1
    assert plan.warnings
    assert make_plan("creative", 30, "9:16", 3, ALL_READY).count == 3

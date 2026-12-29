"""Rules of the Home page: pure, no engine needed."""

from app.studio.create.rules import Problem, Readiness, VoicePick, make_plan, round_seconds

ALL_READY = {
    "local": Readiness(True, True),
    "review": Readiness(True, True),
    "creative": Readiness(True, True),
    "sitcom": Readiness(True, True),
    "stock": Readiness(True, True),
}
VOICE = VoicePick(id="Ly", name="Ly", how="default")


def test_auto_prefers_creative_when_ready():
    plan = make_plan("auto", 30, "9:16", 1, ALL_READY)
    assert plan.style == "creative"
    assert plan.engine == "creative"
    assert "Phim hoạt hình AI" in plan.reason
    assert plan.problems == []


def test_auto_falls_back_to_local_then_stock():
    no_creative = dict(ALL_READY, creative=Readiness(False, True, "Chưa có bộ viết.", "/settings/llm"))
    assert make_plan("auto", 30, "9:16", 1, no_creative, voice=VOICE).style == "local"
    no_local = dict(no_creative, local=Readiness(False, True, "Chưa cài giọng.", "/settings/tts"))
    plan = make_plan("auto", 30, "9:16", 1, no_local, voice=VOICE)
    assert plan.style == "stock"
    assert "kho mạng" in plan.reason


def test_auto_with_nothing_ready_names_one_fix_with_its_link():
    ready = {
        "local": Readiness(False, True, "Chưa cài giọng đọc tiếng Việt VieNeu.", "/settings/tts"),
        "creative": Readiness(False, True, "Chưa có khóa.", "/settings/llm"),
        "stock": Readiness(False, True, "Chưa có khóa cho Pexels.", "/settings/material?provider=pexels"),
        "review": Readiness(False, True, "x"),
        "sitcom": Readiness(False, True, "y"),
    }
    plan = make_plan("auto", 30, "9:16", 1, ready)
    assert plan.engine == "none"
    assert len(plan.problems) == 1
    assert plan.problems[0] == Problem("Chưa cài giọng đọc tiếng Việt VieNeu.", "/settings/tts")


def test_unwired_style_is_a_blocking_problem_not_a_fake_start():
    ready = dict(ALL_READY, sitcom=Readiness(True, False))
    plan = make_plan("sitcom", 30, "9:16", 1, ready)
    assert plan.problems and "chưa được nối" in plan.problems[0].message


def test_missing_style_carries_its_settings_link():
    ready = dict(ALL_READY, creative=Readiness(False, True, "Kimi API chưa có khóa API", "/settings/llm"))
    plan = make_plan("creative", 30, "9:16", 1, ready)
    assert plan.problems == [Problem("Kimi API chưa có khóa API", "/settings/llm")]


def test_studio_viet_cannot_do_square_and_says_so():
    plan = make_plan("local", 30, "1:1", 1, ALL_READY, voice=VOICE)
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


def test_several_videos_are_a_batch_for_creative_local_sitcom_and_stock():
    plan = make_plan("local", 30, "9:16", 3, ALL_READY, voice=VOICE)
    assert plan.count == 3 and plan.warnings  # the warning says that ideas come first
    assert make_plan("creative", 30, "9:16", 3, ALL_READY).count == 3
    assert make_plan("sitcom", 30, "9:16", 3, ALL_READY).count == 3
    review = make_plan("review", 30, "9:16", 3, ALL_READY, voice=VOICE)
    assert review.count == 1 and review.warnings  # review stays one video at a time


def test_pasted_script_is_used_by_studio_viet_and_its_length_follows_the_lines():
    plan = make_plan("local", 30, "9:16", 1, ALL_READY, script="a\nb\nc\nd", script_lines=4, voice=VOICE)
    assert plan.script_used is True
    assert plan.seconds == 20
    assert any("4 dòng" in line for line in plan.adjustments)


def test_pasted_script_is_said_to_be_unused_by_writing_styles():
    plan = make_plan("creative", 30, "9:16", 1, ALL_READY, script="a\nb\nc", script_lines=3)
    assert plan.script_used is False
    assert any("không được dùng" in w for w in plan.warnings)


def test_auto_with_a_script_prefers_studio_viet():
    plan = make_plan("auto", 30, "9:16", 1, ALL_READY, script="a\nb\nc\nd\ne\nf", script_lines=6, voice=VOICE)
    assert plan.style == "local"
    assert plan.script_used is True


def test_script_problems_block_the_start():
    plan = make_plan("local", 30, "9:16", 1, ALL_READY, script="x", script_lines=1,
                     script_problems=["Cần 6 dòng lời đọc"], voice=VOICE)
    assert plan.problems[0].message == "Cần 6 dòng lời đọc"


def test_missing_voice_blocks_studio_viet_and_stock_with_the_voice_link():
    no_voice = VoicePick(problem=Problem("Chưa cài giọng.", "/settings/tts"))
    assert make_plan("local", 30, "9:16", 1, ALL_READY, voice=no_voice).problems == [Problem("Chưa cài giọng.", "/settings/tts")]
    assert make_plan("stock", 30, "9:16", 1, ALL_READY, voice=no_voice).problems


def test_review_is_its_own_style_and_names_itself():
    plan = make_plan("review", 30, "9:16", 1, ALL_READY, voice=VOICE)
    assert plan.style == "review" and plan.engine == "review"
    assert "Review phim" in plan.reason

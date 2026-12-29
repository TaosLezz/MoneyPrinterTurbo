"""Publishing state and remote ids of a classic task reach the job contract (audit C-146, C-148, C-150)."""

from app.studio.engines.classic import _publishing, _remote_ids


def test_no_cross_post_means_no_publishing_block():
    assert _publishing({"task_id": "x"}) is None


def test_failed_cross_post_keeps_per_video_results_and_error():
    task = {
        "cross_post_state": "failed",
        "cross_post_error": "rate limited",
        "cross_post_results": [
            {"video_index": 1, "success": True, "request_id": "r1"},
            {"video_index": 2, "success": False, "error": "rate limited", "request_id": "r2"},
            {"video_index": 3, "status": "processing", "request_id": "r3"},
        ],
    }
    publishing = _publishing(task)
    assert publishing is not None
    assert publishing.state == "failed"
    assert publishing.error == "rate limited"
    assert [r.status for r in publishing.results] == ["success", "failed", "processing"]
    assert [r.request_id for r in publishing.results] == ["r1", "r2", "r3"]


def test_unknown_cross_post_state_is_ignored():
    assert _publishing({"cross_post_state": "weird"}) is None


def test_remote_ids_only_for_known_non_empty_keys():
    task = {"useapi_job_id": " job-42 ", "ofox_task_id": "", "unrelated": "x"}
    assert [(r.label, r.value) for r in _remote_ids(task)] == [("useapi.net", "job-42")]

"""Connection checks of the background-music services that cost nothing (old bgm_panel.py).

Only checks that the old page makes and that do not use generation credits:
- Sonilo: the list of services (GET), no music is made.
- ElevenLabs music: the subscription (GET) of the shared ElevenLabs key; no music is made.
- useapi.net music: the account count of the selected service (no credits).
A check that would cost something has no entry here, so the screen shows no button for it.
Messages are Vietnamese and never carry a key, header or raw engine text.
"""

from dataclasses import dataclass
from typing import Callable

from app.studio.errors import StudioError


@dataclass(frozen=True)
class CheckResult:
    ok: bool
    message: str


def _sonilo() -> CheckResult:
    from app.services import sonilo

    if not sonilo.get_api_key():
        return CheckResult(False, "Nhập khóa API Sonilo trước khi kiểm tra.")
    try:
        sonilo.test_connection()
    except sonilo.SoniloError:
        return CheckResult(False, "Không kết nối được tới Sonilo. Kiểm tra khóa API và mạng, rồi thử lại.")
    return CheckResult(True, "Kết nối Sonilo thành công.")


def _elevenlabs_music() -> CheckResult:
    from app.services import elevenlabs_music

    if not elevenlabs_music.get_api_key():
        return CheckResult(False, "Nhập khóa API ElevenLabs trước khi kiểm tra.")
    try:
        elevenlabs_music.test_connection()
    except elevenlabs_music.ElevenLabsPaidPlanRequiredError:
        return CheckResult(False, "Tài khoản ElevenLabs đang ở gói miễn phí. Nhạc cần gói trả phí.")
    except elevenlabs_music.ElevenLabsMusicError:
        return CheckResult(False, "Không kiểm tra được tài khoản ElevenLabs. Kiểm tra khóa API, rồi thử lại.")
    return CheckResult(True, "Tài khoản ElevenLabs đã được kiểm tra. Quyền truy cập nhạc sẽ được xác nhận khi tạo nhạc.")


def _useapi_music() -> CheckResult:
    from app.services import useapi_music

    try:
        count = useapi_music.test_connection(None)
    except useapi_music.UseAPIMusicError:
        return CheckResult(False, "Không kiểm tra được useapi.net. Kiểm tra mã truy cập và mạng, rồi thử lại.")
    return CheckResult(True, f"Đã kết nối useapi.net, {count} tài khoản sẵn sàng.")


CHECKS: dict[str, Callable[[], CheckResult]] = {
    "sonilo": _sonilo,
    "elevenlabs_music": _elevenlabs_music,
    "useapi_music": _useapi_music,
}


def run(check_id: str) -> CheckResult:
    fn = CHECKS.get(check_id)
    if fn is None:
        raise StudioError(404, "unknown_check", "Không có kiểm tra này.", "Tải lại trang cài đặt.")
    return fn()

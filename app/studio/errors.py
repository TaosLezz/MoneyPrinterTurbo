"""One error shape for the Studio API: what went wrong and what the user can do."""


class StudioError(Exception):
    """An expected failure, told in Vietnamese for the person at the screen.

    ``code`` is stable and in English: the web app branches on it, never on the text.
    ``message`` and ``hint`` must not contain keys, tokens or absolute paths.
    """

    def __init__(self, status: int, code: str, message: str, hint: str = ""):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.hint = hint


def not_found(what: str = "mục này") -> StudioError:
    return StudioError(404, "not_found", f"Không tìm thấy {what}.")


def busy(message: str = "Máy đang bận dựng một video khác.") -> StudioError:
    return StudioError(409, "busy", message, "Đợi lượt đang chạy xong hoặc dừng nó trong Hàng đợi.")


def unavailable(code: str, message: str, hint: str = "") -> StudioError:
    """A model, a tool or a key that this machine does not have."""
    return StudioError(424, code, message, hint)

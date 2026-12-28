"""Explicit writer routing. API jobs do not require a local Ollama server."""

import json, os, re, urllib.request, urllib.error, urllib.parse
from collections import Counter
import numpy as np


def codex():
    return os.getenv("MPT_VN_WRITER") == "codex"


def external():
    return codex() or os.getenv("MPT_VN_WRITER") == "openai"


def endpoint(base):
    u = urllib.parse.urlsplit(base.strip())
    local = u.hostname in {"localhost", "127.0.0.1", "::1"}
    if (
        not u.hostname
        or u.username
        or u.password
        or u.query
        or u.fragment
        or (u.scheme != "https" and not (local and u.scheme == "http"))
    ):
        raise ValueError(
            "Base URL cần HTTPS hoặc HTTP cục bộ, không chứa khóa, tham số hay thông tin đăng nhập."
        )
    path = u.path.rstrip("/")
    if not path.endswith("/chat/completions"):
        path = (path or "/v1") + "/chat/completions"
    return urllib.parse.urlunsplit((u.scheme, u.netloc, path, "", ""))


def identity():
    if codex():
        return "codex-cli"
    if not external():
        return "ollama"
    return (
        "openai",
        endpoint(os.environ["MPT_VN_BASE_URL"]),
        os.environ["MPT_VN_MODEL"],
    )


class Direct(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def strict_schema(schema):
    result = dict(schema)
    if "properties" in schema:
        result.update(
            additionalProperties=False,
            required=list(schema["properties"]),
            properties={k: strict_schema(v) for k, v in schema["properties"].items()},
        )
    if "items" in schema:
        result["items"] = strict_schema(schema["items"])
    return result


def complete(prompt, schema):
    if codex():
        import time
        import subprocess
        from .direction import codex_json

        if os.getenv("MPT_VN_CODEX_CONFIRMED") != "1":
            raise ValueError("Cần xác nhận sử dụng Codex CLI.")
        start = time.perf_counter()
        try:
            data = codex_json(
                "Chỉ viết nội dung JSON, không gọi công cụ. Dùng mảng rỗng cho edits nếu không có lỗi. "
                + prompt, strict_schema(schema)
            )
            if not isinstance(data, dict) or not data:
                raise ValueError()
        except (OSError, ValueError, subprocess.SubprocessError):
            raise RuntimeError("Codex CLI chưa trả về JSON hợp lệ. Kiểm tra cài đặt, đăng nhập và hạn mức.") from None
        print(f"TIME codex {time.perf_counter()-start:.3f}s", flush=True)
        return {"response": json.dumps(data, ensure_ascii=False)}
    _, url, model = identity()
    if os.environ.get("MPT_VN_API_CONFIRMED") != "1":
        raise ValueError("Cần xác nhận chi phí API trước khi tạo.")
    headers = {"Content-Type": "application/json"}
    token = os.environ.get("MPT_VN_API_KEY", "").strip()
    if token:
        headers["Authorization"] = "Bearer " + token
    body = dict(
        model=model,
        messages=[
            dict(
                role="system",
                content="Chỉ trả về một đối tượng JSON đúng cấu trúc sau. "
                + json.dumps(schema, ensure_ascii=False),
            ),
            dict(role="user", content=prompt),
        ],
        response_format={"type": "json_object"},
    )
    request = urllib.request.Request(url, json.dumps(body).encode(), headers)
    try:
        with urllib.request.build_opener(Direct()).open(request, timeout=180) as r:
            text = json.load(r)["choices"][0]["message"]["content"]
        if not isinstance(text, str) or not text.strip():
            raise ValueError()
    except urllib.error.HTTPError as exc:
        raise RuntimeError(
            f"API viết lời trả về HTTP {exc.code}. Kiểm tra Base URL, model và khóa."
        ) from None
    except (IndexError, KeyError, TypeError, ValueError, OSError):
        raise RuntimeError(
            "API viết lời không phản hồi theo định dạng Chat Completions."
        ) from None
    return {"response": text}


def lexical(groups):
    """Fit one local TF-IDF vocabulary across all queries and catalog captions."""
    docs = [Counter(re.findall(r"\w+", s.lower())) for group in groups for s in group]
    df = Counter(k for doc in docs for k in doc)
    terms = {key: i for i, key in enumerate(df)}
    mat = np.zeros((len(docs), len(df)), dtype=np.float32)
    for i, doc in enumerate(docs):
        for k, v in doc.items():
            mat[i, terms[k]] = (1 + np.log(v)) * (
                1 + np.log((len(docs) + 1) / (df[k] + 1))
            )
    mat /= np.maximum(np.linalg.norm(mat, axis=1, keepdims=True), 1e-8)
    return np.split(mat, np.cumsum([len(g) for g in groups])[:-1])

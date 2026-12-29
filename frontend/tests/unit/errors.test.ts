import { describe, expect, it } from "vitest";

import { ApiError, toApiError } from "@/lib/api/errors";
import { shouldRetry } from "@/lib/query-client";

describe("toApiError", () => {
  it("reads the backend's code, message and hint", () => {
    const error = toApiError(424, { message: "Thiếu mô hình.", data: { code: "model_missing", hint: "Tải mô hình trong Cài đặt." } });
    expect(error).toBeInstanceOf(ApiError);
    expect(error.code).toBe("model_missing");
    expect(error.message).toBe("Thiếu mô hình.");
    expect(error.hint).toBe("Tải mô hình trong Cài đặt.");
  });

  it("falls back to a Vietnamese text for a known status", () => {
    expect(toApiError(503, undefined).code).toBe("backend_offline");
    expect(toApiError(404, "not json").message).toBe("Không tìm thấy nội dung này.");
  });

  it("never returns English text for an unknown status", () => {
    expect(toApiError(500, undefined).message).toBe("Máy chủ gặp lỗi khi xử lý.");
  });
});

describe("retry policy", () => {
  it("retries only network and 503, at most twice", () => {
    expect(shouldRetry(0, new ApiError(0, "network", "x"))).toBe(true);
    expect(shouldRetry(0, new ApiError(503, "backend_offline", "x"))).toBe(true);
    expect(shouldRetry(0, new ApiError(404, "not_found", "x"))).toBe(false);
    expect(shouldRetry(0, new ApiError(400, "invalid", "x"))).toBe(false);
    expect(shouldRetry(2, new ApiError(503, "backend_offline", "x"))).toBe(false);
  });
});

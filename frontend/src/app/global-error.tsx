"use client";

/** Last resort: the root layout itself failed. Must render its own html and body. */
export default function GlobalError({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <html lang="vi">
      <body style={{ fontFamily: "system-ui, sans-serif", padding: 24, background: "#09090B", color: "#FAFAFA" }}>
        <h1 style={{ fontSize: 18 }}>Ứng dụng gặp lỗi.</h1>
        <p style={{ color: "#A1A1AA" }}>Thử tải lại trang. Nếu lỗi còn, hãy khởi động lại ứng dụng.</p>
        <button type="button" onClick={() => reset()} style={{ marginTop: 12, padding: "8px 14px" }}>
          Thử lại
        </button>
      </body>
    </html>
  );
}

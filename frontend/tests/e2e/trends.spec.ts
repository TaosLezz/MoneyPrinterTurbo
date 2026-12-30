import { expect, realProblems, test } from "./fixtures";

// Runs against the throw-away home of scripts/studio_e2e.py, which seeds the trends files (scripts/studio_e2e_seed.py).
// No YouTube, GPU or model is used. No scan is clicked: "Quét ngay" would send a request to YouTube.

test("trends: list, next step with the GPU reason, rights gate, takes, and no problems", async ({ page, problems }) => {
  await page.goto("/trends");
  const list = page.getByRole("list", { name: "Video đã tìm thấy" });
  await expect(list).toBeVisible();
  await expect(list.getByRole("button", { name: /Review phim hài cuối tuần/ })).toBeVisible();
  await expect(list.getByRole("button", { name: /Tóm tắt phim tình cảm/ })).toBeVisible();

  // The scan button says where the request goes, before any click.
  await expect(page.getByText(/gửi yêu cầu đến YouTube/)).toBeVisible();

  // A video that is only found: the next step is separation, which needs the GPU on this machine.
  await list.getByRole("button", { name: /Review phim hành động mới/ }).click();
  const separate = page.getByRole("button", { name: "Tách 40 giây đầu" });
  await expect(separate).toBeVisible();
  const rights = page.getByRole("checkbox", { name: /Tôi có quyền sử dụng giọng này làm mẫu/ });
  await expect(rights).toBeVisible();
  await rights.check();
  await expect(page.getByRole("link", { name: "Xem trên YouTube" })).toHaveAttribute("href", /watch\?v=TrendSeed01/);

  // A video with takes: the best take is first and the save step asks for the rights box.
  await list.getByRole("button", { name: /Review phim hài cuối tuần/ }).click();
  await expect(page.getByRole("heading", { name: "Ba lượt thử" })).toBeVisible();
  await expect(page.getByText("Lượt tốt nhất").first()).toBeVisible();
  await expect(page.getByText(/F5 ViVoice chỉ dùng phi thương mại/)).toBeVisible();
  await page.getByText("Đối chiếu lời đọc", { exact: true }).click();
  await expect(page.getByText(/Lượt 2 · Xin chào.*Cần nghe lại/)).toBeVisible();
  await page.getByText("Đọc báo cáo · Lượt 2", { exact: true }).click();
  await expect(page.getByText(/Whisper nghe được.*Xin chào/).filter({ visible: true })).toHaveCount(1);
  const enroll = page.getByRole("button", { name: "Lưu giọng cho thể loại" });
  await expect(enroll).toBeDisabled();

  expect(realProblems(problems)).toEqual([]);
});

test("trends: the weekly switch is a real setting and comes back the same way", async ({ page }) => {
  await page.goto("/trends");
  const weekly = page.getByRole("switch", { name: "Cập nhật mỗi tuần khi GPU rảnh" });
  await expect(weekly).toBeVisible();
  const before = await weekly.getAttribute("aria-checked");
  await weekly.click();
  await expect(weekly).not.toHaveAttribute("aria-checked", before ?? "");
  await weekly.click();
  await expect(weekly).toHaveAttribute("aria-checked", before ?? "true");
});

test("trends: sample offsets keep hundredths, clamp to limits and reject overlap", async ({ page }) => {
  await page.goto("/trends");
  await page.getByRole("button", { name: /Tóm tắt phim tình cảm/ }).click();
  const start = page.getByRole("spinbutton", { name: "Mẫu từ giây" });
  const length = page.getByRole("spinbutton", { name: "Độ dài mẫu" });
  await start.fill("38");
  await start.blur();
  await expect(start).toHaveAttribute("aria-valuenow", "37");
  await length.fill("2");
  await length.blur();
  await expect(length).toHaveAttribute("aria-valuenow", "3");
  await start.fill("6.01");
  await start.blur();
  await expect(start).toHaveValue("6.01");
  await expect(page.getByText("Hai đoạn không được chồng nhau.")).toBeVisible();
});

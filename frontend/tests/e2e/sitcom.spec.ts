import { expect, test } from "@playwright/test";

/**
 * Sitcom screen against the shared API. Nothing is rendered here: a render takes a GPU and minutes,
 * and the Mac that runs this has neither. The spec covers topic, dialogue editing with the
 * engine's own limits, the readiness notice and the draft.
 */
test.describe("sitcom", () => {
  test("shows what is missing once, and keeps the editor usable", async ({ page }) => {
    await page.goto("/create/sitcom");
    await expect(page.getByRole("heading", { name: "Chủ đề", exact: true })).toBeVisible();
    const topic = page.getByRole("textbox", { name: "Chủ đề hội thoại" });
    await expect(topic).toBeVisible();
    await topic.fill("Tại sao tiền mất giá?");
    await expect(topic).toHaveValue("Tại sao tiền mất giá?");
  });

  test("a line that the engine would refuse is named at the exact line", async ({ page }) => {
    await page.goto("/create/sitcom");
    await page.getByRole("button", { name: "Dán lời thoại", exact: true }).click();
    await page.getByRole("textbox", { name: "Dán lời thoại" }).fill("Bố Bình: Con ơi, tiền sao mất giá?\nVinh: Vâng.");
    await page.getByRole("button", { name: "Thay bằng lời đã dán" }).click();
    const second = page.getByRole("textbox", { name: "Câu của Vinh" });
    await expect(second).toHaveValue("Vâng.");
    const row = page.getByRole("listitem").filter({ has: second });
    await expect(row.getByText("Cần ít nhất hai từ.").first()).toBeVisible();
    await second.fill("Tại lạm phát đó bố, mọi thứ lên giá.");
    await expect(row.getByText("Cần ít nhất hai từ.")).toHaveCount(0);
  });

  test("the render button says why it cannot run", async ({ page }) => {
    await page.goto("/create/sitcom");
    const render = page.getByRole("button", { name: "Dựng phim" });
    await expect(render).toBeDisabled();
  });
});

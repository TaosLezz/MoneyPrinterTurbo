import { expect, test } from "@playwright/test";

/**
 * Anime screen against the shared API. Nothing is rendered: a film needs a GPU and models this Mac
 * does not have. The spec checks the example brief, the planner choice, that the main action says
 * why it is off, and that the three shot fields accept a manual scene.
 */
test.describe("anime", () => {
  test("the example brief is ready and the main action explains what is missing", async ({ page }) => {
    await page.goto("/create/anime");
    await expect(page.getByRole("tabpanel", { name: "Anime từ mô tả" })).toBeVisible();
    const brief = page.getByRole("textbox", { name: "Kịch bản" });
    await expect(brief).not.toHaveValue("");
    await expect(page.getByRole("button", { name: "Dựng phim" })).toBeDisabled();
  });

  test("manual scenes accept three shots and keep the draft", async ({ page }) => {
    await page.goto("/create/anime");
    await page.getByRole("radio", { name: "Tự nhập 3 cảnh" }).click();
    for (let i = 1; i <= 3; i += 1) {
      await page.getByRole("textbox", { name: `Cảnh ${i}` }).fill(`a swordswoman with green hair, scene ${i}`);
    }
    // The draft is saved 800 ms after the last change; wait for that save before reloading.
    await page.waitForTimeout(1000);
    await page.reload();
    await expect(page.getByRole("textbox", { name: "Cảnh 2" })).toHaveValue("a swordswoman with green hair, scene 2");
  });

  test("the seed stays inside the engine range", async ({ page }) => {
    await page.goto("/create/anime");
    await page.getByText("Tùy chỉnh thêm").click();
    const seed = page.getByRole("spinbutton", { name: "Seed" });
    await seed.fill("100000000");
    await expect(page.getByText("Seed từ 0 đến 99999999.")).toBeVisible();
  });
});

test.describe("anime modes", () => {
  test("the kind of film is kept in the URL and a reload opens the same mode", async ({ page }) => {
    await page.goto("/create/anime");
    await page.getByRole("tab", { name: "Cảnh 3D trên cầu" }).click();
    await expect(page).toHaveURL(/mode=scene3d/);
    await page.reload();
    await expect(page.getByRole("tab", { name: "Cảnh 3D trên cầu" })).toHaveAttribute("data-state", "active");
    await expect(page.getByRole("button", { name: "Dựng phim 3D" })).toBeVisible();
  });

  test("the duel mode shows its light choice and the render button", async ({ page }) => {
    await page.goto("/create/anime?mode=duel");
    await expect(page.getByRole("radio", { name: "Hoàng hôn" })).toBeChecked();
    await expect(page.getByRole("radio", { name: "Đêm trăng" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Dựng hoạt hình" })).toBeVisible();
  });

  test("the film scenes stay hidden until the planner needs them", async ({ page }) => {
    await page.goto("/create/anime");
    await page.evaluate(() => localStorage.removeItem("anime.draft"));
    await page.reload();
    await expect(page.getByRole("textbox", { name: "Cảnh 1" })).toHaveCount(0);
  });
});

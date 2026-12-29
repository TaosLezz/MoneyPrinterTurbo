import { expect, test } from "@playwright/test";

/**
 * The film page of a Creative Engine film: a click on a shot of the storyboard moves the player.
 * Runs against the shared servers with the seeded film "phim-thu-1" in the test home.
 */
test("a click on a shot of the film panel moves the player to that second", async ({ page }) => {
  const film = await page.request.get("/api/v1/studio/projects/creative:phim-thu-1");
  test.skip(film.status() !== 200, "the film phim-thu-1 is not in this test home (scripts/studio_e2e_seed.py writes it)");
  await page.goto("/projects/creative:phim-thu-1");
  const video = page.locator("video").first();
  await expect(video).toBeVisible();
  // the second shot ("Xem từ lúc …" with its start time) must be clickable, not disabled
  const shot = page.getByRole("button", { name: /^Xem từ lúc 0:0[1-9]/ }).first();
  await shot.scrollIntoViewIfNeeded();
  await expect(shot).toBeEnabled();
  const label = (await shot.getAttribute("aria-label")) ?? "";
  const match = label.match(/(\d+):(\d{2})/);
  expect(match).not.toBeNull();
  const wanted = Number(match![1]) * 60 + Number(match![2]);
  await shot.click();
  await expect
    .poll(() => video.evaluate((el: HTMLVideoElement) => el.currentTime), { timeout: 5000 })
    .toBeGreaterThanOrEqual(wanted - 0.5);
});

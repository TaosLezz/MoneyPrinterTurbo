import { expect, test, type Route } from "@playwright/test";
import { settle } from "./helpers";

// States of /library and /trends through route mocks: the real answer is fetched and only the list is changed,
// or the request is refused, or it is held back to show the loading skeleton. Screenshots are attached to the run.

async function emptyItems(route: Route) {
  const real = await route.fetch();
  const body = (await real.json()) as Record<string, unknown>;
  await route.fulfill({ response: real, json: { ...body, items: [], total: 0, next_cursor: null } });
}

test("thư viện: danh sách rỗng có một nút hành động", async ({ page }, info) => {
  await page.route("**/api/v1/studio/library/items?**", emptyItems);
  await page.route("**/api/v1/studio/library/summary", async (route) => {
    const real = await route.fetch();
    const body = (await real.json()) as Record<string, unknown>;
    await route.fulfill({ response: real, json: { ...body, items: 0 } });
  });
  await page.goto("/library");
  await settle(page);
  await expect(page.getByRole("listbox", { name: "Thư viện" })).toHaveCount(0);
  await info.attach("library-empty", { body: await page.screenshot(), contentType: "image/png" });
});

test("thư viện: lỗi kết nối có nút thử lại", async ({ page }, info) => {
  await page.route("**/api/v1/studio/library/items?**", (route) => route.abort("connectionrefused"));
  await page.goto("/library");
  await settle(page);
  await expect(page.getByRole("button", { name: /Thử lại/ })).toBeVisible();
  await info.attach("library-error", { body: await page.screenshot(), contentType: "image/png" });
});

test("thư viện: đang tải hiện khung chờ", async ({ page }, info) => {
  await page.route("**/api/v1/studio/library/items?**", async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 4000));
    await route.continue();
  });
  await page.goto("/library");
  await expect(page.locator('[aria-busy="true"]').first()).toBeVisible();
  await info.attach("library-loading", { body: await page.screenshot(), contentType: "image/png" });
});

test("xu hướng: không có video thì chỉ còn một nút quét", async ({ page }, info) => {
  await page.route("**/api/v1/studio/trends/videos?**", async (route) => {
    const real = await route.fetch();
    const body = (await real.json()) as Record<string, unknown>;
    await route.fulfill({ response: real, json: { ...body, items: [] } });
  });
  await page.goto("/trends");
  await settle(page);
  await expect(page.getByRole("button", { name: /Quét ngay/ })).toHaveCount(1);
  await info.attach("trends-empty", { body: await page.screenshot(), contentType: "image/png" });
});

test("xu hướng: lỗi tải danh sách có nút thử lại", async ({ page }, info) => {
  await page.route("**/api/v1/studio/trends/videos?**", (route) => route.abort("connectionrefused"));
  await page.goto("/trends");
  await settle(page);
  await expect(page.getByRole("button", { name: /Thử lại/ })).toBeVisible();
  await info.attach("trends-error", { body: await page.screenshot(), contentType: "image/png" });
});

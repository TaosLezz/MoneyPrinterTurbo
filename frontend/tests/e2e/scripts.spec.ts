import { expect, test, type APIRequestContext } from "@playwright/test";

/**
 * Scripts screen. A script is created through the real API first, so the editor opens on
 * stored data. Nothing is mocked: the web app proxies /api/v1 to the backend.
 */
const created: string[] = [];

async function createScript(request: APIRequestContext, title: string): Promise<string> {
  // The web proxy only accepts studio requests that carry this header.
  const response = await request.post("/api/v1/studio/scripts", {
    headers: { "x-requested-with": "studio" },
    data: {
      title,
      topic: "Kinh tế",
      target_engine: "local",
      lines: [{ text: "Vàng tăng giá khi đồng tiền mất giá." }, { text: "Nhà đầu tư tìm đến vàng." }],
    },
  });
  expect(response.ok()).toBe(true);
  const id = (await response.json()).id as string;
  created.push(id);
  return id;
}

// Every script a test creates is removed again, so the test home does not fill up.
test.afterEach(async ({ request }) => {
  for (const id of created.splice(0)) {
    await request.delete(`/api/v1/studio/scripts/${id}`, { headers: { "x-requested-with": "studio" } });
  }
});

test("open a script, edit it, see it saved, then undo the change", async ({ page, request }) => {
  const id = await createScript(request, `Kiểm thử ${Date.now()}`);
  await page.goto(`/scripts?id=${id}`);
  const text = page.getByRole("textbox", { name: /Lời của cảnh 1/ }).or(page.getByLabel(/Lời của cảnh 1/));
  await expect(text).toBeVisible();

  await text.fill("Vàng tăng giá khi đồng tiền mất giá và lạm phát cao.");
  await expect(page.getByText("Có thay đổi chưa lưu")).toBeVisible();
  await expect(page.getByText(/Đã lưu · bản \d+/)).toBeVisible({ timeout: 10_000 });

  await page.getByRole("button", { name: "Hoàn tác" }).click();
  await expect(text).toHaveValue("Vàng tăng giá khi đồng tiền mất giá.");
});

test("Ctrl+Enter adds a scene after the current one", async ({ page, request }) => {
  const id = await createScript(request, `Cảnh ${Date.now()}`);
  await page.goto(`/scripts?id=${id}`);
  const text = page.getByLabel(/Lời của cảnh 1/);
  await text.click();
  await text.press("ControlOrMeta+Enter");
  await expect(page.getByLabel(/Lời của cảnh 2/)).toBeVisible();
});

test("the trash lists a deleted script and can restore it", async ({ page, request }) => {
  const title = `Thùng ${Date.now()}`;
  const id = await createScript(request, title);
  await request.delete(`/api/v1/studio/scripts/${id}`, { headers: { "x-requested-with": "studio" } });
  await page.goto("/scripts");
  await page.getByText("Thùng rác", { exact: true }).first().click();
  await expect(page.getByText(title)).toBeVisible();
  await page.getByRole("button", { name: "Khôi phục" }).first().click();
  await expect(page.getByText(title)).toHaveCount(0);
});

test("no horizontal scroll on the scripts screen", async ({ page }) => {
  await page.goto("/scripts");
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > document.documentElement.clientWidth);
  expect(overflow).toBe(false);
});

import { expect, test } from "@playwright/test";

/**
 * /create/local summary column: the newest finished film, or the sample when none exists.
 * Every answer is faked with page.route; nothing renders and nothing is downloaded.
 */
const JOB = {
  id: "vietnamese:fake-film",
  engine: "vietnamese",
  title: "Phim thử cho kiểm thử",
  state: "done",
  project_id: "fake-project",
  outputs: [
    {
      url: "/api/v1/studio/media/vn-outputs/Video-fake.mp4",
      download: "/api/v1/studio/media/vn-outputs/Video-fake.mp4",
      kind: "video",
      name: "Video-fake.mp4",
      mime: "video/mp4",
      size: 10,
      poster: null,
      duration: 1,
      width: 720,
      height: 1280,
    },
  ],
};

test("the summary column shows the newest finished film with a link to its project", async ({ page }) => {
  await page.route(/\/api\/v1\/studio\/projects\?.*engine=vietnamese/, (route) =>
    route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ projects: [JOB], next_cursor: null, total: 1 }) }),
  );
  await page.goto("/create/local");
  await expect(page.getByText("Video gần nhất", { exact: true })).toBeVisible();
  await expect(page.getByText(/Mã lượt.*fake-film/)).toBeVisible();
  await expect(page.getByText(/00:01/)).toBeVisible();
  await expect(page.getByRole("link", { name: "Mở trang dự án" })).toHaveAttribute("href", "/projects/fake-project");
  await expect(page.getByRole("link", { name: "Tải MP4" })).toHaveAttribute("href", JOB.outputs[0].download);
  await expect(page.getByText("Video mẫu", { exact: true })).toHaveCount(0);
});

test("with no finished film and the sample file present, the sample is shown as Video mẫu", async ({ page }) => {
  await page.route(/\/api\/v1\/studio\/projects\?.*engine=vietnamese/, (route) =>
    route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ projects: [], next_cursor: null, total: 0 }) }),
  );
  await page.route("**/api/v1/studio/local/options", async route => {
    const response = await route.fetch();
    await route.fulfill({ response, json: { ...await response.json(), sample_url: "/api/v1/studio/media/vn-outputs/JuniorAI-01.mp4" } });
  });
  await page.goto("/create/local");
  await expect(page.getByText("Video mẫu", { exact: true })).toBeVisible();
  await expect(page.getByText("Video gần nhất", { exact: true })).toHaveCount(0);
});

test("with no finished film and no sample, the column shows nothing extra", async ({ page }) => {
  await page.route(/\/api\/v1\/studio\/projects\?.*engine=vietnamese/, (route) =>
    route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ projects: [], next_cursor: null, total: 0 }) }),
  );
  await page.route("**/api/v1/studio/local/options", async route => {
    const response = await route.fetch();
    await route.fulfill({ response, json: { ...await response.json(), sample_url: null } });
  });
  const requests: string[] = [];
  page.on("request", request => {
    if (request.url().includes("JuniorAI-01.mp4")) requests.push(request.method());
  });
  const options = page.waitForResponse("**/studio/local/options");
  const projects = page.waitForResponse(/studio\/projects\?.*engine=vietnamese/);
  await page.goto("/create/local");
  await Promise.all([options, projects]);
  await expect(page.getByRole("textbox", { name: "Chủ đề video" })).toBeVisible();
  expect(requests).toEqual([]);
  await expect(page.getByText("Video mẫu", { exact: true })).toHaveCount(0);
  await expect(page.getByText("Video gần nhất", { exact: true })).toHaveCount(0);
});

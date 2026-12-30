// Mandatory test 03 (10-F): sitcom from a topic to a finished film on the real stack.
// The writer and the renderer are simulated (test/studio/fake_engines/sitcom_worker.py, switched on only by
// vn/e2e_switch.py for the marked E2E home). Everything else is real: the screen, the API, the job, the files.
// The spec reads the worker's own sidecar in the throw-away home to prove what the worker received.
import { expect, test } from "./fixtures";
import { settle } from "./helpers";
import { mkdirSync, readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";

const TOPIC = "Tại sao tiền mất giá?";
const EDITED = "Tại lạm phát đó bố, mọi thứ lên giá.";
const VOICES = { "Bố Bình": "Thanh Bình", "Mẹ Ly": "Quỳnh Anh", "Vinh": "Anh Khôi" } as const;
const shots = process.env.MPT_SHOTS ? join(process.env.MPT_SHOTS, "sitcom") : "";
const home = process.env.MPT_E2E_HOME ?? "";

async function station(page: import("@playwright/test").Page, name: string) {
  if (!shots) return;
  mkdirSync(shots, { recursive: true });
  await page.screenshot({ path: join(shots, `${name}.png`), fullPage: false });
}

/** The newest sitcom sidecar the fake worker wrote: [topic, [[role, text], …], [{voice, …}, …]]. */
function latestSidecar(): { topic: string; rows: [number, string][]; cast: { voice: string }[] } | null {
  if (!home) throw new Error("MPT_E2E_HOME is not set: run through scripts/studio_e2e.py");
  const dir = join(home, "vn", "outputs");
  let files: string[] = [];
  try {
    files = readdirSync(dir).filter((f) => /^Sitcom-.*\.json$/.test(f));
  } catch {
    return null;
  }
  if (files.length === 0) return null;
  files.sort((a, b) => statSync(join(dir, b)).mtimeMs - statSync(join(dir, a)).mtimeMs);
  const [topic, rows, cast] = JSON.parse(readFileSync(join(dir, files[0]), "utf-8"));
  return { topic, rows, cast };
}

test.describe("Mục 03: phim ba nhân vật từ một chủ đề", () => {
  test("viết lời, chọn ba giọng, sửa một câu, dựng, thấy phim và giọng đúng trong dòng của worker", async ({ page, problems }) => {
    test.setTimeout(240_000);
    await page.goto("/create/sitcom");
    await settle(page);

    // 1. topic → dialogue written by the fake writer
    await page.getByRole("textbox", { name: "Chủ đề hội thoại" }).fill(TOPIC);
    await page.getByRole("button", { name: "Viết lời thoại", exact: true }).click();
    await expect(page.getByRole("textbox", { name: "Câu của Vinh" }).first()).toBeVisible({ timeout: 60_000 });
    await expect(page.getByText(/Lời thoại đã được viết\./)).toBeVisible();
    await expect(page.getByRole("listitem").filter({ has: page.getByRole("textbox") })).toHaveCount(6);
    await station(page, "1-written");

    await expect(page.getByRole("combobox", { name: /nhân vật cho Bố Bình/ })).toHaveText("Không khóa nhân vật");

    // 2. three characters, three voices (each voice picked from the list, by name)
    for (const [role, voice] of Object.entries(VOICES)) {
      const automatic = page.getByRole("button", { name: `Tự chọn giọng cho ${role}` });
      await automatic.click();
      const picker = page.getByRole("dialog");
      if (role === "Mẹ Ly") {
        await picker.getByRole("button", { name: /Chọn Trúc Ly/ }).click();
        await page.getByRole("button", { name: "Trúc Ly cho Mẹ Ly" }).click();
        await picker.getByRole("button", { name: "Tự chọn giọng", exact: true }).click();
        await automatic.click();
      }
      const search = picker.getByRole("textbox", { name: "Tìm giọng" });
      await search.fill(voice === "Thanh Bình" ? "thanh binh" : voice);
      if (voice === "Quỳnh Anh") {
        await expect(picker.getByRole("button", { name: /Nghe thử Quỳnh Anh/ })).toBeVisible();
      }
      await picker.getByRole("button", { name: `Chọn ${voice}` }).click();
      await expect(page.getByRole("button", { name: `${voice} cho ${role}` })).toBeVisible();
    }
    await station(page, "2-cast-three-voices");

    // 3. edit one line (Vinh's first line) and leave the field, so the edit is committed
    const vinhFirst = page.getByRole("textbox", { name: "Câu của Vinh" }).first();
    await vinhFirst.fill(EDITED);
    await vinhFirst.blur();
    await expect(vinhFirst).toHaveValue(EDITED);
    await station(page, "3-edited-line");

    // 4. build the film
    await page.getByRole("button", { name: "Dựng phim", exact: true }).click();
    const video = page.getByRole("region", { name: "Phim đang dựng" }).locator("video").first();
    await expect(video).toBeVisible({ timeout: 120_000 });
    await expect.poll(async () => video.evaluate((v: HTMLVideoElement) => v.readyState), { timeout: 30_000 })
      .toBeGreaterThanOrEqual(2);
    const name = "Giọng và điểm thử giọng";
    await page.getByRole("button", { name }).click();
    await expect(page.getByRole("list", { name }).getByRole("listitem")).toHaveCount(3);
    await station(page, "4-film-playing");

    // 5. the worker received the edited line and the three voices
    const sidecar = latestSidecar();
    expect(sidecar, "the fake worker wrote no sidecar").not.toBeNull();
    const rows = sidecar!.rows;
    expect(rows).toHaveLength(6);
    expect(rows.some(([role, text]) => role === 2 && text === EDITED)).toBe(true);
    expect(rows.filter(([role]) => role === 0).length).toBe(2);
    expect(rows.filter(([role]) => role === 1).length).toBe(2);
    expect(rows.filter(([role]) => role === 2).length).toBe(2);
    const cast = sidecar!.cast.map((c) => c.voice);
    expect(cast).toEqual(Object.values(VOICES).map((voice) => `v3:${voice}`));

    // 6. the film plays in the project page as well
    await page.goto("/projects");
    await settle(page);
    await page.getByText(TOPIC, { exact: true }).first().click({ timeout: 15_000 });
    await page.waitForURL(/\/projects\//);
    await settle(page);
    const projectVideo = page.locator("video").first();
    await expect(projectVideo).toBeVisible({ timeout: 30_000 });
    await expect.poll(async () => projectVideo.evaluate((v: HTMLVideoElement) => v.readyState), { timeout: 30_000 })
      .toBeGreaterThanOrEqual(2);
    await station(page, "5-project-film");

    const unexpected = problems.console.filter((m) => !/ERR_INCOMPLETE_CHUNKED_ENCODING/.test(m));
    expect(unexpected).toEqual([]);
  });
});

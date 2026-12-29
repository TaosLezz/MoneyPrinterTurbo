import { describe, expect, it } from "vitest";

import { bytesText, clock, dbfs, fileProblem, seconds } from "./logic";

describe("analysis formatting", () => {
  it("writes time as minutes, seconds and tenths", () => {
    expect(clock(0)).toBe("00:00.0");
    expect(clock(2.4)).toBe("00:02.4");
    expect(clock(75.26)).toBe("01:15.3");
    expect(clock(Number.NaN)).toBe("00:00.0");
  });

  it("uses a decimal comma and a true minus sign", () => {
    expect(seconds(11.2)).toBe("11,20 s");
    expect(dbfs(-3.25)).toBe("−3,3 dBFS");
    expect(dbfs(null)).toBe("—");
  });

  it("refuses non-MP4 files and files over 150 MB before upload", () => {
    expect(fileProblem({ name: "clip.mov", size: 10 })).toMatch(/MP4/);
    expect(fileProblem({ name: "clip.MP4", size: 10 })).toBeNull();
    expect(fileProblem({ name: "clip.mp4", size: 151 * 1024 * 1024 })).toBe("Tệp vượt quá 150 MB.");
  });

  it("writes sizes in MB or KB", () => {
    expect(bytesText(2.5 * 1024 * 1024)).toBe("2,5 MB");
    expect(bytesText(300 * 1024)).toBe("300 KB");
  });
});

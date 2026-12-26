import { describe, expect, it } from "vitest";

import { WEB_DEFAULT_TIME_ZONE, formatDateTime } from "@/lib/datetime";

describe("标准时间统一格式化（Web）", () => {
  it("按指定时区将后端标准 UTC 时间格式化为 YYYY-MM-DD HH:mm:ss", () => {
    expect(formatDateTime("2026-12-26T02:54:25Z", { timeZone: WEB_DEFAULT_TIME_ZONE })).toBe("2026-12-26 10:54:25");
    expect(formatDateTime("2026-01-01T16:00:00Z", { timeZone: WEB_DEFAULT_TIME_ZONE })).toBe("2026-01-02 00:00:00");
    expect(formatDateTime("2026-03-05T07:08:09.654321Z", { timeZone: "UTC" })).toBe("2026-03-05 07:08:09");
  });

  it("空值返回占位符，非法值不输出 Invalid Date", () => {
    expect(formatDateTime(null)).toBe("-");
    expect(formatDateTime(undefined)).toBe("-");
    expect(formatDateTime("")).toBe("-");
    expect(formatDateTime("invalid-time")).toBe("invalid-time");
  });
});

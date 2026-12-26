import { formatDateTime, fromDatetimeLocalInput, toDatetimeLocalInput } from "@ckcoral/datetime";
import { describe, expect, it } from "vitest";

import { formatTime } from "@/components/PageFrame";

describe("标准时间统一格式化（Admin）", () => {
  it("将后端标准 UTC ISO 时间格式化为 YYYY-MM-DD HH:mm:ss", () => {
    expect(formatDateTime("2026-12-26T02:54:25Z", { timeZone: "Asia/Hong_Kong" })).toBe("2026-12-26 10:54:25");
    expect(formatDateTime("2026-01-02T00:05:09.123456Z", { timeZone: "UTC" })).toBe("2026-01-02 00:05:09");
    expect(formatDateTime("2026-12-26T00:00:00+00:00", { timeZone: "UTC" })).toBe("2026-12-26 00:00:00");
  });

  it("妥善处理空值、自定义占位符与非法字符串", () => {
    expect(formatDateTime(null)).toBe("-");
    expect(formatDateTime(undefined)).toBe("-");
    expect(formatDateTime("   ")).toBe("-");
    expect(formatDateTime(null, { emptyText: "未发布" })).toBe("未发布");
    expect(formatDateTime("not-a-date")).toBe("not-a-date");
    expect(formatTime(null)).toBe("-");
  });

  it("支持 datetime-local 输入与标准 UTC ISO 双向转换", () => {
    const localInput = toDatetimeLocalInput("2026-12-26T02:54:25Z");
    expect(localInput).toMatch(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/);
    const iso = fromDatetimeLocalInput(localInput);
    expect(iso).toMatch(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:00\.000Z$/);
    expect(toDatetimeLocalInput(null)).toBe("");
    expect(fromDatetimeLocalInput("")).toBeNull();
  });
});

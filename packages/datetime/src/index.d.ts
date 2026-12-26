export interface FormatDateTimeOptions {
  /** 空值（null、undefined 或空字符串）时的占位文本，默认 "-" */
  emptyText?: string;
  /** 指定 IANA 时区（如 "Asia/Hong_Kong" 或 "UTC"）；不传则使用运行环境本地时区 */
  timeZone?: string;
}

/**
 * 将后端返回的标准时间（ISO 8601 字符串、时间戳毫秒或 Date）统一格式化为 "YYYY-MM-DD HH:mm:ss"。
 */
export declare function formatDateTime(
  value: string | number | Date | null | undefined,
  options?: FormatDateTimeOptions,
): string;

/**
 * 将标准 ISO 8601 UTC 字符串转换为 HTML datetime-local 控件所需的本地输入值（YYYY-MM-DDTHH:mm）。
 */
export declare function toDatetimeLocalInput(iso?: string | null): string;

/**
 * 将 HTML datetime-local 控件的本地时间值转换为标准 UTC ISO 8601 字符串（以 Z 结尾）。
 */
export declare function fromDatetimeLocalInput(value?: string | null): string | null;

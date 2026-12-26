/**
 * 标准时间格式化与解析工具（管理端与消费者 Web 唯一事实来源）。
 *
 * 约定：
 * 1. 数据库保存标准 UTC 时间（PostgreSQL TIMESTAMPTZ），后端统一返回标准 ISO 8601 UTC 字符串（以 Z 结尾）。
 * 2. 管理端与消费者 Web 统一通过本模块将时间格式化为 "YYYY-MM-DD HH:mm:ss"（年-月-日 时:分:秒，24 小时制补零）。
 */

function pad2(value) {
  return String(value).padStart(2, "0");
}

function parseDate(value) {
  if (value === null || value === undefined) {
    return null;
  }
  if (typeof value === "string") {
    const trimmed = value.trim();
    if (!trimmed) {
      return null;
    }
    const parsed = new Date(trimmed);
    return Number.isNaN(parsed.getTime()) ? null : parsed;
  }
  if (value instanceof Date) {
    return Number.isNaN(value.getTime()) ? null : value;
  }
  if (typeof value === "number" && Number.isFinite(value)) {
    const parsed = new Date(value);
    return Number.isNaN(parsed.getTime()) ? null : parsed;
  }
  return null;
}

/**
 * 将后端返回的标准时间（ISO 8601 字符串、时间戳毫秒或 Date）统一格式化为 "YYYY-MM-DD HH:mm:ss"。
 *
 * @param {string | number | Date | null | undefined} value 后端标准时间值
 * @param {{ emptyText?: string; timeZone?: string }} [options] 格式化选项
 * @returns {string} 格式化后的时间字符串，空值返回 emptyText（默认 "-"）
 */
export function formatDateTime(value, options = {}) {
  const emptyText = options.emptyText ?? "-";
  if (value === null || value === undefined) {
    return emptyText;
  }
  if (typeof value === "string" && value.trim() === "") {
    return emptyText;
  }

  const date = parseDate(value);
  if (!date) {
    return typeof value === "string" ? value : emptyText;
  }

  if (options.timeZone) {
    const parts = new Intl.DateTimeFormat("en-CA", {
      timeZone: options.timeZone,
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
      hourCycle: "h23",
    }).formatToParts(date);
    const map = {};
    for (const part of parts) {
      if (part.type !== "literal") {
        map[part.type] = part.value;
      }
    }
    const hour = map.hour === "24" ? "00" : map.hour;
    return `${map.year}-${map.month}-${map.day} ${hour}:${map.minute}:${map.second}`;
  }

  return `${date.getFullYear()}-${pad2(date.getMonth() + 1)}-${pad2(date.getDate())} ${pad2(date.getHours())}:${pad2(date.getMinutes())}:${pad2(date.getSeconds())}`;
}

/**
 * 将标准 ISO 8601 UTC 字符串转换为 HTML datetime-local 控件所需的本地输入值（YYYY-MM-DDTHH:mm）。
 *
 * @param {string | null | undefined} iso 标准时间字符串
 * @returns {string}
 */
export function toDatetimeLocalInput(iso) {
  const date = parseDate(iso);
  if (!date) {
    return "";
  }
  return `${date.getFullYear()}-${pad2(date.getMonth() + 1)}-${pad2(date.getDate())}T${pad2(date.getHours())}:${pad2(date.getMinutes())}`;
}

/**
 * 将 HTML datetime-local 控件的本地时间值转换为后端要求的标准 UTC ISO 8601 字符串（以 Z 结尾）。
 *
 * @param {string | null | undefined} value 本地时间输入值
 * @returns {string | null}
 */
export function fromDatetimeLocalInput(value) {
  const date = parseDate(value);
  if (!date) {
    return null;
  }
  return date.toISOString();
}

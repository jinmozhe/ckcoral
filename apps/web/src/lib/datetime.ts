import { formatDateTime, type FormatDateTimeOptions } from "@ckcoral/datetime";

/** 消费者 Web 服务端渲染（SSR）默认展示时区，避免容器运行在 UTC 时直接输出 UTC 时间。 */
export const WEB_DEFAULT_TIME_ZONE = "Asia/Hong_Kong";

export { formatDateTime };
export type { FormatDateTimeOptions };

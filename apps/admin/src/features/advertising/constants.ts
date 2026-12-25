import type { AdCategoryRead, AdRead } from "@ckcoral/api-client";

export { MINIAPP_PAGE_PRESETS } from "@/lib/miniapp-pages";

export const AD_LAYOUT_LABELS: Record<AdCategoryRead["layout_type"], string> = {
  carousel: "轮播图",
  single: "单图通栏",
  grid: "多图宫格",
};

export const AD_LAYOUT_OPTIONS: Array<{ value: AdCategoryRead["layout_type"]; label: string }> = [
  { value: "carousel", label: "轮播图（多图自动轮播）" },
  { value: "single", label: "单图通栏（固定单张横幅）" },
  { value: "grid", label: "多图宫格（双列图文卡片）" },
];

export const AD_LINK_TYPE_LABELS: Record<AdRead["link_type"], string> = {
  none: "无跳转",
  product: "绑定商品",
  category: "商品分类",
  miniapp_page: "小程序路径",
};

export const AD_LINK_TYPE_OPTIONS: Array<{ value: AdRead["link_type"]; label: string }> = [
  { value: "none", label: "无跳转（默认）" },
  { value: "product", label: "绑定商品" },
  { value: "category", label: "绑定商品分类" },
  { value: "miniapp_page", label: "小程序页面路径" },
];

export const AD_AUDIENCE_LABELS: Record<AdRead["audience_type"], string> = {
  all: "全部用户",
  guest_only: "仅游客（未绑手机）",
  member_only: "仅会员（已绑手机）",
};

export const AD_AUDIENCE_OPTIONS: Array<{ value: AdRead["audience_type"]; label: string }> = [
  { value: "all", label: "全部用户（含游客与会员）" },
  { value: "guest_only", label: "仅游客（未绑定手机号）" },
  { value: "member_only", label: "仅会员（已绑定手机号）" },
];

export const AD_DELIVERY_STATUS_META: Record<
  AdRead["delivery_status"],
  { label: string; color: string }
> = {
  live: { label: "投放中", color: "success" },
  scheduled: { label: "排期中", color: "processing" },
  expired: { label: "已过期", color: "default" },
  disabled: { label: "已停用", color: "default" },
  target_invalid: { label: "目标失效", color: "error" },
};

export const AD_DELIVERY_STATUS_OPTIONS: Array<{ value: AdRead["delivery_status"]; label: string }> = [
  { value: "live", label: "投放中" },
  { value: "scheduled", label: "排期中" },
  { value: "expired", label: "已过期" },
  { value: "disabled", label: "已停用" },
  { value: "target_invalid", label: "目标失效" },
];

export function formatLocalDateTime(iso?: string | null): string {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

export function isoToDatetimeLocalInput(iso?: string | null): string {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

export function datetimeLocalInputToIso(value?: string | null): string | null {
  if (!value || !value.trim()) return null;
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return null;
  return date.toISOString();
}

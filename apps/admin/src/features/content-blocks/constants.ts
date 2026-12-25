import type { ContentBlockListItem } from "@ckcoral/api-client";

export const BLOCK_DELIVERY_STATUS_META: Record<
  ContentBlockListItem["delivery_status"],
  { label: string; color: string }
> = {
  live: { label: "生效中", color: "success" },
  scheduled: { label: "待生效", color: "processing" },
  expired: { label: "已过期", color: "default" },
  disabled: { label: "已停用", color: "default" },
};

export const BLOCK_DELIVERY_STATUS_OPTIONS: Array<{
  value: ContentBlockListItem["delivery_status"];
  label: string;
}> = [
  { value: "live", label: "生效中" },
  { value: "scheduled", label: "待生效" },
  { value: "expired", label: "已过期" },
  { value: "disabled", label: "已停用" },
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

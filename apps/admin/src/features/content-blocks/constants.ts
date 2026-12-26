import type { ContentBlockListItem } from "@ckcoral/api-client";
import { formatDateTime, fromDatetimeLocalInput, toDatetimeLocalInput } from "@ckcoral/datetime";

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
  return formatDateTime(iso, { emptyText: "" });
}

export function isoToDatetimeLocalInput(iso?: string | null): string {
  return toDatetimeLocalInput(iso);
}

export function datetimeLocalInputToIso(value?: string | null): string | null {
  return fromDatetimeLocalInput(value);
}

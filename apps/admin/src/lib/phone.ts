const HK_LOCAL_PHONE = /^[0-9]{8}$/;
const CN_LOCAL_PHONE = /^1[3-9][0-9]{9}$/;
const E164_SUPPORTED_PHONE = /^\+(?:852[0-9]{8}|861[3-9][0-9]{9})$/;

/**
 * 展示手机号：隐藏香港 +852 前缀，保留其他区号，空值返回兜底文案。
 */
export function formatPhoneDisplay(phone?: string | null, emptyText = "未绑定"): string {
  if (!phone) return emptyText;
  return phone.startsWith("+852") ? phone.slice(4) : phone;
}

/**
 * 规范化输入的手机号为标准 E.164：8 位香港号默认自动补 +852；保留大陆 11 位及完整 E.164 兼容。
 */
export function normalizeInputPhone(rawPhone?: string | null): string | null {
  const cleaned = (rawPhone ?? "").trim();
  if (!cleaned) return null;
  if (HK_LOCAL_PHONE.test(cleaned)) return `+852${cleaned}`;
  if (CN_LOCAL_PHONE.test(cleaned)) return `+86${cleaned}`;
  if (E164_SUPPORTED_PHONE.test(cleaned)) return cleaned;
  return null;
}

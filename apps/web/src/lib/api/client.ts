import { getSystemStatusApiV1SystemStatusGet } from "@ckcoral/api-client";
import type { SystemStatus } from "@ckcoral/api-client";
import { client } from "@ckcoral/api-client/client.gen";

client.setConfig({ baseURL: typeof window === "undefined" ? "http://127.0.0.1:8000" : window.location.origin });

export async function fetchSystemStatus(): Promise<SystemStatus> {
  const result = await getSystemStatusApiV1SystemStatusGet({ client, throwOnError: true });
  return result.data.data;
}

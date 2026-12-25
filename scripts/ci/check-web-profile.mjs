import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import path from "node:path";

const root = path.resolve(import.meta.dirname, "../..");
const read = (file) => readFileSync(path.join(root, file), "utf8");
const pkg = JSON.parse(read("apps/web/package.json"));
assert.ok(!read("apps/web/next.config.ts").includes("disabled-web"), "Web configuration still imports the retired runtime blocker");
for (const [name, command] of Object.entries({
  dev: "next dev --hostname 127.0.0.1 --port 3000",
  start: "next start --hostname 127.0.0.1 --port 3000",
  build: "next build",
  typecheck: "tsc --noEmit",
  lint: "eslint .",
  test: "vitest run",
})) assert.equal(pkg.scripts[name], command, `Consumer Web ${name} entry point drifted`);
const schema = JSON.parse(read("openapi.json"));
for (const [route, method] of [
  ["/api/v1/auth/web/sms", "post"], ["/api/v1/auth/web/login", "post"],
  ["/api/v1/auth/web/refresh", "post"], ["/api/v1/auth/web/logout", "post"],
  ["/api/v1/products", "get"], ["/api/v1/checkout/preview", "post"],
  ["/api/v1/orders", "post"],
]) assert.ok(schema.paths[route]?.[method], `Missing Web contract ${method} ${route}`);
for (const route of ["/api/v1/auth/register", "/api/v1/users/me/password"]) {
  assert.ok(!schema.paths[route], `Retired consumer password route restored: ${route}`);
}
console.log("Consumer Web scripts and required contract profile passed. Runtime and channel checks were not executed.");

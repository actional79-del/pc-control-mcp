// End-to-end smoke test with the OFFICIAL MCP TypeScript SDK client (Streamable HTTP).
// Usage:  node tests/smoke_client.mjs [http://127.0.0.1:8765/mcp]
// The bearer token is read from config/config.json and never printed.
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
// The SDK comes from `npm install @modelcontextprotocol/sdk` (in this folder or any parent),
// or from the folder named by MCP_SDK_DIR.
let sdkRoot = process.env.MCP_SDK_DIR;
if (!sdkRoot) {
  try {
    sdkRoot = path.dirname(createRequire(import.meta.url).resolve("@modelcontextprotocol/sdk/package.json"));
  } catch {
    console.error("Install the MCP SDK first:  npm install @modelcontextprotocol/sdk   (or set MCP_SDK_DIR)");
    process.exit(2);
  }
}
const load = (p) => import(pathToFileURL(path.join(sdkRoot, "dist", "esm", p)).href);
const { Client } = await load("client/index.js");
const { StreamableHTTPClientTransport } = await load("client/streamableHttp.js");

const cfg = JSON.parse(readFileSync(path.join(here, "..", "config", "config.json"), "utf8").replace(/^﻿/, ""));
const url = new URL(process.argv[2] || `http://127.0.0.1:${cfg.port}/mcp`);

// 1) without a token the server must refuse
{
  const c = new Client({ name: "smoke-noauth", version: "1.0.0" });
  try {
    await c.connect(new StreamableHTTPClientTransport(url));
    console.log("FAIL: connected without a token");
    process.exit(1);
  } catch (e) {
    console.log("OK  no-token connection refused:", String(e.message || e).slice(0, 80));
  }
}

// 2) with the local API token
const transport = new StreamableHTTPClientTransport(url, {
  requestInit: { headers: { Authorization: `Bearer ${cfg.local_api_token}` } },
});
const client = new Client({ name: "smoke-client", version: "1.0.0" });
await client.connect(transport);
console.log("OK  initialize ->", JSON.stringify(client.getServerVersion()));

const { tools } = await client.listTools();
console.log(`OK  tools/list -> ${tools.length} tools: ${tools.map((t) => t.name).join(", ")}`);

const info = await client.callTool({ name: "server_info", arguments: {} });
const mode = info.structuredContent.permission?.mode ?? (info.structuredContent.read_only ? "read" : "full");
console.log("OK  server_info -> permission mode =", mode);
const r = await client.callTool({ name: "run_powershell",
  arguments: { command: "Write-Output (\"hello from \" + $env:COMPUTERNAME)", timeout_sec: 30 } });
let shellOk;
if (mode === "full") {
  const out = r.structuredContent ?? JSON.parse(r.content[0].text);
  shellOk = out.exit_code === 0;
  console.log(`OK  run_powershell (device control) -> exit ${out.exit_code}`);
} else {
  shellOk = r.isError && /READ-ONLY|scoped/.test(r.content[0].text);
  console.log(`OK  run_powershell refused while ${mode}: ${r.content[0].text.slice(0, 60)}`);
}
const denied = await client.callTool({ name: "read_file",
  arguments: { path: path.join(process.env.USERPROFILE, ".ssh", "id_rsa") } });
console.log(`OK  protected read -> isError=${denied.isError}: ${denied.content[0].text.slice(0, 70)}`);

await client.close();
if (!shellOk || !denied.isError) process.exit(1);
console.log("SMOKE PASSED");

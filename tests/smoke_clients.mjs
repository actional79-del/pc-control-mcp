// Multi-client smoke test with the OFFICIAL MCP TypeScript SDK.
//   node tests/smoke_clients.mjs stdio   -> stdio, the way Claude Desktop / Cursor / Gemini CLI start the server
//   node tests/smoke_clients.mjs sse     -> legacy SSE transport against the running server (local token)
// Secrets are read from config/config.json and never printed.
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
let sdkRoot = process.env.MCP_SDK_DIR;
if (!sdkRoot) {
  try { sdkRoot = path.dirname(createRequire(import.meta.url).resolve("@modelcontextprotocol/sdk/package.json")); }
  catch { console.error("Install the MCP SDK first:  npm install @modelcontextprotocol/sdk   (or set MCP_SDK_DIR)"); process.exit(2); }
}
const load = (p) => import(pathToFileURL(path.join(sdkRoot, "dist", "esm", p)).href);
const { Client } = await load("client/index.js");
const mode = process.argv[2] || "stdio";
const root = path.join(here, "..");
const cfg = JSON.parse(readFileSync(path.join(root, "config", "config.json"), "utf8").replace(/^﻿/, ""));
let ok = true;
const check = (cond, msg) => { console.log((cond ? "OK  " : "FAIL") + "  " + msg); ok &&= cond; };

let transport;
if (mode === "stdio") {
  const { StdioClientTransport } = await load("client/stdio.js");
  transport = new StdioClientTransport({
    command: process.env.PCC_PYTHON || "python",
    args: [path.join(root, "pcctl.py"), "stdio", "--name", "SDK stdio smoke", "--read-only"],
    stderr: "ignore",
  });
} else {
  const { SSEClientTransport } = await load("client/sse.js");
  const auth = { Authorization: `Bearer ${cfg.local_api_token}` };
  transport = new SSEClientTransport(new URL(`http://127.0.0.1:${cfg.port}/sse`), {
    eventSourceInit: { fetch: (u, init) => fetch(u, { ...init, headers: { ...(init?.headers || {}), ...auth } }) },
    requestInit: { headers: auth },
  });
}
const client = new Client({ name: `smoke-${mode}`, version: "1.0.0" });
await client.connect(transport);
const info = client.getServerVersion();
check(info.name === "pc-control-mcp", `initialize over ${mode} -> ${JSON.stringify(info)}`);
const { tools } = await client.listTools();
const names = tools.map((t) => t.name);
console.log(`      tools/list -> ${names.length}: ${names.join(", ")}`);
if (mode === "stdio") {
  check(!names.includes("run_powershell") && !names.includes("write_file"), "read-only client sees no write tools");
  const si = await client.callTool({ name: "server_info", arguments: {} });
  check(si.structuredContent.read_only === true, "server_info reports read_only for this client");
  const denied = await client.callTool({ name: "run_powershell", arguments: { command: "'x'" } });
  check(denied.isError === true, "run_powershell refused for the read-only client");
} else {
  check(names.includes("run_powershell") && names.includes("ui_action"), `full tool set over SSE (${names.length} tools)`);
  const si = await client.callTool({ name: "server_info", arguments: {} });
  const mode = si.structuredContent.permission.mode;
  const r = await client.callTool({ name: "run_powershell", arguments: { command: "'hello over SSE'", timeout_sec: 30 } });
  if (mode === "full") check((r.structuredContent?.stdout || "").includes("hello over SSE"), "run_powershell over SSE");
  else check(r.isError && r.content[0].text.includes("READ-ONLY"), `run_powershell refused over SSE while ${mode}`);
}
await client.close();
console.log(ok ? "SMOKE PASSED" : "SMOKE FAILED");
process.exit(ok ? 0 : 1);

# Security policy

PC Control MCP gives a remote AI assistant real control over a Windows PC, so security
reports are taken seriously.

## Reporting a vulnerability

Please **do not open a public issue** for a security problem. Use GitHub's
*Report a vulnerability* button (private advisory) on this repository, with:

- what an attacker can do, and what they need first (the public URL? a stolen token? local access?),
- steps to reproduce,
- the version (`python pcctl.py --help` shows it).

## Design summary

- The server listens on `127.0.0.1` only; a tunnel you choose provides HTTPS.
- OAuth 2.1 with PKCE (S256) is required, plus a one-time approval code that is shown only in the
  local window, so knowing the public URL is not enough to connect.
- Tokens are stored only as SHA-256 hashes. Secrets live in `config/config.json`, which is
  git-ignored and blocked from every tool.
- File tools resolve links and junctions before checking the allow-list and the protected list.
- Every tool call is written to an append-only audit log before the result is returned.

## Known limits

`run_powershell` runs with the rights of your Windows account. Its filter for protected names is
best effort and is **not** a security boundary. Use read-only mode or set `"enable_shell": false`
when that matters. Never run the tool as Administrator.

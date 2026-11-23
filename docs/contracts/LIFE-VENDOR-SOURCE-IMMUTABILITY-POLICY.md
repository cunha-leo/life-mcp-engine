# LIFE — INVARIANT: THIRD-PARTY VENDOR SOURCE IS IMMUTABLE
**Effective:** 2026-11-23 · **Owner-approved, permanent rule**

The LIFE project may integrate with n8n, Google Drive, SaaS providers, IDEs, browsers and other third-party software exclusively through **documented, supported interfaces**: public APIs, OAuth, plugin APIs, connectors, external workflows, configuration and custom nodes/extensions clearly owned by LIFE when the provider supports them.

**Absolutely prohibited:** modifying, patching, forking in place or hot-editing third-party vendor source code; altering their bundled libraries, Docker images, installed vendor packages, internal migrations, minified UI assets or backend runtime to make LIFE work. This restriction is permanent and applies to ChatGPT, Claude, Codex, Gemini, manual scripts, CI/CD and all future agents.

**Permitted under scoped authorization:** LIFE-owned repository code; LIFE-owned extensions/services; supported n8n workflows/nodes and official credential configuration; LIFE PostgreSQL schema under its own `life` namespace; Google Drive API using OAuth legitimately granted through official consent; LIFE-only deployment containers and config. Never put tokens in Git, Drive documentation or chat.

**Operational consequence:** if the vendor's supported interface is inadequate, implement an adapter/proxy under our ownership or stop and document the blocker. Never work around it by patching the vendor.

**Change review:** each M milestone checkpoint must explicitly certify `vendor_software_modified = false`, with evidence and exceptions prohibited.

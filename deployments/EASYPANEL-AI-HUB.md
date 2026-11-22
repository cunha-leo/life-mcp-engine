# Deploy M1 diagnostic service in Easypanel — ai-hub

**Status:** prepared for Easypanel registration; NOT deployed.

## Architecture

- Private source: `cunha-leo/life-mcp-engine`, branch `main`, build path `/`.
- App service within existing Easypanel project `ai-hub`, name `life-mcp`.
- Build: Dockerfile `./Dockerfile`.
- Internal service: TCP 8000; Streamable HTTP endpoint `/mcp`.
- Network: Easypanel-managed `easypanel-ai-hub`.
- No public hostname, no external port publishing.
- No volumes or database credentials at M1.
- **Security:** Until OAuth/auth enforcement is implemented, NEVER expose the MCP endpoint publicly or route it through a public hostname.

## Easypanel registration

1. Open `https://vps.upexflow.com/projects/ai-hub/create`.
2. Choose **App**; service name `life-mcp`.
3. Source: the private repository; authenticate using GitHub integration or read-only deploy key.
4. Select branch `main`, Dockerfile builder, build path `/`.
5. Do NOT add a public domain or published TCP port yet.
6. Deploy; inspect build logs and internal container status.
7. Test from the VPS through the internal Docker network, without making it internet-accessible.

## Invariants

- This service must remain separate from `ai-hub` source repository.
- Do not touch Authelia, docs, DSH, Traefik config, UpexNote or Evolution during M1.
- `life_mcp_db` is a separate future database, not yet provisioned.
- Record deployment revision, service ID, test evidence, and architecture checkpoint after verifying service appears in Easypanel.

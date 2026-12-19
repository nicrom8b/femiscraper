## ADDED Requirements

### Requirement: MCP publicado por Caddy
The `femiscraper-mcp` service SHALL join the external network `caddy_edge` and declare the labels that make `caddy-docker-proxy` publish it at `mcp.siempre-vivas.com`, proxying to port 8001 with immediate flush (`flush_interval -1`) and setting the header `X-Siempre-Vivas-Origen: publico`. The host port SHALL stay bound to `127.0.0.1:8001`.

#### Scenario: Acceso público
- **WHEN** a client calls `https://mcp.siempre-vivas.com/mcp`
- **THEN** Caddy serves it with TLS and the request reaches the MCP with origin `publico`

#### Scenario: Puerto del host
- **WHEN** someone connects to the server's public IP on port 8001
- **THEN** the connection is refused

### Requirement: Purgado programado de consultas
The scheduler crontab SHALL run `femiscraper mcp-purgar-consultas` once per day.

#### Scenario: Crontab
- **WHEN** the scheduler starts
- **THEN** its crontab includes a daily entry for the purge command

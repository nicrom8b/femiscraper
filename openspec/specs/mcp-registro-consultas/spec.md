# mcp-registro-consultas Specification

## Purpose
TBD - created by archiving change mcp-publico. Update Purpose after archive.
## Requirements
### Requirement: Registro de cada llamada a tool
The system SHALL store every tool call, from any origin, in the table `mcp_consultas` with: timestamp, origin, tool name, arguments (strings truncated to 300 characters), number of results, duration in ms, error flag and message, MCP client name and version (from `initialize`), MCP session id and pseudonymized client identity. A failure to write the record SHALL NOT fail the tool call.

#### Scenario: Búsqueda pública registrada
- **WHEN** a public client calls `buscar_noticias(query="femicidios 2020", top_k=5)`
- **THEN** a row is stored with origin `publico`, tool `buscar_noticias`, the arguments, the number of results and the duration

#### Scenario: Llamada rechazada por límite
- **WHEN** a public call is rejected for exceeding the limit
- **THEN** a row is stored with the error flag set and message `limite`

#### Scenario: Base no disponible
- **WHEN** the record cannot be written
- **THEN** the tool result is returned anyway and the failure is logged

### Requirement: IP seudonimizada
The system SHALL NOT store client IP addresses. It SHALL store `HMAC-SHA256(MCP_SAL_IP + fecha, ip)` truncated to 16 hex characters, so the same client is recognizable within a day but not across days or without the secret. Internal requests SHALL store no identity.

#### Scenario: Mismo cliente el mismo día
- **WHEN** a client makes two calls on the same day
- **THEN** both rows have the same pseudonym and neither contains the IP

#### Scenario: Mismo cliente otro día
- **WHEN** the same client calls the next day
- **THEN** the pseudonym is different

### Requirement: Retención
The system SHALL delete records older than `MCP_RETENCION_DIAS` (default 180) days with the command `femiscraper mcp-purgar-consultas`, run daily by the scheduler.

#### Scenario: Purgado diario
- **WHEN** the purge command runs
- **THEN** rows older than the retention period are deleted and the count is logged

### Requirement: Resumen de consultas
The system SHALL provide the command `femiscraper mcp-consultas [--dias N]` that prints calls per day, origin and tool, distinct public clients per day, errors and rejections by limit.

#### Scenario: Resumen de la última semana
- **WHEN** the command runs with `--dias 7`
- **THEN** it prints the totals of the last 7 days grouped by day, origin and tool


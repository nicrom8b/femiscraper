# mcp-acceso-publico Specification

## Purpose
TBD - created by archiving change mcp-publico. Update Purpose after archive.
## Requirements
### Requirement: Origen de cada request
The system SHALL classify every HTTP request to the MCP server as `publico` when it carries the header `X-Siempre-Vivas-Origen: publico` (set by Caddy) and as `interno` otherwise. For `publico` requests the client identity SHALL be the first address of `X-Forwarded-For`.

#### Scenario: Request desde Caddy
- **WHEN** a request arrives with `X-Siempre-Vivas-Origen: publico` and `X-Forwarded-For: 200.1.2.3`
- **THEN** its origin is `publico` and its client identity is `200.1.2.3`

#### Scenario: Request del chatbot
- **WHEN** a request arrives through the Docker network without that header
- **THEN** its origin is `interno` and no usage limit applies

### Requirement: Límite de uso público por cliente
The system SHALL limit tool calls with origin `publico` per client identity to `MCP_LIMITE_POR_MINUTO` (default 60) per minute and `MCP_LIMITE_POR_HORA` (default 600) per hour. Protocol messages that are not tool calls (initialize, tools/list, ping) SHALL NOT count. A call over the limit SHALL fail with a tool error that states the limit and how many seconds to wait, and SHALL NOT run the tool.

#### Scenario: Dentro del límite
- **WHEN** a public client makes its 60th tool call within a minute
- **THEN** the tool runs normally

#### Scenario: Fuera del límite
- **WHEN** a public client makes its 61st tool call within a minute
- **THEN** the call returns a tool error mentioning the limit and the seconds to wait, and the tool does not run

#### Scenario: Listar tools no cuenta
- **WHEN** a public client calls `tools/list` 50 times in a minute
- **THEN** none of those calls counts toward the limit

### Requirement: Búsquedas semánticas públicas acotadas
The system SHALL run at most `MCP_BUSQUEDAS_PUBLICAS_SIMULTANEAS` (default 2) `buscar_noticias` calls with origin `publico` at the same time; further public calls SHALL wait up to 30 seconds and then fail with a tool error. Calls with origin `interno` SHALL NOT wait for this limit.

#### Scenario: Tercera búsqueda pública simultánea
- **WHEN** two public `buscar_noticias` calls are running and a third arrives
- **THEN** the third waits until one finishes, or fails with a "servicio ocupado" tool error after 30 seconds

#### Scenario: El chatbot no espera
- **WHEN** two public searches are running and the chatbot calls `buscar_noticias`
- **THEN** the chatbot's call runs without waiting

### Requirement: Hosts permitidos
The system SHALL accept MCP requests only for the hosts `mcp.siempre-vivas.com`, `femiscraper-mcp:8001`, `localhost:8001` and `127.0.0.1:8001` (configurable), and SHALL reject others with HTTP 421 or 403 as the MCP transport security does.

#### Scenario: Host desconocido
- **WHEN** a request arrives with `Host: otro.example`
- **THEN** the server rejects it without running any tool

### Requirement: Instrucciones de uso cuidado
The system SHALL publish MCP server `instructions` stating that the corpus contains news about femicides in Jujuy, that answers must cite the outlet and the date, name victims as people and without morbid details, and warn about under-reporting.

#### Scenario: Cliente inicializa la sesión
- **WHEN** an MCP client sends `initialize`
- **THEN** the result includes those instructions


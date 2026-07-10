## ADDED Requirements

### Requirement: Error accionable ante dependencias ML faltantes

Cuando un subcomando que requiere embeddings (`embed`, `search`, `mcp-serve`) se ejecuta en un entorno donde el extra `ml` no está instalado, la CLI SHALL terminar con exit code no-cero e imprimir en stderr un mensaje que incluya la instrucción de instalación `uv sync --extra ml`. La CLI SHALL NOT propagar el `ImportError` crudo al usuario.

#### Scenario: embed sin extra ml instalado
- **WHEN** se ejecuta `femiscraper embed` en un entorno sin `sentence-transformers`
- **THEN** el proceso sale con código no-cero y stderr contiene "uv sync --extra ml"

#### Scenario: los subcomandos batch no requieren el extra
- **WHEN** se ejecuta `femiscraper scrape --help` o `femiscraper classify --dry-run` en un entorno sin `sentence-transformers`
- **THEN** el comando funciona normalmente sin mencionar dependencias ML

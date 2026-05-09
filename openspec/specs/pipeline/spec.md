# Pipeline Spec

## Purpose

Define el contrato del pipeline de transformación aplicado a cada `RawArticle` antes de persistirlo. Incluye limpieza de texto y normalización de fechas.

## Requirements

### Requirement: clean_text() elimina HTML residual y normaliza encoding
`clean_text(text: str) -> str` SHALL eliminar tags HTML residuales, decodificar entidades HTML, y normalizar espacios/saltos de línea. El resultado SHALL ser texto plano legible, sin modificar el contenido semántico.

#### Scenario: HTML residual eliminado
- **WHEN** el texto contiene tags HTML como `<p>`, `<br>`, `<span>` u otros
- **THEN** `clean_text()` retorna el texto sin ningún tag HTML

#### Scenario: Entidades HTML decodificadas
- **WHEN** el texto contiene entidades como `&amp;`, `&quot;`, `&nbsp;`, `&#x27;`
- **THEN** `clean_text()` retorna el texto con los caracteres correspondientes decodificados

#### Scenario: Espacios múltiples normalizados
- **WHEN** el texto contiene espacios múltiples consecutivos o saltos de línea excesivos
- **THEN** `clean_text()` retorna el texto con espacios simples y sin líneas en blanco repetidas

#### Scenario: Texto sin HTML se retorna sin modificación significativa
- **WHEN** el texto es texto plano sin HTML
- **THEN** `clean_text()` retorna el mismo texto (posiblemente con normalización de espacios mínima)

### Requirement: normalize_date() valida fecha contra FECHA_LIMITE
`normalize_date(fecha: date | None, fecha_limite: date) -> date | None` SHALL retornar la fecha si es `>= fecha_limite`, o `None` si la fecha es `None`, anterior al límite, o inválida.

#### Scenario: Fecha válida dentro del rango retornada
- **WHEN** se pasa una `date` con valor >= `fecha_limite`
- **THEN** `normalize_date()` retorna esa misma fecha

#### Scenario: Fecha anterior al límite descartada
- **WHEN** se pasa una `date` con valor < `fecha_limite`
- **THEN** `normalize_date()` retorna `None`

#### Scenario: Fecha None descartada
- **WHEN** se pasa `None` como fecha
- **THEN** `normalize_date()` retorna `None`

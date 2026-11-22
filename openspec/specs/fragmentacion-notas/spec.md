# Fragmentación de notas Spec

## Purpose

Define cómo se limpia y fragmenta el texto de una nota para indexarlo por fragmentos.

## Requirements

### Requirement: texto_para_indexar limpia el relleno conocido sin modificar la nota
El sistema SHALL implementar `texto_para_indexar(noticia) -> str` en `femiscraper/embeddings/fragmentos.py` como función pura. SHALL partir de `noticia.contenido` y aplicar, en este orden:
- Si `noticia.fuente == "todojujuy"`: eliminar desde «Recibí las noticias en tu celular sumándote al Canal de WhatsApp» hasta el final del texto.
- Si `noticia.fuente == "somosjujuy"`: eliminar los bloques que empiezan con «Temas relacionados».
- Para toda fuente: eliminar las oraciones repetidas cuya forma normalizada (minúsculas, sin caracteres no alfanuméricos) tenga 25 caracteres o más, conservando la primera aparición.

La función SHALL NOT modificar `noticia.contenido` ni ningún otro atributo de la nota.

#### Scenario: Pie de WhatsApp de Todo Jujuy
- **WHEN** una nota de `todojujuy` termina con «Recibí las noticias en tu celular sumándote al Canal de WhatsApp de TodoJujuy.com»
- **THEN** el texto devuelto no contiene «Canal de WhatsApp»
- **AND** conserva todo el texto anterior al aviso

#### Scenario: Oraciones repetidas
- **WHEN** el contenido repite tres veces una misma oración de 120 caracteres
- **THEN** el texto devuelto la contiene una sola vez, en la posición de la primera aparición

#### Scenario: Oraciones cortas repetidas se conservan
- **WHEN** el contenido repite dos veces «Sin embargo, no fue así.»
- **THEN** el texto devuelto conserva las dos apariciones

#### Scenario: Regla de una fuente no se aplica a otra
- **WHEN** una nota de `pregon` contiene la frase «Canal de WhatsApp» en medio del cuerpo
- **THEN** el texto devuelto conserva la frase y lo que sigue

#### Scenario: La nota no se modifica
- **WHEN** se llama `texto_para_indexar(noticia)`
- **THEN** `noticia.contenido` es idéntico antes y después de la llamada

### Requirement: fragmentar parte el texto en ventanas solapadas de tokens
El sistema SHALL implementar `fragmentar(texto, tokenizador, ventana=440, paso=220) -> list[str]` en `femiscraper/embeddings/fragmentos.py`. Los fragmentos SHALL cubrir todo el texto: la concatenación de los fragmentos, descontando los solapamientos, reproduce la secuencia completa de tokens. Ningún fragmento SHALL superar `ventana` tokens. Un texto de hasta `ventana` tokens SHALL producir exactamente un fragmento con el texto completo. Los fragmentos SHALL empezar cada `paso` tokens hasta que uno alcance el final del texto; el último SHALL terminar en el último token y contener tokens que el anterior no contiene. Un texto vacío o solo de espacios SHALL producir una lista vacía.

#### Scenario: Texto corto produce un fragmento
- **WHEN** se fragmenta un texto de 300 tokens con `ventana=440`
- **THEN** el resultado tiene un único fragmento igual al texto

#### Scenario: Texto largo se cubre completo
- **WHEN** se fragmenta un texto de 1.000 tokens con `ventana=440` y `paso=220`
- **THEN** el resultado tiene 4 fragmentos, que empiezan en los tokens 0, 220, 440 y 660
- **AND** cada token del texto aparece en al menos un fragmento
- **AND** el último fragmento termina en el último token del texto

#### Scenario: Ningún fragmento supera la ventana
- **WHEN** se fragmenta cualquier texto con `ventana=440`
- **THEN** todos los fragmentos tienen 440 tokens o menos

#### Scenario: Texto vacío
- **WHEN** se fragmenta `"   "`
- **THEN** el resultado es `[]`

### Requirement: Cada fragmento se embebe con el título antepuesto
El sistema SHALL construir el texto que se envía al embedder como `"{titulo}. {fragmento}"`, limitando el título a 48 tokens. El texto resultante, con el prefijo de pasaje del embedder incluido, SHALL NOT superar la longitud máxima de secuencia del modelo. El texto persistido del fragmento SHALL ser el fragmento sin título ni prefijo.

#### Scenario: Título antepuesto a cada fragmento
- **WHEN** una nota titulada «Condenaron al acusado» produce 3 fragmentos
- **THEN** los 3 textos enviados al embedder empiezan con «Condenaron al acusado. »

#### Scenario: Título largo se limita
- **WHEN** el título de la nota tiene 90 tokens
- **THEN** el texto enviado al embedder incluye solo los primeros 48 tokens del título
- **AND** su longitud total no supera el máximo del modelo

#### Scenario: Ningún fragmento se trunca
- **WHEN** se preparan los fragmentos de una nota de 5.000 tokens para `intfloat/multilingual-e5-base`
- **THEN** ningún texto enviado al embedder supera los 512 tokens contando el prefijo `"passage: "`

### Requirement: Embedders exponen un tokenizador para fragmentar
`Embedder` SHALL exponer `tokenizador`, un objeto con `codificar(texto) -> list` y `decodificar(ids) -> str`. `LocalEmbedder` SHALL usar el tokenizador del modelo cargado, sin tokens especiales. Los embedders que no disponen de tokenizador local SHALL proveer una aproximación por palabras con la misma interfaz.

#### Scenario: LocalEmbedder usa el tokenizador del modelo
- **WHEN** se construye `LocalEmbedder("intfloat/multilingual-e5-base", dim=768, ...)`
- **THEN** `len(embedder.tokenizador.codificar(texto))` coincide con la cantidad de tokens que el modelo asigna a `texto`, sin contar tokens especiales

#### Scenario: Ida y vuelta conserva el texto
- **WHEN** se llama `decodificar(codificar("La víctima tenía 34 años."))`
- **THEN** el resultado es «La víctima tenía 34 años.» salvo diferencias de espacios

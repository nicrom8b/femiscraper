## ADDED Requirements

### Requirement: Servicio ingest-job efímero y aislado del working tree

El `docker-compose.yml` SHALL declarar un servicio `ingest-job` con build target `serve`, bajo profile `jobs`, sin puertos publicados y sin bind mounts de código fuente. El servicio SHALL ejecutar `python -m femiscraper.main ingest` y terminar (proceso efímero, no long-running).

#### Scenario: ingesta manual con compose run
- **WHEN** se ejecuta `docker compose run --rm ingest-job`
- **THEN** el pipeline de ingesta corre completo y la salida incluye la línea de resumen `TOTAL:`

#### Scenario: el job corre el código de la imagen, no el working tree
- **WHEN** se modifica un archivo local sin rebuild y se ejecuta `docker compose run --rm ingest-job`
- **THEN** el job ejecuta el código empaquetado en la imagen, sin reflejar la modificación local

### Requirement: Scheduler crond en compose con timezone de Jujuy

El `docker-compose.yml` SHALL declarar un servicio `scheduler` (profile `cron`, `restart: unless-stopped`) que ejecute `crond` en foreground con `TZ=America/Argentina/Jujuy`, con el socket de Docker y el proyecto montados, y el crontab del repo (`scripts/crontab`) como crontab de root. La imagen SHALL extender `docker:cli` agregando el paquete `tzdata` — la imagen `docker:cli` pelada no lo incluye, por lo que `TZ=` no tiene ningún efecto sin él (validado empíricamente durante la implementación).

#### Scenario: el scheduler interpreta horarios en hora de Jujuy
- **WHEN** el servicio scheduler está corriendo
- **THEN** `docker compose exec scheduler date` reporta la hora local de Jujuy (UTC-3)

#### Scenario: el scheduler no se levanta en dev por default
- **WHEN** se ejecuta `docker compose up -d` sin profiles
- **THEN** el servicio scheduler no se inicia (requiere `--profile cron`)

### Requirement: Ingesta programada dos veces por día

El crontab versionado en `scripts/crontab` SHALL disparar `docker compose run --rm ingest-job` a las 06:00 y a las 13:00 hora de Jujuy, redirigiendo la salida del job al stdout del scheduler para que sea visible vía `docker compose logs scheduler`.

#### Scenario: corrida programada visible en logs
- **WHEN** crond dispara una corrida programada
- **THEN** `docker compose logs scheduler` contiene la salida del job, incluida la línea `TOTAL:` del resumen de ingest

#### Scenario: corridas solapadas no duplican trabajo
- **WHEN** una corrida programada se dispara mientras otra ingesta sigue corriendo
- **THEN** la nueva corrida hace skip por advisory lock y termina con exit 0

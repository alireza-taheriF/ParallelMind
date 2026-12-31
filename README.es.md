<p align="center"><a href="README.md">English</a> · <a href="README.zh-CN.md">简体中文</a> · <a href="README.es.md">Español</a> · <a href="README.fa.md">فارسی</a> · <a href="README.ja.md">日本語</a></p>

![ParallelMind](docs/assets/banner.svg)

# ParallelMind

**Permite que tu agente de IA ejecute miles de tareas con una sola misión.**

El agente decide qué buscar y qué resultados importan. ParallelMind coordina las lecturas independientes, aplica filtros y devuelve una selección ordenada. Funciona en local con Python 3.11 o posterior y sin clave de un modelo.

![Dos misiones con esperas simuladas](docs/assets/terminal.gif)

## Un ejemplo medido

En una [prueba de MCP con 100 registros](reports/v06/host.jsonl), una sola llamada devolvió los mismos 20 identificadores que 100 llamadas individuales. La mediana de datos intercambiados pasó de 127 982 a 5 537 bytes. Esta medida no indica cuánto consume tu suscripción.

![Tiempos de 100 solicitudes HTTP locales](docs/assets/http.svg)

En la [prueba local](reports/v06/README.md), ocho operaciones simultáneas dieron la mejor mediana. Para cálculos sencillos, un bucle de Python fue más rápido.

## Primeros pasos

Instala Git y [uv](https://docs.astral.sh/uv/). Estos comandos usan la rama de desarrollo 0.6.
~~~sh
git clone -b v0.6/universal-parallel-execution https://github.com/alireza-taheriF/ParallelMind.git
cd ParallelMind
uv sync --locked
uv run parallelmind demo --live
uv run parallelmind run examples/batch.json
~~~

## Conecta tu agente

Ejecuta `uv run parallelmind mcp` desde un cliente compatible con stdio. Se ha probado el cliente oficial de Python. Falta validar esta versión en ChatGPT, Codex, Claude Code, Cursor y Gemini CLI. [Configuración y prueba](docs/clients.md).

## De los datos a la respuesta

El [grafo](mission.json) respeta las dependencias. El [lote](examples/batch.json) recorre objetos anidados y selecciona campos. El [rango](examples/range.json) guarda el progreso en SQLite al usar el servicio local. Puedes pedir más resultados por página sin enviar todo el conjunto al modelo.

![Arquitectura](docs/assets/architecture.svg)

La [búsqueda de empleo](docs/sources.md) separa la ubicación de la empresa de los países desde los que se puede trabajar. La muestra no confirmó ninguna oferta que cumpliera todos los requisitos. Nunca se envían candidaturas.

## Alojamiento, seguridad y límites

El [piloto privado](docs/gateway.md) admite hasta cuatro usuarios invitados con credenciales y bases de datos independientes. No compartas la clave del propietario. Solo los rangos numéricos tienen un cursor persistente por bloques. El registro público sigue pendiente.

[Seguridad](SECURITY.md) · [Hoja de ruta](ROADMAP.md) · [Cómo colaborar](CONTRIBUTING.md) · [Licencia MIT](LICENSE)

Si te resulta útil, dale una estrella en GitHub y comparte una prueba reproducible.

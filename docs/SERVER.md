# Servidor HTTP local

Compila y arranca el listener desde la raíz del repositorio:

```sh
mkdir -p target
../sal/target/debug/sal build src/main.sal -o target/questdb-sal
./target/questdb-sal server tests/fixtures/h1 9000
```

En otra terminal, comprueba salud y una consulta JSON:

```sh
curl -fsS http://127.0.0.1:9000/health
curl -G --data-urlencode 'query=SELECT id, note FROM sensors LIMIT 2' http://127.0.0.1:9000/exec
```

El argumento de datos es la raíz que contiene el subdirectorio `db` (en esta fixture, `tests/fixtures/h1/db/sensors`). Para apuntar a otra base, pasa su raíz con esa misma estructura.

## Docker

Construye una imagen con el compilador SAL fijado a `../sal` HEAD `b3860d00c400c8f81b8d9922c8689cbfd4382417` y arranca el servidor con una fixture local en solo lectura:

```sh
docker build -t questdb-sal .
docker run --rm --name questdb-sal -p 9000:9000 \
  -v "$PWD/tests/fixtures/h1:/data:ro" questdb-sal
```

El endpoint queda disponible en `http://127.0.0.1:9000/health`; se pueden usar también `/exec` y `/query` como arriba. La imagen compila el ejecutable durante `docker build`, por lo que no necesita el checkout de `../sal` al arrancar. El runtime SAL liga el listener a `127.0.0.1`; el contenedor ejecuta `socat` para publicar el puerto 9000 en sus interfaces y reenviar las conexiones al listener interno. Para otra ruta o puerto publicados, pasa los argumentos `data-dir` y `port` al contenedor, por ejemplo `questdb-sal /data 9001` y publica `-p 9001:9001`.

El puerto predeterminado es `9000`. El argumento opcional acepta solo dígitos decimales en el rango `1..65535`; una entrada inválida muestra el uso y termina con código 2. Si el bind falla, se informa el host y puerto en stderr y el proceso termina con código 1. El listener acepta conexiones desde `127.0.0.1` y las distribuye entre cuatro workers; cada conexión se cierra después de una petición.

## PostgreSQL Wire (port inicial)

`pg-server <data-dir> [port]` abre un listener PostgreSQL v3 en loopback, con puerto predeterminado `8812`. Acepta StartupMessage, responde a SSLRequest con `N` y completa el handshake sin autenticación. Admite `SELECT * FROM tabla` sin cláusulas en protocolo simple y en el flujo extendido `Parse/Bind/Describe/Execute/Sync`, siempre sin parámetros. Envía metadatos y filas con NULLs por PostgreSQL Wire. Las demás consultas o binds con parámetros devuelven SQLSTATE `0A000`. No permite aún ejecutar migraciones ni usar los modelos de Seawater.

Para comprobar esta rebanada contra el mismo PostgreSQL Wire de `questdb-rust`:

```sh
python3 tools/compare_pgwire_select.py \
  --sal-bin /tmp/questdb-sal-pgwire-select-release \
  --rust-bin ../questdb-rust/target/release/qdb \
  --rust-commit 19b5bae5a8f28e449bac880c99dd28ac51050553 \
  --sal-commit 6bb41ea98ad1def1339413db648ba9d7d649fa7c \
  --output docs/perf/pgwire-select-20261127.json
```

El comparador admite `--protocol extended` para el flujo sin parámetros; el cliente real se prueba con `python3 tools/test_pgwire_pgsal.py --server-bin /tmp/questdb-sal-pgwire-final`. Los benchmarks simple y extended (un warmup y cinco repeticiones de 50 consultas) se reproducen con `tools/benchmark_pgwire_select.py`; sus salidas están en `docs/perf/pgwire-*-select-benchmark-20261127.json`. Solo caracterizan la consulta pequeña de la fixture y el transporte loopback.

- `GET /` y `GET /health` devuelven `{"status":"ok"}`.
- `GET /exec?query=<url-encoded SQL>`, `GET /execute?query=...` y `GET /api/v1/sql/execute?query=...` devuelven JSON. `/exec` decodifica con percent-encoding tanto la clave como el valor del parámetro. `/exec` sigue la ruta del servidor Rust hermano; las otras dos rutas se aceptan como nombres actuales de QuestDB.
- `POST /exec` devuelve `405 Method Not Allowed`, como el servidor Rust hermano.
- `POST /query` acepta SQL en el cuerpo y devuelve TSV como extensión local.
- `POST /query` también acepta `CREATE TABLE nombre (columna tipo, ...)` para tablas vacías, no-WAL y `PARTITION BY NONE`. Se puede consultar la tabla inmediatamente con `SELECT`; los tipos admitidos son boolean, byte, short, int, long, date, timestamp, float, double y texto/string. Tipos PostgreSQL comunes como `bigint`, `serial`, `text` y `varchar(n)` se mapean a esos tipos nativos.
- `POST /query` acepta además un `INSERT INTO nombre [(columnas)] VALUES (...)` de una fila. El append soporta boolean, short, int, long, date, timestamp, float, double y string; omitir columnas deja que el servidor genere `id` y `timestamp` cuando esas columnas existen. El almacenamiento vuelve a leer la tabla bajo lock antes de asignar defaults y publicar `_txn`.
- `POST /query` acepta también `UPDATE nombre SET columna = literal [, ...] WHERE columna operador literal` y `DELETE FROM nombre WHERE columna operador literal`. Los operadores son `=`, `!=`, `<`, `<=`, `>` y `>=`; comparaciones de rango están limitadas a tipos numéricos, DATE y TIMESTAMP. Reescribe la tabla nativa desde staging para tablas NONE, no-WAL y sin timestamp designado. Solo se admite un predicado; `AND`, `OR` y `RETURNING` se rechazan.
- `POST /query` admite `DROP TABLE nombre` y `DROP TABLE IF EXISTS nombre` en tablas NONE sin WAL. El directorio se oculta con rename bajo lock antes de sincronizar y retirar sus archivos; `IF EXISTS` no falla si no hay catálogo o la tabla ya no existe. Identificadores entrecomillados, `CASCADE` y varias sentencias se rechazan.
- Los nombres de cabecera HTTP se comparan sin distinguir mayúsculas. Se admite `Content-Length`; las longitudes duplicadas y `Transfer-Encoding` se rechazan porque el servidor no implementa ese encuadre. El lector espera hasta 15 segundos por cada fragmento, como el servidor Rust.

El JSON contiene `query`, `columns`, `timestamp`, `dataset` y `count`, siguiendo `qdb-server/src/http.rs` del hermano. Columnas simples de los tags SAL existentes se serializan directamente desde los `Scalar`, también después de filtros, orden y límite: `BOOLEAN`, `BYTE`, `SHORT`, `CHAR`, `INT`, `LONG`, `DATE`, `TIMESTAMP`, `FLOAT`, `DOUBLE`, `STRING`, `SYMBOL` y `VARCHAR` (`SYMBOL` se anuncia como `VARCHAR`, como en Rust). También admite aliases, casts `::string`, `::symbol`, `::varchar`, `::char`, `::byte`, `::short`, `::int`, `::long`, `::float`, `::double`, `::boolean`, `::date` y `::timestamp` sobre fuentes aceptadas por el validador SQL, aritmética por literal (`+`, `-`, `*`, `/`, `%`) sobre `LONG`, `INT` y `DOUBLE`, `abs()` para columnas numéricas; `sign()`, `floor()` y `ceil()` para columnas numéricas y literales numéricos/NULL; y `exp()`, `ln()`, `sin()`, `cos()` y `sqrt()` para números/literales. `sin()` y `cos()` admiten además columnas DATE/TIMESTAMP. Los metadatos de `abs()` reflejan su tipo de resultado: BYTE/SHORT→SHORT, INT→INT, LONG→LONG y FLOAT/DOUBLE→DOUBLE; `sign()` conserva el tipo de una columna, y para literales devuelve INT/LONG/DOUBLE según el argumento (NULL produce BYTE); `floor()`/`ceil()` devuelven FLOAT para BYTE/SHORT/INT/FLOAT y enteros literales dentro de i32, y DOUBLE para LONG/DOUBLE y literales Double/NULL; las demás funciones matemáticas y `::double` publican DOUBLE. Otras expresiones aún se rechazan. Los errores SQL se devuelven como JSON con `query`, `error` y `position`. El escapado conserva los bytes UTF-8 no ASCII y codifica comillas y controles JSON.

Ejemplo:

```sh
curl --data-binary 'SELECT id, reading FROM sensors' http://127.0.0.1:9000/query
```

Este es el primer servicio utilizable del port. El JSON de `/exec` cubre solo el subconjunto descrito arriba. CREATE, INSERT, UPDATE, DELETE y DROP usan locks por directorio y GNU `sync -f` antes de publicar con rename; los cuatro workers HTTP además serializan el despacho SQL dentro del proceso para proteger la publicación del catálogo. Esto no coordina con otro proceso QuestDB/Rust escribiendo la misma base. UPDATE/DELETE solo cubren tablas NONE, no-WAL y sin timestamp designado, un predicado simple y literales; los operadores de rango solo comparan tipos numéricos y temporales. DROP solo cubre NONE y no-WAL. Tampoco implementa PostgreSQL wire, autenticación, TLS ni bind externo. El runtime SAL actual fija `tcp_listen` a loopback; el relay Docker solo expone el servicio HTTP y no cambia ese runtime.

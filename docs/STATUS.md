# Estado del port SAL

## Estado actual — 2026-11-16

| Área | Estado | Evidencia / límite |
| --- | --- | --- |
| Bootstrap documental | verified | `AGENTS.md`, `docs/MIGRATION.md`, `.agents/skills/`. |
| `qdb-types`: tags, sentinels, tipos, fechas y errores | in-progress | `src/qdb_types.sal` porta tags/versiones/sentinels, enum `Scalar`, `type_tag`, `type_name`, conversión días↔fecha civil, parseo UTC DATE/TIMESTAMP, ajuste del timestamp clamp inferior, formato float shortest round-trip y `Error` con posición explícita. `tests/test_qdb_types.sal` contiene regresiones para flags, borrados, NULL tipado, época Unix, fecha anterior a época, fracciones 3/6/9 dígitos, exceso de precisión, campos inválidos, clamp de timestamp y formatos float de borde. Fuente: `../questdb-rust` commit `72d535d37bdc1dded435fee84fcaf04a7898d20a`, `crates/qdb-types/src/lib.rs`. `sal check` de ambos archivos pasó con el compilador de `../sal` construido en `/tmp/questdb-sal-toolchain`; no se ejecutó el programa. Los casos no se compararon en runtime con Rust/QuestDB. `OptionalInt` es el equivalente local de `Option<i64>` y sus tags/contratos todavía requieren cotejo. |
| Restante de `qdb-types` | in-progress | El formato shortest float y el clamp de año inferior están implementados/compilados pero esperan cotejo runtime. Otros extremos temporales y la conversión IEEE-754/detección NaN requieren verificación runtime. |
| Lectura de ficheros, `_meta`, `_txn`, columnas y salida CLI | in-progress | `src/qdb_storage_io.sal` lee archivos acotados; `src/qdb_storage_meta.sal` valida cabecera 10.1.0, NONE/DAY, WAL off, tags y UTF-16; `src/qdb_storage_txn.sal` selecciona A/B y valida filas/mapas/particiones; `src/qdb_storage_column.sal` descodifica tipos fijos, sentinels, FLOAT/DOUBLE, STRING, SYMBOL, VARCHAR y UTF-8. `src/qdb_storage_table.sal` integra `PARTITION BY NONE` y renderiza TSV; `src/main.sal` ejecuta consultas SQL con CLI `<data-dir> "<SELECT ...>"`. Regresiones en `tests/test_qdb_storage_{meta,txn,column,table}.sal`. `sal check` pasó en las fuentes/regresiones y `sal build tests/test_qdb_storage_table.sal -o /tmp/qdbsal-table-regression` generó el ejecutable. En la actualización actual pasaron `standard check src/main.sal`, `sal check src/main.sal` y `sal build src/main.sal -o /tmp/questdb-sal-cli`. No se ejecutó ningún binario/regresión ni se cotejó salida con Rust. Fuente Rust: `crates/qdb-storage/src/{bytes,meta,txn,column,table}.rs`; sin cambios en esos crates hasta el commit `c61b37551af1d4e3e41436d54fed3c93e76fafd8`. DAY sigue sin implementarse. |
| SQL: proyección, filtros, orden y límite | in-progress | `src/qdb_sql_query.sal` acepta proyección con alias `AS` para columnas simples y suma/resta/multiplicación/división/módulo por literal numérico/NULL para LONG, INT y DOUBLE, bitwise AND/OR/XOR entre columnas LONG/INT, igualdad/desigualdad `=`/`<>`/`!=` entre columnas LONG/INT o textuales, y casts `::string`/`::long`/`::int`/`::double` sobre tags soportados por `Scalar`; filtros booleanos (`ok`, `true`/`false`, comparadores, IN, `IS [NOT] NULL` por columna), enteros dentro/fuera de rango y decimales, `ORDER BY` multiclave y `LIMIT` firmado/rangos `lo, hi`. Aplica límite tras filtro/orden y slice desde el final. `tests/test_qdb_sql_query.sal` documenta NULL, unicode, precedencia, ceros float con signo, orden lexicográfico/empates, límites/rangos, filtros decimales/NULL/booleanos, alias y expresiones proyectadas. Referencias Rust por unidad: commits `c61b37551af1d4e3e41436d54fed3c93e76fafd8` (filtros/orden inicial), `4564c10133a8bd2ecf1e7e0c1f0203c1143965bd` (LIMIT/decimales), `85ef5bfcbef035f5eef93d61d3f600368bbab056` (NULL, orden multiclave, literales fuera de rango, booleanos y etiquetas), `150e06700c429f36d632a062d10cec105594d2fc` (aritmética +, -, *, /), `47ad61c9437377cb838ea7dc5a465f01cda290fa` (%) y `604d3a1511e95efcd5a50ffc174610615c77d963` (&, |, ^), `bd2158da91c964fa92e8e8ee3cc1fd828a6fe89c` (=) y `801f9ad67cd96ddd2364333b499aae9468007d61` (<> y !=), `bac07980be7731e9ad62eee9b83b52f100c8a994` (`::string`), `80287de0e111c77dc2de5d90768484af8d184ca2` (`::long`) y `c27fbd27b6a261965a4e1a9da93a196b76ea061a` (`::int`, `::double`). `standard check`, `sal check` y `sal build` pasaron para query/test/CLI; los ejecutables no se ejecutaron. Paridad runtime y rendimiento siguen sin medir. La conversión decimal iterativa no garantiza el mismo redondeo que `str::parse::<f64>` para todos los valores. Alias en expresiones/ORDER BY y otros comparadores proyectados entre columnas siguen sin implementar; `WHERE NULL` falla al parsear y `NOT NULL` se porta como true. |
| Fixture binaria | verified | Copia de `sensors` en `tests/fixtures/h1/db/sensors` (104 KiB), creada por QuestDB OSS 10.1.0 commit `e11c837f8a169b533540bd6fa57ef3d520b68ad9`; cuatro filas, 13 columnas, NONE/WAL off. `load.sql`, `README.md` y `SHA256SUMS` conservan procedencia/reproducción/checksums. `sha256sum -c SHA256SUMS` confirmó los 24 archivos. Solo se copió la tabla, sin corpus `expected/` ni `target/`. |
| Referencia `questdb-rust` | in-progress | El commit varía por unidad y se registra al iniciarla: `c61b37551af1d4e3e41436d54fed3c93e76fafd8` para filtros/ORDER BY inicial; `4564c10133a8bd2ecf1e7e0c1f0203c1143965bd` para LIMIT/decimales; `85ef5bfcbef035f5eef93d61d3f600368bbab056` para NULL, orden multiclave, booleanos y alias. Último HEAD observado al iniciar `::string`: `bac07980be7731e9ad62eee9b83b52f100c8a994`; revalidar antes de otra unidad. |
| Oráculo QuestDB | not-started | No hay oráculo ni fixtures en este repo. Reutilizar solo evidencia verificable del hermano y documentar procedencia. |
| Toolchain / dependencia de IO | in-progress | `Sal.toml` declara `io = { std = "io" }`; `/tmp/questdb-sal-toolchain/debug/sal install` creó `sal_modules/io` y permitió compilar la ruta de lectura. `sal_modules/` y `target/` quedan ignorados. |
| Rendimiento SAL vs `questdb-rust` | not-started | Hay parsers estáticos pero aún no un camino de consulta equivalente ejecutado. Exigirá escenario reproducible, ≥5 repeticiones, p50/p99, memoria/IO y comando documentado (ver `docs/MIGRATION.md`). |
| Rendimiento vs QuestDB 10.1.0 | not-started | No hay servidor/oráculo local configurado en este repo; la tabla fixture ya está versionada localmente. No se declaran comparaciones relativas. |

## Incidencias abiertas en `sal`

Ninguna. Cualquier fallo del compilador, runtime, stdlib o tooling de SAL debe abrirse en `github.com/demonodojo/sal` y enlazarse desde aquí.

## Próximo paso

### Unidad completada: filtros SQL compuestos

- Referencia registrada: `../questdb-rust` commit `c61b37551af1d4e3e41436d54fed3c93e76fafd8`; `crates/qdb-sql/src/parse.rs` (`parse_filter_or`, `parse_filter_and`, `parse_filter_atom`) y `exec.rs` (`row_matches`), test `where_alias_in_lists_compose_with_boolean_logic`.
- Dependencias SAL: filtros de comparación y listas ya portados; sin dependencias nuevas.
- Criterio: `AND` tiene mayor precedencia que `OR`; paréntesis y `NOT` unario agrupan predicados; conservar evaluación individual de `IN`/`NOT IN` y comparación. Rechazar operandos faltantes y paréntesis desbalanceados. No incorporar alias en esta unidad.
- Casos de aceptación: `id IN (1,2) AND flags IN (10)`, `id IN (1) OR flags IN (0)`, `id IN (1) OR flags IN (0) AND note IN ('')`, y `NOT (id NOT IN (1) OR flags IN (0))`, tomados del test Rust.
- Estado: implementado y compilado; `standard check`, `sal check` y `sal build` pasaron para query/test/CLI. No se ejecutaron binarios; la paridad runtime y el benchmark quedan pendientes.

### Unidad completada: ordenación por una columna

- Referencia: `../questdb-rust` commit `c61b37551af1d4e3e41436d54fed3c93e76fafd8`; `qdb-sql/src/parse.rs` (`parse_query`, cláusula ORDER BY) y `exec.rs` (`compare_asc`, `compare_values`, test `descending_order_matches_captured_exec`).
- Dependencias SAL: `SqlQuery`, `Table`, `Scalar` y el RPN de filtros; sin dependencias nuevas.
- Criterio: aceptar `ORDER BY <columna> [ASC|DESC]`; ordenar filas tras el filtro y antes de renderizar; desempates mantienen orden de entrada; NULL sube primero para tipos no flotantes y va al final para FLOAT/DOUBLE en ASC, invirtiéndose en DESC; columna desconocida genera error.
- Casos de aceptación: `ORDER BY id`, `ORDER BY reading DESC`, `ORDER BY note DESC`, ties y columna inexistente sobre H1.
- Dependencias registradas al iniciar: parser/ejecutor SQL SAL, acceso a `Table.columns`, comparadores de tipos de `qdb-types`; Rust sigue en el commit indicado.

- Estado: implementada y compilada; `sal check`, `standard check` y `sal build` pasaron para query/test/CLI. Los binarios no se ejecutaron. Queda cotejo runtime y benchmark.

### Unidad completada: `LIMIT` de filas

- Referencia al inicio: `../questdb-rust` commit `4564c10133a8bd2ecf1e7e0c1f0203c1143965bd`; `crates/qdb-sql/src/parse.rs` (`parse_query`, `parse_limit`, `parse_limit_int`, `single_limit`) y `exec.rs` (`apply_limit`, `limit_follows_timestamp_order`); test parser `query_order_by_and_limit`.
- Dependencias SAL: `SqlQuery`, parseo de cláusulas y `row_ids` tras filtros/ORDER BY; sin dependencia nueva.
- Criterio: portar límites firmados simples y forma `lo, hi` (incluidos extremos abiertos y `LIMIT n,`), detección de overflow/sintaxis, aplicación tras filtro y orden con índices negativos relativos al final. Mantener el error de Rust para `lo < 0 < hi` cuando la ruta usa orden de timestamp.
- Aceptación: `LIMIT 0`, positivo menor/mayor que filas, negativo, rangos de dos límites, `WHERE` + `ORDER BY`; errores decimal, incompleto y fuera de rango.
- Estado: implementado. Pasaron `/tmp/questdb-sal-toolchain/debug/sal check` para query/test/CLI, `../sal/target/debug/standard check src/qdb_sql_query.sal tests/test_qdb_sql_query.sal src/main.sal`, y `sal build` para regresión SQL y CLI. Los binarios no se ejecutaron; no se afirma paridad runtime ni benchmark.
- Limitación: el subconjunto SAL actual no implementa `limit_follows_timestamp_order` para expresiones/join/agrupaciones; en el camino de consulta simple se conserva la regla para la única columna de orden. Los errores del parser comunican la categoría, no el texto exacto de Rust.

### Unidad completada: orden total de FLOAT/DOUBLE

- Fuente inicial: `../questdb-rust` commit `4564c10133a8bd2ecf1e7e0c1f0203c1143965bd`, `crates/qdb-sql/src/exec.rs` (`compare_values`, `total_cmp`) y fixture H1 (`reading`, `score`). Revalidar HEAD al empezar.
- Dependencias: `Scalar`, funciones IEEE-754 en `qdb-types` y comparator de `ORDER BY` SAL.
- Criterio: distinguir `-0.0` de `+0.0` en ASC/DESC según `f64::total_cmp`/`f32::total_cmp`; mantener NULL y demás valores numéricos.
- Aceptación: `tests/fixtures/h1/load.sql` define `reading` como `1.5`, NULL, `+0.0`, `-0.0` y `score` como `1.25`, NULL, `+0.0`, `-1.5`. Ordenar en ambos sentidos y comprobar orden relativo. No ampliar a NaN salvo que pueda representarse sin confundir sentinels de NULL.
- Estado: `sql_sort_values` desempata floats numéricamente iguales según el signo preservado por `scalar_to_string`; se añadieron expectativas ASC/DESC para ambos ceros y FLOAT/DOUBLE. Pasaron `sal check`, `standard check` y `sal build` de la regresión y CLI. Los binarios no se ejecutaron; runtime y benchmark pendientes.

### Unidad completada: literales decimales en filtros

- Fuente inicial: `../questdb-rust` commit `4564c10133a8bd2ecf1e7e0c1f0203c1143965bd`; `crates/qdb-sql/src/parse.rs` (`parse_literal`, `parse_number`) y `exec.rs`, test `where_float_double_scalar_in_lists_match_questdb`.
- Dependencias: parser de literales/`Scalar`, validación de tipos y comparadores `WHERE`/`IN` SAL.
- Criterio: aceptar decimal y notación científica finita como `Scalar::Double`; preservar comparación numérica de igualdad (incluye `-0.0 == +0.0` en predicados) y admitirlos en filtros/listas FLOAT/DOUBLE; rechazar sintaxis malformada, infinito/overflow y underflow a cero.
- Aceptación: `reading > 0.5`, `reading IN (-0.0)`, decimal en notación científica y decimal malformado sobre H1; literal decimal en columna entera debe fallar explícitamente.
- Estado: implementado y compilado; pasaron `sal check`, `standard check` y `sal build` de regresión SQL y CLI. Binarios no ejecutados, así que no hay cotejo runtime ni medición.
- Limitación: la conversión decimal iterativa no garantiza redondeo idéntico a Rust para todo `f64`; enteros fuera de rango i64 se rechazan aunque Rust los convierte a Double cuando caben en f64.

### Unidad completada: predicados `IS NULL` / `IS NOT NULL`

- Referencia al inicio: `../questdb-rust` commit `85ef5bfcbef035f5eef93d61d3f600368bbab056`; `crates/qdb-sql/src/parse.rs` (`parse_filter_atom`) y `exec.rs` (`row_matches`, `where_is_null_handles_arithmetic_and_parenthesized_projections`, `where_text_scalar_is_null_predicates_match_questdb`).
- Dependencias SAL: `SqlFilter`, RPN booleano y `scalar_is_null`.
- Criterio: admitir `col IS NULL` y `col IS NOT NULL` como predicados sin literal; conservar su composición con `AND`/`OR`/`NOT` y resolver columna inexistente con error explícito.
- Aceptación: columnas enteras, FLOAT, STRING/SYMBOL con NULL y no-NULL, paréntesis/composición y error por columna desconocida.
- Estado: `SqlIsNullFilter` se valida por nombre y se ejecuta dentro del programa booleano; se añadieron casos H1 de tipos integer/FLOAT/STRING, composición y errores. Pasaron `sal check`, `standard check` y `sal build` de regresión SQL y CLI. Binarios no ejecutados; runtime y benchmark pendientes.

### Unidad completada: `ORDER BY` con varias columnas

- Referencia al inicio: `../questdb-rust` commit `85ef5bfcbef035f5eef93d61d3f600368bbab056`; `crates/qdb-sql/src/parse.rs` (bucle de claves de `parse_query`) y `exec.rs` (bucle lexicográfico en `execute_on`, test `multi_column_order_matches_captured_exec`).
- Dependencias SAL: parser/ejecutor de `ORDER BY` actual, comparator total por tipo, `row_ids` estable.
- Criterio: aceptar dos o más claves con dirección opcional por clave; comparar lexicográficamente y conservar orden de entrada si todas las claves empatan; error explícito para clave desconocida.
- Aceptación: mezcla ASC/DESC, NULL en claves secundarias, igualdad de primera clave con desempate por segunda y empates completos.
- Estado: `SqlQuery` conserva lista de claves/direcciones y el insertion sort compara lexicográficamente; se añadieron casos Rust de H1 para claves mixtas, desempate por NULL/valor y float secundario. Pasaron `sal check`, `standard check`, `sal build` de regresión SQL/CLI y `git diff --check`. Binarios no ejecutados; runtime y benchmark pendientes.

### Unidad completada: literales enteros fuera de rango

- Referencia al inicio: `../questdb-rust` commit `85ef5bfcbef035f5eef93d61d3f600368bbab056`; `crates/qdb-sql/src/parse.rs` (`parse_number`) convierte `i64::MIN` y enteros fuera de rango i64 a Double cuando f64 los representa finitamente.
- Dependencias: parser numérico SAL y validación/comparación de filtros `Long`/`Double`.
- Criterio: igualar al menos casos `i64::MIN`, `i64::MAX + 1`, desbordamiento de f64 y signos; no confundir integer literal con decimal en la forma del scalar.
- Aceptación: parseo y ejecución sobre H1 con comparación/IN FLOAT y errores en columnas incompatibles.
- Estado: enteros que desbordan i64 y `i64::MIN` se conservan como `Double` si `format_float` confirma un valor finito; se añadieron casos de comparación/IN. Pasaron `sal check`, `standard check` y `sal build` de regresión y CLI. Binarios no ejecutados; cotejo runtime y benchmark pendientes.
- Limitación: el acumulador decimal SAL no garantiza el redondeo correctamente redondeado de Rust `str::parse::<f64>` para magnitudes grandes.

### Unidad completada: predicado de columna booleana

- Referencia al inicio: `../questdb-rust` commit `85ef5bfcbef035f5eef93d61d3f600368bbab056`; `crates/qdb-sql/src/parse.rs` (`parse_filter_atom`) y `exec.rs` (`Filter::BooleanColumn`, `row_matches`). Revalidar HEAD al empezar.
- Dependencias: parser de predicados SAL, validación por `TAG_BOOLEAN`, RPN `NOT` ya existente.
- Criterio: aceptar `WHERE ok` como true solo para `Boolean(true)`; `false` y NULL no seleccionan filas. Rechazar columnas no booleanas y desconocidas; conservar `NOT ok` y composición.
- Aceptación: sobre H1, `WHERE ok` selecciona id `1` y NULL; `WHERE NOT ok` selecciona `2` y `-1`; `WHERE id` falla por tipo; columna desconocida falla.
- Estado: `SqlBooleanFilter` valida el tipo de columna y selecciona solo `Boolean(true)`; `NOT`/composición siguen por RPN. Se añadieron casos H1 de true/false/null, composición, tipo incompatible y desconocida. Pasaron `sal check`, `standard check` y `sal build` de regresión SQL/CLI. Binarios no ejecutados; runtime y benchmark pendientes.
- Limitación: el error de tipo es genérico (`unsupported comparison...`) y no reproduce el texto exacto de Rust.

### Unidad completada: predicados booleanos literales

- Revalidar HEAD al inicio; referencia Rust `parse_filter_atom` y `row_matches`, casos `WHERE true` y `WHERE false` en `exec.rs`.
- Dependencias: programa RPN y evaluación de filtros SAL.
- Criterio: `WHERE true` mantiene todas las filas, `WHERE false` ninguna, y `NOT`/`AND`/`OR` operan sobre ellas; `WHERE NULL` falla como expresión no booleana y `NOT NULL` equivale a true en Rust.
- Aceptación: literales true/false solos y combinados, más NULL y literal no booleano como errores explícitos.
- Estado: añadidos `SqlBooleanConstant`, evaluación RPN para true/false y forma especial `NOT NULL`; regresiones compiladas para solos/composición y errores. Pasaron `sal check`, `standard check` y `sal build` de regresión SQL/CLI. Binarios no ejecutados; runtime y benchmark pendientes.
- Limitación: `NOT (NULL)` y otras composiciones parentizadas que contienen NULL siguen rechazadas durante el parseo, mientras Rust lo representa como literal booleano nulo y devuelve error/resultado según NOT.

### Unidad completada: alias de proyección simple

- Referencia al inicio: `../questdb-rust` commit `85ef5bfcbef035f5eef93d61d3f600368bbab056`; `crates/qdb-sql/src/parse.rs` (`parse_select_list`, `ColumnExpr { name, label }`) y `exec.rs` (`SelectList::Columns`). Rust conserva etiqueta en parseo, aunque el executor de columnas simples actualmente emite el nombre físico; etiquetas sí se consumen en la ruta `Projection`.
- Dependencias SAL: lista de columnas proyectadas, encabezado TSV, búsqueda case-insensitive de columnas y parser SQL.
- Criterio: aceptar `SELECT col AS alias` para columnas simples; resolver datos por el nombre físico y presentar el alias como encabezado. No admitir alias desnudo ni `ORDER BY alias` en esta unidad; el camino simple Rust no aporta evidencia para ese comportamiento.
- Aceptación: alias simple/múltiple, combinación con `ORDER BY` por nombre físico, salida sin alias intacta, alias ausente o expresión de alias inválida como error.
- Nota de compatibilidad: emitir el alias en salida difiere del executor Rust actual para `SelectList::Columns`; es el comportamiento SQL esperado, pendiente de cotejo con QuestDB 10.1.0.
- Estado: el parser guarda nombres físicos y etiquetas en paralelo; el executor muestra la etiqueta para columnas simples. Se añadieron casos simples/múltiples, con orden por nombre físico, error de alias ausente y rechazo de `ORDER BY alias`. Pasaron `sal check`, `standard check`, `sal build` de regresión y CLI, y `git diff --check`. Binarios no ejecutados; runtime/benchmark y cotejo con QuestDB pendientes.
- Diferencia: `questdb-rust` conserva `ColumnExpr.label` pero el camino `SelectList::Columns` del executor emite actualmente el nombre físico; SAL muestra el alias por semántica SQL. `ORDER BY alias` sigue fuera de alcance porque el executor Rust simple resuelve claves contra nombres físicos.

### Unidad completada: suma simple en proyección

- Referencia al inicio: `../questdb-rust` commit `85ef5bfcbef035f5eef93d61d3f600368bbab056`; fuente `parse_select_list`/`parse_add` en `crates/qdb-sql/src/parse.rs` y `resolve_add`/`add_value`/`ad_matches_captured_exec` en `exec.rs`.
- Dependencias: columnas proyectadas con alias, parser de literales, lectura de `Scalar` y render TSV.
- Criterio: aceptar `SELECT columna + entero` y `+ NULL` para columnas LONG, INT y DOUBLE; propagar NULL; mantener etiqueta `columna + literal` o aplicar `AS alias`; errores explícitos para columna desconocida y tipos no soportados. Para INT, conservar el cast/wrapping a i32 de Rust.
- Aceptación H1: `id + 1` produce 2, 3, NULL, 0; `flags + 1` produce 11, NULL, 1, 43; `id + NULL` devuelve NULL; variante con alias y nombre de columna inválido.
- Estado: parser de proyección conserva columna física, literal, operación y etiqueta; el runner valida el tipo antes de filas y calcula la suma al renderizar. Se añadieron casos H1 para LONG, INT, NULL, alias combinado con ORDER BY físico, columna desconocida y tipo incompatible. Pasaron `/tmp/questdb-sal-toolchain/debug/sal check src/qdb_sql_query.sal`, el mismo check para `tests/test_qdb_sql_query.sal`, `../sal/target/debug/standard check src/qdb_sql_query.sal tests/test_qdb_sql_query.sal src/main.sal`, `sal build tests/test_qdb_sql_query.sal -o /tmp/qdbsal-sql-addition-regression`, `sal build src/main.sal -o /tmp/questdb-sal-cli` y `git diff --check`. No se ejecutaron binarios por instrucción. Paridad runtime, QuestDB y benchmark pendientes.

### Unidad completada: resta simple en proyección

- Fuente y commit al inicio: `../questdb-rust` `150e06700c429f36d632a062d10cec105594d2fc`; `crates/qdb-sql/src/parse.rs` (`parse_add`, `ArithOp::Sub`) y `crates/qdb-sql/src/exec.rs` (`resolve_add`, `add_value`, test `mn_matches_captured_exec`).
- Dependencias SAL: la suma proyectada del slice anterior, `Scalar`, parser numérico, renderer TSV y fixture H1.
- Criterio: admitir `columna - literal` en LONG/INT/DOUBLE con etiqueta default `columna - literal`, alias `AS`, propagación de NULL, aritmética entera wrapping compatible con Rust y error para columnas/tipos no soportados. Operadores `*`, `/`, `%` siguen fuera del corte.
- Aceptación H1: `id - 1` da `0, 1, NULL, -2`; `flags - 1` da `9, NULL, -1, 41`; `id - NULL` da todo NULL; alias más `ORDER BY` físico, columna desconocida y tipo no soportado.
- Estado: parser conserva el operador de suma/resta y el label; el runner aplica resta en LONG/INT/DOUBLE, preserva wrapping INT y valida tipo antes de renderizar. Se añadieron casos H1 para LONG, INT, NULL, alias combinado con ORDER BY físico, columna desconocida y tipo no soportado. Pasaron `/tmp/questdb-sal-toolchain/debug/sal check src/qdb_sql_query.sal`, el mismo check para `tests/test_qdb_sql_query.sal`, `../sal/target/debug/standard check src/qdb_sql_query.sal tests/test_qdb_sql_query.sal src/main.sal`, `sal build tests/test_qdb_sql_query.sal -o /tmp/qdbsal-sql-subtraction-regression`, `sal build src/main.sal -o /tmp/questdb-sal-cli` y `git diff --check`. No se ejecutaron binarios. Runtime diferencial, QuestDB y benchmark pendientes.

### Unidad completada: multiplicación simple en proyección

- Fuente y commit al inicio: `../questdb-rust` `150e06700c429f36d632a062d10cec105594d2fc`; `crates/qdb-sql/src/parse.rs` (`parse_add`, `ArithOp::Mul`) y `crates/qdb-sql/src/exec.rs` (`resolve_add`, `add_value`, test `cc_matches_captured_exec`).
- Dependencias SAL: suma/resta proyectadas del slice anterior, `Scalar`, parser numérico, renderer TSV y fixture H1.
- Criterio: admitir `columna * literal` para LONG, INT y DOUBLE, mantener precedencia del signo del literal, etiqueta y alias, NULL y aritmética wrapping para INT. División, módulo y expresiones entre dos columnas quedan fuera.
- Aceptación H1 según `tests/fixtures/h1/expected/{mu_flags,mu_null,mu_zero}.tsv`: `id * 2` produce 2, 4, NULL, -2; `flags * 2` produce 20, NULL, 0, 84; `reading * 0` produce 0.0, NULL, 0.0, -0.0; también `id * NULL`, alias/orden, columna desconocida y tipo no soportado.
- Estado: parser conserva operador, literal y etiqueta; el runner multiplica LONG/INT/DOUBLE, incluidos literales con signo y NULL, preserva wrapping INT y valida tipo antes de renderizar. Se añadieron casos H1 que siguen `expected/mu_{flags,null,zero}.tsv`, literal negativo, alias/ORDER BY, columna desconocida y tipo no soportado. Pasaron `/tmp/questdb-sal-toolchain/debug/sal check src/qdb_sql_query.sal`, el mismo check para `tests/test_qdb_sql_query.sal`, `../sal/target/debug/standard check src/qdb_sql_query.sal tests/test_qdb_sql_query.sal src/main.sal`, `sal build tests/test_qdb_sql_query.sal -o /tmp/qdbsal-sql-multiplication-regression`, `sal build src/main.sal -o /tmp/questdb-sal-cli` y `git diff --check`. No se ejecutaron binarios. Runtime diferencial, QuestDB y benchmark pendientes.

### Unidad completada: división simple en proyección

- Fuente y commit al inicio: `../questdb-rust` `150e06700c429f36d632a062d10cec105594d2fc`; `crates/qdb-sql/src/parse.rs` (`parse_add`, `ArithOp::Div`) y `crates/qdb-sql/src/exec.rs` (`resolve_add`, `apply_i64`, `apply_f64`, `add_value`, test `dv_matches_captured_exec`).
- Dependencias SAL: suma/resta/multiplicación proyectadas del slice anterior, `Scalar`, parser numérico, renderer TSV y fixture H1.
- Criterio: aceptar división de columnas LONG/INT/DOUBLE por literal numérico/NULL; división entera trunca hacia cero y devuelve NULL al dividir por cero; DOUBLE devuelve NULL para divisor cero y para resultado no finito; conservar alias, label y validación de tipos.
- Aceptación H1 según `expected/dv_{all,null,zero,read,flags}.tsv`: `id / 2` => 0, 1, NULL, 0; `flags / 2` => 5, NULL, 0, 21; `reading / 2` => 0.75, NULL, 0.0, -0.0; divisor NULL/cero, alias con ORDER BY, columna inexistente y tipo no soportado.
- Estado: parser conserva operador, literal y etiqueta; el runner hace división LONG/INT con truncamiento hacia cero, convierte divisor cero a NULL, preserva el caso wrapping `i64::MIN / -1` y convierte DOUBLE no finito a NULL. Se añadieron casos H1 conforme a `expected/dv_{all,null,zero,read,flags}.tsv`, división DOUBLE por cero/no finita, alias/ORDER BY, columna desconocida y tipo incompatible. Pasaron `/tmp/questdb-sal-toolchain/debug/sal check src/qdb_sql_query.sal`, el mismo check para `tests/test_qdb_sql_query.sal`, `../sal/target/debug/standard check src/qdb_sql_query.sal tests/test_qdb_sql_query.sal src/main.sal`, `sal build tests/test_qdb_sql_query.sal -o /tmp/qdbsal-sql-division-regression`, `sal build src/main.sal -o /tmp/questdb-sal-cli` y `git diff --check`. No se ejecutaron binarios; equivalencia runtime, QuestDB y benchmark pendientes.

### Unidad completada: módulo simple en proyección

- Fuente y commit al inicio: `../questdb-rust` `47ad61c9437377cb838ea7dc5a465f01cda290fa`; `crates/qdb-sql/src/parse.rs` (`parse_add`, `ArithOp::Mod`) y `crates/qdb-sql/src/exec.rs` (`resolve_add`, `apply_i64`, `apply_f64`, `add_value`, test `rm_matches_captured_exec`).
- Dependencias SAL: suma/resta/multiplicación/división proyectadas del slice anterior, `Scalar`, parser numérico, renderer TSV y fixture H1.
- Criterio: aceptar módulo LONG/INT/DOUBLE por literal numérico/NULL; resto entero conserva el signo del dividendo, divisor cero devuelve NULL, DOUBLE no finito devuelve NULL; conservar alias, etiqueta y validación de tipos.
- Aceptación H1 según `expected/rm_{all,null,zero,read,flags}.tsv`: `id % 2` => 1, 0, NULL, -1; `flags % 2` => 0, NULL, 0, 0; `reading % 2` => 1.5, NULL, 0.0, -0.0; divisor NULL/cero, alias/ORDER BY, columna desconocida y tipo no soportado.
- Estado: parser conserva operador, literal y etiqueta; el runner calcula módulo entero con resto del signo del dividendo, NULL con divisor cero, y DOUBLE con algoritmo de reducción por potencias de dos para evitar overflow del cociente. Se preserva el cero con signo y se convierte resultado DOUBLE no finito a NULL. Se añadieron casos H1 conformes a `expected/rm_{all,null,zero,read,flags}.tsv`, divisor `0.0`, negativo, alias/ORDER BY, columna desconocida y tipo incompatible. Pasaron `/tmp/questdb-sal-toolchain/debug/sal check src/qdb_sql_query.sal`, el mismo check para `tests/test_qdb_sql_query.sal`, `../sal/target/debug/standard check src/qdb_sql_query.sal tests/test_qdb_sql_query.sal src/main.sal`, `sal build tests/test_qdb_sql_query.sal -o /tmp/qdbsal-sql-modulo-regression`, `sal build src/main.sal -o /tmp/questdb-sal-cli` y `git diff --check`. No se ejecutaron binarios; paridad runtime y benchmark pendientes. La reducción DOUBLE requiere cotejo diferencial para precisión subnormal y patrones extremos.

### Unidad completada: bitwise AND entre columnas

- Fuente y commit al inicio: `../questdb-rust` `604d3a1511e95efcd5a50ffc174610615c77d963`; `crates/qdb-sql/src/parse.rs` (`starts_bitand`, `parse_bitand`) y `crates/qdb-sql/src/exec.rs` (`resolve_add`, `add_value`, test `bd_matches_captured_exec`).
- Dependencias SAL: proyección aritmética actual, lookup de columnas, `Scalar`, reglas de tipos LONG/INT.
- Criterio: admitir `SELECT a & b` solo para pares LONG/LONG, LONG/INT, INT/LONG e INT/INT; NULL se propaga; resultado LONG salvo INT/INT. Rechazar literal en la derecha y tipos no compatibles con error explícito.
- Aceptación H1 según `expected/bd_{all,flags,rev,none}.tsv`: `id & id`, `id & flags`, `flags & id`, filtro sin filas y columna derecha inexistente; cubrir pares LONG/LONG, INT/INT, LONG/INT, INT/LONG y NULL.
- Nota: los operadores bitwise Rust son entre columnas; el parser no ofrece `col & literal`.
- Estado: parser conserva nombre físico y segunda columna; runner valida ambas antes del recorrido, aplica las cuatro combinaciones LONG/INT y propaga NULL. Se añadieron los casos Rust H1 para LONG/LONG, INT/INT, LONG/INT e INT/LONG, más alias/ORDER BY, filtro vacío, columna derecha ausente, tipo incompatible y rechazo de literal. Pasaron `/tmp/questdb-sal-toolchain/debug/sal check src/qdb_sql_query.sal`, el mismo check para `tests/test_qdb_sql_query.sal`, `../sal/target/debug/standard check src/qdb_sql_query.sal tests/test_qdb_sql_query.sal src/main.sal`, `sal build tests/test_qdb_sql_query.sal -o /tmp/qdbsal-sql-bitand-regression`, `sal build src/main.sal -o /tmp/questdb-sal-cli` y `git diff --check`. No se ejecutaron binarios; runtime diferencial, QuestDB y benchmark pendientes.

### Unidad completada: bitwise OR entre columnas

- Fuente y commit al inicio: `../questdb-rust` `604d3a1511e95efcd5a50ffc174610615c77d963`; `crates/qdb-sql/src/parse.rs` (`starts_bitor`, `parse_bitor`) y `crates/qdb-sql/src/exec.rs` (`resolve_add`, `add_value`, test `vb_matches_captured_exec`).
- Dependencias SAL: resolución de dos columnas y tipos LONG/INT portada en el slice de bitwise AND; parser de SELECT con distinción de `|` frente a `||`.
- Criterio: aceptar `SELECT a | b` para pares LONG/LONG, LONG/INT, INT/LONG e INT/INT; NULL se propaga; resultado LONG salvo INT/INT. No consumir `||` como bitwise ni permitir literal a la derecha; mantener errores para columna ausente o tipos incompatibles.
- Aceptación H1 conforme a `expected/vb_{all,flags,rev,none}.tsv`: `id | id`, `id | flags`, `flags | id`, filtro vacío; además alias/ORDER BY, NULL, columna desconocida, tipo incompatible y rechazo de literal. Confirmar que los filtros lógicos existentes conservan `OR`.
- Estado: el parser distingue `|` simple de `||`, guarda la segunda columna y mantiene la etiqueta; el runner valida tipos/columnas y aplica OR bitwise para LONG/LONG, LONG/INT, INT/LONG e INT/INT con NULL propagado. Se añadieron casos H1 equivalentes a `expected/vb_{all,flags,rev,none}.tsv`, alias/ORDER BY, error de tipo/columna/literal y un filtro `OR` para comprobar que el operador lógico sigue funcionando. Pasaron `/tmp/questdb-sal-toolchain/debug/sal check src/qdb_sql_query.sal`, el mismo check para `tests/test_qdb_sql_query.sal`, `../sal/target/debug/standard check src/qdb_sql_query.sal tests/test_qdb_sql_query.sal src/main.sal`, `sal build tests/test_qdb_sql_query.sal -o /tmp/qdbsal-sql-bitor-regression`, `sal build src/main.sal -o /tmp/questdb-sal-cli` y `git diff --check`. No se ejecutaron binarios; runtime diferencial, QuestDB y benchmark pendientes.

### Unidad completada: bitwise XOR entre columnas

- Fuente y commit al inicio: `../questdb-rust` `604d3a1511e95efcd5a50ffc174610615c77d963`; `crates/qdb-sql/src/parse.rs` (`starts_bitxor`, `parse_bitxor`) y `crates/qdb-sql/src/exec.rs` (`resolve_add`, `add_value`, test `bx_matches_captured_exec`).
- Dependencias SAL: segunda columna, reglas LONG/INT y bitwise AND/OR proyectados.
- Criterio: admitir `SELECT a ^ b` para LONG/LONG, LONG/INT, INT/LONG e INT/INT; propagar NULL, producir LONG salvo INT/INT y fallar explícitamente con columna o tipo inválidos. No admitir literal derecho.
- Aceptación H1 según `expected/vx_{all,flags,rev,none}.tsv`: XOR entre pares, filtro sin filas, alias/ORDER BY, NULL, columna desconocida y tipo no compatible.
- Estado: el parser conserva la segunda columna y etiqueta; el runner aplica XOR para LONG/LONG, LONG/INT, INT/LONG e INT/INT y propaga NULL. Se añadieron casos H1 equivalentes a `expected/vx_{all,flags,rev,none}.tsv`, alias/ORDER BY y errores por columna, tipo o literal. Pasaron `/tmp/questdb-sal-toolchain/debug/sal check src/qdb_sql_query.sal`, el mismo check para `tests/test_qdb_sql_query.sal`, `../sal/target/debug/standard check src/qdb_sql_query.sal tests/test_qdb_sql_query.sal src/main.sal`, `sal build tests/test_qdb_sql_query.sal -o /tmp/qdbsal-sql-bitxor-regression`, `sal build src/main.sal -o /tmp/questdb-sal-cli` y `git diff --check`. No se ejecutaron binarios; runtime diferencial, QuestDB y benchmark pendientes.

### Unidad completada: igualdad entre columnas en proyección

- Fuente y commit al inicio: `../questdb-rust` `bd2158da91c964fa92e8e8ee3cc1fd828a6fe89c`; `crates/qdb-sql/src/parse.rs` (`starts_column_eq`, `parse_column_eq`) y `crates/qdb-sql/src/exec.rs` (`resolve_eq`, `compare_columns`, `compare_null_columns`, `eq_value`, test `qe_matches_captured_exec`).
- Dependencias SAL: lookup/validación de segunda columna, `Scalar`, comparadores ya usados en filtros y renderer de booleanos.
- Criterio: admitir `SELECT izquierda = derecha` en el subconjunto LONG/INT y STRING/SYMBOL/VARCHAR, devolver Boolean; un NULL contra valor da false, dos NULL se comparan según sus sentinels enteros o igualdad de texto. Errores explícitos para columna ausente y familias no soportadas. Otros comparadores y coerciones texto-número quedan fuera.
- Aceptación H1 según `expected/qe_{all,flags,rev,none,note}.tsv`: `id = id`, `id = flags`, `flags = id`, `note = note`, filtro sin filas, NULL, columna derecha desconocida y mezcla con BOOLEAN incompatible.
- Estado: `SqlQuery` reconoce `columna = otra_columna`; el runner resuelve ambas, valida el subconjunto LONG/INT y STRING/SYMBOL/VARCHAR, compara filas, emite Boolean y conserva NULL/null-sentinel según tipo. Se añadieron casos H1 equivalentes a `expected/qe_{all,flags,rev,none,note}.tsv`, alias/ORDER BY, error por columna ausente y mezcla LONG/BOOLEAN incompatible. Pasaron `/tmp/questdb-sal-toolchain/debug/sal check src/qdb_sql_query.sal`, el mismo check para `tests/test_qdb_sql_query.sal`, `../sal/target/debug/standard check src/qdb_sql_query.sal tests/test_qdb_sql_query.sal src/main.sal`, `sal build tests/test_qdb_sql_query.sal -o /tmp/qdbsal-sql-column-eq-regression`, `sal build src/main.sal -o /tmp/questdb-sal-cli` y `git diff --check`. No se ejecutaron binarios. Runtime diferencial, QuestDB y benchmark pendientes; coerciones texto/número y sentinels de otros tags se mantienen explícitamente fuera del corte.

### Unidad completada: desigualdad entre columnas en proyección

- Fuente y commit al inicio: `../questdb-rust` `801f9ad67cd96ddd2364333b499aae9468007d61`; `crates/qdb-sql/src/parse.rs` (`starts_column_ne`, `parse_column_ne`) y `crates/qdb-sql/src/exec.rs` (`resolve_eq`, `compare_columns`, `compare_null_columns`, `eq_value`, test `nq_matches_captured_exec`).
- Dependencias SAL: parser/evaluador de igualdad entre columnas y su manejo de NULL.
- Criterio: aceptar `<>` entre las mismas familias de columnas que `=`, invertir la igualdad con semántica Rust y conservar errores de nombre/tipo. Alias y orden físico permitidos.
- Aceptación H1 según `expected/nq_{all,flags,rev,none,note}.tsv`: comparaciones LONG/INT y STRING/STRING, NULL, filtro vacío, columna inexistente y tipo incompatible.
- Estado: el parser reconoce `<>` antes de `<`, conserva la etiqueta y reutiliza la validación/ejecución de igualdad para invertir cada resultado, incluidos NULL y sentinels. Se añadieron casos H1 equivalentes a `expected/nq_{all,flags,rev,none,note}.tsv`, alias/ORDER BY y errores de columna/tipo. Pasaron `/tmp/questdb-sal-toolchain/debug/sal check src/qdb_sql_query.sal`, el mismo check para `tests/test_qdb_sql_query.sal`, `../sal/target/debug/standard check src/qdb_sql_query.sal tests/test_qdb_sql_query.sal src/main.sal`, `sal build tests/test_qdb_sql_query.sal -o /tmp/qdbsal-sql-column-neq-regression`, `sal build src/main.sal -o /tmp/questdb-sal-cli` y `git diff --check`. No se ejecutaron binarios; runtime diferencial, QuestDB y benchmark pendientes.

### Unidad implementada: `!=` entre columnas en proyección

- Fuente y commit al inicio: `../questdb-rust` `801f9ad67cd96ddd2364333b499aae9468007d61`; `crates/qdb-sql/src/parse.rs` (`starts_column_neq`, `parse_column_neq`) y `crates/qdb-sql/src/exec.rs` (`resolve_eq`, `compare_columns`, `eq_value`, test `yn_matches_captured_exec`).
- Dependencias SAL: parser/evaluador de `<>` entre columnas, comparación de igualdad y propagación de NULL.
- Criterio: aceptar `!=` para el mismo subconjunto de tags que `=`/`<>`, preservando el spelling en etiqueta, NULL y errores.
- Aceptación H1 conforme a `expected/yn_{all,flags,rev,none,note}.tsv`: LONG/INT y STRING/STRING, filtro vacío, alias/ORDER BY, columna ausente y tipo incompatible.
- Estado: parser reconoce `!=` y `<>` separadamente, conserva el operador en la etiqueta y ambos reutilizan la inversión de igualdad. Se añadieron regresiones H1 para comparaciones LONG/INT en ambos sentidos, STRING, filtro vacío, alias/ORDER BY y errores de columna/tipo. Pasaron `/tmp/questdb-sal-toolchain/debug/sal check src/qdb_sql_query.sal`, el mismo check para `tests/test_qdb_sql_query.sal`, `../sal/target/debug/standard check src/qdb_sql_query.sal tests/test_qdb_sql_query.sal src/main.sal`, `sal build tests/test_qdb_sql_query.sal -o /tmp/qdbsal-sql-bang-neq-regression`, `sal build src/main.sal -o /tmp/questdb-sal-cli` y `git diff --check`. Los ejecutables no se corrieron; la paridad runtime con Rust/QuestDB y el benchmark siguen pendientes. No se declara `verified`.

### Unidad completada: cast de proyección `columna::string` (LONG/INT/texto)

- Fuente y commit al inicio: `../questdb-rust` `bac07980be7731e9ad62eee9b83b52f100c8a994`; `crates/qdb-sql/src/parse.rs` (`starts_colon_cast`, `parse_colon_cast`) y `crates/qdb-sql/src/exec.rs` (`resolve_cast`, `cast_scalar`, `cast_text`, `zs_matches_captured_exec`).
- Dependencias SAL: proyección simple, lookup case-insensitive de columnas, `Scalar` y renderer TSV.
- Criterio: admitir `columna::string` sobre LONG/INT y STRING/SYMBOL/VARCHAR; conservar NULL, texto y spelling del tipo en la etiqueta; alias y filtro vacío; errores para columna ausente, tipo destino y tags de origen fuera de este corte.
- Aceptación H1: `id::string`, `flags::string`, `note::string`; `NULL` de integer/texto, texto vacío y Unicode, alias/ORDER BY, `STRING` en mayúsculas, filtro sin filas, columna ausente, origen BOOLEAN y destino DATE no soportados.
- Estado de la primera rebanada: parser conserva el label y permite solo el destino STRING; runner valida los tags iniciales y convierte LONG/INT a decimal, conserva text y NULL. Se añadieron casos H1 para id, flags y note. Pasaron `/tmp/questdb-sal-toolchain/debug/sal check src/qdb_sql_query.sal`, el mismo check para `tests/test_qdb_sql_query.sal`, `../sal/target/debug/standard check src/qdb_sql_query.sal tests/test_qdb_sql_query.sal src/main.sal`, `sal build tests/test_qdb_sql_query.sal -o /tmp/qdbsal-sql-string-cast-regression`, `sal build src/main.sal -o /tmp/questdb-sal-cli` y `git diff --check`. El binario de regresión no se ejecutó; no hay paridad runtime, cotejo QuestDB ni benchmark. No se declara `verified`.
- Límite deliberado del slice: BOOLEAN, BYTE, SHORT, CHAR, FLOAT, DOUBLE, DATE y TIMESTAMP tienen conversión Rust implementada, pero falta cotejar sus reglas de formato en SAL.

### Unidad completada: ampliar `::string` a los tags restantes

- Fuente y commit al inicio: `../questdb-rust` `bac07980be7731e9ad62eee9b83b52f100c8a994`; `crates/qdb-sql/src/exec.rs` (`cast_text`, `cast_scalar`) y test `zs_matches_captured_exec`.
- Dependencias SAL: representación de cada tag en `Scalar`, `scalar_to_string`, `format_float`, formato UTC DATE/TIMESTAMP y sentinels de CHAR.
- Criterio: admitir casts a STRING para BOOLEAN/BYTE/SHORT/CHAR/FLOAT/DOUBLE/DATE/TIMESTAMP además de LONG/INT/texto; emular lowercase boolean, CHAR(0)→NULL, Unicode válido, NULL, ceros float con signo, no finitos y formato temporal. Mapear a NULL `CHAR(0)` y valores CHAR que no sean escalares Unicode, igual que `cast_text` de Rust.
- Aceptación H1: columnas `ok`, `b`, `code`, `ch`, `reading`, `score`, `day`, `ts`, además de `id`, `flags`, `note`; incluye NULL, CHAR(0), Unicode, `0.0`/`-0.0`, alias/orden y filtro vacío. Las expectativas H1 de los tipos numéricos/temporales se derivan de `tests/fixtures/h1/load.sql` y el formato documentado en Rust; runtime diferencial aún no ejecutado.
- Estado: se amplió la validación a todos los tags `Scalar` legibles en este slice. `sql_project_string_cast` emite texto decimal/integral, booleano lowercase, Unicode válido, NULL para CHAR(0)/surrogates y no finitos, y usa los formateadores temporales existentes. Pasaron `/tmp/questdb-sal-toolchain/debug/sal check src/qdb_sql_query.sal`, el mismo check para `tests/test_qdb_sql_query.sal`, `../sal/target/debug/standard check src/qdb_sql_query.sal tests/test_qdb_sql_query.sal src/main.sal`, `sal build tests/test_qdb_sql_query.sal -o /tmp/qdbsal-sql-string-cast-all-tags`, `sal build src/main.sal -o /tmp/questdb-sal-cli` y `git diff --check`. No se ejecutó el binario; no se afirma paridad runtime, QuestDB ni rendimiento.
- Límite pendiente: `format_float` SAL no está cotejado en magnitudes subnormales, exponentes extremos ni formatos científicos frente a `qdb-types::format_f64`; el formateador Rust también clampa algunos timestamps cercanos a su límite de año.

### Unidad implementada (runtime pendiente): clamp de año en `format_timestamp_micros`

- Fuente y commit al inicio: `../questdb-rust` `80287de0e111c77dc2de5d90768484af8d184ca2`; `crates/qdb-types/src/lib.rs` (`format_timestamp_micros`, `timestamp_year_clamps`, `split_subseconds`). El cambio más reciente del hermano toca SQL/error positions, no este helper; se fija HEAD igualmente.
- Dependencias SAL: `floor_div`, `civil_from_unix_days`, `format_year`, `split_subseconds`, aritmética Int de 64 bits.
- Criterio: replicar detección de overflow del origen de año de QuestDB y mapear los timestamps cercanos a `i64::MIN` a enero del año calculado por Rust, conservando hora, microsegundos y sufijo UTC. Evitar overflow intermedio en `wrapping_sub(i64::MIN)`.
- Aceptación: comparar `i64::MIN`, incrementos diarios cercanos y valores fuera de la ventana de clamp con el algoritmo Rust; checks/build permitidos, sin ejecutar regresiones hasta autorización.
- Estado: `format_timestamp_micros` aplica el ajuste de enero de Rust usando un umbral de días equivalente a su multiplicación wrapping, y calcula `value - i64::MIN` por ramas para evitar overflow. Se añadieron expectativas para `i64::MIN`, +1 día, +9 días y +10 días. Pasaron `/tmp/questdb-sal-toolchain/debug/sal check src/qdb_types.sal`, el mismo check para `tests/test_qdb_types.sal`, `../sal/target/debug/standard check src/qdb_types.sal tests/test_qdb_types.sal`, `sal build tests/test_qdb_types.sal -o /tmp/qdbsal-types-timestamp-clamp`, `sal build src/main.sal -o /tmp/questdb-sal-cli` y `git diff --check`. El binario no se ejecutó; no se afirma equivalencia runtime. El HEAD Rust se mantuvo en `80287de0e111c77dc2de5d90768484af8d184ca2` al cierre.

### Unidad en curso: formato float `Scalar` frente a Rust

- Fuente y commit al inicio: `../questdb-rust` `80287de0e111c77dc2de5d90768484af8d184ca2`; `crates/qdb-types/src/lib.rs` (`format_f32`, `format_f64`, `python_scientific`).
- Dependencias SAL: `format_float` delega a `FloatDecimal.format` en `src/qdb_float_format.sal`; su semilla es `Float.to_str()` (`sal_f64_bits_to_str`, `%.17g`), y contrasta candidatos mediante `str_to_f64_bits`.
- Criterio: igualar la salida Rust para finitos, ceros con signo, magnitudes grandes, científicos y subnormales; `NaN`/infinito siguen como `NULL`. No modificar `../sal`; usar el round-trip de bits del runtime para validar cada candidato decimal corto.
- Aceptación: comparar casos Rust y SAL con la misma secuencia de bits y strings esperados para cada frontera, y corregir cualquier diferencia observada antes de declarar paridad.
- Estado: se añadió `src/qdb_float_format.sal`; `FloatDecimal.format` parte del `%.17g` round-trip de SAL y busca de 1 a 17 cifras la forma más corta que `str_to_f64_bits` vuelva a mapear a los bits originales. Después aplica los umbrales Rust de entero ancho y fracción menor a `1e-4`, incluyendo el signo positivo del exponente. Se añadieron expectativas por bits para `0.1`, `1e-5`, `1e-4`, `1e16`, `1.2345678901234567`, el subnormal mínimo, `-0.0` e infinito negativo. Pasaron `/tmp/questdb-sal-toolchain/debug/sal check src/qdb_float_format.sal`, `sal check` para `src/qdb_types.sal` y `tests/test_qdb_types.sal`, `../sal/target/debug/standard check src/qdb_float_format.sal src/qdb_types.sal tests/test_qdb_types.sal`, `sal build tests/test_qdb_types.sal -o /tmp/qdbsal-types-float-format`, `sal build src/main.sal -o /tmp/questdb-sal-cli` y `git diff --check`. No se ejecutó ningún binario; la paridad float aún no está verificada y requiere comparación runtime autorizada.


### Unidad implementada (runtime pendiente): cast de proyección `columna::long`

- Fuente y commit al inicio: `../questdb-rust` `80287de0e111c77dc2de5d90768484af8d184ca2`; `crates/qdb-sql/src/parse.rs` (`starts_colon_cast`, `parse_colon_cast`) y `crates/qdb-sql/src/exec.rs` (`resolve_cast`, `cast_scalar`, `cast_i64`, `cast_finite_i64`, test `zl_matches_captured_exec`).
- Dependencias SAL: parser/renderer de `::string`, `Scalar`, tags de almacenamiento y parsing decimal estricto.
- Criterio: admitir `columna::long` en tags representados por `Scalar`; conservar NULL/sentinel `i64::MIN`, conversiones enteras/booleanas/texto numérico, truncamiento y saturación de float finito, y NULL para texto no numérico/no finitos. Preservar label `::long`, alias y filtros vacíos; error explícito para columna ausente y destino desconocido.
- Aceptación H1: `expected/zl_{all,flags,none,note,one}.tsv`; añadir bordes de texto entero válido/overflow, sentinel, float y alias. El caso `s.id::long` con tabla calificada en Rust queda fuera hasta portar alias/identificadores calificados.
- Estado: parser acepta `::string` y `::long` preservando el destino en la etiqueta. El runner valida tags y convierte BOOLEAN, enteros, fechas, timestamps, floats y texto numérico; los floats finitos truncan hacia cero, saturan como Rust y filtran el sentinel LONG, mientras no finitos/texto inválido producen NULL. Se añadieron regresiones para H1 `zl_{all,flags,none,note,one}`, tags BYTE/SHORT/CHAR/DOUBLE/FLOAT/DATE/TIMESTAMP, alias, error de columna/destino, sentinel, extremos de texto y límites float. Pasaron `/tmp/questdb-sal-toolchain/debug/sal check src/qdb_sql_query.sal`, el mismo check para `tests/test_qdb_sql_query.sal`, `../sal/target/debug/standard check src/qdb_sql_query.sal tests/test_qdb_sql_query.sal src/main.sal`, `sal build tests/test_qdb_sql_query.sal -o /tmp/qdbsal-sql-long-cast`, `sal build src/main.sal -o /tmp/questdb-sal-cli` y `git diff --check`. No se ejecutaron binarios; equivalencia runtime con Rust/QuestDB y benchmark siguen pendientes.
- Límite: proyección calificada `s.id::long` no está soportada porque este parser aún no resuelve alias de tabla; tampoco se afirma compatibilidad hasta comparar runtime.

### Unidad implementada (runtime pendiente): cast de proyección `columna::int`

- Fuente y commit al inicio: `../questdb-rust` HEAD `c27fbd27b6a261965a4e1a9da93a196b76ea061a` (2026-11-16); `crates/qdb-sql/src/parse.rs` (`starts_colon_cast`, `parse_colon_cast`) y `crates/qdb-sql/src/exec.rs` (`resolve_cast`, `cast_scalar`, `cast_i64`, `cast_finite_i64`, test `zi_matches_captured_exec`).
- Dependencias SAL: cast `::long` recién implementado, `Scalar`, parser decimal estricto y renderer TSV.
- Criterio: admitir `columna::int` sobre tags admitidos por `cast_scalar` de Rust; reproducir conversiones a i32, NULL/sentinel `i32::MIN`, truncamiento y saturación float; rechazar explícitamente nombre/destino no válidos. Mantener etiqueta, alias y filtros vacíos.
- Aceptación Rust H1: `expected/zi_{all,flags,none,note,one}.tsv`, más fixture `days` (`zi_days.tsv`); bordes i32, sentinel, booleano, float, texto no numérico/overflow y alias. Las columnas calificadas quedan fuera hasta portar resolución de alias.
- Estado: parser preserva `::int` en la etiqueta; validación limita los tags de origen al subconjunto que puede convertir `cast_scalar`; el renderer convierte booleanos, enteros, fechas/timestamps, floats y texto entero mediante estrechamiento wrapping a 32 bits, devolviendo NULL para el sentinel `i32::MIN`, entradas nulas, no numéricas y floats no finitos. Añadí regresiones SAL H1 para `id`, `flags`, `note`, `reading`, `score`, `day`, `ts`, filtro vacío, alias/ORDER BY, error por columna/tag, sentinel y bordes de wrap entero y float. Pasaron `/tmp/questdb-sal-toolchain/debug/sal check src/qdb_sql_query.sal`, el mismo check para `tests/test_qdb_sql_query.sal`, `../sal/target/debug/standard check src/qdb_sql_query.sal tests/test_qdb_sql_query.sal src/main.sal` y builds `sal build tests/test_qdb_sql_query.sal -o /tmp/qdbsal-sql-int-cast` y `sal build src/main.sal -o /tmp/questdb-sal-cli`. No se ejecutó el binario; runtime Rust/QuestDB y benchmark pendientes. La fixture Rust `h2/days` (`zi_days.tsv`) no se comparó: el arnés/lector SAL actual solo abre la fixture H1 `PARTITION BY NONE`; queda pendiente al portar `PARTITION BY DAY`.

### Unidad implementada (runtime pendiente): cast de proyección `columna::double`

- Fuente y commit a verificar al inicio: `../questdb-rust` actual, inicialmente `c27fbd27b6a261965a4e1a9da93a196b76ea061a`; `crates/qdb-sql/src/parse.rs` (`starts_colon_cast`, `parse_colon_cast`) y `crates/qdb-sql/src/exec.rs` (`cast_scalar`, `cast_f64`, test `zd_matches_captured_exec`).
- Dependencias SAL: parser de casts y validación común, `Scalar`, conversión float shortest y formateo TSV.
- Criterio: convertir a DOUBLE con las reglas de Rust para NULL, booleanos, enteros, fechas, float existente y texto decimal finito; preservar valores IEEE-754, propagar NULL/error parseo y respetar representación de salida. No afirmar equivalencia de `str::parse::<f64>` en casos no cotejados.
- Aceptación Rust: `expected/zd_{all,flags,none,note,one}.tsv` y casos restantes de `zd_matches_captured_exec`; cubrir exponentes, ceros con signo, texto inválido y alias. Registrar brecha de fixtures no soportadas en SAL.
- Estado: parser conserva `::double` en la etiqueta; el runner convierte booleanos, enteros, fechas/timestamps, FLOAT/DOUBLE y texto decimal finito; el parser de texto valida toda la cadena antes de llamar al parser de bits para evitar aceptar prefijos parciales, y rechaza overflow no finito. Añadí regresiones H1 de Rust `zd_{all,one,none,flags,note,reading}` y casos adicionales para BOOLEAN/BYTE/SHORT/CHAR/DATE/TIMESTAMP, alias/orden, columna/tag no soportados, exponente, signo de cero, texto inválido y overflow decimal. Pasaron `/tmp/questdb-sal-toolchain/debug/sal check src/qdb_sql_query.sal`, el mismo check para `tests/test_qdb_sql_query.sal`, `../sal/target/debug/standard check src/qdb_sql_query.sal tests/test_qdb_sql_query.sal src/main.sal`, `sal build tests/test_qdb_sql_query.sal -o /tmp/qdbsal-sql-double-cast`, `sal build src/main.sal -o /tmp/questdb-sal-cli` y `git diff --check`. No se ejecutó el binario; runtime Rust/QuestDB y benchmark pendientes. `zd_days.tsv` sigue fuera del arnés porque el lector SAL no soporta `PARTITION BY DAY`.

### Siguiente unidad registrada: cast de proyección `columna::float`

- Fuente y commit a verificar al inicio: `../questdb-rust` HEAD `c27fbd27b6a261965a4e1a9da93a196b76ea061a`; `crates/qdb-sql/src/parse.rs` (`starts_colon_cast`, `parse_colon_cast`) y `crates/qdb-sql/src/exec.rs` (`cast_scalar`, `cast_f64`, test `zf_matches_captured_exec`).
- Dependencias SAL: parser de casts, conversión a DOUBLE recién implementada, redondeo IEEE-754 a binary32 y formato `format_float`.
- Criterio: reproducir `f64 as f32` para las fuentes aceptadas por `cast_f64`, incluidos overflow/underflow, signed zero y NULL; respetar salida formateada Rust y errores de destino/columna. Identificar si SAL tiene conversión Float de precisión simple disponible; no simularla con un redondeo decimal no validado.
- Aceptación Rust H1: `expected/zf_{all,one,none,flags,note,reading,score}.tsv`, destino en mayúsculas y bordes IEEE; fixture `days` queda supeditada a `PARTITION BY DAY`.
- Estado al registro: pendiente; verificar HEAD y disponibilidad de conversión binary32 antes de elegir representación SAL.

Ejecutar y cotejar regresiones SQL cuando el usuario autorice la ejecución; luego medir los slices con `docs/MIGRATION.md`. `qdb-types` aún tiene igualdad/formato exactos de `Scalar`; el almacenamiento solo abre NONE. DAY, funciones SQL, agregados, escritura y protocolos siguen pendientes.

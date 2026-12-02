---
name: sal-buenas-practicas
description: Escribir, revisar o refactorizar cualquier fichero .sal de este repositorio siguiendo las buenas prácticas de SAL de ../sal/docs/buenas-practicas.md — structs con métodos, un módulo por struct, protocolos, lambdas, ownership y efectos explícitos, y standard check limpio. Use whenever SAL source, tests or harness code is authored or reviewed; not for Rust-only work or documentation-only requests.
---

# Escribir SAL conforme a las buenas prácticas

La autoridad es `../sal/docs/buenas-practicas.md` (repo hermano, **solo lectura**). Esta skill
resume cómo aplicarla aquí; si hay duda o conflicto, gana ese documento y, por encima,
`../sal/SPEC.md` para la semántica. `standard` solo automatiza una parte: lo que no cubre se
revisa a mano, no se ignora.

Precedencia: `../sal/SPEC.md` (semántica) → `../sal/docs/buenas-practicas.md` (estilo y
diseño) → `AGENTS.md` y `docs/MIGRATION.md` (reglas de este repo) → esta skill (resumen
operativo). No modifiques `../sal`; un hueco real del linter se reporta como issue.

## Cuándo aplica

Siempre que se escribe o se toca `.sal` en este repositorio: `src/`, `tests/`, arneses de
comparación, fixtures ejecutables. No es solo para el port de módulos; también para un test
nuevo o un helper de `tests/support/`.

## Reglas que se revisan una a una

1. **El tipo manda.** Si la función toma un tipo propio como primer argumento, es `method`;
   si lo construye o devuelve, `static` o `init Tipo(...)`. Solo quedan libres las utilidades
   sin receptor, los envoltorios de syscall y el cuerpo compartido de un protocolo, y van al
   final del fichero, debajo del tipo. No se definen métodos para tipos de otro módulo
   (`String`, `List`, `Bytes`, `Path`): se usa su API existente.
2. **Receptor y efectos mínimos.** `&self` para leer, `&mut self` para escribir, `self` solo
   al consumir. Elegir mal el receptor cambia el ownership de todo el que llama. `! alloc` /
   `! io` se declaran y se propagan; una reserva sin declarar es error de tipos, no estilo.
3. **Un struct por fichero**, en snake_case y con el nombre del tipo (`TypeEnv` →
   `type_env.sal`). Dentro: struct y sus `method`/`static`, luego las constantes del módulo,
   luego los helpers privados. Única excepción: el struct auxiliar que solo existe para
   devolver varios valores de una función interna y no tiene vida propia (aquí, casos como
   `ReadInt`/`ReadText` junto a su único consumidor). Prohibido `utils.sal` como cajón.
4. **Protocolos antes que duplicación.** Si dos tipos comparten el algoritmo (recorrer,
   validar, serializar), va en `protocol` como método **provisto**; cada tipo declara solo lo
   que cambia. Requeridos = mínimo imprescindible. `impl` en el módulo del tipo o del
   protocolo (regla de huérfanos). `any[P]` solo con despacho dinámico real: encajona y exige
   `alloc`.
5. **Lambdas en vez de bucles repetidos.** Con `each`/`map`/`filter`/`reduce` disponibles, no
   escribas el `while` a mano. Lambda final: `xs.map x => x * 2`,
   `xs.reduce(0) (a, x) => a + x`. Dentro de una lambda no hay `return` ni `break`; si hace
   falta salir antes, reestructura con `filter`/`any` o devuelve un valor.
6. **Ownership como en Rust, sin adornos.** Movimiento por defecto, `x.clone()` explícito para
   copiar, `&T`/`&mut T` con lifetimes y elisión, liberación por glue al salir de ámbito. No
   escribas liberaciones a mano, no añadas lógica de memoria a pases heredados y no uses
   `@arena` para evitar pensar el ownership.
7. **`d"…"` solo si hace falta la copia.** El literal normal basta mientras se pueda prestar;
   `d"…"` reserva un `String` con dueño (y arrastra `alloc`), así que se usa únicamente cuando
   el valor tiene que poseerse: guardarse en un struct o lista, devolverse con dueño o
   mutarse. En una concatenación con `+` **nunca** hace falta: `d"clave=" + v` se escribe
   `"clave=" + v` (`Style/PlusLiteral` lo corrige).
8. **Límites del lenguaje.** No amplíes la superficie de SAL, no inventes códigos `E_*` y no
   parchees `../sal` para que entre el código. Lo no soportado se modela de otra forma o se
   reporta como incidencia del compilador (ver `qdb-sal-port`).

## Verificación al cerrar un fichero

- `standard check <fichero>.sal` sin avisos. Aplica `standard fix` y **revisa el diff**; no
  silencies una regla ni la des por cosmética.
- `sal fmt` no debe cambiar nada si el fichero ya está estable.
- Si una práctica se repite y ninguna cop la cubre, se propone en el repo de SAL; aquí no se
  añade un linter propio.
- Documenta el comando exacto y su resultado donde corresponda (`docs/STATUS.md` en unidades
  del port). Un check no ejecutado se declara como tal; no se presume pasado.

## Checklist de `buenas-practicas.md` §8, adaptada

- [ ] ¿El tipo y sus operaciones están juntos, con `method`/`static`?
- [ ] ¿El fichero tiene nombre propio, un solo tema y vive en la carpeta de su función?
- [ ] ¿Quedan funciones libres que deberían ser métodos (o al revés)?
- [ ] ¿Dos tipos repiten un algoritmo que podría ser método provisto?
- [ ] ¿Los recorridos son `each`/`map`/`filter`/`reduce` con lambda?
- [ ] ¿Receptores y efectos son los mínimos correctos?
- [ ] ¿Cada `d"…"` es una copia imprescindible y ninguno aparece dentro de un `+`?
- [ ] ¿`standard check` pasa sin avisos y `sal fmt` no cambia nada?
- [ ] ¿Hay test ejecutable del comportamiento, con expectativa escrita a mano?

## Skills relacionadas

- `qdb-sal-port` al portar una unidad desde `../questdb-rust`.
- `qdb-sal-oracle` al escribir arneses y casos diferenciales.
- `qdb-sal-status` al auditar el estilo del código ya portado.

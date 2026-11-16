# Skills de questdb-sal

Las skills específicas están bajo `.agents/skills/`, donde los runners de agentes las descubren automáticamente. Están escritas con frontmatter Agent Skills y pueden instalarse globalmente si se desea, aunque no es necesario para este repositorio.

| Skill | Aplicación |
| --- | --- |
| [sal-buenas-practicas](sal-buenas-practicas/SKILL.md) | Escribir/revisar cualquier `.sal` según `../sal/docs/buenas-practicas.md` (autoridad de estilo, solo lectura). |
| [qdb-sal-port](qdb-sal-port/SKILL.md) | Portar una unidad de `questdb-rust` a SAL idiomático (métodos, structs, protocolos, lambdas). |
| [qdb-sal-oracle](qdb-sal-oracle/SKILL.md) | Diseñar/ejecutar comparación funcional y de rendimiento entre Rust, SAL y QuestDB. |
| [qdb-sal-status](qdb-sal-status/SKILL.md) | Auditar y actualizar evidencia de progreso, incluida la conformidad de estilo. |

La autoridad de estilo y diseño es `../sal/docs/buenas-practicas.md`; esa skill la resume en
forma operativa y las demás remiten a ella antes de escribir o auditar SAL.

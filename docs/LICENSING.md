# Licensing and provenance audit

The project is Apache-2.0. Preserve original notices for any copied or translated code. The root NOTICE is not a substitute for file-specific notices. For each derived source, record upstream commit and path, retain applicable notices and mark modifications prominently. Do not add blanket upstream copyright to independently written files without evidence.

Before distributing binaries, inventory linked components and include their applicable license texts and notices. This checklist is not a completed dependency or source-provenance audit.

## SAL toolchain

The pinned SAL revision b3860d00c400c8f81b8d9922c8689cbfd4382417 lacks a general LICENSE file. Confirm rights and licensing for compiler output, embedded runtime and standard library before redistribution; update the pin after the upstream license is clarified. Do not assume the compiler's license automatically applies to output. Verify the supported Sal.toml manifest schema before adding a license field.

The Rust benchmark helper also uses local questdb-rust crates; audit its dependency licenses if distributed.

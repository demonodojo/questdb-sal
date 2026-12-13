# Licensing and provenance audit

The project is Apache-2.0. Preserve original notices for any copied or translated code. The root NOTICE is not a substitute for file-specific notices. For each derived source, record upstream commit and path, retain applicable notices and mark modifications prominently. Do not add blanket upstream copyright to independently written files without evidence.

Before distributing binaries, inventory linked components and include their applicable license texts and notices. This checklist is not a completed dependency or source-provenance audit.

## SAL toolchain

The Dockerfile pins SAL revision 2e1156c8b50bf5ed2ca2f69fde51e877679b207e, licensed under Apache-2.0 WITH LLVM-exception. The runtime and standard library are covered by that policy unless otherwise noted. The LLVM exception waives specific Apache section 4 conditions for qualifying embedded object code; it does not waive independent third-party obligations. The Docker image includes the SAL license and NOTICE directly from the actual checked-out toolchain. The default pinned revision's notices are also retained in third_party/sal/ for source and standalone distribution reference. For other SAL_REV values verify the applicable license and update the inventory. Verify the supported Sal.toml manifest schema before adding a license field. Build compatibility and full third-party inventory remain to be verified.

The Rust benchmark helper also uses local questdb-rust crates; audit its dependency licenses if distributed.

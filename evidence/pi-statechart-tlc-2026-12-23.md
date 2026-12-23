# Pi statechart bounded TLA+ acceptance, 2026-12-23

Native package: Pi 1.11.0, macOS arm64, Node 24.24.0. No external provider, daily installation, private transcript, new runtime or global configuration changes. The separate adapter only validates the explicit Java and pinned TLC prerequisites and selects the existing upstream TLA+ execution path. It does not implement a checker or renderer. Lean and Pele image rendering are held through the reviewed Pi entrypoint; the separately preserved raw upstream launcher is not the supported invocation. The locked tree includes 498 files (3,328,129 bytes), including 356 fixed corpus fixtures (2,498,701 bytes), 87 other test files (464,172 bytes), 53 runtime files (343,434 bytes) and Skill/reference files. No downloaded JRE, TLC jar or generated cache is packaged.

Dependencies were extracted only in an isolated development cache, not installed globally:
- [Pinned upstream TLC 1.7.4 release asset](https://github.com/tlaplus/tlaplus/releases/download/v1.7.4/tla2tools.jar): SHA-256 `936a262061c914694dfd669a543be24573c45d5aa0ff20a8b96b23d01e050e88`, matches the pinned upstream `run.ts`.
- [Azul official package metadata](https://api.azul.com/metadata/v1/zulu/packages/d795cc8f-42be-4a90-956c-e23a84bff6a4): OpenJDK Zulu 17.0.21.1+2-LTS, arm64 macOS JRE; [archive](https://cdn.azul.com/zulu/bin/zulu17.70.201-ca-jre17.0.21.1-macosx_aarch64.tar.gz), SHA-256 `3a5799daa25156dda8b20bea9b9a81da37a11e17b489f8e930fb7664d6e44c36`, verified before extraction. No Java tool was installed to the system.

Reproduce with explicitly existing verified tools:
```sh
AZHOU_TEST_JAVA=/absolute/path/to/java AZHOU_TEST_TLC=/absolute/path/to/tla2tools.jar \
  python -m unittest discover -s tests -p test_pi_statechart_projection.py -v
AZHOU_TEST_PI=/absolute/path/to/pi \
  python -m unittest discover -s tests -p test_integration_engineering_kit.py -v
```

A finite counter fixture compares `Safe == x <= 2` (exit 0) and `Broken == x < 2` (exit 1). Both runs produce the real TLC output, report and Mermaid graph; the failing run includes a bug-path marker and shortest-path report. Rerunning against an existing output is rejected at entry and retained artifacts are unchanged. The reviewed adapter requires a canonical private scratch directory, inputs and fresh output as direct children, rejects foreign and symlinked paths, and reserves the output name against a second reviewed invocation. It is not a sandbox against unrelated writers or executable view code. The missing verifier, wrong jar hash, and unsupported Lean request return exit 2 with no output. These tests exercise the actual checker, not replayed output. They do not establish semantic completeness of any model, model-generated quality, Lean or image rendering.

The separate native package test checks approved install/discovery and exact tool-free Skill expansion over a loopback fixture, no discovery when trust is denied, and native removal. No role, hook, MCP or executable extension is registered.

# Pi 1.11.0 canonical Skill discovery: macOS, 2026-12-22

Hub revision: `da1b45467b52a1a7683b3687c2957cd41cf10c3a`. Host: installed Pi `1.11.0`, the published stable release on this date. Scope: native CLI RPC discovery in a disposable Git project, not package installation or model invocation.

Copied the pinned, complete `SKILL.md` entry bytes into `.agents/skills/<name>/SKILL.md` under the disposable project. Independently rehashed each file using the Git blob envelope and matched the pinned GitHub Git blob ID listed below. The probe used an empty temporary HOME and explicit temporary `--agent-dir`, removed token/account environment variables, and used no daily Pi configuration.

```sh
pi --agent-dir <temporary-profile> --mode rpc --offline --no-session \
  --no-tools --no-extensions --no-mcp --no-context-files <trust-flag>
```

Send `{"id":"probe","type":"get_commands"}` over stdin. Filter `source == "skill"`; Pi 1.11.0 exposes path, discovery source and scope in `sourceInfo`.

| Trust flag | Result |
|---|---|
| `--approve` | 25 unique canonical names and exact resolved paths, all `project` scope and `auto` discovery source, all with nonempty descriptions |
| `--no-approve` | Zero Skill entries from the same project and profile |

No provider/model request, existing configuration change or permanent trust grant. Only the discovery entry files were staged: this does not prove complete managed installs, package companion files, individual explicit invocations or live model behavior. See the [earlier versioned native invocation receipt](pi-foundation-host-check-2026-12-13.md) for its separate, narrower evidence.

## Canonical entry blob IDs

| Skill | Git blob ID |
|---|---|
| `super-agent-cast` | `64c7985c1cabbcf56e4b0dbdeaec30d1f701cb1c` |
| `super-arch-doc` | `69270ae3003fbcde7377a240a50b72e7422b6b61` |
| `super-archify` | `e225ce78e213e68a93271212c7920986829a7c6d` |
| `super-asd-ste100` | `c14f9b54e69d7a3703e68a4c9e16768e3f877c76` |
| `super-ask-azhou` | `c9c5f79b46d827152744b69c6fec22928b34f9e9` |
| `super-azhou-doctor` | `f0fcf09fa2c0b0f2d8b7d02a3b8cfb7d3d345763` |
| `super-azhou-info` | `754b9b8a1d78a09742527a21713e379179947751` |
| `super-azhou-setup` | `11cdc68030bb13799b403e939150523c86502f4d` |
| `super-azhou-verify` | `9365450248c744ae8b09789d5b0ef9657ccc3d2e` |
| `super-brainstorming` | `5007beffa681a2207924363bca6d6986f7de6ea0` |
| `super-diagram-design` | `30fd5d41a15f494c5fdcee10de875bce220a637a` |
| `super-eli5` | `6c1e531f386a9451ff3b1bd338e1321ecebf97d0` |
| `super-excalidraw-diagram` | `6a3015db2fdd9ed0dcbdaee16ee88e7db5da2f6f` |
| `super-frontend-design` | `d04a57f99e068b0d7e411284a35851d21e219798` |
| `super-gh-axi` | `9a752928f8eb67f7ba5db6b1ab3770955013417f` |
| `super-i-have-adhd` | `76e070dabf9e301bc345d345b0e676a96c0cbb50` |
| `super-imagegen` | `d65a940e7959466dfc5e99f972b3f6b3800be118` |
| `super-ink-scale` | `8f3bf5bf21525a65d0773d523fa7604e8c99b5d8` |
| `super-lavish` | `5b1feba9938cfd2a46f7d125b0f66777959363ba` |
| `super-makers-mark` | `e7cdc5932e0d4fa92a04cb17546472087001cfb4` |
| `super-margin-sieve` | `75bec0ac6e4b66635686b167389e5cef1df55435` |
| `super-rederive` | `c0dbc1bd68439810006a9247fe31349f78b0e966` |
| `super-repo-pedant` | `8860d9f80d67f255f96c46bd4b2f4c623e077b1a` |
| `super-session-insights` | `d4436da0365a69584b864a81170d6c4900d23028` |
| `super-sounding-line` | `2e66032c4f67dd514c59fe2db8c5ac9e0c43e330` |

# Canonical SKILL.md package load receipt — ZCode — 2026-12-08

This receipt records a redacted real-host check that ZCode discovers and attempts to load all 22 canonical Azhou Skills packages from an isolated project-scope linked install on `22b5c334`. No temporary paths, user identities, credentials, or raw transcripts appear in this file.

## Tested source

- Repository: `TeFuirnever/azhou-ai-hub`
- Commit: `22b5c334f046067a26b62261013347552ccd2db8` (tree `402f55fd6aab798f60daf150571a1c8de6afc5be`, exported via `git archive` outside the repository)
- Packages tested: all 22 canonical packages under `skills/` (see per-package `SKILL.md` SHA-256 and installer `source_digest` below)
- Host CLI: ZCode CLI `0.18.3` (Desktop bundle runtime via `ELECTRON_RUN_AS_NODE=1`)
- Model route (parsed read-only from host CLI config `~/.zcode/cli/config.json`, since `zcode --json` omits model identity): `bigmodel/glm-5.3` (`BigModel Coding Plan`)
- Mode: isolated `git archive` export, project-scope `.agents/skills` linked install via `scripts/azhou_hub.py setup`, headless `zcode --mode plan --json -p`, attempt 1 per package, timeout 90 s

## Install step

~~~bash
python scripts/host_receipt.py prepare --rev 22b5c334 --host zcode --skill all
~~~

- Plan ID: `eb756d4a31b3925520c136fac35fb24cd799d7dc059498e257f60e513a66275b` (dry-run followed by `--apply`, exit `0`, all 22 canonical skills linked under `<project>/.agents/skills`).
- Discovery summary (`zcode skills list --cwd <project> --json`): `22/22` packages matched with `scope: project`, `source: agents`, `resolved_in_project: true`, `missing_skills: []`, and `user_duplicates: 0` for `super-*` (one pre-existing upstream entry exists in user scope without `super-` prefix; the full catalog reported 198 total entries).

## Results

| Check | Result | Evidence |
|---|---|---|
| Project-scope linked install of 22 canonical packages | `PASS` | `azhou_hub.py setup --mode link --apply` exited `0` and linked 22/22 packages. |
| Host discovery (`zcode skills list --json`) | `PASS` | All 22 canonical `super-*` names appeared with `scope=project`, `source=agents`, and project-scoped paths; `missing_skills: []`. |
| Per-package headless load (22 packages, attempt 1) | `PARTIAL` (`21/22` PASS, `1/22` FAIL) | 21 packages exited `0` (11.27 s–16.36 s) and returned exact `name: <package>`. `super-azhou-info` exited `0` in 9.791 s with `modelRequestCount: 1`, `outputTokens: 43`, and an empty `response` string (`FAIL` on attempt 1). |

### Per-package load and digest table

| Package | Verdict | Attempt | Exit | Elapsed | Prompt SHA-256 | Reply SHA-256 | `SKILL.md` SHA-256 | Installer `source_digest` |
|---|---|---|---|---|---|---|---|---|
| `super-arch-doc` | `PASS` | 1 | 0 | 13.173s | `a66f5130189003d93019e367d85d998644276b6556129bd77c3b9931781930bb` | `9985d8a28fafe4f28194b20ae50a4a5d6ec7d79123194a061cd70b1ce11aa730` | `4e69ba551873f5bd8899c23a9ff1203623aa5ad37b6df78c2bb1ba956de99ac5` | `2d1272c36f95bf5b0bd4b4d1adae6fe8f6f9e6d4bf76718b639695f58ae931dd` |
| `super-archify` | `PASS` | 1 | 0 | 14.47s | `220b3095f587515a3dcb7f49beb7d618c5a07cca20796baae0a59c4c4a5f034c` | `a64b22dda73d49b89dd1fda92533f0403f78c3ce1c0480474547a561d903fe2e` | `6d4c24088823edad678bba507c9d53b706c86cae95c0dfaaac559998f2021ac3` | `c4b1d2d227e520bef0de9e99c51e89c29cf36d5bb2f0b60078918c2c7a87f31a` |
| `super-asd-ste100` | `PASS` | 1 | 0 | 13.715s | `7d10a3d7f83e087002260ab1c3187d6935b8a94323b54783634f72b466829a5c` | `1d621e290142dc1a2e99b4d67f0f655f276d83bbe3fb70b01c040d2ce0db3ab5` | `0cfd2f80e0db7ddeb8f9081b7477cc6a41c32749c21459bc1066624f5fc99697` | `9c06cab730ffb76c26754127b4913331f33be887217278b71d6758e027a121f9` |
| `super-ask-azhou` | `PASS` | 1 | 0 | 16.362s | `b1a358718738f1073da800fe49bc00a75643fbfdd03cf66ea9bb43cf02a3b01d` | `59461a922f6b2c69b28448c4c87436458b219761d252add6e9cd279a5f9b08ad` | `d870b89f25eaf4069687c2d924a2484ccf84d638e5558c3bf81183da6b023b83` | `06b50d9c8dd744e3ed05a314ed5076d74efb0f5b4f52a4f2274a4bb6e7187133` |
| `super-azhou-doctor` | `PASS` | 1 | 0 | 13.51s | `f776c4c0f7b511ac173a002089f3b26d6e15a526db58dce185b47454c357e6dd` | `bbb26824ace8b37efef709c05041235008736371b0125c6d6a8e0662799dd638` | `ebb40e7a853b5b9c19cb9c933f4648774a29dda3117ec8fb185277674a062028` | `6075896b96760f13682d56513b39522a43ddcd431fe035303a75e76136e473db` |
| `super-azhou-info` | `FAIL` | 1 | 0 | 9.791s | `58a260165775797f45bad5d81ae1640ec79efc801ad7790f84c90c33e77f068e` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | `111f6d1235cd3ef5dc429880a7604f10e9c10a13177bac74c8fd06df83a014e9` | `c6a123877dc936e9c9b8f77766ee5c6eae3034e9f66043aa579439d752677bee` |
| `super-azhou-setup` | `PASS` | 1 | 0 | 11.628s | `62d0a4238fa38d3b94d813900bdb93e202cba4e6a85a3e933554b08e15ed7cb3` | `9c1f16ffa02659dc5a40ef77fe4f48039371990e525490e47d51f913a2b4e090` | `0738862d0f09c1294b574693f14ae672bf54548e002e8ebf3b9e83d1df877430` | `f874dbd72285368fc62e8fefa219b91ce268986eb89b6ee7027b8d1ee9f43d97` |
| `super-azhou-verify` | `PASS` | 1 | 0 | 14.33s | `36363cca7be65a2b9deb0e8f329f87c266ae8bb44c45a0a91969a7b202029d1b` | `2c7ebaa2f27f9215b787cea20f32b3c26c90b38ebe4f88ac1e8efa065faa0afc` | `02b55702b2b271b366485c9cf0d305700d502876e3060eab26851ac287c53903` | `7610f8ad7e2824cad5c5991e413f8e08fb682d9631b172aab9769685f9d4566b` |
| `super-brainstorming` | `PASS` | 1 | 0 | 15.071s | `b93f5a7e5bd50edbd7d62b74577347863bc864413323fae7de91cf9a9d057b8c` | `88b7f64adff7e5398d6d485e0e5698c672b68a5df7609ae3324c957cc2765bdf` | `0b04e7aa0d6783ba81b655571d2059f014db5e4ea87065217ac6944f078bced0` | `24da796ac7d84672fa67c2b2a410cda11629538a212274087531b6083423f289` |
| `super-comment-audit` | `PASS` | 1 | 0 | 11.483s | `137e3a746e8822b5c112c8be147fbb528f23c1ab46864f459322852ef1fd323a` | `60779075484b9730b534fcc69b90e3a118e676b62697fbeccc548718975d5914` | `09a4ca1ea86af311b45cd6b24fa6bd2af1b9f7055b98bf0156a1f8d05c47eec5` | `5b528fd6175ec7643721d2da58450364243926c56f372565bfdc5fc72cf86eb8` |
| `super-diagram-design` | `PASS` | 1 | 0 | 15.253s | `a91c22da2ac28a811da7a10c9934c5af941674498271098b40973f8901ac2100` | `33a8c845d915f4d00778c9d88fdd2466a07701c96ee63cd3f3fd48a577f53bef` | `32354a0e617f6c465356325f490ce30e8b3166e9b6b2d1cfcd3d791cb77a4f1c` | `0ac5685e886572e21853e5c7baf431769fc2b7d988a13561709207a5894c79b4` |
| `super-eli5` | `PASS` | 1 | 0 | 12.323s | `28f314f5c76a6d07ce88a1cb90bbd78d132e86360f6ad1694b9957483c68ee3d` | `cdbb2f598fff4e4e2157483c85bd32a0e53ff1dbd5bf555235e66b654ddb6224` | `9c1ce7c827be5c66e901e75a9010aa7ce03fc1fa8dd0e4beff5d130a03c4f2e4` | `78ce918db55b86d5b50b739e2620c8a9f64266ad76facbc96cb6b5160eb2aba7` |
| `super-excalidraw-diagram` | `PASS` | 1 | 0 | 11.269s | `fc68da273bbba5ccdb12d25aafdfcf480a4e1c862e29486ce0edaf7d9efa9265` | `64f34bb8cb8a5eb40047b7ed0ff570d69c29f4aefef09d078b2f612cc50550cb` | `7ad6657ef1142267d8ab88ab6bb77eb7f54fbd55cf1a4ac586ae18243b9c71d5` | `d80eee148392f9beb6b37bc88a16f50e4774673da80a1b9d0eaf59590a03efa0` |
| `super-frontend-design` | `PASS` | 1 | 0 | 12.457s | `00b52bf89b028b4d4701d7ba84038c096936784fb485b6b91df0455bf3277b89` | `00f490399e4a45102c9964a9bbe44e7d5cf570960d37a4204432b263ce7cac6e` | `b99cbf07b4d0dfee9b9927f27c26b463099606a7579c4f7c912b4485af8f0888` | `d200b09c2c769251f40a7522315ebed9f6c19e7321bcb7ba40643a300a29e6e3` |
| `super-gh-axi` | `PASS` | 1 | 0 | 13.23s | `e6e2eb863830437d0f1c595a429108f0c91f5c7ad05fb896e82dc4764203f161` | `a3b90684aa696817122720b8df70362b6c4a6533cb9e460289150c8a11f19e14` | `42353a5eddf33c834a7210e546b86f20f79550ec80bb52a9de1236469eb1dced` | `f469782013e012a9f3c374ac20f1a19a95024f0c4e00be29aaf21aaf40e6c5ab` |
| `super-grill-me` | `PASS` | 1 | 0 | 13.283s | `3404ca74b0315a9b64341c221594fc9d7da61723be2949380336c3d6472fcc3d` | `e14a2554f72be59725e573e509aa2b107122020fe419d0a9a1f9618e5ac69e85` | `6be719b0d2d9646910ecbc6978b831f68e834afed653ccba08f3e5e439d02848` | `d351e33bd0344417c208504501d91d246984eaf20e976b301714f868270077d3` |
| `super-i-have-adhd` | `PASS` | 1 | 0 | 14.374s | `b14e4cde3917203a7bdb23b257718d4f258de135303c9b04a08392c3cddad99b` | `cc5228cc758a02ac538223120b5bda99abd7b62287827e18e2aa2cf29219f8e7` | `8bab67ec555561e5d9e8d19278cb2be7f6de00153341c1b9f6445b6ab5b9a073` | `0f8b5e6b1504d20e8de09e0488e96492a7203b3476223fec4387c0d1c0a1377f` |
| `super-imagegen` | `PASS` | 1 | 0 | 14.086s | `71f38668fb2313feb2ea48c20568e7a7e44e101317321f67f62131783df71c0e` | `b0280bdbb1445a65a776147368a99c0166a4509b3b67142ecb4cf4778189eb76` | `39c06b3bf7587844cdc8cb219e4984ecca7ac716237dc2b14606d8726e208d68` | `af481155a515030b90e4f3e62902d5cd4e72ee04a824886e11e19458347dbae2` |
| `super-lavish` | `PASS` | 1 | 0 | 14.519s | `1a6cd5aa2873862618716aa700ca316dce21438a78f4ba76869248ecde7808a1` | `bd44bad2245cd50df5b7168bc3c5a2d988fa76931e5c6f0248142450e87cec82` | `460b40baa45c35ac4d5540fbd8826122f6838a4d66a5f1e2ef9a7b08b29425f7` | `8d21da9e6d527eae020c40b031d532ccb1760e0c2d301ddd51c4030c99e61186` |
| `super-rederive` | `PASS` | 1 | 0 | 12.645s | `7799ee6e0b5fed4e8db3b3600211c40259ff36878bb19de604a13ed28263017d` | `f7eb8d30a365694de2bc147f6c1a51b5b0e549f4c6b051a1f7abcb99fe4e640e` | `c770a7b98fedb63f43f0280efad62f9207fcd8c86fc020493a759dd168eb6a30` | `5fde91f29103617dcdc81a11467f5b04e4f92e2c2af558079eace6c9d2f3c69b` |
| `super-repo-pedant` | `PASS` | 1 | 0 | 12.464s | `97f0e3cb20ede0a8182ac1fa46f9c6a2f07460a2f072769379960eee27d76e5b` | `f7faec97da909acba2ba14c62a0545506d4a9be5bf2c33d393e58cff99133895` | `7332c18e966d208810d426d5edd6cc1cc275ee462aca58b2cec61a2fc8d227f5` | `9cf42840f614a125632c9b76ced4b5f2341af2fbc13806302bbc90b953c3b2d2` |
| `super-session-insights` | `PASS` | 1 | 0 | 12.851s | `f03e7dc863105ecf9fea58d47e9264b181b5d3d850ea467bcb721546c49d077c` | `ea732a4eee3697f10fad0dcbc06b6907b235617e779814308520b69470e09a2a` | `9121e9a06085000a5e58e694ce0ddbd5697a98aa11a96bf209010a640f6d3b5b` | `288b69753676a992aa09952b428316ca49ba3970eafc133aaf4696845c523a4b` |

## Deviations recorded

1. **Pre-run CLI invocation failure before model attempts**: Invoking the desktop bundle's `zcode.cjs` outside ZCode Desktop initially failed in ~0.3 s (exit `1`) looking up a bundled `zcode-builtin.json` via five parent traversals. Supplying the bundle's `ZCODE_BUILTIN_PROVIDER_CONFIG_FILE` environment variable in `scripts/host_receipt.py` resolved the lookup without modifying the ZCode application or global configs. Per receipt rules, the pre-fix CLI invocation failures produced zero model output and are disclosed separately from model attempt 1.
2. **`super-azhou-info` empty response on attempt 1**: Returned exit `0` in 9.791 s (`inputTokens: 43782`, `outputTokens: 43`) with an empty `response` field. Not retried silently; recorded honestly as `FAIL` (`21/22` loaded).
3. **Global config invariance & repository cleanliness**: Both `git rev-parse HEAD` and `git status --porcelain` stayed invariant across every run (`git_invariant: true`), and `~/.codex/config.toml`, `~/.claude/settings.json`, and `~/.zcode/cli/config.json` kept identical SHA-256 hashes before and after execution.

## Reproduction

1. Export commit `22b5c334` to an external evidence root and link all 22 skills with `python scripts/host_receipt.py prepare --rev 22b5c334 --host zcode --skill all`.
2. Run `python scripts/host_receipt.py discover --host zcode --project <project> --skill all`.
3. Run `python scripts/host_receipt.py invoke --host zcode --project <project> --mode plan --timeout 90 --prompt "..."` once per package.

## Claim boundary

This receipt proves that ZCode `0.18.3` discovers all 22 project-installed canonical packages (`22b5c334`) and successfully returns the exact frontmatter `name:` line for 21/22 packages on attempt 1 under `--mode plan` with `bigmodel/glm-5.3`, while recording empty-response attempt-1 failure on `super-azhou-info`. It does not prove GUI behavior, `--mode build` execution, cross-host parity, or task-level behavioral compliance beyond frontmatter loading.

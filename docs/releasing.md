# Releasing

The hub uses repository-level Semantic Versioning. A tag such as <code>v0.2.0</code> identifies one installable snapshot of every skill; release notes list which skills changed.

[`VERSION`](../VERSION) defines the Hub version and the first-party versions for Workbench, Cursor Pendant, the website, and Source Library. After editing it, run `python scripts/release_manifest.py sync` to update the package metadata and lockfiles. The Cursor Pendant build number follows its own sequence. pstack follows its pinned upstream version. Super Engineering Kit keeps its own version. The release manifest records both build plans, their input fingerprints, and their shared source pins. It does not claim that archives were published or that daily installations were migrated. Generate it from a clean checkout of the exact release commit.

Each formal GitHub release includes `azhou-hub-release.json` with its Hub tag, exact source commit, and component versions. The pstack entry also identifies its upstream commit.

## Version policy

- Patch: behavior-preserving fix, documentation correction or deterministic tooling repair.
- Minor: new skill, new user-visible capability or backward-compatible package contract.
- Major: incompatible trigger, install, receipt, schema or runtime-package change.

Benchmark reruns and evidence refreshes do not create a release unless they change the installable contract.

## Release checklist

Before external distribution, check package-local rights in the [provenance ledger](integration-provenance.md). Azhou artwork is covered by the [asset notice](../assets/azhou/NOTICE.md).

1. Update [CHANGELOG.md](../CHANGELOG.md), both READMEs, the [security policy](../SECURITY.md) and affected support/provenance documents.
2. From a clean checkout, activate the verification environment and run the public integrity gate using the [contributor setup](../CONTRIBUTING.md#start).
3. Confirm required checks pass on a pull request and all review conversations are resolved.
4. Use the manual “Draft release” workflow with the intended SemVer tag. It collects public experience-review references from eligible merged PRs since the previous formal release. If no usable reference is available, provide the optional `experience_review_evidence` input: a merged PR written as `#NNN` in this repository, or a tracked repository-relative path to an experience-review record containing the actual review results. You can also use that input to override the automatic collection. Evidence collection runs in a read-only job; the release write token is scoped to the draft job, which runs only on `main` and fails instead of creating a draft when the collected evidence arrives empty.
5. Review generated notes, the component version manifest, installation commands, breaking changes, skill digests and known limitations before publishing the draft. The draft workflow checks the tag and every first-party version against `VERSION`, including the three Workbench host manifests and the ZCode marketplace entry.

For user-visible changes to website, Skill, or CLI functionality, copy, or interaction, confirm the final candidate has passed the [pre-release experience review](principles.md#上线前体验复核). The automated check verifies records and references; it does not perform that review. GitHub Pages deploys from `main`, so complete this review before merging website changes.

The [Pages build](../.github/workflows/pages.yml) packages every Hub Skill and Agent Rules Book, plus `downloads/manifest.sha256`, from the deployment commit. For a change to the archives, the manifest or their install commands, run the published command from the [Codex walkthrough](installation.md#first-install-in-codex) in a clean project after deployment, then follow [Verify what you installed](installation.md#verify-what-you-installed) for that copy and check the largest archive against `downloads/manifest.sha256`. Check that a fresh Codex session finds the skill, then record the Pages run and the install result together.

Both draft workflows compare an existing remote tag to the verified workflow commit, using the commit behind an annotated tag. If no tag exists, the draft records the verified commit as its target. The workflows check again after creating the draft, but draft creation and the tag check are separate operations. Immediately before publishing, confirm the current tag still resolves to the workflow commit, or, if it is absent, that the draft target is that exact commit. If the workflow failed its final tag check, leave any draft unpublished; investigate rather than moving the tag or publishing the draft.

Do not rewrite a published tag or default-branch history. A faulty release gets a new patch release and an explicit changelog correction.

## Release notes

GitHub categories come from [.github/release.yml](../.github/release.yml). Every release should state:

- user-visible outcomes;
- affected skills;
- upgrade or migration action;
- verification summary;
- security/privacy changes;
- known holds;
- full changelog comparison.

The [Signed release rehearsal](../.github/workflows/signed-release-rehearsal.yml) signs the skill hash manifest with keyless Sigstore. The workflow uses Fulcio OIDC bound to its own identity and records a Rekor bundle. See the [2026-10-17 rehearsal evidence](../evidence/signed-release-rehearsal-2026-10-17.md). Before describing a downloadable artifact or a tag as signed, check the signature evidence for that exact artifact or tag.

The signing job runs on `main`, installs Sigstore with hash verification, and checks the bundle identity before handing the files to the draft job. The signing job can request an OIDC token. The draft job alone can write releases.

The CI Python locks in [`.github/requirements/`](../.github/requirements/) target CPython 3.11 on Ubuntu x86-64. To refresh one, run the following on that platform with the desired top-level Coverage or Sigstore pin. Review the resolved wheel versions and hashes before replacing the pinned rows.

~~~bash
python -m pip install --dry-run --ignore-installed --only-binary=:all: --report wheels.json 'coverage==7.6.1'
jq -r '.install[] | "\(.metadata.name)==\(.metadata.version) --hash=sha256:\(.download_info.archive_info.hashes.sha256)"' wheels.json | sort -f
~~~

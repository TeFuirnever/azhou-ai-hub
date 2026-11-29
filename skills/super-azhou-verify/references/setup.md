# Azhou Verify setup and compatibility

## Requirements

- An Azhou AI Hub checkout containing `scripts/azhou_hub.py`, `scripts/verify.py`, and `docs/skill-standard.md`.
- Python 3.11 or newer.
- Git for working/staged whitespace gates.
- Skill-specific benchmark dependencies only when the registered benchmark requires them.
- The checkout’s pinned comment lexer.

Install the lexer with the selected Python interpreter from the checkout root.

~~~bash
python -m pip install --require-hashes --only-binary=:all: -r .github/requirements/comment-lint.txt
~~~

This Skill is harness-neutral and does not bundle or replace the repository verifier. Install the same Skill directory into any Agent Skills-compatible root, then invoke it while working in the checkout or provide the checkout path explicitly.

## Full gate

~~~bash
python scripts/azhou_hub.py verify
~~~

The command delegates to `python scripts/verify.py` and preserves its exit code. Passing this gate proves the repository's registered deterministic checks at that revision; it does not prove every external harness, platform, or human-review condition.

The default command needs no private inputs. It proves the repository's registered deterministic checks at that revision; it does not authenticate any Git-external human-approval evidence, and the default public gate must never be described as authenticated promotion evidence.

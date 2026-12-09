# Azhou Verify setup and compatibility

## Requirements

- An Azhou AI Hub checkout containing `scripts/azhou_hub.py`, `scripts/verify.py`, and `docs/skill-standard.md`.
- Python 3.11 or newer.
- Git for working/staged whitespace gates.
- Skill-specific benchmark dependencies only when the registered benchmark requires them.
- The checkout’s pinned Pygments comment lexer, installed in a virtual environment.

Follow the Hub's [contributor setup](https://github.com/TeFuirnever/azhou-ai-hub/blob/main/CONTRIBUTING.md#start) from the checkout root to create and activate a virtual environment and install the pinned lexer. Run the Foundation verify command with that environment's interpreter. If you pass `--python <interpreter>`, prepare that interpreter with the same contributor setup, including the pinned lexer.

This Skill is harness-neutral and does not bundle or replace the repository verifier. Install the same Skill directory into any Agent Skills-compatible root, then invoke it while working in the checkout or provide the checkout path explicitly.

## Full gate

~~~bash
python scripts/azhou_hub.py verify --print-summary
~~~

Foundation runs `scripts/verify.py` and its Python checks with the selected interpreter, then returns the verifier's exit code. The default command uses public checkout inputs. Its result covers the registered deterministic checks at that revision. Promotion evidence requires its own checks.

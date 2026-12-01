---
name: setup-pstack
description: Choose an Antigravity model tier for pstack subagents in the current session.
disable-model-invocation: true
---

# Setup pstack for this Antigravity session

Read [the Antigravity adapter](../../docs/harness/antigravity.md) first. Ask the
user to choose `inherit`, `flash`, or `pro` for pstack subagents if they have
not already stated a preference. `inherit` is the conservative default. These
are host tiers, not promises about a particular model vendor or reasoning level.

Use the unsuffixed bundled role for `inherit`, or its `-flash` / `-pro` variant
for the other tiers, only when that role is actually listed by the host. Tell
the user the chosen tier and that it lasts only for this conversation. Keep the
choice in conversation context; this skill writes no configuration file and
does not change global settings. If the host cannot provide the selected tier,
report the limitation rather than claim the requested model ran.

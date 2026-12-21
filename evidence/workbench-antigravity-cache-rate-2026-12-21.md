# Experimental Antigravity Workbench cache hit rate

The existing opt-in usage hook observes one completed model record per invocation and uses the sum for a completed turn. For Antigravity, the shared percentage receives total observed prompt input: uncached input plus cache reads. The raw counters, hook defaults, file access and state format are unchanged. This is a percentage of observed input tokens, not a billing or quota estimate.

- A [first-hand Desktop 2.41.1 trace](https://github.com/google-antigravity/antigravity-cli/issues/1533) reports 2,643 uncached input and 94,396 cache-read tokens on a warm generation, followed by 97,449 uncached and an explicit zero cache reads. The warm generation is 97.3%, not 3,571.5%.
- A [Google CLI headless example](https://antigravity.google/docs/cli/headless/) likewise separates cache reads from its input-plus-output total. It corroborates the field shape; the Desktop trace is the relevant public evidence for the desktop adapter.
- The hook-to-panel fixtures preserve an explicit zero, hide the percentage when any invocation lacks usage or total input is zero, and keep a small positive value distinct from zero. This is fixture verification, not a fresh live Desktop/model run.

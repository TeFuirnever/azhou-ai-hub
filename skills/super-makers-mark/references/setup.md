# Setup

No external runtime is required for a text preview. The optional local renderer uses Python 3.10+ and the standard library. From the installed Skill folder, verify the command with `python scripts/mark.py --help`. To test a neutral label, run `python scripts/mark.py preview --hub-participated` only as a synthetic example.

Use a verified local output path for an SVG. If Python or the image asset is unavailable, return the text preview. Do not install packages, fetch remote images, or ask for account access to recover this optional renderer.

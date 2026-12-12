This directory holds agent skills for the bench.

A skill is a folder with a `SKILL.md`: YAML front matter (`name`, `description`,
`license`) followed by when to use it, the exact commands, the rules, the output
shape and the success criteria. Anything a model needs beyond that lives in
`reference/` and is loaded only when needed.

| Skill | What it does | Needs |
| --- | --- | --- |
| [`windhawk-mod-review`](windhawk-mod-review/SKILL.md) | Reconstructs Windhawk's `/ai-review` reviewer and uses it to find defects in a `.wh.cpp` before submission; emits a prompt packet plus a machine-readable candidate list. | Python 3, this repository. No Wine, no network, no Windows. |

Conventions:

* Skills never upgrade a verdict. Anything that needs compilation, injection or
  a real desktop stays `not_executed` / `not_verifiable_here`.
* A skill's success criteria must be checkable by an exit code or a schema, not
  by prose. For `windhawk-mod-review` that is `python3 -m awt.reviewprompt
  --schema` and the `--json` report.
* Test a skill like code: `python3 tests/unit/run_unit.py reviewprompt` covers
  the tool behind the review skill.

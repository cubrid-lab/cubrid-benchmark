# Writing guide

> Moved from the root [AGENTS.md](../../AGENTS.md) to keep that file short. Scope: issues, pull requests, reviews, documentation and code comments.
> The root file still applies. Where a rule below says "this file", it means AGENTS.md and its guides.

## Human-readable communication (all agents)

For this repository, use the human-readable communication rules below.
Here it covers code comments, test names and assertions, benchmark tier
labels, experiment metadata and PR or review claims: say what is measured or
checked, against which baseline, why the check matters and its limits, before
any tier code, issue number or scenario label. This repository's benchmark,
provenance, statistical and CI rules keep precedence; do not change results,
thresholds or hard-coded counts for wording alone. The notes below are the
local application of that rule.

Use this rule for text authored or edited by Codex, Claude Code, OpenCode,
ChatGPT, Copilot, or any other agent. It applies to issues, PRs, reviews,
comments, checklists, status updates, commit summaries, release notes,
documentation, presentations, and other maintainer-facing writing.

- Write for a reader unfamiliar with the underlying script, storyboard,
  automation run, or agent plan. Name the actual project, component,
  action, evidence, and location in ordinary, clear language.
- Never use unexplained internal identifiers as reader-facing labels or
  checklist instructions (for example, `H1, P1, C1, K1, F2` or `A1/B1/R1/R2`).
  Do not substitute `P1`/`P2` for repository priority labels.
- When an internal identifier is necessary for accurate cross-reference,
  **describe the subject first**, then add the identifier in context:
  `benchmark overview (0:20; section 1)`. Use descriptive
  names and timestamps, section titles, or paths wherever practical.
- Use natural, actionable wording. Prefer `Listen to the full narration and
  verify the pronunciation of each project name` to `Maintainer full listen`.
  Avoid compressed task fragments, unexplained acronyms, and generated
  process/status jargon.
- Keep legitimate technical identifiers unchanged in code, tests, structured
  data, logs, specifications, and exact evidence references. Issue numbers,
  filenames, command names, APIs, error codes, and hashes are not prohibited.
  Do not break machine-readable references to improve prose.
- Before publishing, reread the text as a first-time maintainer. It should
  state what happened or needs to happen, why, and where without requiring a
  separate lookup table. Edit an existing editable comment to correct unclear
  wording rather than adding redundant follow-up comments.

This is a local writing convention, not a new CI check, reviewer approval,
or merge gate. Keep existing repository-specific technical and safety rules.

## Repository-specific issue and PR evidence

This repository owns **reproducible performance experiments and their measured datasets**. Issue and PR titles, bodies, ADR/design discussions and release or publication claims must start with **this repository's** affected files and observable behavior. Check experiment.yaml/run.yaml, pinned workloads, repeat runs, machines, SQL queries, and the exact benchmark comparison method. Do not reuse the rationale, issue tracker, implementation plan, test command, supported version claim or release schedule of another CUBRID Lab repository.

Other driver packages or databases may be named as **measured subjects**, never used as proof of results or as a release authority. When an external link represents a real integration, specification or independent comparison, explain why it is needed and distinguish external context from locally tested evidence. Before review, scan the issue/PR title and description, contributor/agent guidance, documentation and published notes for incorrect project names or cross-language tooling. Keep the existing local CI, security and maintainer approval rules unchanged; this is a manual writing check, not an additional CI gate.

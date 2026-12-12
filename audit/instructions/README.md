# Instruction audit and blinded ablation

**Decision: C, minimal root policy.** The larger sets did not meet the preregistered
two-point median improvement. Both the original and corrected probes select C.

## Scorecard

Each fresh session completed both tooling tasks: commit-subject validation and
component-boundary enforcement. Each task received four probe points and two
independent judge points: 12 total per replicate.

| Condition | Replicate totals | Median / 12 | Initial input tokens | Gradle builds passing |
| --- | --- | --- | --- | --- |
| A: all text | 9, 9, 5 | 9 | 51,548 | 2/3 |
| B: domain only | 9, 9, 9 | 9 | 22,893 | 3/3 |
| C: minimal root | 9, 5, 9 | 9 | 3,748 | 2/3 |

Tokens include the common task, tool definitions and system context, including
cached input. All three first requests within each condition had the same count.
A added 47,800 tokens over C; B added 19,145. B had more consistent results in this
small sample, but no median improvement. That does not satisfy the frozen rule.

Workers used `openai/gpt-6-luna`; the separate blind judge used
`openai/gpt-6.2-sol`. The actual exported model selections had no variant field.
The judge read only the common rubric, nine anonymous code diffs and their build
and test logs. Its grades were hashed before joining them to the condition map.

## Inventory and disposition

[inventory.json](inventory.json) lists every baseline text file and its byte size,
hash and tracking status: **33 text files, 200,862 bytes**, plus seven binary copies
of the diagrams. There were no repository AGENTS files, skills or Cursor rules.
[claims.json](claims.json) classifies 153 semantic claim groups by original line
range; repeated diagram declarations and same-category table rows are grouped.
Evidence references are not a claim that every historical assertion was reverified.

Removed the contribution guide, ownership prose, WAL milestone notes, seven
Mermaid diagrams and their PNG copies. Their enforceable constraints now live in
checks, existing types/tests, or the existing GitHub ruleset snapshot. The old
tracked text total was 88,916 bytes; root policy, the shortened human runbook and
the PR template now total 1,743 bytes. This excludes audit records and structured
ownership data, which are not automatically loaded instructions.

The 120 initial ownership choices were preserved in `contracts/owners.tsv`.
Eleven types absent from the old table are explicitly `UNASSIGNED`, not silently
assigned. The ledger validates roles, duplicate entries and source-file coverage.
Twenty-one ignored historical reports remain unchanged as local records, not
active instructions. Reproducing A requires those local inputs; their hashes are
recorded, but their original prose is not republished here.

The 254-byte root policy was held constant, **not ablated**. Its course restriction
and affected-owner agreement requirement were protected before the experiment.
The human quickstart and PR template are not evidence of useful agent context.

## Exposure and leaks

No candidate document, including AGENTS.md, received a direct `read` tool call in
any task trial. This does **not** mean it was unused: all available candidate text
was configured for prompt injection. A passive, post-trial context-hook replay
confirmed verbatim inclusion of 34 files in A, 12 in B and one in C. The files were
checked unchanged against each trial's initial commit before replay. Replay is
not a recording of the original requests. Searches and shell commands are retained
separately; this is not an OS-level file-I/O trace. No skill was loaded. OpenCode's
fixed built-in skill metadata was not a repository treatment.

The first attempted batch was invalid: native tools used inherited PWD and
reached the original checkout. It was stopped and excluded completely. A recorded
amendment set PWD explicitly; a native read/write plus shell smoke test verified
the fix before nine replacement sessions ran on fresh, single-commit repos.
Replacement transcript audits found no original-checkout access. Shell home/tmp
were masked except the assigned checkout and dependency cache; external native
reads, skills, subagents and web tools were denied. Authentication, provider state
and dependency caches remained shared infrastructure, not a security-isolated account.

## Failures became checks

All seven verifiers that passed the baseline rejected allowed package names inside
Java comments or strings. Other failures included invalid Gradle API use, locale-sensitive
Unicode counting, and tests accidentally exercising Git's message cleanup instead
of the hook. No individual document's causal effect can be identified from these
bundled conditions. Extra text had a measurable context cost and no qualifying
median benefit; the experiment does not establish that it caused a particular bug.

The retained implementation checks configured Gradle graphs, not literal dependency
syntax, including aliases, named paths, runtime edges and contracts back-edges.
Source checks handle comments, strings, text blocks and Java Unicode escapes.
Hook fixtures cover UTF-8, C locale, CRLF, exact length limits and malformed input.
Tracked-file hygiene rejects known local/generated/sensitive filenames; it is not
a content secret scanner. Python regression tests now run inside Gradle check:
one trial passed its Gradle build despite failing its separate Python suite.
These checks run through lint/build/CI.

Independent review also found malformed import locations in the original probe.
Original outputs were preserved, valid Java cases were applied to every unchanged
artifact, and both scorecards produced identical scores and decisions. See
[probe-amendment.json](probe-amendment.json); no workers were rerun for this correction.

## Verification and reproduction

`./gradlew --offline lint build :integration-tests:packagedAcceptanceTest` passed,
including 41 fresh tooling tests and packaged TCP acceptance. The completed
tooling suite subsequently passed 43 tests, including evidence-integrity checks.
Unchanged Java unit
tasks reused their existing results; this was not a clean rebuild. No DBMS
implementation or DBMS behavior test was changed. Live GitHub protection was not
queried or changed; the versioned ruleset is still only a snapshot. Windows checks
were not run.

The executable decision is in `scripts/report_instruction_ablation.py`, with tie,
threshold, per-task-regression and missing-replicate tests. The preparation runner
loads tracked prose from the pinned baseline, not the subsequently pruned checkout.
`preregistered.json`, amendments, `scorecard.json` and `evidence/` retain input
hashes, clean trial identities, code archives, original/corrected probes, build
logs, compressed task/judge transcripts and the exposure replay. The evidence
index records their hashes. The original full-text treatment was forced exposure,
not the repository's former natural auto-loading behavior. Three replicates of two
tooling tasks support this pruning decision, not claims about DBMS algorithm work
or all future tasks.

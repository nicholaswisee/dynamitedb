# DynamiteDB

A relational mini-DBMS for IF3140 Database Systems.

## Stack

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/stack-dark.png">
  <img src="docs/stack.png" alt="DynamiteDB's Java runtime: app wires the query processor, optimizer, storage, concurrency and recovery modules through shared contracts, with local data files and a Git, Gradle, JUnit, Python and GitHub Actions verification toolchain.">
</picture>

[Self-contained HTML](docs/stack.html) · [Light PNG](docs/stack.png) · [Dark PNG](docs/stack-dark.png)

The HTML is the diagram's source of truth; both PNGs are browser-rendered previews.
Solid arrows show selected runtime calls through injected contracts, **not**
implementation-module dependencies. The dashed module-to-contracts arrow shows
the compile-time boundary.

## Open a database

Install JDK 21, then run from the repository root. The first build needs internet.

```sh
./dynamitedb
./dynamitedb --data-dir "$HOME/dynamitedb-practice"
```

Reuse the same directory to reopen a database. A directory is a database; a `.sql`
file is a script. End SQL statements with `;`. Shell commands occupy their own line:

```text
:help
:read reports/grades.sql
:quit
```

`:read` stops at the first error but does not undo earlier commits. Try unfamiliar
scripts against a disposable database. Stub/mock drivers are not durability evidence.

On Windows PowerShell:

```powershell
.\gradlew.bat :app:installDist
.\app\build\install\app\bin\app.bat shell
```

## Develop

Install Git, JDK 21 and Python 3.12+. Enable the versioned hooks once per clone:

```sh
git config --local core.hooksPath .githooks
./gradlew format
./gradlew lint build :integration-tests:packagedAcceptanceTest
```

Use Git Bash for development checks on Windows. APIs live in
`contracts/src/main/java`; initial role assignments are in
[the checked ownership ledger](contracts/owners.tsv).

## Rules enforced by checks and tests

This table points to the executable definitions; it does not add new rules.

| Rule | Enforcing code / tests | Run with |
| --- | --- | --- |
| Java, Gradle and configured repository files must match the formatter. Java uses Google Java Format, no unused imports and no wildcard imports. | [Spotless configuration](build.gradle) | `./gradlew format` to fix; `./gradlew lint` to check |
| Java compiles as UTF-8 with the JDK 21 toolchain; compiler warnings fail compilation (`-Xlint:all -Werror`). | [Java compile configuration](build.gradle) | `./gradlew lint build` |
| Production project dependencies of the five DBMS implementation modules may target only `contracts`; `contracts` may not depend on another project. Production imports and qualified references cannot cross implementation modules or reach `app`. App/integration composition is allowed. | [Configured dependency-graph check](build.gradle), [source checker](scripts/check_component_boundaries.py), [graph regression tests](scripts/test_component_dependency_graph.py), [source regression tests](scripts/test_repository_rules.py) | `./gradlew verifyComponentBoundaries` (also in `lint` / `build`) |
| Every shared-contract Java file has one valid ownership row; missing, duplicate, nonexistent-file and invalid-role rows fail. `UNASSIGNED` is allowed, but is not owner approval. | [Metadata checker](scripts/check_repository_metadata.py), [metadata fixtures](scripts/test_repository_metadata.py) | `./gradlew verifyRepositoryMetadata` (also in `lint` / `build`) |
| Known build, IDE and runtime paths, compiled outputs, `.env` files and key filenames must not be tracked; `.env.example` is allowed. This is filename hygiene, not a secret-content scanner. | [Tracked-file checker](scripts/check_repository_metadata.py), [negative fixtures](scripts/test_repository_metadata.py) | `./gradlew verifyRepositoryMetadata` |
| Commit subjects and PR titles use `<type> (<component>): <description>`, at most 72 Unicode code points, with a nonempty description and no outer whitespace or trailing period. Commit files use a UTF-8 first line; CRLF and arbitrary bodies are supported. | [Subject validator](scripts/check_commit_subject.py), [commit-msg hook](.githooks/commit-msg), [hook tests](scripts/test_hooks.py), [CI title check](.github/workflows/ci.yml) | Hook on commit; CI on PRs; `python3 scripts/check_commit_subject.py --subject 'fix (repo): repair checks'` |
| Local pre-commit checks reject unstaged tracked changes and untracked source/build inputs. Formatting changes abort for review and re-staging; tools never stage files automatically. | [Pre-commit hook](.githooks/pre-commit), [disposable-repository tests](scripts/test_hooks.py) | `git commit` after enabling hooks |
| Public canonical declarations and provider relationships must match the independent structural fixtures. | [CanonicalStructureTest](integration-tests/src/test/java/dynamitedb/integration/CanonicalStructureTest.java), [fixture](integration-tests/src/test/resources/canonical-structure.tsv) | `./gradlew :integration-tests:test` (also in `build`) |
| Java unit/structural tests and Python tooling tests must pass. Packaged acceptance tests exercise the installed real server over TCP, separately from stub/mock drivers. | [Build tasks](build.gradle), [packaged acceptance task](integration-tests/build.gradle), [CI command](.github/workflows/ci.yml) | `./gradlew lint build :integration-tests:packagedAcceptanceTest` |
| Archived ablation evidence hashes and the frozen scoring/pruning rule must reproduce the recorded decision. | [Executable scorecard](scripts/report_instruction_ablation.py), [integrity and decision tests](scripts/test_ablation_scorecard.py) | `python3 -m unittest discover -s scripts -p 'test_ablation_scorecard.py'` (also in `build`) |

Allowed commit/PR **types**: `feat`, `fix`, `docs`, `style`, `refactor`, `perf`,
`test`, `build`, `chore`, `revert`. **Components**: `contracts`, `qp`, `qo`, `sm`,
`ccm`, `frm`, `app`, `integration`, `repo`. The space before `(` is required.

Local hooks are opt-in and bypassable; CI runs the checks independently. Packaged
acceptance is explicitly requested by CI, not included in plain `build`.
Course restrictions and affected-owner agreement remain human
[project policy](AGENTS.md). The [ruleset snapshot](.github/rulesets/main.json)
does not automatically synchronize live GitHub protection, and passing tests
does not prove ownership approval or substantive review.

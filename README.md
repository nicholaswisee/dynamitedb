# DynamiteDB

A relational mini-DBMS for IF3140 Database Systems.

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

Use Git Bash for development checks on Windows. APIs live in `contracts/src/main/java`; initial role
assignments are in [the checked ownership ledger](contracts/owners.tsv).
`UNASSIGNED` entries need a human owner decision, not an invented assignment.
See [project policy](AGENTS.md). The [ruleset snapshot](.github/rulesets/main.json)
does not automatically synchronize live GitHub protection.

---
name: context7-docs
description: Use when a task depends on current external library, framework, SDK, CLI, or cloud-service behavior - API syntax, configuration, version-specific features, migrations, deprecation, or errors raised by that dependency - especially when writing code against it or when the answer is not in this repository. Also use before answering library usage from memory. Do not use for general programming concepts or questions answerable from local code.
---

# Context7 Documentation

## Core principle

External library knowledge from memory goes stale. When correctness depends on a third-party API, verify version-accurate documentation before answering or writing code.

## Use context7 when

- The user asks about an external library, framework, SDK, CLI, or cloud service: API usage, configuration, setup, migration, deprecation, or best practice.
- You are about to write or review code that calls a third-party API, and the exact signature or behavior matters.
- A version is named or pinned in `pyproject.toml`, `package.json`, a lockfile, or the prompt.
- An error or stack trace originates in a third-party dependency.
- You are unsure about an external API or about to guess.

## Do not use context7 when

- The answer is in this repository's code, config, tests, or docs. Read those first.
- The task is about our own business logic, architecture, or refactoring with no external API change.
- The question is a general language or concept question not tied to a framework's behavior.
- The script only uses the standard library.
- The needed documentation is already in the current context. Reuse it instead of re-fetching.

## Workflow

1. Identify the dependency and its pinned version from the project.
2. Call `resolve-library-id` unless the user or context already provides an `/org/project` ID.
3. Call `query-docs` with one focused, version-specific query. Include the language when it matters.
4. Refine at most twice. Do not exceed three `query-docs` calls for one question.
5. If docs are missing or insufficient, say so and fall back to official docs or source; state which you used.
6. Answer or write code, flagging version-specific behavior that could break on upgrade.

## Decision rule

If the correct answer could change between versions, or a wrong API guess would break the code, consult context7. If the answer is "read our own code", do not.

## Common mistakes

| Mistake | Correction |
| --- | --- |
| Answering an external API question from memory | Verify with context7 first. |
| Using latest docs for a pinned old version | Query the version the project actually uses. |
| Calling context7 for our own project symbols | Read the repository instead. |
| Fetching documentation and then ignoring it | Apply the documented API and cite the version. |

## Notes

- Tool names are as exposed by the context7 MCP server (`context7_resolve-library-id`, `context7_query-docs`). Use the available names.
- If context7 is unavailable, say so and use official docs or source.
- Never invent API signatures; pinned-version docs beat memory.

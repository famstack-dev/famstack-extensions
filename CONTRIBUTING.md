# Contributing

## What is in this repository?

Each folder in the root is one extension. An extension has its own
`stacklet.toml`, README and tests. Put one extension in one folder, and
never put an extension inside another.

## How do I test an extension?

Extension tests run inside famstack. Read [docs/testing.md](docs/testing.md)
for how to write and run them. To run every check that CI runs, use this
command:

```
FAMSTACK_REPO=<famstack checkout> script/cibuild
```

## How do I name my pull request?

Name the PR like a commit: `type(scope): <verb> <what>`. The scope is the
folder name of the extension.

```
feat(hue): call up a scene by room
fix(web): keep the search URL after a restart
```

- Write the title in the imperative, in lowercase, with no full stop.
- Aim for 50 characters. 72 is the limit.
- Do not name the project in the title.
- Use `ci` or no scope for changes to the repository itself.

The types are `feat`, `fix`, `security`, `perf`, `docs`, `refactor`,
`test`, `build`, `ci`, `chore` and `style`.

## How do I check the title?

CI checks the title of every PR. To check it on your computer, run this
command:

```
script/check-title "feat(hue): call up a scene by room"
```

An ERROR line means the title breaks the standard. A NOTE line is a hint.

## How is my pull request merged?

The maintainer squashes the PR by default. The PR title becomes the commit
subject and the line in the release notes.

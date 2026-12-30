# Offline knowledge

**Offline knowledge** is a famstack extension that answers general questions from offline wikis. The wikis run on your own server. It lists the articles it used, each with a link to your server.

It runs [kiwix-serve](https://github.com/kiwix/kiwix-tools) in one container. Kiwix-serve serves ZIM files. A ZIM file holds a whole wiki, for example Klexikon (a children's encyclopedia) or Kochwiki (recipes).

This extension is not affiliated with Kiwix or with the owners of the wikis.

## What it does

- `./stack knowledge ask "<question>"` answers the question from the articles. The answer cites the articles by number.
- `./stack knowledge list` shows what each enabled collection holds and what it answers.
- `./stack knowledge sync` downloads the collections you enable and deletes the ones you disable.
- The articles are on port 42110 of your server, or at `knowledge.<your domain>` in domain mode.

`ask` answers in the language of the question. It names the closest article when no article holds the answer. It says so when nothing matches. The answer lists only the articles it cites.

## How `ask` finds the articles

1. The model picks the collections that fit the question, at most three. It uses the `contains` and `answers` lines of `collections.toml`.
2. The model writes keyword searches for each collection in the language of that collection. A German question about a chisel gets English searches in the woodworking Q&A.
3. Wikipedia gets one search too, if the server holds it. A wrong pick then does not lose the answer.
4. Kiwix-serve searches each collection. The article with the same title as the search comes first. Disambiguation pages, category pages and dictionary entries come last or are dropped.
5. The model writes the answer from the five best articles.

If the model cannot make a plan, `ask` searches the question itself in each language.

## How to install it

Run:

```bash
./stack extensions add knowledge
./stack up knowledge
```

The first `up` downloads two small collections, Klexikon and Kochwiki. If the download fails, run `./stack knowledge sync`. Sync resumes a broken download.

`ask` also needs core, because it runs in the bot runner of core.

## How to use it

To ask a question, run:

```bash
./stack knowledge ask "Warum ist der Himmel blau?"
```

| To | Add |
|---|---|
| Get the answer as JSON, for an agent | `--json` |
| Give the model fewer or more articles | `--sources 3` |

To let the Stacky agent ask, add this line to the `[agent]` table in `stack.toml`:

```toml
allow = ["knowledge ask"]
```

`cli/status.toml` tells the agent that `ask` and `list` only read and that `sync` changes the collections. It also holds the status line that the agent shows while a command runs.

## How to choose collections

Open `collections.toml` in the `knowledge` folder of your data folder. Set `enabled = true` for each collection you want. Then run:

```bash
./stack knowledge sync
```

A comment above each collection gives its download size. Sync prints how much space it frees when you disable a collection. A run that changes nothing downloads and deletes nothing.

Sync never overwrites `collections.toml`. If the file does not parse, sync deletes nothing.

A download that breaks leaves a `.part` file. Kiwix-serve does not serve it. The next sync resumes it.

To see the choices, run `./stack knowledge list`. A disabled collection shows on one line with its download size.

## Settings for tests

The `[knowledge]` table in `stack.toml` has two keys. Both exist for tests. You do not need them.

| Key | Meaning |
|---|---|
| `catalog_url` | The Kiwix catalog to download from. |
| `retry_wait` | Seconds to wait between download tries. |

## When something goes wrong

| You see | The cause | Do this |
|---|---|---|
| `Search needs the knowledge stacklet running: stack up knowledge` | The kiwix-serve container is not running. | Run `./stack up knowledge`. |
| `Could not reach the model` | The AI model of the stack does not answer. | Run `./stack status`. The sources are still listed. |
| `not downloaded: run stack knowledge sync` | You enabled a collection and did not sync. | Run `./stack knowledge sync`. |
| `The server is not running` after sync | The container is stopped. | Run `./stack up knowledge`. |

## What was tested

- **CI**, on every pull request: each command runs against stand-ins for kiwix-serve, the catalog and the model. The lane is famstack's extension lane ([`tests/`](tests/), [how it works](../docs/testing.md)).
- **Not yet tested** on real hardware with the full ZIM files.

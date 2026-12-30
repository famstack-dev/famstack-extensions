"""stack knowledge ask <question>: a general question, a short answer, the articles it used.

    stack knowledge ask "Warum ist der Himmel blau?"
      Weil die Atmosphäre blaues Licht stärker streut als rotes [1].

      Sources
        [1] Himmel (Klexikon)
            http://192.168.1.20:42110/content/klexikon_de_all_nopic/Himmel

    stack knowledge ask "..." --json         the answer and its sources, for an agent
    stack knowledge ask "..." --sources 3    fewer articles, a shorter prompt

The model writes keyword searches. Kiwix-serve searches the house's offline
collections. One more model call answers from the top articles. Each source
links to the house's own copy. When the model cannot be reached, the command
fails and still prints the sources. Nothing leaves the house.

The work runs in core's bot runner (`bot/cli_entrypoint.py`), which has the
AI client and reaches kiwix-serve on the stack network. It needs the
knowledge stacklet up for the articles and core up for the model.
"""

# The agent picks a command by this line. The trigger words send a request to
# look something up here even when the agent would answer from its own knowledge.
HELP = ("Look up a general question in the house's offline encyclopedias (Wikipedia, Klexikon, recipes, DIY and "
        "garden Q&A), also when someone says nachschlagen, Lexikon, Wissensdatenbank or look it up; "
        "not the family's own notes, not the internet")

import json

from stack import bot_runner


def run(args, stacklet, config):
    if not args or args[0] in ("-h", "--help"):
        print(__doc__.strip())
        return {}
    answer = json.loads(bot_runner.call_stacklet(stacklet, "ask", *args))
    print(_reply(answer))
    return answer


def _reply(answer: dict) -> str:
    """The answer, then the sources under it, as people read them."""
    said = answer["answer"] or "  No answer: the model could not be reached."
    if not answer["sources"]:
        return f"\n{said}\n"
    sources = "\n".join(f"  [{s['n']}] {s['title']} ({s['book']})\n      {s['url']}" for s in answer["sources"])
    return f"\n{said}\n\n  Sources\n{sources}\n"

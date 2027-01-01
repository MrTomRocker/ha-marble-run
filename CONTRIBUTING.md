# Contributing

Bug reports, ideas and pull requests are welcome. Reports about real elements help the most: many of them could only
be tried with an emulated Connect so far.

## Trying a known element

The [README](README.md#supported-elements) lists the elements that still need testers. If you have one of them, fill
in the [element report](https://github.com/MrTomRocker/ha-marble-run/issues/new?template=element_report.yml). It tells
you what to try.

## Recording an unknown element

1. In Home Assistant, go to **Settings → Devices & services → Marble Run for GraviTrax Connect** and choose **Enable debug
   logging** in the menu.
2. Trigger the element a few times, in each of its three colors. Note the order.
3. Disable debug logging again. Home Assistant offers the log for download.
4. Open an [issue](https://github.com/MrTomRocker/ha-marble-run/issues) with the name of the element, what you did
   and the lines that look like this:

```text
Signal received: 13 01 00 5a 21 8f 01
```

The second byte is the kind of element, the third one the status and the last one the color. The meaning of all bytes is
described at the top of
[`core/protocol.py`](custom_components/marble_run/core/protocol.py). Lines that start with `Signal rejected` are
just as interesting.

Instead of the log, you can also attach the diagnostics, which you download in the same menu. They list the last 50
signals, also those that did not count.

## Development

You need Python 3.14 and [uv](https://docs.astral.sh/uv/). A Connect is not necessary, the tests bring their own.

```bash
uv venv --python 3.14
source .venv/bin/activate
uv pip install "pytest-homeassistant[bluetooth]" pytest-cov ruff mypy
uv pip install hassil home-assistant-intents gazetteer-matcher   # for the voice examples

python -m pytest -q     # all tests
ruff check .            # lint
ruff format .           # format
python -m mypy          # types
```

These checks also run for every pull request, against the oldest supported and the latest Home Assistant.

### Layout

| Path | Content |
|---|---|
| `custom_components/marble_run/core/` | protocol and device logic, without any import of Home Assistant |
| `custom_components/marble_run/core/program.py` | what a program is and how it runs |
| `custom_components/marble_run/programs.py`, `websocket.py`, `panel.py` | stores and runs the programs, and serves the programming page |
| `custom_components/marble_run/home.py` | what programs may switch and wait for at home |
| `custom_components/marble_run/frontend/panel.js` | the programming page, plain JavaScript without a build step |
| `custom_components/marble_run/connection.py` | keeps the Connect connected through the Bluetooth of Home Assistant |
| `custom_components/marble_run/` | config flow, entities and actions, as thin as possible |
| `docs/` | the guides that the README links to |
| `tests/core/` | tests of the protocol and the device, without Home Assistant |
| `tests/suite/` | tests of the integration inside Home Assistant |

### Pull requests

- Create your branch from `dev`, and open the pull request against `dev`. `main` is what has been released or is about to be.
- Start the title with `feat:`, `fix:`, `docs:`, `refactor:` or `ci:`. The changelog is sorted by it.
- Keep a pull request to one topic and add a test for what you change.
- Examples in the README and in `docs/` are tested: Home Assistant has to accept them, and their entities have to exist.
- Texts live in `translations/`. Add them in English and German; a test compares the two.
- The keys of colors, elements and event types are used in automations. Do not rename them.
- Say whether you tried the change on real elements, and on which ones.
- Do not add logos, product photos or graphics from manuals. They belong to Ravensburger.

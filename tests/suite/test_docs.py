"""Tests for the documentation: the examples work, and the links lead somewhere."""

import asyncio
from collections.abc import Iterator
from pathlib import Path
import re
from typing import Any

from freezegun.api import FrozenDateTimeFactory
import homeassistant.components
from homeassistant.components.conversation import async_converse
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import Context, HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.setup import async_setup_component
from homeassistant.util.yaml import parse_yaml
import pytest
from pytest_homeassistant.common import (
    MockConfigEntry,
    async_fire_time_changed,
    async_mock_service,
)

import custom_components.marble_run
from custom_components.marble_run.const import DOMAIN
from custom_components.marble_run.core.protocol import Color, Stone, Target
from tests.core.fakes import received
from tests.core.test_program import data

from .conftest import ADDRESS, FakeConnect, settle
from .test_programs import STOPWATCH, measure

ROOT = Path(__file__).parents[2]
PAGES = [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md"))]
REPOSITORY = "https://github.com/MrTomRocker/ha-marble-run/blob/main/"
IMAGES = "https://raw.githubusercontent.com/MrTomRocker/ha-marble-run/main/"

# What stands in the examples instead of the Connect of the reader.
DEVICE = "0123456789abcdef0123456789abcdef"
NAME = "gravitrax_connect_1234_"


def blocks(page: Path) -> Iterator[tuple[str, Any]]:
    """Return the YAML of a page, each with the heading above it."""
    heading = ""
    for match in re.finditer(
        r"^#+ (?P<heading>[^\n]+)$|^```yaml\n(?P<yaml>.*?)^```$",
        page.read_text(encoding="utf-8"),
        re.MULTILINE | re.DOTALL,
    ):
        if match["heading"]:
            heading = match["heading"]
        else:
            yield heading, match["yaml"]


# These are for ESPHome and Docker, not for Home Assistant.
FOREIGN = ("bluetooth_proxy:", "cap_add:")

EXAMPLES = [
    pytest.param(text, id=f"{page.stem}: {heading}")
    for page in PAGES
    for heading, text in blocks(page)
    if not any(key in text for key in FOREIGN)
]


def anchors(page: Path) -> set[str]:
    """Return the anchors that GitHub makes from the headings of a page."""
    text = re.sub(
        r"^```.*?^```$", "", page.read_text(encoding="utf-8"), flags=re.M | re.S
    )
    return {
        re.sub(r"[^\w\- ]", "", heading.lower()).replace(" ", "-")
        for heading in re.findall(r"^#+ (.+)$", text, re.MULTILINE)
    }


def example(hass: HomeAssistant, entry: MockConfigEntry, text: str) -> Any:
    """Return an example for the Connect of the test, as its reader would adapt it."""
    (device,) = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    return parse_yaml(text.replace(DEVICE, device.id).replace(NAME, _prefix(hass)))


def _prefix(hass: HomeAssistant) -> str:
    """Return how the entity IDs of the Connect begin."""
    starter = er.async_get(hass).async_get_entity_id(
        "button", DOMAIN, f"{ADDRESS}_starter_red"
    )
    assert starter
    return starter.removeprefix("button.").removesuffix("starter_red")


def calls(config: Any) -> Iterator[tuple[str, set[str]]]:
    """Return every action that an example calls, with the names of its fields."""
    if isinstance(config, dict):
        if isinstance(action := config.get("action"), str):
            yield action, set(config.get("data", {}))
        config = list(config.values())
    if isinstance(config, list):
        for item in config:
            yield from calls(item)


def fields(action: str) -> set[str]:
    """Return the fields of an action, as its integration describes them."""
    domain, name = action.split(".")
    folder = Path(custom_components.marble_run.__file__).parents[1] / domain
    if not folder.exists():
        folder = Path(homeassistant.components.__file__).parent / domain
    described = parse_yaml((folder / "services.yaml").read_text(encoding="utf-8"))
    found: set[str] = set()
    for field, details in (described[name].get("fields") or {}).items():
        found |= set(details["fields"]) if "fields" in (details or {}) else {field}
    return found


def find(heading: str, page: str) -> str:
    """Return the first example below a heading."""
    return next(
        text for title, text in blocks(ROOT / "docs" / page) if title == heading
    )


@pytest.mark.parametrize("page", PAGES, ids=lambda page: page.name)
def test_links(page: Path) -> None:
    """Links to files and headings of the repository lead somewhere."""
    links = re.findall(r'(?:\]\(|src=")([^)"\s]+)', page.read_text(encoding="utf-8"))
    for link in links:
        link = link.removeprefix(IMAGES).replace("%40", "@")
        if link.startswith(REPOSITORY):
            path, _, anchor = link.removeprefix(REPOSITORY).partition("#")
            target = ROOT / path
        elif "://" in link:
            continue
        else:
            path, _, anchor = link.partition("#")
            # Images are relative to the root because their address was removed above.
            target = (page.parent / path).resolve() if path else page
            if not target.exists():
                target = ROOT / path
        assert target.exists(), link
        if anchor:
            assert anchor in anchors(target), link


def test_readme_links_work_in_home_assistant() -> None:
    """The Marketplace shows the README, where relative links lead nowhere."""
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert not re.findall(r"\]\((?!https?://|#)[^)]+\)", text)


def test_readme_without_the_parts_for_github(tmp_path: Path) -> None:
    """The Marketplace leaves out how to install it, and no link leads there."""
    marker = r"<!-- ha-marketplace:exclude-{} -->"
    text, parts = re.subn(
        marker.format("start") + ".*?" + marker.format("end"),
        "",
        (ROOT / "README.md").read_text(encoding="utf-8"),
        flags=re.DOTALL,
    )
    assert parts
    assert "ha-marketplace" not in text
    page = tmp_path / "README.md"
    page.write_text(text, encoding="utf-8")
    shown = anchors(page)
    assert {"requirements", "getting-started"} <= shown
    assert "installation" not in shown
    assert set(re.findall(r"\]\(#([^)]+)\)", text)) <= shown


@pytest.mark.parametrize("text", EXAMPLES)
async def test_example_is_valid(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
    text: str,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Home Assistant accepts every example, and its entities exist."""
    config = example(hass, loaded, text)
    for name in re.findall(rf"\b\w+\.{NAME}\w+", text):
        entity = name.replace(NAME, _prefix(hass))
        assert hass.states.get(entity), name

    for action, used in calls(config):
        if not action.startswith("script."):
            assert used <= fields(action), action

    if isinstance(config, list) or "action" in config:
        config = {"sequence": config}
    if "alias" not in config:
        config = {"alias": "Example"} | config
    if "sequence" in config:
        assert await async_setup_component(
            hass, "script", {"script": {"example": config}}
        )
        assert hass.states.get("script.example").state == "off"
    elif "triggers" in config:
        assert await async_setup_component(
            hass, "automation", {"automation": {"actions": []} | config}
        )
        (automation,) = hass.states.async_all("automation")
        assert automation.state == "on"
        # Triggers that wait for a time must not outlive the test.
        await turn_off(hass)
    assert "ERROR" not in caplog.text


async def turn_off(hass: HomeAssistant) -> None:
    """Turn all automations off, which also ends what they are doing."""
    await hass.services.async_call(
        "automation", "turn_off", {ATTR_ENTITY_ID: "all"}, blocking=True
    )


async def start(
    hass: HomeAssistant, entry: MockConfigEntry, heading: str, page: str = "ideas.md"
) -> None:
    """Set up an automation of a page, normally of the one with the ideas."""
    config = example(hass, entry, find(heading, page))
    assert await async_setup_component(hass, "automation", {"automation": config})


async def test_stopwatch(
    hass: HomeAssistant,
    connect: FakeConnect,
    loaded: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """The stopwatch measures the time and announces a record, but only a record."""
    hass.states.async_set("input_number.marble_record", "5.0")
    numbers = async_mock_service(hass, "input_number", "set_value")
    speech = async_mock_service(hass, "tts", "speak")
    await start(hass, loaded, "Stopwatch with record")

    for seconds, records in ((4.25, 1), (7.5, 1)):
        connect.link.on_data(received(Stone.STARTER, 0, Color.RED, nonce=int(seconds)))
        await hass.async_block_till_done()
        freezer.tick(seconds)
        connect.link.on_data(received(Stone.FINISH, 0, Color.RED, nonce=int(seconds)))
        await hass.async_block_till_done()
        time = next(
            call.data["value"]
            for call in reversed(numbers)
            if call.data[ATTR_ENTITY_ID] == ["input_number.marble_time"]
        )
        assert float(time) == seconds
        assert len(speech) == records
    assert speech[0].data["message"] == "New record: 4.25 seconds!"


async def test_record_of_a_program(
    hass: HomeAssistant, loaded: MockConfigEntry
) -> None:
    """The stopwatch of a program announces a record, but only a record."""
    speech = async_mock_service(hass, "tts", "speak")
    await start(hass, loaded, "Stopwatches", "programming.md")
    program = data(STOPWATCH)
    del program["id"]
    saved = await loaded.runtime_data.programs.async_save(program)
    for lap, records in ((4.2, 1), (7, 1), (4.2, 1), (3.1, 2)):
        await measure(loaded, saved.id, lap)
        await hass.async_block_till_done()
        assert len(speech) == records
    assert speech[-1].data["message"] == "New record: 3.1 seconds!"


async def test_reaction_game(
    hass: HomeAssistant,
    connect: FakeConnect,
    loaded: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """The time runs from the green light to the Controller."""
    lights = async_mock_service(hass, "light", "turn_on")
    speech = async_mock_service(hass, "tts", "speak")
    assert await async_setup_component(
        hass, "input_button", {"input_button": {"reaction_game": {}}}
    )
    await start(hass, loaded, "Reaction game")
    try:
        await hass.services.async_call(
            "input_button", "press", {ATTR_ENTITY_ID: "input_button.reaction_game"}
        )
        await steps()
        assert [call.data["rgb_color"] for call in lights] == [[255, 0, 0]]
        freezer.tick(8)
        async_fire_time_changed(hass)
        await steps()
        assert [call.data["rgb_color"] for call in lights[1:]] == [[0, 255, 0]]
        freezer.tick(0.5)
        connect.link.on_data(received(Stone.REMOTE, 0, Color.BLUE))
        await steps()
        assert [call.data["message"] for call in speech] == ["0.5 seconds!"]
    finally:
        # The clock stands still, so a game that goes on would never end.
        await turn_off(hass)


async def steps() -> None:
    """Let an automation go on until it has to wait."""
    for _ in range(100):
        await asyncio.sleep(0)


@pytest.fixture
async def voice(
    hass: HomeAssistant, connect: FakeConnect, loaded: MockConfigEntry
) -> None:
    """Set up the scripts and the sentences of the page about voice."""
    scripts = {
        "marble_run_signal": "Trigger an element",
        "marble_run_start_program": "Start a program",
        "marble_run_stop_program": "Stop the program",
    }
    assert await async_setup_component(hass, "homeassistant", {})
    assert await async_setup_component(hass, "conversation", {})
    assert await async_setup_component(
        hass,
        "script",
        {
            "script": {
                name: example(hass, loaded, find(heading, "voice.md"))
                for name, heading in scripts.items()
            }
        },
    )
    sentences = example(hass, loaded, find("2. Sentences for Assist", "voice.md"))
    german, color = (
        parse_yaml(text)
        for heading, text in blocks(ROOT / "docs" / "voice.md")
        if heading == "2. Sentences for Assist" and not text.startswith("alias")
    )
    translated = sentences | german | {"alias": "Kugelbahn"}
    (choice, answer) = sentences["actions"]
    (signal,) = choice["default"]
    translated["actions"] = [
        choice | {"default": [signal | {"data": signal["data"] | color}]},
        answer,
    ]
    assert await async_setup_component(
        hass, "automation", {"automation": [sentences, translated]}
    )


async def say(hass: HomeAssistant, sentence: str) -> str:
    """Say something to the assistant and return the answer."""
    result = await async_converse(hass, sentence, None, Context(), "en")
    await hass.async_block_till_done()
    return result.response.speech["plain"]["speech"]


@pytest.mark.usefixtures("voice")
@pytest.mark.parametrize(
    ("sentence", "target", "colors", "answer"),
    [
        ("Fire!", "cannon", "all", "Fire!"),
        ("Fire the red cannon", "cannon", "red", "Fire!"),
        ("shoot with the blue cannon", "cannon", "blue", "Fire!"),
        ("fire the green cannon gently", "cannon_low_shot", "green", "Small shot!"),
        ("Release a marble.", "starter", "all", "Marble released!"),
        ("let the green marble go", "starter", "green", "Marble released!"),
        ("flip the blue track switch", "switch", "blue", "Switch flipped!"),
        ("pull the red lever", "lever", "red", "Lever moved!"),
        ("trigger everything in red", "all", "red", "Everything triggered!"),
        ("Feuer frei", "cannon", "all", "Fire!"),
        ("Schieß mit der roten Kanone", "cannon", "red", "Fire!"),
        ("Kugel los!", "starter", "all", "Marble released!"),
        ("Lass die grüne Kugel rollen", "starter", "green", "Marble released!"),
        ("Stelle die blaue Weiche um", "switch", "blue", "Switch flipped!"),
        ("Alle Steine rot", "all", "red", "Everything triggered!"),
    ],
)
async def test_voice(
    hass: HomeAssistant,
    connect: FakeConnect,
    loaded: MockConfigEntry,
    sentence: str,
    target: str,
    colors: str,
    answer: str,
) -> None:
    """A sentence sends the signal it asks for."""
    hass.config_entries.async_update_entry(loaded, options={"resends": 1})
    await hass.async_block_till_done()
    connect.link.written.clear()
    assert await say(hass, sentence) == answer
    expected = ["red", "green", "blue"] if colors == "all" else [colors]
    assert connect.link.sent == [
        (Target[target.upper()], Color[color.upper()]) for color in expected
    ]


@pytest.mark.usefixtures("voice")
async def test_voice_programs(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    """Programs start by their name, however it is written, and stop again."""
    programs = loaded.runtime_data.programs
    await programs.async_save(
        {
            "name": "Three Laps",
            "icon": "flag",
            "exclusive": False,
            "rows": [
                {
                    "start": None,
                    "repeat": True,
                    "blocks": [{"type": "pause", "seconds": 60}],
                }
            ],
        }
    )
    assert await say(hass, "Stop the marble run") == "No program was running."
    assert await say(hass, "Start the program three laps.") == "Three Laps is running."
    assert programs.running
    assert (
        await say(hass, "run program four laps")
        == "I could not start the program four laps."
    )
    assert programs.running
    assert await say(hass, "Stopp die Kugelbahn") == "Three Laps stopped."
    assert not programs.running


@pytest.mark.usefixtures("voice")
async def test_voice_without_connection(
    hass: HomeAssistant, connect: FakeConnect
) -> None:
    """Without a connection the assistant says so."""
    connect.on = False
    connect.link.drop()
    await settle(hass)
    assert await say(hass, "Fire!") == "The marble run is not connected."

"""Tests that texts, icons and the descriptions of the actions are complete."""

from collections.abc import Iterator
import json
from pathlib import Path
import re
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util.yaml import load_yaml_dict
import probatio
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.marble_run.core import program
from custom_components.marble_run.core.program import (
    DEEDS,
    ICONS,
    SOUNDS,
    SOURCES,
    TINTS,
)
from custom_components.marble_run.core.protocol import Target
from custom_components.marble_run.services import (
    COLORS,
    SEND_SIGNAL_SCHEMA,
    START_PROGRAM_SCHEMA,
    STOP_PROGRAM_SCHEMA,
    TARGETS,
)

KINDS = (
    *("light", "switch", "fan", "cover", "door", "motion"),
    *("scene", "script", "button", "speaker"),
)
FOLDER = Path(__file__).parents[2] / "custom_components" / "marble_run"
LANGUAGES = ("en", "de")
HOME_CHANGES = {
    *(f"{kind}_{state}" for kind in KINDS[:6] for state in ("on", "off")),
    "button_pressed",
    # The same for all of them.
    "changed",
}


def load(name: str) -> dict[str, Any]:
    """Return a JSON file of the integration."""
    return json.loads((FOLDER / name).read_text())


def flat(data: dict[str, Any], path: str = "") -> Iterator[tuple[str, str]]:
    """Return every text with its key."""
    for key, value in data.items():
        if isinstance(value, dict):
            yield from flat(value, f"{path}{key}.")
        else:
            yield f"{path}{key}", value


def test_languages_match() -> None:
    """Every text exists in both languages, with the same placeholders."""
    english, german = (
        dict(flat(load(f"translations/{name}.json"))) for name in LANGUAGES
    )
    assert english.keys() == german.keys()
    for key, text in english.items():
        assert text and german[key]
        assert set(re.findall(r"{\w+}", text)) == set(
            re.findall(r"{\w+}", german[key])
        ), key


@pytest.mark.parametrize("language", LANGUAGES)
async def test_entities_have_texts(
    hass: HomeAssistant, loaded: MockConfigEntry, language: str
) -> None:
    """Every entity has a name of its own, every event a text."""
    texts = load(f"translations/{language}.json")["entity"]
    icons = load("icons.json")["entity"]
    used: dict[str, set[str]] = {}
    names: list[tuple[str, str]] = []
    for item in er.async_entries_for_config_entry(er.async_get(hass), loaded.entry_id):
        if item.translation_key is None:
            # Named after its device class.
            assert item.original_device_class == "battery"
            continue
        used.setdefault(item.domain, set()).add(item.translation_key)
        text = texts[item.domain][item.translation_key]
        names.append((item.domain, text["name"]))
        assert item.original_device_class or item.translation_key in icons[item.domain]
        if item.domain == "event":
            states = text["state_attributes"]["event_type"]["state"]
            assert states.keys() == set(item.capabilities["event_types"])
    assert len(names) == len(set(names))
    # Nothing is left over from an entity that no longer exists.
    assert used == {domain: set(keys) for domain, keys in texts.items()}


def test_every_error_has_a_text() -> None:
    """Every translation key that is raised exists, and no other."""
    code = "".join(path.read_text() for path in FOLDER.glob("*.py"))
    raised = {
        *re.findall(r'self\._(?:error|failure)\("(\w+)"\)', code),
        *re.findall(r'translation_domain=DOMAIN,\s+translation_key="(\w+)"', code),
    }
    assert raised == load("translations/en.json")["exceptions"].keys()


def test_no_error_without_translation() -> None:
    """Whatever the user gets to see as an error can be translated."""
    for path in FOLDER.glob("*.py"):
        code = path.read_text()
        for error in re.finditer(
            r"\b(?:HomeAssistantError|ServiceValidationError)\(\s*(\S*)", code
        ):
            assert error[1].startswith("translation_domain="), path.name
        for error in re.finditer(r"\.send_error\((.*?)\n    \)", code, re.S):
            assert "translation_key=" in error[1], path.name


def test_page_has_no_fixed_text() -> None:
    """Every word on the page comes from the translations, and every one is used."""
    script = (FOLDER / "frontend" / "panel.js").read_text()
    code, style = script.split("const STYLE = `")
    code += style.split("`;", 1)[1]
    code = re.sub(r"/\*.*?\*/|^\s*//[^\n]*", "", code, flags=re.S | re.M)
    # The log of the browser is for developers.
    code = re.sub(r"console\.warn\(.*\);", "", code)

    # What a screen reader says or what appears as a hint is never a plain string.
    assert not re.findall(r'(?:"aria-label"|title|placeholder|alt): ["`]', code)
    # A string that begins with a capital letter or contains several words is a text,
    # unless it is one of these.
    strings = re.findall(r'"((?:[^"\\\n]|\\.)*)"', code)
    texts = {
        string
        for string in strings
        if re.match(r"[A-ZÄÖÜ][a-zäöüß]+", string)
        or re.match(r"[a-zäöüß]{2,} [a-zäöüß]{2,}", string)
    }
    classes = set(re.findall(r'(?:class: |_labelled\([^,]+, )"([^"]+)"', code))
    calls = set(re.findall(r'classList\.\w+\("([^"]+)"\)|fill\w*: "([^"]+)"', code))
    assert texts <= classes | {part for call in calls for part in call}

    keys = dict(flat(load("translations/en.json")["config_panel"])).keys()
    exact = {string for string in strings if string in keys}
    # Keys that are put together: `color.${color}`, or "example." and a name.
    prefixes = set(re.findall(r"`([a-z_]+\.)\$\{", code))
    assert "color." in prefixes
    unused = {key for key in keys - exact if not key.startswith(tuple(prefixes))}
    # The sidebar shows it.
    assert unused <= {"title"}


def test_page_matches_programs() -> None:
    """The page offers exactly what a program may contain, and has a text for it."""
    script = (FOLDER / "frontend" / "panel.js").read_text()
    texts = dict(flat(load("translations/en.json")["config_panel"]))
    # What is special about an element is offered below it, not as another element.
    (body,) = re.findall(r"^const VARIANTS = {\n(.*?)^};", script, re.M | re.S)
    offered = {
        element: re.findall(r'"(\w+)"', variants)
        for element, variants in re.findall(r"^  (\w+): \[(.*)\],$", body, re.M)
    }
    variants = {element: [element] for element in offered}
    for key, (stone, status) in SOURCES.items():
        if stone and status:
            variants[stone.key].append(key)
    # Only an order: a Cannon does not tell how it shot.
    variants[Target.CANNON.key].append(Target.CANNON_LOW_SHOT.key)
    assert offered == variants
    assert {
        f"variant.{key}" for keys in offered.values() for key in keys
    } < texts.keys()
    special = {key for keys in offered.values() for key in keys[1:]}
    for constant, known, prefix in (
        ("TARGETS", {target.key for target in Target}, "target"),
        ("SOURCES", set(SOURCES), "source"),
        ("SOUNDS", set(SOUNDS), "sound"),
        ("PICTURES", set(ICONS), "picture"),
        ("NEW_BLOCK", {"send", "wait", "pause", "sound", "act"}, "block"),
        ("DEEDS", set(DEEDS), "deed"),
        ("TINTS", set(TINTS), "tint"),
        ("CHANGES", HOME_CHANGES, "change"),
    ):
        (body,) = re.findall(rf"^const {constant} = {{\n(.*?)^}};", script, re.M | re.S)
        assert set(re.findall(r"^  (\w+):", body, re.M)) == known
        assert {f"{prefix}.{key}" for key in known - special} <= texts.keys()
    (lit,) = re.findall(r"^const LIT = \[(.*)\];$", script, re.M)
    assert re.findall(r'"(\w+)"', lit) == list(program.LIT)
    # A speaker plays the same files as the page.
    files = {path.stem for path in (FOLDER / "frontend" / "sounds").glob("*.mp3")}
    assert files == set(SOUNDS)
    # They have 96 kbit/s.
    lengths = {
        sound: (FOLDER / "frontend" / "sounds" / f"{sound}.mp3").stat().st_size / 12_000
        for sound in SOUNDS
    }
    assert lengths == pytest.approx(SOUNDS, abs=0.1)
    (kinds,) = re.findall(r"^const KINDS = {\n(.*?)^};", script, re.M | re.S)
    assert set(re.findall(r"^  (\w+):", kinds, re.M)) == set(KINDS)
    assert {f"kind.{kind}" for kind in KINDS} <= texts.keys()
    for constant, limit in (
        ("MAX_ROWS", 6),
        ("MAX_BLOCKS", 40),
        ("MAX_COUNT", 20),
        ("MAX_NAME_LENGTH", 40),
    ):
        assert f"const {constant} = {limit};" in script
        assert getattr(program, constant) == limit
    used = set(re.findall(r'(?:\bt\(|_tool\([^,]+, |_stepper\()"([a-z_.]+)"', script))
    used |= {f"example.{key}" for key in re.findall(r'\bchoice\("(\w+)"', script)}
    assert "example.file" in used
    assert used <= texts.keys()


@pytest.mark.parametrize(
    ("action", "action_schema"),
    [
        ("send_signal", SEND_SIGNAL_SCHEMA),
        ("start_program", START_PROGRAM_SCHEMA),
        ("stop_program", STOP_PROGRAM_SCHEMA),
    ],
)
def test_action_is_described(action: str, action_schema: probatio.Schema) -> None:
    """The user interface offers exactly what the action accepts."""
    fields = load_yaml_dict(FOLDER / "services.yaml")[action]["fields"]
    advanced = fields.pop("advanced", {"fields": {}})["fields"]
    offered = {**fields, **advanced}
    schema = {str(key): key for key in action_schema.schema}
    assert offered.keys() == schema.keys()
    texts = load("translations/en.json")
    assert offered.keys() == texts["services"][action]["fields"].keys()
    assert action in load("icons.json")["services"]
    for name, field in offered.items():
        marker = schema[name]
        assert field.get("required", False) == (type(marker).__name__ == "Required")
        if "default" in field:
            assert field["default"] == marker.default()
        if known := {"target": TARGETS, "color": COLORS}.get(name):
            assert set(field["selector"]["select"]["options"]) == known.keys()
            assert texts["selector"][name]["options"].keys() == known.keys()

"""What programs may switch at home, and what they may wait for.

Only what an adult has chosen in the options. The page shows nothing else, and a
program cannot reach anything else, whatever is in it.
"""

import asyncio
from collections.abc import Callable, Collection, Iterable
from dataclasses import asdict, dataclass
from typing import Any, Final

from homeassistant.components.binary_sensor import BinarySensorDeviceClass
from homeassistant.components.button import ButtonDeviceClass, ButtonService
from homeassistant.components.cover import (
    CoverDeviceClass,
    CoverEntityFeature,
    CoverState,
)
from homeassistant.components.event import (
    ButtonEventType,
    DoorbellEventType,
    EventDeviceClass,
    EventEntityCapabilityAttribute,
    EventEntityStateAttribute,
)
from homeassistant.components.fan import FanEntityFeature
from homeassistant.components.group import DOMAIN as GROUP_DOMAIN
from homeassistant.components.input_boolean import DOMAIN as INPUT_BOOLEAN_DOMAIN
from homeassistant.components.input_button import DOMAIN as INPUT_BUTTON_DOMAIN
from homeassistant.components.light import (
    LightEntityCapabilityAttribute,
    LightServiceArgument,
    brightness_supported,
    color_supported,
)
from homeassistant.components.media_player import (
    DOMAIN as MEDIA_PLAYER_DOMAIN,
    MediaPlayerEntityFeature,
    MediaPlayerService,
    MediaPlayerServiceArgument,
    MediaType,
    async_process_play_media_url,
)
from homeassistant.components.notify import DOMAIN as NOTIFY_DOMAIN
from homeassistant.components.script import DOMAIN as SCRIPT_DOMAIN
from homeassistant.const import (
    ATTR_DEVICE_CLASS,
    ATTR_ENTITY_ID,
    ATTR_ICON,
    ATTR_SUPPORTED_FEATURES,
    EVENT_STATE_CHANGED,
    SERVICE_CLOSE_COVER,
    SERVICE_OPEN_COVER,
    SERVICE_STOP_COVER,
    SERVICE_TOGGLE,
    SERVICE_TURN_OFF,
    SERVICE_TURN_ON,
    STATE_OFF,
    STATE_ON,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
    Platform,
)
from homeassistant.core import (
    Event,
    EventStateChangedData,
    HomeAssistant,
    State,
    callback,
    split_entity_id,
)
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.selector import (
    EntitySelector,
    EntitySelectorConfig,
    EntityWithDeviceFilterSelectorConfig,
)

from .const import DOMAIN
from .core.program import CHANGED, Act, Change, Program
from .echo import ALEXA_DOMAIN, async_is_echo, async_voice, spoken

_DOORS = (
    BinarySensorDeviceClass.DOOR,
    BinarySensorDeviceClass.GARAGE_DOOR,
    BinarySensorDeviceClass.OPENING,
    BinarySensorDeviceClass.WINDOW,
)
_MOTIONS = (
    BinarySensorDeviceClass.MOTION,
    BinarySensorDeviceClass.OCCUPANCY,
    BinarySensorDeviceClass.PRESENCE,
)
_BUTTONS = (EventDeviceClass.BUTTON, EventDeviceClass.DOORBELL)

# Harmless things only: no locks, heating or alarms.
FILTER: Final[list[EntityWithDeviceFilterSelectorConfig]] = [
    {
        "domain": [
            Platform.LIGHT,
            Platform.SWITCH,
            Platform.FAN,
            Platform.COVER,
            Platform.SCENE,
            Platform.BUTTON,
            SCRIPT_DOMAIN,
            INPUT_BOOLEAN_DOMAIN,
            INPUT_BUTTON_DOMAIN,
        ]
    },
    {"domain": Platform.BINARY_SENSOR, "device_class": [*_DOORS, *_MOTIONS]},
    {"domain": Platform.EVENT, "device_class": [*_BUTTONS]},
    # Whoever can browse the media of Home Assistant can play its files. The others know
    # only songs of a service, channels or apps. A group does not tell what it can do.
    # Asking for both features here would show players that have only one of them.
    {
        "domain": Platform.MEDIA_PLAYER,
        "supported_features": ["media_player.MediaPlayerEntityFeature.BROWSE_MEDIA"],
    },
    {
        "domain": Platform.MEDIA_PLAYER,
        "integration": GROUP_DOMAIN,
        "supported_features": ["media_player.MediaPlayerEntityFeature.PLAY_MEDIA"],
    },
    # An Echo cannot do it either, but it can say a sound.
    {"domain": Platform.MEDIA_PLAYER, "integration": ALEXA_DOMAIN},
]

DOMAINS = frozenset(
    str(domain)
    for choice in FILTER
    for domain in (
        choice["domain"] if isinstance(choice["domain"], list) else [choice["domain"]]
    )
)

# Whoever can open these gets into the house, and these stop a part of it.
_OFF_LIMITS: dict[str, tuple[str, ...]] = {
    Platform.COVER: (
        CoverDeviceClass.DOOR,
        CoverDeviceClass.GARAGE,
        CoverDeviceClass.GATE,
    ),
    Platform.BUTTON: (ButtonDeviceClass.RESTART, ButtonDeviceClass.UPDATE),
}

# The kind of the things that can play the sounds of a program.
SPEAKER = "speaker"

# What decides about the area of a device.
_PLACE = {"area_id", "parent_device_id"}

# One press may be reported as several events. The first of these that a button knows
# is the one that counts, like for the triggers of Home Assistant.
_PRESSES = (
    DoorbellEventType.RING,
    ButtonEventType.SINGLE_PRESS,
    ButtonEventType.PRESS_END,
    ButtonEventType.PRESS_START,
)

_SERVICES = {
    "on": SERVICE_TURN_ON,
    "off": SERVICE_TURN_OFF,
    "toggle": SERVICE_TOGGLE,
    "color": SERVICE_TURN_ON,
    "start": SERVICE_TURN_ON,
    "open": SERVICE_OPEN_COVER,
    "close": SERVICE_CLOSE_COVER,
    "stop": SERVICE_STOP_COVER,
    "press": ButtonService.PRESS,
}
TINTS = {
    "red": (255, 0, 0),
    "orange": (255, 110, 0),
    "yellow": (255, 200, 0),
    "green": (0, 255, 0),
    "blue": (0, 0, 255),
    "purple": (150, 0, 255),
    "pink": (255, 70, 160),
    "white": (255, 255, 255),
}


# The domain, the name and the data of an action of Home Assistant.
type ActionCall = tuple[str, str, dict[str, Any]]


@dataclass(frozen=True, slots=True)
class Thing:
    """Something at home that the page offers."""

    id: str
    name: str
    # Decides about the picture and the words on the page.
    kind: str
    icon: str | None
    deeds: tuple[str, ...] = ()
    changes: tuple[str, ...] = ()
    # Whether a program can set how loud or how bright it is.
    volume: bool = False
    brightness: bool = False

    def as_dict(self) -> dict[str, Any]:
        """Return the thing for the page."""
        return asdict(self)


@callback
def async_things(hass: HomeAssistant, entity_ids: Iterable[str]) -> dict[str, Thing]:
    """Return what there is of the chosen entities."""
    things = (async_thing(hass, entity_id) for entity_id in entity_ids)
    return {thing.id: thing for thing in things if thing}


@callback
def async_thing(hass: HomeAssistant, entity_id: str) -> Thing | None:
    """Return what programs can do with an entity, if there is anything."""
    return thing_from(
        hass.states.get(entity_id),
        speaks=async_voice(hass, entity_id) is not None,
    )


@callback
def async_everything(
    hass: HomeAssistant, areas: Collection[str] | None = None
) -> dict[str, Thing]:
    """Return all there is that programs can use, everywhere or in these areas."""
    return async_things(
        hass,
        [
            entity_id
            for entity_id in hass.states.async_entity_ids(DOMAINS)
            if async_is_public(hass, entity_id, areas)
        ],
    )


@callback
def async_is_public(
    hass: HomeAssistant, entity_id: str, areas: Collection[str] | None
) -> bool:
    """Return whether an entity belongs to everything, everywhere or in these areas.

    Home Assistant also leaves out what is hidden and what only configures a device
    when an action is meant for a whole room.
    """
    entity = er.async_get(hass).async_get(entity_id)
    if entity is None:
        # It cannot be put into an area.
        return areas is None
    if entity.hidden_by or entity.entity_category or entity.platform == DOMAIN:
        return False
    return areas is None or er.async_get_effective_area_id(hass, entity) in areas


def _is_off_limits(state: State) -> bool:
    return state.attributes.get(ATTR_DEVICE_CLASS) in _OFF_LIMITS.get(state.domain, ())


def thing_from(state: State | None, *, speaks: bool = False) -> Thing | None:
    """Return what programs can do with an entity in this state.

    Its state does not tell that an Echo can play the sounds by saying them.
    """
    if state is None or _is_off_limits(state):
        return None
    device_class = state.attributes.get(ATTR_DEVICE_CLASS)
    deeds: tuple[str, ...] = ()
    changes: tuple[str, ...] = (STATE_ON, STATE_OFF, CHANGED)
    brightness = False
    match state.domain:
        case Platform.LIGHT:
            kind = "light"
            deeds = ("on", "off", "toggle")
            modes = state.attributes.get(
                LightEntityCapabilityAttribute.SUPPORTED_COLOR_MODES
            )
            brightness = brightness_supported(modes)
            if color_supported(modes):
                deeds += ("color",)
        case Platform.SWITCH | "input_boolean":
            kind = "switch"
            deeds = ("on", "off", "toggle")
        case Platform.FAN:
            kind = "fan"
            deeds = _deeds(
                state,
                {
                    "on": FanEntityFeature.TURN_ON,
                    "off": FanEntityFeature.TURN_OFF,
                    "toggle": FanEntityFeature.TURN_ON | FanEntityFeature.TURN_OFF,
                },
            )
        case Platform.COVER:
            kind = "cover"
            deeds = _deeds(
                state,
                {
                    "open": CoverEntityFeature.OPEN,
                    "close": CoverEntityFeature.CLOSE,
                    "stop": CoverEntityFeature.STOP,
                    "toggle": CoverEntityFeature.OPEN | CoverEntityFeature.CLOSE,
                },
            )
        case Platform.SCENE | "script":
            kind, deeds, changes = state.domain, ("start",), ()
        case Platform.BINARY_SENSOR if device_class in _DOORS:
            kind = "door"
        case Platform.BINARY_SENSOR if device_class in _MOTIONS:
            kind = "motion"
        case Platform.BUTTON | "input_button":
            kind, deeds, changes = "button", ("press",), ("pressed",)
        case Platform.EVENT if device_class in _BUTTONS and _press(state):
            kind, changes = "button", ("pressed",)
        case Platform.MEDIA_PLAYER if speaks or _plays_files(state):
            kind, changes = SPEAKER, ()
        case _:
            return None
    return Thing(
        id=state.entity_id,
        name=state.name,
        kind=kind,
        icon=state.attributes.get(ATTR_ICON),
        deeds=deeds,
        changes=changes,
        volume=kind == SPEAKER and _can(state, MediaPlayerEntityFeature.VOLUME_SET),
        brightness=brightness,
    )


def _press(state: State) -> str | None:
    """Return the event type that stands for a press of this button."""
    known = state.attributes.get(EventEntityCapabilityAttribute.EVENT_TYPES) or ()
    return next((press for press in _PRESSES if press in known), None)


def _plays_files(state: State) -> bool:
    """Return whether a media player can play the sounds, see FILTER."""
    is_group = ATTR_ENTITY_ID in state.attributes
    return _can(state, MediaPlayerEntityFeature.PLAY_MEDIA) and (
        is_group or _can(state, MediaPlayerEntityFeature.BROWSE_MEDIA)
    )


def _can(state: State, features: int) -> bool:
    """Return whether an entity can do all of this."""
    supported = state.attributes.get(ATTR_SUPPORTED_FEATURES) or 0
    return supported & features == features


def _deeds(state: State, needed: dict[str, int]) -> tuple[str, ...]:
    """Return what can be done, by the features it needs."""
    return tuple(deed for deed, features in needed.items() if _can(state, features))


def _condition(state: State) -> str:
    """Return the state. A cover that moves or stands half open is not closed."""
    if state.domain != Platform.COVER or state.state not in CoverState:
        return state.state
    return STATE_OFF if state.state == CoverState.CLOSED else STATE_ON


@callback
def async_change(old: State | None, new: State | None) -> Change | None:
    """Return what happened, if programs can wait for it.

    Nothing happened when a thing gets lost or only shows up again. The one exception is
    a button that was never pressed: Its state is unknown until then.
    """
    if (
        old is None
        or new is None
        or old.state == STATE_UNAVAILABLE
        or new.state in (STATE_UNAVAILABLE, STATE_UNKNOWN)
        or old.state == new.state
        or (thing := thing_from(new)) is None
    ):
        return None
    if thing.changes == ("pressed",):
        if new.domain == Platform.EVENT:
            reported = new.attributes.get(EventEntityStateAttribute.EVENT_TYPE)
            if reported != _press(new):
                return None
        return Change(thing.id, "pressed")
    condition = _condition(new)
    if (
        condition in thing.changes
        and old.state != STATE_UNKNOWN
        and condition != _condition(old)
    ):
        return Change(thing.id, condition)
    return None


class Home:
    """The things at home that the programs of one Connect may use."""

    def __init__(
        self,
        hass: HomeAssistant,
        *,
        publish: Callable[[dict[str, Any]], None],
        changed: Callable[[Change], None],
    ) -> None:
        """Share nothing until an adult has chosen something."""
        self._hass = hass
        self._publish = publish
        self._changed = changed
        self._chosen: dict[str, None] = {}
        # Whole areas, or None for everything there is.
        self._areas: frozenset[str] | None = frozenset()
        self._stop_watching: Callable[[], None] | None = None
        self._update_due: asyncio.Handle | None = None
        self.things: dict[str, Thing] = {}

    def as_event(self) -> dict[str, Any]:
        """Return all things for the page. There may be many, so it gets them once."""
        return {
            "type": "things",
            "things": [thing.as_dict() for thing in self.things.values()],
        }

    @callback
    def async_choose(
        self,
        entity_ids: Iterable[str],
        *,
        areas: Iterable[str] = (),
        everything: bool = False,
    ) -> None:
        """Take over what an adult has chosen. Nothing else can be reached."""
        self.async_stop()
        self._chosen = dict.fromkeys(entity_ids)
        self._areas = None if everything else frozenset(areas)
        if everything or self._areas:
            self._stop_watching = self._watch_everything()
        else:
            self._stop_watching = async_track_state_change_event(
                self._hass, self._chosen, self._state_changed
            )
        self._update_all()

    @callback
    def async_stop(self) -> None:
        """Stop following what happens at home."""
        if self._stop_watching:
            self._stop_watching()
            self._stop_watching = None
        if self._update_due:
            self._update_due.cancel()
            self._update_due = None

    def has_all_for(self, program: Program) -> bool:
        """Return whether everything the program needs is shared and can do it."""
        return (
            all(
                act.thing in self.things and act.deed in self.things[act.thing].deeds
                for act in program.acts
            )
            and all(
                change.thing in self.things
                and change.change in self.things[change.thing].changes
                for change in program.changes
            )
            and all(
                speaker in self.things and self.things[speaker].kind == SPEAKER
                for speaker in program.speakers
            )
        )

    def _watch_everything(self) -> Callable[[], None]:
        """Follow all entities programs can use, also those that are still to come."""

        @callback
        def _is_usable(data: EventStateChangedData) -> bool:
            return split_entity_id(data["entity_id"])[0] in DOMAINS

        @callback
        def _registry_changed(event: Event[er.EventEntityRegistryUpdatedData]) -> None:
            # It may be hidden now, or in another area.
            self._update(event.data["entity_id"])
            if split_entity_id(event.data["entity_id"])[0] == NOTIFY_DOMAIN:
                # An Echo can play sounds as soon as it can speak.
                self._update_all_soon()

        @callback
        def _device_moved(event: Event[dr.EventDeviceRegistryUpdatedData]) -> None:
            # All its entities move along, and the devices that are a part of it.
            if event.data["action"] == "update" and not _PLACE.isdisjoint(
                event.data["changes"]
            ):
                self._update_all_soon()

        unsubscribe = (
            self._hass.bus.async_listen(
                EVENT_STATE_CHANGED, self._state_changed, event_filter=_is_usable
            ),
            self._hass.bus.async_listen(
                er.EVENT_ENTITY_REGISTRY_UPDATED, _registry_changed
            ),
            self._hass.bus.async_listen(
                dr.EVENT_DEVICE_REGISTRY_UPDATED, _device_moved
            ),
        )

        @callback
        def _stop() -> None:
            for stop in unsubscribe:
                stop()

        return _stop

    def _is_shared(self, entity_id: str) -> bool:
        return entity_id in self._chosen or async_is_public(
            self._hass, entity_id, self._areas
        )

    @callback
    def _state_changed(self, event: Event[EventStateChangedData]) -> None:
        entity_id = event.data["entity_id"]
        change = async_change(event.data["old_state"], event.data["new_state"])
        if change and self._is_shared(entity_id):
            self._changed(change)
        self._update(entity_id)

    @callback
    def _update_all_soon(self) -> None:
        """Look at everything once for all devices that move at the same time.

        Whoever deletes an area moves all of its devices, and Home Assistant would
        stand still if each of them took its own look.
        """
        if self._update_due is None:
            self._update_due = self._hass.loop.call_soon(self._update_all)

    @callback
    def _update_all(self) -> None:
        """Find out again what is shared, and tell the page if that is different."""
        self._update_due = None
        things = async_things(self._hass, self._chosen)
        things |= async_everything(self._hass, self._areas)
        if things != self.things:
            self.things = things
            self._publish(self.as_event())

    @callback
    def _update(self, entity_id: str) -> None:
        """Tell the page if a thing appeared, disappeared, or can do something else."""
        thing = async_thing(self._hass, entity_id)
        if thing and not self._is_shared(entity_id):
            thing = None
        if thing == self.things.get(entity_id):
            return
        if thing:
            self.things[entity_id] = thing
        else:
            del self.things[entity_id]
        self._publish(
            {
                "type": "thing",
                "id": entity_id,
                "thing": thing.as_dict() if thing else None,
            }
        )


def service_call(act: Act) -> ActionCall:
    """Return the domain, the name and the data of the action to call."""
    assert act.thing is not None
    domain = split_entity_id(act.thing)[0]
    data: dict[str, Any] = {ATTR_ENTITY_ID: act.thing}
    if act.tint:
        data[LightServiceArgument.RGB_COLOR] = TINTS[act.tint]
    # Lamps that cannot be dimmed ignore it, but everything else would refuse it.
    if act.brightness and domain == Platform.LIGHT:
        data[LightServiceArgument.BRIGHTNESS_PCT] = act.brightness
    return domain, _SERVICES[act.deed], data


def sound_call(hass: HomeAssistant, speaker: str, path: str) -> ActionCall:
    """Return the action that plays a file of Home Assistant on a speaker."""
    return (
        MEDIA_PLAYER_DOMAIN,
        MediaPlayerService.PLAY_MEDIA,
        {
            ATTR_ENTITY_ID: speaker,
            MediaPlayerServiceArgument.MEDIA_CONTENT_ID: async_process_play_media_url(
                hass, path
            ),
            MediaPlayerServiceArgument.MEDIA_CONTENT_TYPE: MediaType.MUSIC,
            # Players that know this turn their music down instead of stopping it.
            MediaPlayerServiceArgument.ANNOUNCE: True,
        },
    )


def echo_call(voice: str, sound: str) -> ActionCall:
    """Return the action that lets an Echo say a sound."""
    # The constants for these have a new name after Home Assistant 2026.12.
    return (
        NOTIFY_DOMAIN,
        "send_message",
        {ATTR_ENTITY_ID: voice, "message": spoken(sound)},
    )


def volume_call(speaker: str, volume: int) -> ActionCall:
    """Return the action that sets how loud a speaker is."""
    return (
        MEDIA_PLAYER_DOMAIN,
        MediaPlayerService.VOLUME_SET,
        {
            ATTR_ENTITY_ID: speaker,
            MediaPlayerServiceArgument.VOLUME_LEVEL: volume / 100,
        },
    )


def stop_call(speaker: str) -> ActionCall:
    """Return the action that stops a speaker."""
    return (
        MEDIA_PLAYER_DOMAIN,
        MediaPlayerService.MEDIA_STOP,
        {ATTR_ENTITY_ID: speaker},
    )


@callback
def async_selector(hass: HomeAssistant) -> EntitySelector:
    """Return the field of the options that chooses the things."""
    entities = er.async_get(hass).entities.values()
    exclude = [
        # A program must not switch off the connection it runs on.
        *(entity.entity_id for entity in entities if entity.platform == DOMAIN),
        *(
            entity.entity_id
            for entity in entities
            if async_is_echo(hass, entity.entity_id)
            and async_voice(hass, entity.entity_id) is None
        ),
        *(
            state.entity_id
            for state in hass.states.async_all(_OFF_LIMITS)
            if _is_off_limits(state)
        ),
    ]
    return EntitySelector(
        EntitySelectorConfig(filter=FILTER, exclude_entities=exclude, multiple=True)
    )

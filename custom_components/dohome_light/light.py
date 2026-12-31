"""Light platform for the DoHome Light integration."""
from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

import voluptuous as vol
from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_COLOR_TEMP_KELVIN,
    ATTR_RGB_COLOR,
    ColorMode,
    LightEntity,
)
from homeassistant.components.light import (
    PLATFORM_SCHEMA as LIGHT_PLATFORM_SCHEMA,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_call_later, async_track_time_interval
from homeassistant.helpers.typing import ConfigType, DiscoveryInfoType

from .const import (
    CONF_HOST,
    CONF_NAME,
    CONF_PORT,
    CONF_SCAN_INTERVAL,
    CONF_SID,
    DEFAULT_MAX_KELVIN,
    DEFAULT_MIN_KELVIN,
    DEFAULT_NAME,
    DEFAULT_PORT,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MANUFACTURER,
    MAX_COLOR_VAL,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
    READBACK_DELAY,
)
from .dohome_client import DoHomeClient

_LOGGER = logging.getLogger(__name__)

PLATFORM_SCHEMA = LIGHT_PLATFORM_SCHEMA.extend(
    {
        vol.Required(CONF_HOST): cv.string,
        vol.Optional(CONF_PORT, default=DEFAULT_PORT): cv.port,
        vol.Optional(CONF_SID): cv.string,
        # Home Assistant passes this value to EntityPlatform as a timedelta,
        # so it must be validated with cv.time_period, not as a plain number.
        vol.Optional(CONF_SCAN_INTERVAL): cv.time_period,
        vol.Optional(CONF_NAME, default=DEFAULT_NAME): cv.string,
    }
)


async def async_setup_platform(
    hass: HomeAssistant,
    config: ConfigType,
    async_add_entities: AddEntitiesCallback,
    discovery_info: DiscoveryInfoType | None = None,
) -> None:
    """Set up the DoHome light platform from YAML."""
    async_add_entities(
        [await _async_create_entity(hass, dict(config), via_config_entry=False)],
        update_before_add=True,
    )


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the DoHome light platform from a config entry."""
    conf = {**entry.data, **entry.options}
    async_add_entities(
        [await _async_create_entity(hass, conf, via_config_entry=True)],
        update_before_add=True,
    )


def _scan_interval(value: Any) -> timedelta:
    """Normalise a scan interval from YAML (timedelta) or options (seconds)."""
    if value is None:
        return timedelta(seconds=DEFAULT_SCAN_INTERVAL)
    seconds = value.total_seconds() if isinstance(value, timedelta) else float(value)
    return timedelta(
        seconds=max(MIN_SCAN_INTERVAL, min(MAX_SCAN_INTERVAL, int(seconds)))
    )


async def _async_create_entity(
    hass: HomeAssistant, conf: dict[str, Any], *, via_config_entry: bool
) -> DoHomeLightEntity:
    """Create a light entity, resolving the SID with a ping when needed."""
    client = DoHomeClient(conf[CONF_HOST], conf[CONF_PORT], conf.get(CONF_SID))
    # The ping is optional: it fills in the model for the device registry, but a
    # bulb that is offline at startup still gets its entity and recovers later.
    try:
        await hass.async_add_executor_job(client.ping_and_get_sid)
    except OSError as err:
        _LOGGER.debug(
            "Could not ping the DoHome bulb at %s: %s", conf[CONF_HOST], err
        )
    return DoHomeLightEntity(client, conf, via_config_entry=via_config_entry)


class DoHomeLightEntity(LightEntity):
    """Representation of a DoHome smart bulb."""

    _attr_min_color_temp_kelvin = DEFAULT_MIN_KELVIN
    _attr_max_color_temp_kelvin = DEFAULT_MAX_KELVIN
    _attr_supported_color_modes = {ColorMode.COLOR_TEMP, ColorMode.RGB}
    _attr_should_poll = False

    def __init__(
        self, client: DoHomeClient, conf: dict[str, Any], *, via_config_entry: bool
    ) -> None:
        """Initialize the light entity."""
        self._client = client
        self._display_name = conf.get(CONF_NAME) or DEFAULT_NAME
        self._scan_interval = _scan_interval(conf.get(CONF_SCAN_INTERVAL))

        # Both setups share the same registry identity (the bulb SID), so moving
        # a bulb from YAML to the UI reuses its entity: same entity_id, area and
        # name. Only a config entry declares a device though - a device from a
        # YAML entity would be taken over by the entry for the same bulb and take
        # the friendly name down with it when that entry is removed.
        self._via_config_entry = via_config_entry
        self._attr_unique_id = f"dohome_{client.sid or client.host}"
        if via_config_entry:
            self._attr_has_entity_name = True
            self._attr_name = None
        else:
            self._attr_has_entity_name = False
            self._attr_name = self._display_name

        self._attr_available = True
        self._failed_updates = 0
        self._attr_is_on = False
        self._attr_brightness = 255
        self._attr_color_mode = ColorMode.COLOR_TEMP
        self._attr_color_temp_kelvin = 4600
        self._attr_rgb_color = (255, 255, 255)

        self._last_w = 2500
        self._last_m = 2500
        self._last_r = 0
        self._last_g = 0
        self._last_b = 0

        self._cancel_readback: Callable[[], None] | None = None

    @property
    def device_info(self) -> DeviceInfo | None:
        """Return the device information of the bulb."""
        if not self._via_config_entry:
            return None
        return DeviceInfo(
            identifiers={(DOMAIN, self._client.sid or self._client.host)},
            name=self._display_name,
            manufacturer=MANUFACTURER,
            model=self._client.model,
            sw_version=self._client.firmware,
        )

    async def async_added_to_hass(self) -> None:
        """Start polling the bulb at the configured interval."""
        self.async_on_remove(
            async_track_time_interval(
                self.hass, self._async_poll, self._scan_interval
            )
        )
        self.async_on_remove(self._cancel_readback_now)

    def _cancel_readback_now(self) -> None:
        """Cancel a pending read-back, if any."""
        if self._cancel_readback is not None:
            self._cancel_readback()
            self._cancel_readback = None

    def _schedule_readback(self) -> None:
        """Read the bulb back shortly after a command."""
        self._cancel_readback_now()
        self._cancel_readback = async_call_later(
            self.hass, READBACK_DELAY, self._async_poll
        )

    async def _async_poll(self, _now: datetime | None = None) -> None:
        """Poll the bulb and publish the new state."""
        await self.async_update()
        self.async_write_ha_state()

    def _update_from_state(self, state: dict[str, Any] | None) -> None:
        """Update the entity attributes from a bulb status dictionary."""
        if not state:
            return

        r = state.get("r", 0)
        g = state.get("g", 0)
        b = state.get("b", 0)
        w = state.get("w", 0)
        m = state.get("m", 0)

        is_on = r > 0 or g > 0 or b > 0 or w > 0 or m > 0
        self._attr_is_on = is_on

        if not is_on:
            return

        self._last_r, self._last_g, self._last_b = r, g, b
        self._last_w, self._last_m = w, m

        if r > 0 or g > 0 or b > 0:
            self._attr_color_mode = ColorMode.RGB
            max_val = max(r, g, b)
            self._attr_brightness = max(
                1, min(255, int(round((max_val / MAX_COLOR_VAL) * 255)))
            )
            self._attr_rgb_color = (
                int(round((r / max_val) * 255)),
                int(round((g / max_val) * 255)),
                int(round((b / max_val) * 255)),
            )
        elif w > 0 or m > 0:
            self._attr_color_mode = ColorMode.COLOR_TEMP
            total_w = w + m
            self._attr_brightness = max(
                1, min(255, int(round((total_w / MAX_COLOR_VAL) * 255)))
            )
            factor = w / float(total_w) if total_w > 0 else 0.5
            self._attr_color_temp_kelvin = int(
                round(
                    DEFAULT_MIN_KELVIN
                    + factor * (DEFAULT_MAX_KELVIN - DEFAULT_MIN_KELVIN)
                )
            )

    def update(self) -> None:
        """Fetch the current status from the bulb synchronously."""
        try:
            state = self._client.get_state()
        except Exception as err:
            _LOGGER.debug(
                "Error fetching DoHome state for %s: %s", self._display_name, err
            )
            state = None

        if state:
            self._failed_updates = 0
            self._attr_available = True
            self._update_from_state(state)
            return

        self._failed_updates += 1
        if self._failed_updates >= 2:
            self._attr_available = False

    async def async_update(self) -> None:
        """Fetch the current status asynchronously."""
        await self.hass.async_add_executor_job(self.update)

    def _build_command(self, **kwargs: Any) -> tuple[int, int, int, int, int]:
        """Translate Home Assistant light attributes into protocol values."""
        brightness = kwargs.get(ATTR_BRIGHTNESS, self._attr_brightness or 255)
        self._attr_brightness = brightness
        level = brightness / 255.0

        if ATTR_RGB_COLOR in kwargs:
            rgb = kwargs[ATTR_RGB_COLOR]
            self._attr_rgb_color = rgb
            self._attr_color_mode = ColorMode.RGB
            return (
                int((rgb[0] / 255.0) * level * MAX_COLOR_VAL),
                int((rgb[1] / 255.0) * level * MAX_COLOR_VAL),
                int((rgb[2] / 255.0) * level * MAX_COLOR_VAL),
                0,
                0,
            )

        if ATTR_COLOR_TEMP_KELVIN in kwargs:
            self._attr_color_temp_kelvin = kwargs[ATTR_COLOR_TEMP_KELVIN]
            self._attr_color_mode = ColorMode.COLOR_TEMP

        if self._attr_color_mode == ColorMode.RGB:
            rgb = kwargs.get(ATTR_RGB_COLOR) or self._attr_rgb_color or (255, 255, 255)
            return (
                int((rgb[0] / 255.0) * level * MAX_COLOR_VAL),
                int((rgb[1] / 255.0) * level * MAX_COLOR_VAL),
                int((rgb[2] / 255.0) * level * MAX_COLOR_VAL),
                0,
                0,
            )

        kelvin = self._attr_color_temp_kelvin or 4600
        factor = (kelvin - DEFAULT_MIN_KELVIN) / float(
            DEFAULT_MAX_KELVIN - DEFAULT_MIN_KELVIN
        )
        factor = max(0.0, min(1.0, factor))
        return (
            0,
            0,
            0,
            int(factor * level * MAX_COLOR_VAL),
            int((1.0 - factor) * level * MAX_COLOR_VAL),
        )

    def turn_on(self, **kwargs: Any) -> None:
        """Turn the light on synchronously."""
        self._client.set_color(*self._build_command(**kwargs))
        self._attr_is_on = True

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the light on asynchronously."""
        await self.hass.async_add_executor_job(lambda: self.turn_on(**kwargs))
        # Publish at once: the state must not wait for the next poll, or a
        # second button press reads a stale value for up to scan_interval.
        self.async_write_ha_state()
        self._schedule_readback()

    def turn_off(self, **kwargs: Any) -> None:
        """Turn the light off synchronously."""
        self._client.set_color(0, 0, 0, 0, 0)
        self._attr_is_on = False

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the light off asynchronously."""
        await self.hass.async_add_executor_job(lambda: self.turn_off(**kwargs))
        self.async_write_ha_state()
        self._schedule_readback()

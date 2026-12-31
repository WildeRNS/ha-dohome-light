"""Config flow for the DoHome Light integration."""
from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er

from .const import (
    CONF_HOST,
    CONF_NAME,
    CONF_PORT,
    CONF_SCAN_INTERVAL,
    CONF_SID,
    DEFAULT_NAME,
    DEFAULT_PORT,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
)
from .dohome_client import DoHomeClient

_LOGGER = logging.getLogger(__name__)


class CannotConnect(Exception):
    """Error to indicate the bulb cannot be reached."""


class InvalidSid(Exception):
    """Error to indicate the bulb did not accept the given SID."""


def _probe(host: str, port: int, sid: str | None) -> str:
    """Contact the bulb and return its SID, retrying once on a lost packet."""
    try:
        return _probe_once(host, port, sid)
    except (CannotConnect, InvalidSid) as err:
        # UDP drops packets. A sleeping bulb answers the second try, and a wrong
        # SID fails twice - one extra round trip is cheaper than a user who
        # assumes the integration is broken.
        _LOGGER.debug("Retrying the DoHome probe of %s after: %s", host, err)
        return _probe_once(host, port, sid)


def _probe_once(host: str, port: int, sid: str | None) -> str:
    """Contact the bulb and return its SID."""
    sid = sid.strip().lower() if sid else None
    client = DoHomeClient(host, port, sid)

    # A ping fills in the device details. It is not fatal when it fails: a
    # configured SID is enough to talk to the bulb.
    try:
        client.ping_and_get_sid()
    except OSError as err:
        if not client.sid:
            raise CannotConnect(str(err)) from err

    if sid and client.detected_sid and sid != client.detected_sid:
        raise InvalidSid(sid)

    if not client.sid:
        raise CannotConnect("no SID in the ping reply")

    if client.get_state() is None:
        if sid:
            raise InvalidSid(sid)
        raise CannotConnect("no state reply from the bulb")

    return client.sid


def _user_schema(defaults: dict[str, Any] | None = None) -> vol.Schema:
    """Return the schema of the user step."""
    defaults = defaults or {}
    return vol.Schema(
        {
            vol.Required(
                CONF_HOST, default=defaults.get(CONF_HOST, vol.UNDEFINED)
            ): cv.string,
            vol.Optional(
                CONF_PORT, default=defaults.get(CONF_PORT, DEFAULT_PORT)
            ): cv.port,
            vol.Optional(
                CONF_NAME, default=defaults.get(CONF_NAME, DEFAULT_NAME)
            ): cv.string,
            vol.Optional(CONF_SID, default=defaults.get(CONF_SID, "")): cv.string,
        }
    )


class DoHomeConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for a DoHome bulb."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            port = user_input[CONF_PORT]
            sid = (user_input.get(CONF_SID) or "").strip().lower() or None
            name = (user_input.get(CONF_NAME) or DEFAULT_NAME).strip()

            try:
                detected_sid = await self.hass.async_add_executor_job(
                    _probe, host, port, sid
                )
            except CannotConnect:
                errors["base"] = "cannot_connect"
            except InvalidSid:
                errors["base"] = "invalid_sid"
            except Exception:
                _LOGGER.exception("Unexpected error while probing the DoHome bulb")
                errors["base"] = "unknown"
            else:
                # A bulb that lives in YAML already owns this registry identity.
                # Creating an entry for it would only produce an entity that
                # Home Assistant silently drops as a duplicate unique ID.
                entity_id = er.async_get(self.hass).async_get_entity_id(
                    "light", DOMAIN, f"dohome_{detected_sid}"
                )
                state = self.hass.states.get(entity_id) if entity_id else None
                # A restored placeholder is all that is left of a bulb whose YAML
                # entry was just removed - that is the migration path, so let it
                # through and let Home Assistant adopt the registry entry. Only a
                # live entity means the bulb is still configured in YAML.
                live = state is not None and not state.attributes.get("restored")
                if entity_id and live:
                    return self.async_abort(
                        reason="already_configured_in_yaml",
                        description_placeholders={"entity_id": entity_id},
                    )

                await self.async_set_unique_id(detected_sid)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=name,
                    data={
                        CONF_HOST: host,
                        CONF_PORT: port,
                        CONF_NAME: name,
                        CONF_SID: detected_sid,
                    },
                )

        return self.async_show_form(
            step_id="user",
            data_schema=_user_schema(user_input),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> DoHomeOptionsFlow:
        """Return the options flow of the integration."""
        return DoHomeOptionsFlow()


class DoHomeOptionsFlow(OptionsFlow):
    """Handle the options of a DoHome bulb."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage the connection settings and the poll interval."""
        entry = self.config_entry
        conf = {**entry.data, **entry.options}
        errors: dict[str, str] = {}

        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            port = user_input[CONF_PORT]
            try:
                await self.hass.async_add_executor_job(
                    _probe, host, port, conf.get(CONF_SID)
                )
            except (CannotConnect, InvalidSid):
                errors["base"] = "cannot_connect"
            except Exception:
                _LOGGER.exception("Unexpected error while probing the DoHome bulb")
                errors["base"] = "unknown"
            else:
                return self.async_create_entry(
                    title="",
                    data={
                        CONF_HOST: host,
                        CONF_PORT: port,
                        CONF_NAME: (user_input.get(CONF_NAME) or DEFAULT_NAME).strip(),
                        CONF_SCAN_INTERVAL: user_input[CONF_SCAN_INTERVAL],
                    },
                )

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_HOST, default=conf.get(CONF_HOST)): cv.string,
                    vol.Optional(
                        CONF_PORT, default=conf.get(CONF_PORT, DEFAULT_PORT)
                    ): cv.port,
                    vol.Optional(
                        CONF_NAME, default=conf.get(CONF_NAME, DEFAULT_NAME)
                    ): cv.string,
                    vol.Optional(
                        CONF_SCAN_INTERVAL,
                        default=conf.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
                    ): vol.All(
                        vol.Coerce(int),
                        vol.Range(min=MIN_SCAN_INTERVAL, max=MAX_SCAN_INTERVAL),
                    ),
                }
            ),
            errors=errors,
        )

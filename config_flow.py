from __future__ import annotations
"""Config flow for Girea System 3000 (Gira Reverse Engineered) integration."""

import logging
from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.components import bluetooth
from homeassistant.components.bluetooth import BluetoothServiceInfoBleak
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers.device_registry import format_mac
from bleak import BLEDevice, BleakClient, BleakError
from bleak_retry_connector import BleakNotFoundError, establish_connection

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

class GireaSystem3000ConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Girea System 3000."""

    VERSION = 1
    MINOR_VERSION = 1

    def __init__(self) -> None:
        """Initialize the config flow."""
        self._discovered_device_info: BluetoothServiceInfoBleak | None = None
        self._discovered_address: str | None = None
        self._discovered_name: str | None = None

    async def _async_validate_device_connection(
        self, address: str, name: str, device: BLEDevice | None = None
    ) -> bool:
        """Validate that the device can be connected through HA's BLE connector."""
        client: BleakClient | None = None
        device = device or bluetooth.async_ble_device_from_address(self.hass, address)
        if not device:
            _LOGGER.warning(
                "Unable to validate Gira device at %s: no Bluetooth device found in Home Assistant",
                address,
            )
            return False

        try:
            _LOGGER.debug(
                "Validating Gira device %s (%s) with bleak-retry-connector",
                name,
                address,
            )
            client = await establish_connection(
                BleakClient,
                device,
                name,
                pair=False,
                timeout=60,
                max_attempts=5,
            )
            if not client.is_connected:
                _LOGGER.warning(
                    "Unable to validate Gira device %s (%s): connection returned disconnected client",
                    name,
                    address,
                )
                return False
            return True
        except (BleakError, BleakNotFoundError, TimeoutError) as err:
            _LOGGER.warning(
                "Unable to validate Gira device %s (%s) with bleak-retry-connector: %s",
                name,
                address,
                err,
            )
            return False
        finally:
            if client and client.is_connected:
                await client.disconnect()

    async def async_step_bluetooth(
        self, discovery_info: BluetoothServiceInfoBleak
    ) -> FlowResult:
        """Handle the bluetooth discovery step."""
        _LOGGER.debug("Bluetooth discovery_info: %s", discovery_info)

        address = discovery_info.address
        # Create a more descriptive name for the discovery card
        name = f"{discovery_info.name} ({address[-5:].replace(':', '')})"

        unique_id = format_mac(address)
        await self.async_set_unique_id(unique_id)
        self._abort_if_unique_id_configured()

        self._discovered_address = address
        self._discovered_name = name
        self._discovered_device_info = discovery_info

        # Redirect to the new `name` step to allow the user to change the name
        self.context["title_placeholders"] = {"name": name}
        return await self.async_step_name()

    async def async_step_name(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Allow the user to name the discovered device."""
        errors: dict[str, str] = {}

        if user_input is not None:
            # User submitted the form, validate and create the entry
            address = user_input["address"]
            name = user_input.get("name", self._discovered_name)

            try:
                if not await self._async_validate_device_connection(
                    address,
                    name,
                    self._discovered_device_info.device
                    if self._discovered_device_info
                    and self._discovered_device_info.address.lower() == address.lower()
                    else None,
                ):
                    errors["base"] = "cannot_connect"
            except (BleakError, Exception):
                _LOGGER.exception(
                    "Failed to connect to Gira device at %s during name step.", address
                )
                errors["base"] = "cannot_connect"

            if not errors:
                return self.async_create_entry(
                    title=name,
                    data={"address": address, "name": name},
                )
        
        # Show the form
        return self.async_show_form(
            step_id="name",
            data_schema=vol.Schema({
                vol.Required("address", default=self._discovered_address): str,
                vol.Required("name", default=self._discovered_name): str,
            }),
            errors=errors,
        )

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Handle the initial step when user manually adds the integration."""
        # This step remains for manual setup and does not change.
        errors: dict[str, str] = {}

        if user_input is not None:
            address = user_input["address"]
            name = user_input.get("name")
            unique_id = format_mac(address)
            await self.async_set_unique_id(unique_id)
            self._abort_if_unique_id_configured()

            try:
                if not await self._async_validate_device_connection(
                    address,
                    name or f"Gira Shutter {address[-5:].replace(':', '')}",
                ):
                    errors["base"] = "cannot_connect"
            except (BleakError, Exception):
                _LOGGER.exception("Failed to connect to Gira device at %s during manual setup.", address)
                errors["base"] = "cannot_connect"

            if not errors:
                return self.async_create_entry(
                    title=name or f"Gira Shutter {address[-5:].replace(':', '')}",
                    data={"address": address, "name": name},
                )

        return self.async_show_form(
            step_id="user", data_schema=vol.Schema({
                vol.Required("address"): str,
                vol.Required("name"): str,
            }), errors=errors
        )

    @callback
    def _async_abort_if_device_already_configured(
        self, discovery_info: BluetoothServiceInfoBleak
    ) -> None:
        """Abort if the device is already configured."""
        pass

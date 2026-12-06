#!/usr/bin/env python3

"""Module that includes functions to add, update and remove number entities."""

import logging
import math
from typing import Any, NotRequired, TypedDict

import ucapi

import adcp
import config
import driver
import enums
import projector

_LOG = logging.getLogger(__name__)


class NumberOptions(TypedDict):
    """Options for a number entity."""
    min: int
    max: int
    step: int
    scale: int
    unit: NotRequired[str]


_NUMBER_OPTIONS: dict[str, NumberOptions] = {
    number_type: {
        "min": 0,
        "max": (
            150
            if number_type in (enums.NumberTypes.BLANKING_TOP, enums.NumberTypes.BLANKING_BOTTOM)
            else 50
            if number_type in (enums.NumberTypes.BLANKING_LEFT, enums.NumberTypes.BLANKING_RIGHT)
            else 100
        ),
        "step": 1,
        **(
            {"unit": "%"}
            if number_type in (enums.NumberTypes.LASER_BRIGHTNESS, enums.NumberTypes.IRIS_BRIGHTNESS)
            else {}
        ),
        # Laser and iris brightness are reported in tenths of the displayed value.
        "scale": 10
        if number_type in (enums.NumberTypes.LASER_BRIGHTNESS, enums.NumberTypes.IRIS_BRIGHTNESS)
        else 1,
    }
    for number_type in enums.NumberTypes
}


def _adcp_value(number_type: str, value: float) -> int:
    """Convert the displayed number value to the projector's ADCP value."""
    return int(round(value * _NUMBER_OPTIONS[number_type]["scale"]))


def _number_value(number_type: str, value: str | int | float) -> float:
    """Convert a projector ADCP value to the number entity's value."""
    result = float(value) / _NUMBER_OPTIONS[number_type]["scale"]
    if not math.isfinite(result):
        raise ValueError(f"Invalid numeric value returned for {number_type}: {value}")
    return result


async def add(device_id: str, number_type: str) -> None:
    """Add a number entity if the projector supports the corresponding setting."""
    if number_type not in enums.NumberTypes.get_all():
        _LOG.error(f"Number type {number_type} is not valid for {device_id}")
        return

    number_id = config.Devices.get(device_id, f"number-{number_type}-id")
    number_name = config.Devices.get(device_id, f"number-{number_type}-name")

    try:
        await projector.get_setting(device_id, setting=number_type)
    except NameError:
        _LOG.info(f"Setting {number_type} is not supported for {device_id}; number entity will not be added")
        return
    except OSError:
        _LOG.info(f"Could not read {number_type} for {device_id}; it will be updated when the projector is reachable")
    except Exception as error:
        _LOG.warning(f"Could not check support for {number_type} on {device_id}; adding the number entity anyway: {error}")

    options = {key: value for key, value in _NUMBER_OPTIONS[number_type].items() if key != "scale"}
    definition = ucapi.Number(
        number_id,
        number_name,
        features=[ucapi.number.Features.VALUE],
        attributes={
            ucapi.number.Attributes.STATE: ucapi.number.States.UNKNOWN,
            ucapi.number.Attributes.VALUE: None,
        },
        options=options,
        cmd_handler=cmd_handler,
    )
    driver.api.available_entities.add(definition)
    _LOG.info(f"Added projector number entity with id {number_id} and name {number_name}")


async def remove(device_id: str, number_type: str) -> None:
    """Remove a number entity from the configured entities list."""
    if number_type not in enums.NumberTypes.get_all():
        _LOG.error(f"Number type {number_type} is not valid for {device_id}")
        return

    number_id = config.Devices.get(device_id, f"number-{number_type}-id")
    driver.api.configured_entities.remove(number_id)
    _LOG.info(f"Removed projector number entity {number_id} from configured entities")


async def _update_value(device_id: str, number_type: str, value: float | None) -> None:
    number_id = config.Devices.get(device_id, f"number-{number_type}-id")
    if not driver.api.available_entities.contains(number_id):
        _LOG.debug(f"{number_id} is not an available entity. Skip updating value")
        return
    if driver.api.configured_entities.get(number_id) is None:
        _LOG.debug(f"{number_id} is not configured. Skip updating value")
        return

    attributes = {
        ucapi.number.Attributes.STATE: ucapi.number.States.ON if value is not None else ucapi.number.States.UNKNOWN,
        ucapi.number.Attributes.VALUE: value,
    }
    driver.api.configured_entities.update_attributes(number_id, attributes)
    _LOG.info(f"Updated {number_id} to {value}")


async def update_from_adcp_value(device_id: str, number_type: str, value: str | int | float | None) -> None:
    """Update an entity using an already-read ADCP value."""
    if value is None:
        await _update_value(device_id, number_type, None)
        return

    try:
        number_value = _number_value(number_type, value)
    except (TypeError, ValueError) as error:
        _LOG.warning(f"Could not convert ADCP value for {number_type} on {device_id}: {error}")
        number_value = None
    await _update_value(device_id, number_type, number_value)


async def update_attributes(device_id: str, number_type: str) -> None:
    """Read and update the number entity for the given numeric setting."""
    number_id = config.Devices.get(device_id, f"number-{number_type}-id")
    if not number_id or not driver.api.available_entities.contains(number_id):
        _LOG.debug(f"{number_id} is not an available entity. Skip updating value")
        return
    if driver.api.configured_entities.get(number_id) is None:
        _LOG.debug(f"{number_id} is not configured. Skip updating value")
        return

    try:
        value = await projector.get_setting(device_id, setting=number_type)
    except OSError:
        _LOG.info(f"Could not temporarily get {number_type} for {device_id}")
        await _update_value(device_id, number_type, None)
        return
    except Exception as error:
        _LOG.warning(f"Failed to get {number_type} for {device_id}: {error}")
        await _update_value(device_id, number_type, None)
        return

    await update_from_adcp_value(device_id, number_type, value)


async def update_all_numbers(device_id: str) -> None:
    """Update all available number entities for a projector."""
    for number_type in enums.NumberTypes.get_all():
        number_id = config.Devices.get(device_id, f"number-{number_type}-id")
        if driver.api.available_entities.contains(number_id) and driver.api.configured_entities.get(number_id) is not None:
            await update_attributes(device_id, number_type)


async def update_blanking_numbers(device_id: str) -> None:
    """Update all blanking number entities after the projector's blanking state changes."""
    await driver.asyncio.sleep(0.5)
    for number_type in (
        enums.NumberTypes.BLANKING_TOP,
        enums.NumberTypes.BLANKING_BOTTOM,
        enums.NumberTypes.BLANKING_LEFT,
        enums.NumberTypes.BLANKING_RIGHT,
    ):
        await update_attributes(device_id, number_type)


async def cmd_handler(
    entity: ucapi.Number,
    cmd_id: str,
    params: dict[str, Any] | None,
) -> ucapi.StatusCodes:
    """Handle commands that set or adjust a projector's numeric setting."""
    number_type = next(
        (item for item in enums.NumberTypes.get_all() if entity.id.startswith(f"number-{item}-")),
        None,
    )
    if number_type is None:
        _LOG.error(f"Could not determine number type from entity id {entity.id}")
        return ucapi.StatusCodes.NOT_FOUND

    device_id = entity.id.removeprefix(f"number-{number_type}-")
    options = _NUMBER_OPTIONS[number_type]
    minimum = float(options["min"])
    maximum = float(options["max"])
    step = float(options["step"])

    try:
        if cmd_id == ucapi.number.Commands.SET_VALUE:
            requested_value = params["value"] if params else None
            if isinstance(requested_value, bool) or not isinstance(requested_value, (int, float)):
                raise ValueError("A numeric value is required")
            requested_value = float(requested_value)
            if not math.isfinite(requested_value) or not minimum <= requested_value <= maximum:
                raise ValueError(f"Value must be between {minimum:g} and {maximum:g}")

            requested_value = minimum + round((requested_value - minimum) / step) * step
            requested_value = min(maximum, max(minimum, requested_value))
            value_adcp = _adcp_value(number_type, requested_value)
            command = {
                "command": config.UC2ADCP.get(number_type),
                "value": str(value_adcp),
            }
        elif cmd_id in (ucapi.number.Commands.INCREMENT, ucapi.number.Commands.DECREMENT):
            relative_step = params.get("step", step) if params else step
            if isinstance(relative_step, bool) or not isinstance(relative_step, (int, float)):
                raise ValueError("Step must be a positive finite number")
            relative_step = float(relative_step)
            if not math.isfinite(relative_step) or relative_step <= 0:
                raise ValueError("Step must be a positive finite number")
            step_adcp = _adcp_value(number_type, relative_step)
            if step_adcp <= 0:
                raise ValueError("Step must result in a positive ADCP value")
            direction = "+" if cmd_id == ucapi.number.Commands.INCREMENT else "-"
            command = {
                "command": config.UC2ADCP.get(number_type),
                "value": f"{adcp.Parameters.RELATIVE} {direction}{step_adcp}",
            }
        else:
            _LOG.error(f"Unknown number command {cmd_id}")
            return ucapi.StatusCodes.NOT_FOUND
    except (KeyError, TypeError, ValueError) as error:
        _LOG.warning(f"Invalid {cmd_id} request for {entity.id}: {error}")
        return ucapi.StatusCodes.BAD_REQUEST
    except TimeoutError:
        return ucapi.StatusCodes.TIMEOUT
    except PermissionError:
        return ucapi.StatusCodes.UNAUTHORIZED
    except (ConnectionError, ConnectionRefusedError, ConnectionResetError):
        return ucapi.StatusCodes.SERVER_ERROR
    except Exception as error:
        _LOG.error(f"Failed to determine value for {entity.id}: {error}")
        return ucapi.StatusCodes.BAD_REQUEST

    try:
        _LOG.info(f"Sending numeric ADCP command for {entity.id}: {command}")
        await projector.send_cmd(device_id, cmd_name=command)
    except TimeoutError:
        return ucapi.StatusCodes.TIMEOUT
    except PermissionError:
        return ucapi.StatusCodes.UNAUTHORIZED
    except KeyError:
        return ucapi.StatusCodes.NOT_IMPLEMENTED
    except (ConnectionError, ConnectionRefusedError, ConnectionResetError):
        return ucapi.StatusCodes.SERVER_ERROR
    except Exception as error:
        _LOG.error(f"Failed to send number command for {entity.id}: {error}")
        return ucapi.StatusCodes.BAD_REQUEST

    async def update_after_command() -> None:
        if number_type in (enums.NumberTypes.LASER_BRIGHTNESS, enums.NumberTypes.IRIS_BRIGHTNESS):
            refresh_command = (
                enums.SimpleCommands.LASER_BRIGHTNESS_UP
                if number_type == enums.NumberTypes.LASER_BRIGHTNESS
                else enums.SimpleCommands.IRIS_BRIGHTNESS_UP
            )
            await projector.update_attributes(device_id, refresh_command)
        else:
            await driver.asyncio.sleep(0.5)
            await update_attributes(device_id, number_type)

    driver.asyncio.create_task(update_after_command())
    return ucapi.StatusCodes.OK

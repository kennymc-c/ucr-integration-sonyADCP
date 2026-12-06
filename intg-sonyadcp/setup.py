#!/usr/bin/env python3

"""Module that includes all functions needed for the setup and reconfiguration process"""

import logging
import json

import socket
import ucapi

import config
import driver
import projector
import media_player
import remote
import sensor
import selects
import number
import adcp as ADCP
import enums

_LOG = logging.getLogger(__name__)


async def init():
    """Advertises the driver metadata and first setup page to the remote using driver.json"""
    await driver.api.init("driver.json", driver_setup_handler)



async def driver_setup_handler(msg: ucapi.SetupDriver) -> ucapi.SetupAction:
    """
    Dispatch driver setup requests to corresponding handlers.

    Either start the setup process or handle the provided user input data.

    :param msg: the setup driver request object, either DriverSetupRequest,
                UserDataResponse or UserConfirmationResponse
    :return: the setup action on how to continue
    """

    if isinstance(msg, ucapi.DriverSetupRequest):
        if msg.reconfigure:
            config.Setup.set(config.Setup.Keys.SETUP_RECONFIGURE, True)
            return await show_setup_action()
        config.Setup.set(config.Setup.Keys.SETUP_RECONFIGURE, False)
        return await show_setup_basic()
    if isinstance(msg, ucapi.UserDataResponse):
        if config.Setup.get(config.Setup.Keys.SETUP_STEP) == config.SetupSteps.basic or config.Setup.get(config.Setup.Keys.SETUP_STEP) == config.SetupSteps.basic_reconfigure:
            return await handle_response_basic(msg)
        if config.Setup.get(config.Setup.Keys.SETUP_STEP) == config.SetupSteps.advanced or \
            config.Setup.get(config.Setup.Keys.SETUP_STEP) == config.SetupSteps.advanced_reconfigure:
            return await handle_response_advanced(msg)
        if config.Setup.get(config.Setup.Keys.SETUP_STEP) == config.SetupSteps.action:
            return await handle_response_action(msg)
        if config.Setup.get(config.Setup.Keys.SETUP_STEP) == config.SetupSteps.choose_device:
            return await handle_response_choose_device(msg)
    elif isinstance(msg, ucapi.AbortDriverSetup):
        _LOG.info("Setup was aborted with code: %s", msg.error)

    _LOG.error("Error during setup")
    config.Setup.set(config.Setup.Keys.SETUP_COMPLETE, False)

    if config.Setup.get(config.Setup.Keys.SETUP_TEMP_DEVICE_NAME) != "":
        _LOG.info("Removing the setup temp device from config and stopping poller tasks for this device")
        await media_player.MpPollerController.stop(config.Setup.get(config.Setup.Keys.SETUP_TEMP_DEVICE_NAME))
        await sensor.HealthPollerController.stop(config.Setup.get(config.Setup.Keys.SETUP_TEMP_DEVICE_NAME))
        try:
            config.Devices.remove(config.Setup.get(config.Setup.Keys.SETUP_TEMP_DEVICE_NAME))
        except ValueError:
            pass

    config.Setup.set(config.Setup.Keys.SETUP_STEP, config.SetupSteps.init)
    config.Setup.set(config.Setup.Keys.SETUP_AUTO_DISCOVERY, False)

    if config.Setup.get(config.Setup.Keys.SETUP_RECONFIGURE) is True:
        _LOG.info("Resetting reconfigure setup device id")
        config.Setup.set(config.Setup.Keys.SETUP_RECONFIGURE_DEVICE, "")

    return ucapi.SetupError()



async def show_setup_action() -> ucapi.SetupAction:
    """
    Start driver reconfiguration setup.

    :param msg: value(s) of input fields in the first setup screen.
    :return: the setup action on how to continue
    """

    _LOG.info("Showing reconfiguration options")

    configured_devices = []
    actions = [
                {"id": "reconfigure", "label": {"en": "Re-configure selected device", "de": "Ausgewähltes Gerät bearbeiten"}},
                {"id": "add", "label": {"en": "Add new device", "de": "Neues Gerät hinzufügen"}}
                ]

    try:
        for device_id in config.Devices.list():
            name = config.Devices.get(device_id, config.DevicesKeys.NAME)
            configured_devices.append({"id": device_id, "label": {"en": name}})
    except Exception:
        return ucapi.SetupError()

    config.Setup.set(config.Setup.Keys.SETUP_STEP, config.SetupSteps.action)

    return ucapi.RequestUserInput(
        {
            "en": "Reconfigure Actions",
            "de": "Aktionen für die Neu-Konfigurierung"
        },
        [
            {
                "id": "notes",
                "label": {"en": "Re-configure setup", "de": "Konfiguration"},
                "field": { "label": {
                        "value": {
                                "en": "Here you can change settings of configured devices or add a new device",
                                "de": "Hier kannst du Einstellungen von konfigurierten Geräten erneut anpassen oder neue Geräte hinzufügen"
                            } }
                            }
            },
            {
                "id": "device",
                "label": {
                    "en": "Configured devices:",
                    "de": "Konfigurierte Geräte:"
                    },
                "field": {"dropdown": {
                                    "value": configured_devices[0]["id"],
                                    "items": configured_devices
                                    }
                        },
            },
            {
                "id": config.SetupSteps.action,
                "label": {
                    "en": "Action:",
                    "de": "Aktion:"
                    },
                "field": {"dropdown": {
                                    "value": actions[0]["id"],
                                    "items": actions
                                    }
                        },
            },
        ]
    )



async def handle_response_action(msg: ucapi.DriverSetupRequest,) -> ucapi.SetupAction:
    """
    Handle the reconfigure action from the user response

    :param msg: value(s) of input fields in the first setup screen.
    :return: the setup action on how to continue
    """

    action = msg.input_values[config.SetupSteps.action]
    device_id = msg.input_values["device"]

    if action == "add":
        _LOG.info("Configure a new device")
        return await show_setup_basic()

    if action == "reconfigure":
        _LOG.info(f"Re-configure device \"{device_id}\"")
        config.Setup.set(config.Setup.Keys.SETUP_RECONFIGURE_DEVICE, device_id)
        return await show_setup_basic(device_id)



async def show_setup_basic(device_id = None) -> ucapi.SetupAction:
    """
    Add a new or configure an existing device and show basic configuration

    :param msg: value(s) of input fields in the first setup screen.
    :return: the setup action on how to continue
    """
    ip_regex = config.Setup.get(config.Setup.Keys.IP_REGEX)

    if device_id is None:
        _LOG.info("Starting basic setup for a new device")

        ip = ""
        adcp_password = ""

        config.Setup.set(config.Setup.Keys.SETUP_STEP, config.SetupSteps.basic)
    else:
        _LOG.info(F"Starting basic reconfigure setup for device \"{device_id}\"")
        ip = config.Devices.get(device_id, config.DevicesKeys.IP)
        adcp_password = config.Setup.get(config.Setup.Keys.SETUP_PASSWORD_MASKED)

        config.Setup.set(config.Setup.Keys.SETUP_STEP, config.SetupSteps.basic_reconfigure)

    #BUG Masked: True works in FYTA integration but not documented in the asyncapi documentation:
    # https://github.com/FYTA-GmbH/uc-integration-fyta/blob/31e27e660d56243c4fe6158220f036a2cdb3f340/driver.py#L199
    # https://studio.asyncapi.com/?url=https://raw.githubusercontent.com/unfoldedcircle/core-api/main/integration-api/UCR-integration-asyncapi.yaml#schema-SettingTypeText
    # Missing masking also mentioned in https://github.com/unfoldedcircle/feature-and-bug-tracker/issues/455

    #TODO #WAIT Remove workaround when masking is working if a field just contains a mask-keyword and doesn't has to exactly match the keyword
    return ucapi.RequestUserInput(
            {
                "en": "Basic Setup",
                "de": "Allgemeine Einrichtung"
            },
            [
                {
                    "id": "notes",
                    "label": {"en": "Basic Setup", "de": "Allgemeine Einrichtung"},
                    "field": { "label": {
                        "value": {
                                "en": "If you leave the ip field empty an attempt is made to **automatically find projectors** \
    via the SDAP advertisement service in your local network. \n\nData is only send **every 30 seconds by default**. \
    The search runs for 31 seconds to find all devices in your network.",
                                "de": "Wenn du das Feld für die IP-Adresse leer lässt, wird versucht den Projektor per SDAP **automatisch \
    in deinem lokalen Netzwerk zu finden**\n\nDie Daten werden **standardmäßig nur alle 30 Sekunden** vom Projektor gesendet. \
    Die Suche läuft 31 Sekunden, um alle Geräte im Netzwerk zu finden."
                            } }
                            }
                },
                {
                    "id": "ip",
                    "label": {
                            "en": "Projector IP (leave empty to use auto discovery):",
                            "de": "Projektor-IP (leer lassen zur automatischen Erkennung):"
                            },
                    "field": {"text": {
                                    "value": ip,
                                    "regex": ip_regex
                                    }
                            }
                },
                {
                    "id": "password",
                    "label": {
                            "en": "ADCP / WebUI password (only required if ADCP authentication is turned on):",
                            "de": "ADCP / WebUI-Passwort (nur erforderlich bei aktivierter ADCP-Authentifizierung):"
                            },
                    "field": {
                        "text": {
                            "value": adcp_password
                        }
                    },
                },
                {
                    "id": "notes",
                    "label": {"en": "Advanced settings", "de": "Erweiterte Einstellungen"},
                    "field": { "label": {
                        "value": {
                                    "en": "If you have changed the default ADCP or SDAP ports, change timeouts \
    or the poller intervals you need to configure them in the advanced settings",
                                    "de":"Wenn du die ADCP oder SDAP Standard-Ports geändert hast, Timeouts oder \
    Poller-Intervalle ändern möchtest, musst du diese in den erweiterten Einstellungen konfigurieren"
                                } }
                            }
                },
                {
                    "id": "advanced_settings",
                    "label": {"en": "Configure advanced settings", "de": "Erweiterte Einstellungen konfigurieren"},
                    "field": {
                    "checkbox": {
                        "value": False
                        }
                    }
                }
            ]
        )


async def handle_response_basic(msg: ucapi.UserDataResponse) -> ucapi.SetupAction:
    """
    Process user data response in a setup process.

    Driver setup callback to provide requested user data during the setup process.

    :param msg: response data from the requested user data
    :return: the setup action on how to continue: SetupComplete if finished.
    """

    ip = msg.input_values[config.DevicesKeys.IP]
    #TODO #WAIT Remove workaround when masking is working if a field just contains a mask-keyword and doesn't has to exactly match the keyword
    adcp_password = msg.input_values["password"]
    #adcp_password = msg.input_values[config.DevicesKeys.ADCP_PASSWORD]
    advanced_settings = msg.input_values["advanced_settings"]

    if ip != "":
        _LOG.info("Entered ip address: " + ip)
    else:
        _LOG.info("No ip address entered. Using auto discovery mode")
        config.Setup.set(config.Setup.Keys.SETUP_AUTO_DISCOVERY, True)

    if ip != "" and config.Setup.get(config.Setup.Keys.SETUP_STEP) == config.SetupSteps.basic:
        config.Devices.add(entity_data={config.DevicesKeys.IP: ip})

    if config.Setup.get(config.Setup.Keys.SETUP_STEP) == config.SetupSteps.basic_reconfigure:
        device_id = config.Setup.get(config.Setup.Keys.SETUP_RECONFIGURE_DEVICE)
        current_ip = config.Devices.get(device_id, config.DevicesKeys.IP)
        if ip == current_ip :
            _LOG.debug("IP has not been changed")
        else:
            config.Devices.add(device_id=device_id, entity_data={config.DevicesKeys.IP: ip})

    if adcp_password == "":
        _LOG.info("No ADCP password entered. Assuming ADCP authentication is not enabled")
    else:
        if config.Setup.get(config.Setup.Keys.SETUP_STEP) == config.SetupSteps.basic_reconfigure:
            device_id = config.Setup.get(config.Setup.Keys.SETUP_RECONFIGURE_DEVICE)
            if adcp_password != config.Setup.get(config.Setup.Keys.SETUP_PASSWORD_MASKED):
                config.Devices.add(device_id=device_id, entity_data={config.DevicesKeys.ADCP_PASSWORD: adcp_password})
            else:
                _LOG.debug("ADCP password has not been changed")
        else:
            config.Devices.add(entity_data={config.DevicesKeys.ADCP_PASSWORD: adcp_password})

    if advanced_settings == "false":
        if config.Setup.get(config.Setup.Keys.SETUP_AUTO_DISCOVERY) is False:
            return await validate_entity_data()
        return await query_projector_data()

    if advanced_settings == "true":
        return await show_setup_advanced()



async def show_setup_advanced():
    """Show the advanced setup settings"""

    _LOG.info("Show advanced setup settings")

    try:
        if config.Setup.get(config.Setup.Keys.SETUP_STEP) == config.SetupSteps.basic_reconfigure:
            device_id = config.Setup.get(config.Setup.Keys.SETUP_RECONFIGURE_DEVICE)
            adcp_port = config.Devices.get(device_id, config.DevicesKeys.ADCP_PORT)
            adcp_timeout = config.Devices.get(device_id, config.DevicesKeys.ADCP_TIMEOUT)
            sdap_port = config.Devices.get(device_id, config.DevicesKeys.SDAP_PORT)
            picture_positions_mapping = config.Devices.get(device_id, config.DevicesKeys.PICTURE_POSITIONS_MAPPING)
            mp_poller_interval = config.Devices.get(device_id, config.DevicesKeys.MP_POLLER_INTERVAL)
            health_poller_interval = config.Devices.get(device_id, config.DevicesKeys.HEALTH_POLLER_INTERVAL)
            config.Setup.set(config.Setup.Keys.SETUP_STEP, config.SetupSteps.advanced_reconfigure)
        else:
            adcp_port = config.Setup.get(config.Setup.Keys.DEFAULT_ADCP_PORT)
            adcp_timeout = config.Setup.get(config.Setup.Keys.DEFAULT_ADCP_TIMEOUT)
            sdap_port = config.Setup.get(config.Setup.Keys.DEFAULT_SDAP_PORT)
            picture_positions_mapping = config.Setup.get(config.Setup.Keys.DEFAULT_PICTURE_POSITIONS_MAPPING)
            mp_poller_interval = config.Setup.get(config.Setup.Keys.DEFAULT_POLLER_INTERVAL_MEDIA_PLAYER)
            health_poller_interval = config.Setup.get(config.Setup.Keys.DEFAULT_POLLER_INTERVAL_HEALTH)
            config.Setup.set(config.Setup.Keys.SETUP_STEP, config.SetupSteps.advanced)
    except ValueError as v:
        _LOG.error(v)

    adcp_port = adcp_port if adcp_port is not None else config.Setup.get(config.Setup.Keys.DEFAULT_ADCP_PORT)
    adcp_timeout = adcp_timeout if adcp_timeout is not None else config.Setup.get(config.Setup.Keys.DEFAULT_ADCP_TIMEOUT)
    sdap_port = sdap_port if sdap_port is not None else config.Setup.get(config.Setup.Keys.DEFAULT_SDAP_PORT)
    picture_positions_mapping = picture_positions_mapping if picture_positions_mapping is not None else config.Setup.get(config.Setup.Keys.DEFAULT_PICTURE_POSITIONS_MAPPING)
    mp_poller_interval = mp_poller_interval if mp_poller_interval is not None else config.Setup.get(config.Setup.Keys.DEFAULT_POLLER_INTERVAL_MEDIA_PLAYER)
    health_poller_interval = health_poller_interval if health_poller_interval is not None else config.Setup.get(config.Setup.Keys.DEFAULT_POLLER_INTERVAL_HEALTH)

    if isinstance(picture_positions_mapping, str):
        picture_positions_mapping = json.loads(picture_positions_mapping)

    if not isinstance(picture_positions_mapping, dict):
        picture_positions_mapping = {}

    for key in ("custom1", "custom2", "custom3", "custom4", "custom5"):
        picture_positions_mapping.setdefault(key, "")

    return ucapi.RequestUserInput(
        {
            "en": "Advanced Settings",
            "de": "Erweiterte Einstellungen"
        },
        [
            {
                "id": "adcp_port",
                "label": {
                        "en": "ADCP control port (TCP):",
                        "de": "ADCP Steuerungs-Port (TCP):"
                        },
                "field": {"number": {
                                "value": adcp_port,
                                "decimals": 1
                                    }
                        }
            },
            {
                "id": "adcp_timeout",
                "label": {
                        "en": "ADCP timeout (in seconds):",
                        "de": "ADCP-Timeout (in Sekunden):"
                        },
                "field": {"number": {
                                "value": adcp_timeout,
                                "decimals": 1
                                    }
                        }
            },
            {
                "id": "sdap_port",
                "label": {
                        "en": "SDAP advertisement port (UDP):",
                        "de": "SDAP Ankündigungs-Port (UDP):"
                        },
                "field": {"number": {
                                "value": sdap_port,
                                "decimals": 1
                                    }
                        }
            },
            {
                "id": "note_mapping",
                "label": {"en": "Custom Picture Presets display names", "de": "Anzeigenamen für Benutzer-Bildpositionen"},
                "field": { "label": { "value": {
                    "en":"Here you can define your own display names for the up to 5 custom picture position presets for sensor and select entities, \
                        for example to assign them to the aspect ratio set with them. Custom 4 and 5 are only available on certain models. \
                        Leave the corresponding field empty so that the default display name is used.",
                    "de":"Hier kannst du eigene Anzeigenamen für die bis zu 5 Benutzer-Bildpositionseinstellungen für Sensor- und Auswahl-Entitäten definieren, \
                        um sie z.B. dem damit eingestelltem Seitenverhältnis zuzuordnen. Custom 4 und 5 sind nur auf bestimmten Modellen verfügbar. \
                        Lass das jeweilige Feld leer, damit der Standardname verwendet wird."
                    } }
                }
            },
            {
                "id": "picture_positions_mapping_1",
                "label": {
                        "en": "Custom 1",
                        "de": "Benutzerdefiniert 1"
                        },
                "field": {"text": {
                                "value": picture_positions_mapping["custom1"]
                                }
                        }
            },
            {
                "id": "picture_positions_mapping_2",
                "label": {
                        "en": "Custom 2",
                        "de": "Benutzerdefiniert 2"
                        },
                "field": {"text": {
                                "value": picture_positions_mapping["custom2"]
                                }
                        }
            },
            {
                "id": "picture_positions_mapping_3",
                "label": {
                        "en": "Custom 3",
                        "de": "Benutzerdefiniert 3"
                        },
                "field": {"text": {
                                "value": picture_positions_mapping["custom3"]
                                }
                        }
            },
            {
                "id": "picture_positions_mapping_4",
                "label": {
                        "en": "Custom 4",
                        "de": "Benutzerdefiniert 4"
                        },
                "field": {"text": {
                                "value": picture_positions_mapping["custom4"]
                                }
                        }
            },
            {
                "id": "picture_positions_mapping_5",
                "label": {
                        "en": "Custom 5",
                        "de": "Benutzerdefiniert 5"
                        },
                "field": {"text": {
                                "value": picture_positions_mapping["custom5"]
                                }
                        }
            },
            {
                "id": "note_poller",
                "label": {"en": "Poller intervals", "de": "Poller-Intervalle"},
                "field": { "label": { "value": {
                    "en":
                        "When running this integration as a custom integration on the remote itself it is best not to change these intervals or \
                        set them as high as possible to reduce battery consumption and save cpu/memory usage. An interval set to low can \
                        lead to unstable system performance. \n\nValues are in seconds. Use 0 to deactivate the task.",
                    "de":
                        "Wenn du diese Integration als Custom Integration auf der Remote selbst laufen lässt, ändere diese Intervalle am Besten nicht oder \
                        setze sie möglichst hoch, um den Batterieverbrauch zu reduzieren und die CPU-/Arbeitsspeichernutzung zu verringern. Ein zu \
                        niedriger Intervall kann zu einem instabilen System führen. \n\nDie Werte werden in Sekunden angegeben. \
                        Verwende 0, um den Prozess zu deaktivieren."
                    } }
                }
            },
            {
                "id": "mp_poller_interval",
                "label": {
                        "en": "Projector power/mute/input poller:",
                        "de": "Projektor Power/Mute/Eingangs-Poller:"
                        },
                "field": {"number": {
                                "value": mp_poller_interval,
                                "decimals": 1
                                    }
                        }
            },
            {
                "id": "health_poller_interval",
                "label": {
                        "en": "Projector health status poller (light source timer, temperature, system status):",
                        "de": "Projektor Gerätestatus-Poller (Lichtquellen-Timer, Temperatur, System-Status):"
                        },
                "field": {"number": {
                                "value": health_poller_interval,
                                "decimals": 1
                                    }
                        }
            }
        ]
    )



async def handle_response_advanced(msg: ucapi.UserDataResponse) -> ucapi.SetupAction:
    """ Process user data response in a setup process for advanced settings"""

    try:
        device_id = config.Setup.get(config.Setup.Keys.SETUP_RECONFIGURE_DEVICE)
    except ValueError:
        device_id = None

    # The advanced settings form has no IP field; it is set during basic setup.
    ip = config.Devices.get(device_id, config.DevicesKeys.IP) if device_id is not None else None
    adcp_port = int(msg.input_values["adcp_port"])
    adcp_timeout = int(msg.input_values["adcp_timeout"])
    sdap_port = int(msg.input_values["sdap_port"])
    mp_poller_interval = int(msg.input_values["mp_poller_interval"])
    health_poller_interval = int(msg.input_values["health_poller_interval"])

    picture_positions_mapping = {}
    picture_positions_names = \
        [msg.input_values["picture_positions_mapping_1"], \
        msg.input_values["picture_positions_mapping_2"], \
        msg.input_values["picture_positions_mapping_3"], \
        msg.input_values["picture_positions_mapping_4"], \
        msg.input_values["picture_positions_mapping_5"]]

    for i, picture_preset_name in enumerate(picture_positions_names):
        if picture_preset_name != "":
            picture_positions_mapping[f"custom{i+1}"] = picture_preset_name

    skip_entities = False

    if not isinstance(picture_positions_mapping, dict):
        _LOG.error("Entered picture presets mapping is not a valid Python dictionary. Please check the example")
        return ucapi.SetupError()

    if config.Setup.get(config.Setup.Keys.SETUP_STEP) == config.SetupSteps.advanced_reconfigure:
        if config.Devices.get(device_id, config.DevicesKeys.ADCP_PORT) is None and config.Devices.get(device_id, config.DevicesKeys.SDAP_PORT) is None:
            skip_entities = True
        else:
            if ip == config.Devices.get(device_id, config.DevicesKeys.IP) and adcp_port == config.Devices.get(device_id, config.DevicesKeys.ADCP_PORT) \
            and sdap_port == config.Devices.get(device_id, config.DevicesKeys.SDAP_PORT):
                _LOG.info("No entity validation or definition related values have been changed. Skipping entity validation and creation")
                skip_entities = True

    try:
        if skip_entities is False:

            if adcp_port != config.Setup.get(config.Setup.Keys.DEFAULT_ADCP_PORT):
                config.Devices.add(device_id=device_id, entity_data={config.DevicesKeys.ADCP_PORT: adcp_port})
            else:
                #Remove existing value if it is changed back to the default value
                if config.Devices.get(device_id=device_id, key=config.DevicesKeys.ADCP_PORT) is not None:
                    _LOG.debug("ADCP port has been changed back to default value. Removing from config")
                    config.Devices.remove(device_id=device_id, key=config.DevicesKeys.ADCP_PORT)

            if sdap_port != config.Setup.get(config.Setup.Keys.DEFAULT_SDAP_PORT):
                config.Devices.add(device_id=device_id, entity_data={config.DevicesKeys.SDAP_PORT: sdap_port})
            else:
                if config.Devices.get(device_id=device_id, key=config.DevicesKeys.SDAP_PORT) is not None:
                    _LOG.debug("SDAP port has been changed back to default value. Removing from config")
                    config.Devices.remove(device_id=device_id, key=config.DevicesKeys.SDAP_PORT)

        if adcp_timeout != config.Setup.get(config.Setup.Keys.DEFAULT_ADCP_TIMEOUT):
            config.Devices.add(device_id=device_id, entity_data={config.DevicesKeys.ADCP_TIMEOUT: adcp_timeout})
        else:
            if config.Devices.get(device_id=device_id, key=config.DevicesKeys.ADCP_TIMEOUT) is not None:
                _LOG.debug("ADCP timeout has been changed back to default value. Removing from config")
                config.Devices.remove(device_id=device_id, key=config.DevicesKeys.ADCP_TIMEOUT)

        if picture_positions_mapping != json.loads(config.Setup.get(config.Setup.Keys.DEFAULT_PICTURE_POSITIONS_MAPPING))\
            and not all(v == "" for v in picture_positions_names):
            config.Devices.add(device_id=device_id, entity_data={config.DevicesKeys.PICTURE_POSITIONS_MAPPING: picture_positions_mapping})
        else:
            if config.Devices.get(device_id=device_id, key=config.DevicesKeys.PICTURE_POSITIONS_MAPPING) is not None:
                _LOG.debug("Picture presets mapping have been changed back to default values or are all empty values. Removing from config")
                config.Devices.remove(device_id=device_id, key=config.DevicesKeys.PICTURE_POSITIONS_MAPPING)

        if mp_poller_interval != config.Setup.get(config.Setup.Keys.DEFAULT_POLLER_INTERVAL_MEDIA_PLAYER):
            config.Devices.add(device_id=device_id, entity_data={config.DevicesKeys.MP_POLLER_INTERVAL: mp_poller_interval})
        else:
            if config.Devices.get(device_id=device_id, key=config.DevicesKeys.MP_POLLER_INTERVAL) is not None:
                _LOG.debug("Mp poller interval has been changed back to default value. Removing from config")
                config.Devices.remove(device_id=device_id, key=config.DevicesKeys.MP_POLLER_INTERVAL)

        if health_poller_interval != config.Setup.get(config.Setup.Keys.DEFAULT_POLLER_INTERVAL_HEALTH):
            config.Devices.add(device_id=device_id, entity_data={config.DevicesKeys.HEALTH_POLLER_INTERVAL: health_poller_interval})
        else:
            if config.Devices.get(device_id=device_id, key=config.DevicesKeys.HEALTH_POLLER_INTERVAL) is not None:
                _LOG.debug("Lt poller interval has been changed back to default value. Removing from config")
                config.Devices.remove(device_id=device_id, key=config.DevicesKeys.HEALTH_POLLER_INTERVAL)

    except ValueError as v:
        _LOG.error(v)
        return ucapi.SetupError()

    if not skip_entities:
        try:
            return await query_projector_data()
        except ConnectionRefusedError:
            _LOG.error("Connection to projector refused. Please check that the device is reachable from the same network \
as the remote and advertisement and ADCP are activated in the projectors web interface")
            return ucapi.SetupError(error_type=ucapi.IntegrationSetupError.CONNECTION_REFUSED)
        except TimeoutError as t:
            _LOG.error(t)
            return ucapi.SetupError(error_type=ucapi.IntegrationSetupError.TIMEOUT)
        except ValueError as v:
            _LOG.error(v)
            return ucapi.SetupError(error_type=ucapi.IntegrationSetupError.NOT_FOUND)
        except PermissionError as p:
            _LOG.error(p)
            return ucapi.SetupError(error_type=ucapi.IntegrationSetupError.AUTHORIZATION_ERROR)
        except Exception as e:
            _LOG.error(f"An error occurred while retrieving projector data: {e}")
            return ucapi.SetupError()
    else:
        return await complete_setup(device_id=device_id, skip_entities=True)



async def query_projector_data():
    """Retrieves the ip and data from the projector (serial number & model name).
    Either via the SDAP protocol which can take up to 30 seconds when the default advertisement interval has not been changed
    or via ADCP commands if the ip has been manually entered in the setup
    
    Afterwards this data will be used to generate the entity id and name and sets and stores them to the runtime storage and config file

    :ip: If empty the ip retrieved via SDAP will be used
    """

    if not config.Setup.get(config.Setup.Keys.SETUP_AUTO_DISCOVERY):
        return await validate_entity_data()

    _LOG.info("Query ip, model name and serial number from projector via SDAP advertisement service")
    _LOG.info("The search will run for 30 seconds and list all devices that have been discovered")

    try:
        devices = await projector.projector_def().get_pjinfo()
    except Exception as e:
        raise Exception(e) from e

    if devices is not None:
        _LOG.info("Got data from projector")

        if devices and len(devices) > 1:
            _LOG.info("More than one projector have been discovered")
            config.Setup.set(config.Setup.Keys.SETUP_STEP, config.SetupSteps.choose_device)

            devices_dropdown = []
            for device in devices:
                name = device["model"]
                ip = device["ip"]
                devices_dropdown.append({"id": ip, "label": {"en": f"{name} ({ip})"}})
                #TODO Add a check if the ip is already in the config file and remove it from devices_dropdown or mark them as already configured

            return ucapi.RequestUserInput(
            {
                "en": "Auto discovery selection",
                "de": "Auswahl für Auto-Entdeckung"
            },
            [
                {
                    "id": "notes",
                    "label": {"en": "Multiple devices discovered", "de": "Mehrere Geräte entdeckt"},
                    "field": { "label": {
                            "value": {
                                    "en": "Please choose a device",
                                    "de": "Bitte wähle ein Gerät aus"
                                } }
                                }
                },
                {
                    "id": "device",
                    "label": {
                        "en": "Discovered devices:",
                        "de": "Entdeckte Geräte:"
                        },
                    "field": {"dropdown": {
                                        "value": devices_dropdown[0]["id"],
                                        "items": devices_dropdown
                                        }
                            },
                },
            ]
            )

        device = devices[0]

        if device["ip"] != "":
            ip = device["ip"]
            _LOG.info("Automatic discovered IP: " + ip)
            config.Devices.add(entity_data={config.DevicesKeys.IP: ip})
        else:
            raise ValueError("Got empty ip from projector")

        if device["model"] or str(device["serial"]) != "":
            model = device["model"]
            serial = str(device["serial"])
        else:
            raise Exception("Got empty model and serial from projector")

        return await validate_entity_data(model, serial)

    raise TimeoutError("Received no projector data within the given timeout. Please check if advertisement is activated \
in the projectors web interface and the interval is <= 30 seconds. Also check that the integration is running in the same (sub) network as the projector")



async def handle_response_choose_device(msg: ucapi.UserDataResponse) -> ucapi.SetupAction:
    """Handles the device selection response from the user"""

    ip = msg.input_values["device"]

    try:
        config.Devices.add(entity_data={config.DevicesKeys.IP: ip})
    except Exception as e:
        raise Exception(e) from e

    return await validate_entity_data()



async def validate_entity_data(model:str = None, serial:str = None):
    """Checks ADCP port and password and generate final device_id and name"""

    skip_entities = False

    try:
        config.Setup.get(config.Setup.Keys.SETUP_RECONFIGURE_DEVICE)
    except ValueError:
        device_id = None
        adcp_port = config.Devices.get(key=config.DevicesKeys.ADCP_PORT)
        ip = config.Devices.get(key=config.DevicesKeys.IP)
    else:
        skip_entities = True
        device_id = config.Setup.get(config.Setup.Keys.SETUP_RECONFIGURE_DEVICE)
        adcp_port = config.Devices.get(device_id, config.DevicesKeys.ADCP_PORT)
        ip = config.Devices.get(device_id, config.DevicesKeys.IP)

    adcp_port = adcp_port if adcp_port is not None else config.Setup.get(config.Setup.Keys.DEFAULT_ADCP_PORT)

    #Check if adcp port is open
    if not port_check(ip, adcp_port):
        _LOG.error("Timeout while connecting to ADCP port " + str(adcp_port) + " on " + ip)
        _LOG.info("Please check if you entered the correct ip of the projector and ADCP is activated and running on port " + str(adcp_port))
        raise ConnectionRefusedError

    #Check if ADCP password is correct with a test command
    _LOG.info("Sending ADCP test command")
    try:
        await projector.get_setting(device_id, enums.SensorTypes.LIGHT_TIMER)
    except OSError as e:
        _LOG.critical(e)
        _LOG.info("This usually happens when the hostname of the device running the integration has changed which is used to decrypt the password")
        _LOG.info("Please either use the old hostname or configure the device again and enter the passwort to decrypt it using the new hostname")
        raise
    except Exception as e:
        error = str(e)
        if error:
            _LOG.error(error)
        _LOG.error("Test command failed")
        raise

    if not skip_entities:
        if model is None and serial is None:
            _LOG.info("Retrieving model name and serial number via ADCP commands")
            try:
                model_raw = await projector.projector_def(device_id).command(ADCP.Commands.Query.MODEL, ADCP.Parameters.QUERY)
                serial_raw = await projector.projector_def(device_id).command(ADCP.Commands.Query.SERIAL, ADCP.Parameters.QUERY)
            except Exception:
                raise

            model = model_raw.strip("\"")
            serial = serial_raw.strip("\"")

        device_id = model + "-" + serial
        device_name= "Sony " + model

        _LOG.debug("Generated device id and name from serial number and model name")
        _LOG.debug("Device ID: " + device_id)
        _LOG.debug("Device Name: " + device_name)

        config.Devices.add(new_device_id=device_id, entity_data={config.DevicesKeys.NAME: device_name})

        return await complete_setup(device_id=device_id, skip_entities=skip_entities)

    return await complete_setup(device_id=device_id, skip_entities=skip_entities)



def port_check(ip, port):
    """Function to check if a specified port from a specified ip is open"""

    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(2)
    try:
        s.connect((ip, int(port)))
        s.shutdown(socket.SHUT_RDWR)
        return True
    except Exception:
        return False
    finally:
        s.close()



async def complete_setup(device_id:str = None, skip_entities:bool = False) -> ucapi.SetupAction:
    """Complete the setup process by creating the entities and starting the poller tasks"""

    if not skip_entities and device_id is not None:
        try:
            config.Devices.set_entity_name_data(device_id=device_id)
        except ValueError as v:
            _LOG.error(v)
            return ucapi.SetupError()

        await media_player.add(device_id)

        await remote.add(device_id)

        for sensor_type in enums.SensorTypes.get_all():
            await sensor.add(device_id, sensor_type)

        for select_type in enums.SelectTypes.get_all():
            await selects.add(device_id, select_type)

        for number_type in enums.NumberTypes.get_all():
            await number.add(device_id, number_type)

    if config.Setup.get(config.Setup.Keys.SETUP_RECONFIGURE) is True:
        #During the initial setup all needed pollers tasks will be started with the subscribe entities event when they get added as configured entities on the remote
        await media_player.MpPollerController.start(device_id)
        await sensor.HealthPollerController.start(device_id)

    config.Setup.set(config.Setup.Keys.SETUP_COMPLETE, True)
    _LOG.info("Setup complete")

    return ucapi.SetupComplete()

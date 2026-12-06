# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.7.0] - 2026-12-06

### Added

- Added number entities for laser/iris brightness, contrast, brightness, color, hue, sharpness and blanking adjustment (top/bottom/left/right)
  - Requires firmware 2.13.0
  - These entities can be used with the number widget in activities to adjust the value using a slider or a stepper
  - Iris brightness range is assumed to be the same as laser brightness as this hasn't been tested on a lamp model wth an iris. If any issues occur please create an issue
- Added up/down simple commands for contrast, brightness, color, hue, sharpness and blanking adjustment (top/bottom/left/right)
- Added a percentage (%) unit to the laser & iris brightness sensors

### Fixed

- Fixed advanced reconfiguration setup failing

### Changed

- Removed workarounds for entities shown as unavailable after the integration reconnects/restart or select entity attributes not updating
  - These issues couldn't be reproduced anymore with firmware 2.14.0
  - This will also speed up the integration restart/reconnection process and declutter log messages coming form the integration api
  - If you still experience these issues with firmware versions >= 2.14.0 please create a GitHub issue
- ADCP value response errors for ADCP numeric commands (e.g. laser/iris brightness) will no longer be handled as an error on the remote as this usually happens when you reached the minimum or maximum value. A info log message will be used instead
- Updated ucapi to 0.8.0
- Using arm64 native runner for a faster build workflow
- Updated actions in build workflow
- Updated pyinstaller build image to 0.8.0
- Pinned action versions in build workflow

## [1.6.1] - 2026-06-12

### Added

- Added a blanking sensor entity, select entity and simple commands (`BLANKING_ON`,`BLANKING_OFF`, `BLANKING_TOGGLE`)
- Added `MUTING_PIC_ON` and `MUTING_PIC_OFF` simple commands

### Fixed

- Fixed non working `MUTING_PIC_TOGGLE` simple command
- Fixed localization of already localized string when a value can't be polled from the projector
- Fixed an error during reconfiguration setup if empty custom picture position labels have been set
- Improved performance of the entity attribute updating process when using the remote entity
- Optimize entity attribute update process for related settings

### Changed

- Optimized check if the integration is running on the remote as a custom integration

## [1.6.0] - 2026-05-19

_🎉 With firmware 2.9.3 or newer you can now finally update all custom integrations through the web configurator without having to delete the integration first and re-adding all entities on your profile pages. See [Updating](/README.md#updating)._

### Added

- Added a German translation for all entity names, sensor values, select options and status messages (e.g. Polling Temporarily Unavailable, No Signal etc.)
  - Already configured entities need to be removed and added again as configured entities to show the translated names
  - After changing the language on the remote the integration needs to be re-connected or the integration/remote needs to be restarted to be able to use the new language
- Some sensor and select entity names and options have been renamed to match the actual setting name used in the projector menu. Simple command names have not been changed to not break existing setups
- Added a default custom icon and description to the media player entity and a description for the remote entity
- Automatically stop the power/mute/input or health poller if all entities that can be updated by a poller have been removed from the configured entities list
  - This needs firmware 2.9.2 or newer

### Fixed

- Fixed system status sensor not updating when using the update all sensors function
- Fixed picture position sensor not updating when using the picture position select entity

### Changed

- The unencrypted ADCP password is now shown as `***REDACTED***` in logs thanks to the updated ucapi library
- Updated ucapi Python library to 0.7.0
- Updated pyinstaller image to 0.6.0

## [1.5.1] - 2026-03-09

### Added

- Added an advanced setup option to define display names for all 5 custom picture positions presets
- Added `MODE_AR_RATIO_SCALE` aspect ratio scaling simple command. This command only works on some models

### Fixed

- Fixed random sensor and/or select entities shown suddenly as unavailable after a restart
- Fixed an issue where a command times out due to a adcp timeout while updating entity attributes after the actual command has been successfully send ([#4](https://github.com/kennymc-c/ucr-integration-sonyADCP/issues/4))

### Changed

- The media player entity is now using the standby state if the projector reports it which is usually when it gets powered off
  - The remote entity is still using on and off as states as these entity types don't support the standby state
- Setting default health status poller interval to 0 if running on the remote
- Moved ip address format validation from internal logic to integration api regex validation
- When sending raw ADCP commands through the remote entity all quotes are now automatically converted to correct straight double quotes (") that are accepted by the adcp protocol

## [1.5.0] - 2026-02-28

### ⚠️ Known issue

- If random sensor and/or select entities are suddenly shown as unavailable after a restart please run the setup for the affected device again without changing anything. For Docker setups you can also stop and restart the integration.

### ⚠️ Breaking

- This update requires firmware 2.8.3 or newer. Otherwise a timeout occurs when opening the available entities list. This issue will be fixed with the next ucapi library update
- Removed video signal infos from media player playback attributes as sensors can be added as widgets to activities since firmware 2.7.2. Please use the video sensor instead
- If you are running the integration externally (e.g. Docker) you need to delete config.json and run the setup again
  - Don't panic: No entity ids have been changed!
- Renamed `UPDATE_SETTING_SENS` simple command to `UPDATE_ALL_SENSORS` as it now updates all sensors and not only some of them
  - This requires re-mapping this command in activities and macros

### Added

- Added 20 select entities (if the setting is supported by your model):
  - This needs firmware 2.8.3 or never
  - Available and current options will be updated when the projector is powered on or off, the input is changed, picture is muted muted or when a send command/send command sequence command from the remote entity has been received
    - Use the `UPDATE_SELECT_OPTION` simple command to update all sensors manually
- Added sensors for input and laser/iris brightness
  - Iris brightness has not been tested with a supported model. Therefore the value shown by the sensor may not match the one in the projector menu. Please report any issues with the iris brightness sensor so these can be fixed
- Added simple commands for iris brightness and contrast/dynamic HDR enhancer
  - Iris brightness has not been tested with a supported model. Therefore the up/down intervals might be too big/small. Currently it uses the same scale and interval as laser brightness. Please report any issues with the iris brightness command so these can be fixed

### Fixed

- Fixed remote entity power state not updating
- Fixed pictures mode button positions on remote user interface page
- Fixed device class of binary sensors

### Changed

- Internal code cleanup, simplification and type-safe measurements
- Removed entity ids and names from config file and generate them at startup to prevent large configuration files
- Updated ucapi Python library to 0.5.2
- Updated UC r2-pyinstaller image in build workflow to 3.11.13-0.5.0
- Updated upload/download build actions

## [1.4.1] - 2026-01-24

### Fixed

- Fixed an issue where some sensors are shown as unavailable after a restart of the integration/remote

### Changed

- Improved log level filters when running under systemd like on the remote

### Added

- Added sensors for gamma, color space and color temperature
  - These sensors will be updated either with the global `UPDATE_SETTING_SENS` simple command or if a send command/send command sequence command has been received which allows you to send raw ADCP commands like changing these settings. There are no dedicated simple commands to change gamma, color space and temperature

## [1.4.0] - 2026-01-05

### Added

- Added 15 setting sensors for almost all settings
  - Please power on the projector during setup as most sensor values can't be retrieved when the device is powered off
    - Otherwise the sensor value will be shown as temporarily unavailable and updated once the projector is powered on
    - You can also manually update all setting sensors at once with a dedicated simple command
  - If a setting is not supported by the projector model the corresponding sensor is not added as available entity
  - Sensors for laser dimming and lens control are not included as their current values can't be polled through ADCP
- Added missing HDR mode commands for HDR10, HDR Reference and HLG
- Added missing Picture Preset commands for User 1-3
- Added debug log messages for websocket connect/disconnect events

### Fixed

- Fixed issue where media player attributes were not updated in some situations ([#3](https://github.com/kennymc-c/ucr-integration-sonyADCP/issues/3))

### Changed

- Updated GitHub actions in build workflow
- Updated UC Python library to 0.5.1

## [1.3.1] - 2025-11-10

### Fixed

- Fixed non working status update of the remote entity
- Fixed wrong status update when using the toggle command

### Changed

- Updated UC Python library to 0.3.2
- Updated pyinstaller build image to 3.11.13-0.4.0

## [1.3.0] - 2025-08-20

### Breaking Changes

- Changed the default remote entity name and the entity id for the light source timer sensor
  - Please re-run the setup when running as an external integration (e.g. via Docker)

### Fixed

- Fixed a timeout while sending an on/off/toggle command ([#2](https://github.com/kennymc-c/ucr-integration-sonyADCP/issues/2))
- Fixed handling of non supported query commands used for the video signal sensor/media playback attributes
- Fixed wrong English sensor names

### Changed

- Improved handling of updating attributes for entities that have not been added as configured entities

## [1.2.0] - 2025-07-21

### Fixed

- Fixed wrong mapping of dynamic light control limited command in remote entity

### Added

- Added a video signal sensor that shows the current resolution, framerate, dynamic range format, color space, color format and 2D/3D status
  - Video signal data is automatically updated when the projector or video muting is turned on or off and when the input is changed
- Added video signal infos (see above) as media playback attributes (artist and title) to show them in activities within the media widget as sensors can't be added to activities
  - If you tap on the refresh icon in the media widget the data is updated
- Added a projector temperature and a system status sensor to show error and warning messages
  - The sensor will only be added as available entity if your model can provide temperature data
  - All health sensors (light source timer, temperature and error/warning) will automatically be updated by the health status poller (see below) and when the projector is turned on or off
- Added simple commands to manually update video signal infos and all health status sensors (light source timer, temperature and error/warning) in both sensors and media playback attributes
  - This can be used in macros or command sequences together with commands of your media playback devices where the video signal may get changed or updated (e.g. play, pause, enter/select)

### Changed

- Renamed the light source timer poller task to health status poller task because it now also polls temperature, error and warning messages

## [1.1.2] - 2025-06-06

### Changed

- Updated ucapi dependency to 0.3.1

### Fixed

- Fixed non working picture position save commands

## [1.1.1] - 2025-04-25

### Fixed

- Fixed missing MODE_HDR_TONEMAP_3 simple command due to a duplicated command name for mode 2

### Changed

- Updated pyinstaller build image to r2-pyinstaller:3.11.12-0.3.0
- Updated dependencies

## [1.1.0] - 2025-04-19

### Breaking Changes

- The integration now support multiple devices. As the configuration file format has changed existing installations have to be reconfigured

### Added

- Added picture position save commands

### Fixed

- Fixed select source command in media player entity not working
- Shortened or renamed some simple commands that exceeded the 20 character limit

## [1.0.0] - 2025-04-05

First release

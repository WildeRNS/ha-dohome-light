# Changelog

All notable changes to this project are documented in this file.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project uses [Semantic Versioning](https://semver.org/).

## [2.0.7] - 2026-12-31

### Fixed

- **The YAML guard blocked the migration it was meant to guide.** After removing the `light:` entry and restarting, the registry entry of the bulb is still there, so `already_configured_in_yaml` fired even though nothing was configured in YAML any more — the migration path a UI user needs was closed. The guard now aborts only while the entity is live; a `restored` placeholder passes and Home Assistant adopts the registry entry, keeping the entity ID, name and area.

## [2.0.6] - 2026-12-31

### Fixed

- **The setup form could fail on a single lost UDP packet.** `_probe` sent one ping and one state request; UDP drops packets, so a working bulb occasionally produced "Failed to reach the bulb" — seen live while adding a lamp that was answering Home Assistant a second earlier. The probe now retries once before giving up.

## [2.0.5] - 2026-12-31

### Fixed

- **The YAML entity lost its registry identity.** 2.0.3 dropped `unique_id` along with `device_info` — too much: without it the entity has no registry entry, so it cannot be renamed, gets no area, and when the old entry lingers the platform lands on `light.dohome_bulb_1_2` instead of `light.dohome_bulb_1`, which breaks every group and automation pointing at the old entity ID. `unique_id` (`dohome_<sid>`) is back for YAML; only `device_info` stays exclusive to config entries.

### Added

- Adding a bulb through the UI that is still configured in YAML now aborts with a clear message naming the YAML entity, instead of creating an entity that Home Assistant drops as a duplicate unique ID.

## [2.0.4] - 2026-12-31

### Fixed

- **The entity state lagged behind the bulb.** With `should_poll = False` the platform only publishes a state on its own timer, so after `light.turn_on` / `light.turn_off` the entity kept reporting the old value for up to `scan_interval` (30 s by default). A second button press, an Adaptive Lighting intercept or any automation reading the entity saw a stale state. A command now publishes the state immediately and reads the bulb back 0.4 s later for the real brightness and colour temperature.

## [2.0.3] - 2026-12-31

### Fixed

- **A YAML light lost its friendly name once the same bulb was also added through the UI.** The YAML entity registered a device (via `device_info`) under the same identifier as the config entry, so the entry took over that device; removing the entry deleted it and left the YAML entity nameless (`friendly_name: null`). YAML entities are now plain entities again: no device registry entry, no `unique_id`, an explicit name. Only config entries create a device page.

### Changed

- `has_entity_name` and the device registry entry are reserved for UI (config entry) setups.

## [2.0.2] - 2026-12-31

### Fixed

- **YAML setups did not load on Home Assistant 2026.12.** `scan_interval` was validated as a plain number, but Home Assistant hands that value to `EntityPlatform`, which calls `.total_seconds()` on it. The platform raised `AttributeError: 'int' object has no attribute 'total_seconds'` and every bulb configured in YAML stayed `unavailable`. `scan_interval` is now validated with `cv.time_period`, so it yields a `timedelta`, and the entity clamps the result to 5–600 s.

### Changed

- `scan_interval` in YAML accepts seconds (`30`), `HH:MM:SS` (`"00:01:00"`) or a dict (`{seconds: 60}`).

## [2.0.1] - 2026-12-31

First public release.

### Added

- Config flow: add a bulb from the UI with host, port, name and an optional SID. The connection is verified with a UDP ping before the entry is created.
- Options flow: change host, port, name and the poll interval (5–600 s) later on; the entry reloads automatically.
- Device registry entry per bulb, with the model reported by the device (`DT-WYRGB_W600`) and firmware when available.
- Configurable poll interval for YAML setups (`scan_interval`).
- Brand images (`brand/icon.png`, `logo.png` and dark variants).
- English and Ukrainian translations.

### Changed

- Control commands (`cmd=6`) are fire-and-forget with a 50 ms drain instead of waiting for the full 1 s socket timeout. One state read dropped from ~1.02 s to ~0.01 s; a group toggle of two bulbs (intercepted by Adaptive Lighting) from 4.0–6.4 s to 0.13–0.17 s.
- State reads (`cmd=25`) return as soon as the reply arrives instead of draining the socket up to the timeout.
- Polling moved from the platform to a per-entity timer, so the interval can differ per bulb.
- The light entity uses `has_entity_name`, so its name follows the device name.
- Manifest: `codeowners`, `documentation`, `issue_tracker`, `categories` (`lighting.bulbs_lamps`), `connectivity` (`network`), `integration_type: device`, `config_flow: true`.

### Fixed

- A second button press could "turn on" a light that was already on, because the service call blocked for several seconds and the group state was still reported as `off`.

## [1.0.0] - 2026-11-13

### Added

- Initial YAML-only version: `platform: dohome_light` with host, port, name and optional SID.
- On/off, brightness, colour temperature (2700–6500 K) and RGB over UDP `cmd=6` / `cmd=25`.

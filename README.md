![hassfest and HACS validation](https://github.com/WildeRNS/ha-dohome-light/actions/workflows/validate.yml/badge.svg)
![release](https://img.shields.io/github/v/release/WildeRNS/ha-dohome-light)
![license](https://img.shields.io/github/license/WildeRNS/ha-dohome-light)

# DoHome Light for Home Assistant

A fully local integration for **DoHome Wi-Fi bulbs** (the `WYRGB` / RGB + CCT family, e.g. `DT-WYRGB_W600`).
No cloud, no vendor app, no Python dependencies — the integration talks to the bulb directly over UDP on port 6091.

[![Open your Home Assistant instance and open a repository inside the Home Assistant Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=WildeRNS&repository=ha-dohome-light&category=integration)
[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=dohome_light)

## Features

- **Local polling** — state is read from the bulb over UDP (`cmd=25`), nothing goes through the vendor cloud.
- **On / off, brightness, colour temperature (2700–6500 K) and RGB** — exposed as one `light` entity with the right colour modes.
- **UI setup** — add a bulb from *Settings → Devices & services*, no YAML required.
- **Options flow** — change the IP address, port, name and the poll interval later on, without editing files.
- **YAML setup still supported** — existing `platform: dohome_light` configuration keeps working.
- **Device registry** — the bulb gets a device page with its model (`DT-WYRGB_W600`) and a configurable name.
- **Fast** — control commands are fire-and-forget (see [Performance](#performance)), so a group of two bulbs reacts in ~0.1 s instead of several seconds.
- **Works well with Adaptive Lighting** — colour temperature limits match the hardware (2700–6500 K), so no out-of-range requests.

### Tested with

| Hardware | Notes |
|---|---|
| `DT-WYRGB_W600` | RGB + CCT E27 bulb, firmware as shipped. Report other models that work. |

The protocol is the one used by the SmartArduino/DoHome app (see [SmartArduino/DoHome](https://github.com/SmartArduino/DoHome) for the vendor sources).

## Installation

### Home Assistant Marketplace / HACS

1. Add this repository as a custom repository:
   - **Marketplace (2026.11+)**: *Settings → Marketplace → Custom repositories → Add* — put `https://github.com/WildeRNS/ha-dohome-light` in the URL field, category **Integration**.
   - **HACS**: *HACS → Integrations → ⋮ → Custom repositories*, same URL, category **Integration**.
2. Install **DoHome Light** and restart Home Assistant.
3. Go to *Settings → Devices & services → Add integration → DoHome Light*.

### Manual

Copy the `custom_components/dohome_light` folder to your Home Assistant `config/custom_components/` directory and restart Home Assistant.

## Configuration

### Through the UI (recommended)

*Settings → Devices & services → Add integration → DoHome Light*

| Field | Description |
|---|---|
| **Host** | IP address of the bulb, e.g. `192.168.1.50`. Give the bulb a static lease in your router — the integration follows the IP, and a new DHCP lease breaks it (fix it later in the options). |
| **Port** | UDP port, `6091` by default. |
| **Name** | Name of the light and its device. |
| **SID** | Optional. The last four characters of the bulb device name. Leave it empty: the integration detects it with a UDP ping and validates the connection before creating the entry. |

### Through YAML

```yaml
light:
  - platform: dohome_light
    host: 192.168.1.50
    name: Hallway bulb
    # port: 6091          # optional
    # sid: 6aa4           # optional, detected automatically
    # scan_interval: 30   # optional: seconds, "00:00:30" or {seconds: 30}; clamped to 5-600
```

> Pick **either** the UI or YAML for a given bulb — not both, or you end up with two entities driving one lamp.
>
> YAML entries stay plain entities (no device page, no `unique_id`), exactly like a classic platform. Only UI entries create a device in the device registry, which is what the Marketplace listing and the device page need.
>
> Migrating from YAML to the UI: delete the `light:` entry for that bulb, restart, then add it under *Settings → Devices & services → Add integration*. The migrated entity keeps its entity ID, name and area, because Home Assistant adopts the existing registry entry.
>
> **One cleanup step:** a YAML-era entity often has an area set on the entity *itself*. A UI entity is the main entity of its device, so an area of its own contradicts the device and Home Assistant raises *"Entity … has an area but no name of its own"*. Open the entity settings and clear the entity's area, keeping it on the device — the light stays in the same area, it just inherits it from the device now.

### Options

*Settings → Devices & services → DoHome Light → Configure*

| Option | Description |
|---|---|
| Host / Port | Connection details, useful after an IP change. |
| Name | Rename the light. |
| Poll interval | How often the state is read, 5–600 s (default 30 s). |

Saving the options reloads the entry, no restart needed.

## Finding the bulb

- **IP address** — check your router's DHCP table, or the vendor app. A static lease is strongly recommended.
- **SID** — the last four characters of the bulb `device_name`, e.g. `Light_6aa4` → `6aa4`. You do not normally need it: the integration detects it with a UDP ping, and a UI entry uses it as the unique ID.

## Performance

DoHome bulbs answer every UDP packet, but waiting for that answer blocks the call. The integration sends control commands (`cmd=6`) *fire-and-forget* and only waits for replies where it needs them (`cmd=25`, state).

Measured on two `DT-WYRGB_W600` bulbs in a light group:

| Operation | Before | After |
|---|---|---|
| One state read | 1.01–1.04 s | 0.002–0.016 s |
| Group toggle (2 bulbs, intercepted by Adaptive Lighting) | 4.0–6.4 s | 0.13–0.17 s |

That difference matters for button automations: while a slow call was running, the group state still reported the old value, so a second press could "turn on" instead of "turn off".

## Troubleshooting

**The light is unavailable.** The bulb is only polled over UDP; the entity goes `unavailable` after two consecutive failed polls. Check that the IP is still correct (DHCP!), that the bulb is powered, and that Home Assistant and the bulb are on the same network (UDP 6091, no VLAN isolation).

**"Failed to reach the bulb" while adding it.** A UDP ping to `<host>:6091` gets no answer. Verify the address, disable client isolation on the Wi-Fi network, and make sure no other tool (the vendor app) holds the bulb.

**Enable debug logging:**

```yaml
logger:
  default: warning
  logs:
    custom_components.dohome_light: debug
```

**Colour temperature.** The bulbs support 2700–6500 K. Anything outside that range is clamped by Home Assistant, so keep `min_color_temp` in tools such as Adaptive Lighting at 2700 K or above.

## How it works

The bulb speaks a small JSON-over-UDP protocol:

| Command | Purpose |
|---|---|
| `cmd=ping` | Returns `device_name`, `device_id`, firmware and the SID. |
| `cmd=25` | Returns the current state: `r`, `g`, `b`, `w`, `m`, each `0..5000`; all zeros means off. |
| `cmd=6` | Sets `r`, `g`, `b`, `w`, `m` (`0..5000`). Colour temperature is the `w`/`m` mix: `w + m` is the brightness and the `w / (w + m)` ratio is the colour temperature. |

Requests look like `cmd=ctrl&devices={[<sid>]}&op={"cmd":25}` and are sent to the bulb's UDP port.

## Support

Open an [issue](https://github.com/WildeRNS/ha-dohome-light/issues) with your bulb model (the `device_name` from a debug log helps) and the relevant log lines.

## License

[MIT](LICENSE). Not affiliated with DoHome or SmartArduino; the protocol documentation in [SmartArduino/DoHome](https://github.com/SmartArduino/DoHome) was used as a reference.

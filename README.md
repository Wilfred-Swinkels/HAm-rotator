*[Lees dit in het Nederlands](README.nl.md)*
*[Stap-voor-stap handleiding (NL)](https://htmlpreview.github.io/?https://raw.githubusercontent.com/Wilfred-Swinkels/HAm-rotator/main/docs/setup.nl.html)*

<p align="center"><img src="assets/logo.png" width="140" alt="HAm-rotator logo"></p>

# HAm-rotator for Home Assistant

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://github.com/hacs/integration)

Made by [ON4NDO](https://www.qrz.com/db/ON4NDO).

Control your ham radio antenna rotator from Home Assistant with a
colorful, interactive azimuthal world map: click anywhere on the map and
the antenna rotator turns straight to that bearing. Talks directly to a
Yaesu GS-232(B)-compatible controller, to [PstRotator](https://www.qsl.net/yo3dmu/index_Page346.htm)
(YO3DMU), to Hamlib rotctld, or to a custom command of your own.

<p align="center"><img src="assets/card-screenshot.png" width="420" alt="HAm-rotator card showing the azimuthal world map, preset buttons and azimuth readout"></p>

See the [step by step configuration](https://htmlpreview.github.io/?https://raw.githubusercontent.com/Wilfred-Swinkels/HAm-rotator/main/docs/setup.html) guide for a full walkthrough, from creating the entity to adding the card to your dashboard.

## What's included

- **Backend integration** that creates a `number` entity for the commanded
  azimuth. Every change (from the map, the HA UI, a service call, or an
  automation) is forwarded to the rotor controller over the network.
- **Lovelace card** (`ham-rotator-card`) with an **azimuthal-equidistant
  world map** centered on your HA home location. This projection was
  chosen deliberately instead of a plain Mercator world map: the angle of
  every point on the map relative to the center is *exactly* the true
  compass bearing (great-circle bearing) — precisely what a rotator needs.
  - Click anywhere on the map, or press and hold the line and drag it
    around → the rotator follows that direction.
  - `+5°` / `−5°` buttons (step size configurable) for fine adjustment, and
    zoom in/out buttons above them (the full-world view is the maximum
    zoom-out level).
  - Every country rendered in its own color (a deterministic palette, so
    colors stay stable across reloads), plus distance rings and a compass
    rose with N/E/S/W. Set `land_color` to force every country to the same
    flat color instead.
  - Home location configurable via a **QTH locator** (e.g. `JO21QE`),
    manual coordinates, or automatically from Home Assistant's own home
    location.
  - Card text follows Home Assistant's own language (English/Dutch for
    now, falling back to English).
- **Storm position**: configure an azimuth and a wind speed sensor +
  threshold, and the antenna automatically turns to that azimuth once wind
  speed crosses the threshold. A **Storm** button also appears on the card
  for turning to it manually at any time.
- **Live position + beam triangle**: when using a protocol that supports
  reading the position back (native PstRotator UDP, rotctld, or Yaesu
  GS-232), the integration queries the rotor's *actual* antenna position
  (not just the commanded target) every 0.5s while it's moving, continuing
  for 15s after it settles before dropping back to an idle poll. The card
  draws a transparent triangle for the antenna's beamwidth — apex at the
  home location, centered on the real position — that fades out once
  polling goes idle. Configure the beamwidth directly, or enter the
  antenna's gain (dBi) to have it calculated automatically.

## Installation via HACS

HAm-rotator is in the HACS default repository list, so in most cases:

1. HACS → search for **HAm-rotator** and install it.
2. Restart Home Assistant.
3. **Settings → Devices & services → Add integration → HAm-rotator**.

Not showing up in search yet (freshly added, or your HACS cache is stale)?
Add it manually as a custom repository instead:

1. HACS → top-right **⋮** → **Custom repositories**.
2. Add this repository URL, category **Integration**.
3. Continue from step 1 above.

## Multiple rotors (remote stations)

Each integration entry controls one rotor and comes with its own
entities, wind sensors, and storm settings — fully independent of any
others. Add the integration again (Settings → Devices & services → Add
integration → HAm-rotator) once per rotor, each with its own host/port
and **Antenna name** (top of the Connection options, defaults to
"Antenna 1" if left blank), and you get a separate card and wind-direction
arrow per antenna. Handy if you run several masts, or remote stations
that each have their own weather station.

<p align="center"><img src="assets/multi-rotor-setup.png" width="700" alt="Four HAm-rotator cards side by side, each with its own antenna name, plus a Shack remote panel"></p>

I haven't been able to test this with real multi-rotor hardware myself
(I only have the one rotor here) — the screenshot above uses four cards
pointed at the same test entity, just to check the layout and the
**Antenna name** labels. If you actually run more than one rotor or wind
sensor, I'd genuinely like to hear how it goes — [open an issue](https://github.com/Wilfred-Swinkels/HAm-rotator/issues)
with your feedback.

## Configuring your rotor controller

Four protocols are available under **Protocol** when setting up the
integration (and later in its options):

- **Yaesu GS-232(B)** — talks directly to a rotor controller that speaks
  this protocol natively (for example an Arco controller), over TCP.
  Typically port `4533`, but check your controller's manual. No extra
  software needed in between — this is the simplest setup if your
  hardware supports it.
- **PstRotator native UDP** (default, port `12000`) — sends
  [PstRotator](https://www.qsl.net/yo3dmu/index_Page346.htm)'s own UDP
  command (`<PST><AZIMUTH>123</AZIMUTH></PST>`), the input PstRotator
  listens for out of the box. Note the IP address of the PC running
  PstRotator and enter that as the host.
- **Hamlib rotctld-compatible** — if you enabled PstRotator's "Hamlib Net
  rotctl" interface (Settings → Rotor interfacing), typically on port
  `4533`, or any other rotctld-compatible daemon.
- **Custom text command** — set your own command template, using `{az}` as
  a placeholder for the azimuth, for example:

  ```
  AZ{az:.1f}\n
  ```

## Home location (map center)

The center of the map — and therefore the zero reference for every
computed bearing — is determined in this order of priority:

1. A **QTH locator** (Maidenhead grid square, e.g. `JO21` or, more
   precisely, `JO21QE`), entered during setup or via the integration's
   options. This is the recommended approach: more precise than a country,
   and the notation amateur radio operators already use.
2. Manual **latitude/longitude**, also via the integration's options, for
   anyone who prefers plain coordinates.
3. Otherwise, automatically, Home Assistant's own **home location** (as
   set under **Settings → System → General**).

This location is passed to the card automatically via the `number` entity
— you don't need to change anything in the card configuration itself,
unless you deliberately want to override it (see `home_latitude` /
`home_longitude` below).

## Wind alarm with a weather station

Open the integration's options and pick **Wind alarm with weather
station**. Choose your weather station; the wind sensors are found
automatically and shown for you to check. No helpers or automations needed.

- **Gusts are preferred.** The antenna turns when gusts average above the
  first limit over 10 minutes, so a single gust doesn't move it. One gust
  above the second limit turns it immediately, because a squall comes too
  fast to wait for.
- **Only wind speed?** Wind speed reads much lower than gusts in the same
  weather. The gusts are then estimated on the high side (2.2 times the
  wind speed on average, 1.5 times for peaks) and averaged over half the
  time, so the alarm comes sooner.
- **No nervous turning.** The alarm ends after 30 minutes with the average
  below 80% of the limit. During the alarm the antenna only turns again if
  the wind shifts by more than 15°. These values are under **Wind alarm -
  advanced**.
- If the wind sensor drops out during an alarm, the alarm stays on.

The default limits (25 and 45 km/h) are a starting point. The right values
depend on your antenna, your mast and how sheltered the weather station is.

## Storm position (single sensor)

This is the simpler alarm without a weather station: it reacts to every
reading above the threshold. It is only offered while no weather station is
chosen.

Open the integration's options (**Settings → Devices & services →
HAm-rotator → ⋮ → Options**) and pick **Wind alarm with a single sensor** from the menu:

- **Storm position azimuth** — fixed fallback: where the antenna turns to
  if no wind direction sensor is configured (below).
- **Wind speed sensor** — pick any `sensor` entity that reports wind speed
  (e.g. from a local weather station integration).
- **Wind threshold** — once the sensor's value goes above this, the
  antenna turns automatically (in whatever unit that sensor reports in).
- **Wind direction sensor (realtime)** — optional; if set, the card draws
  an arrow on the compass rose showing live wind direction (straddling the
  outer ring, pointing inward), turning red once the wind threshold above
  is crossed.
- **Wind direction sensor (averaged)** — optional; if set, this takes
  priority over the fixed storm azimuth once the wind threshold is
  crossed: the antenna turns to track the wind instead of a static value.
  An averaged sensor is recommended here (rather than the realtime one)
  so a single gust doesn't send the antenna chasing it — point this at
  your weather station's own 10-minute average if it has one, or at the
  sensor created below.
- **Also create an averaged wind direction sensor over N minutes** —
  optional; enter any window in minutes and the integration computes it
  itself from the realtime wind direction sensor above (a proper
  circular/vector average, weighted by wind speed if that sensor is set,
  not a naive mean that breaks across the 0°/360° boundary). Becomes a
  regular sensor entity you can point the option above at, graph, or use
  elsewhere. Also shown on the card as a second (green, red once alerted)
  arrow next to the realtime one.
- **Storm turn direction** — when turning to track the wind, either turn
  straight into the wind, or perpendicular to it.

Leave the wind speed sensor empty to turn this off entirely. Either way,
the **Storm** button on the card always lets you turn to the fixed storm
azimuth by hand.

## Antenna beamwidth and live position

Pick **Antenna** from the same options menu to configure:

- **Beamwidth** — the antenna's -3dB beamwidth in degrees, entered
  directly, *or*
- **Antenna gain (dBi)** — if set, the beamwidth is calculated from this
  instead (Kraus' approximation for a symmetric beam: `θ ≈ √(41253 / G)`).
  This is a rule-of-thumb figure, not exact for any specific antenna
  design. Gain takes priority over a manually entered beamwidth.

With either set, the card draws a semi-transparent triangle representing
the antenna's beam, apex at the home location.

This only works with protocols that support reading the position back:
native PstRotator UDP, rotctld, and Yaesu GS-232(B) — not the custom text
command protocol, which is send-only. For native UDP, PstRotator's manual
documents `<PST>AZ?</PST>` as the position query, answered as `AZ:xxx.x`
on UDP port + 1 (e.g. 12001 for the default port 12000). The integration
polls this every 0.5s while the antenna is moving, keeps polling for 15s
after it settles, then drops back to an idle poll until the next command
or a detected (e.g. manual) movement. The beam triangle fades out while
idle and back in once tracking resumes.

## Adding the card to your dashboard

After installation the card is automatically registered as a Lovelace
resource. Easiest way to add it: edit your dashboard, **+ Add card**,
search for **"HAm-rotator"** (or "rotator") under **By card** — it shows
a live preview and, if you only have one rotor set up, auto-fills the
right entity for you.

Prefer YAML? Switch the card editor to "Edit in YAML", or add a card
directly:

```yaml
type: custom:ham-rotator-card
entity: number.ham_rotator_azimuth
step: 5
```

(`title` is optional — leave it out, as above, to keep the header free for
just the Storm button and the azimuth readout.)

Optional configuration options:

| Option | Description | Default |
|---|---|---|
| `entity` | **(required)** The integration's `number` entity | — |
| `title` | Title shown above the card | *(none)* |
| `antenna_name` | Label shown to the left of the azimuth readout -- override for just this card; normally set once in the integration's Connection options (see below) so it applies everywhere | *(from the integration, or "Antenna 1")* |
| `step` | Step size of the +/− buttons | `5` |
| `home_latitude` / `home_longitude` | Override the location from the integration/HA | see "Home location" above |
| `land_color` | Force every country to this one flat color instead of the per-country palette | *(per-country palette)* |
| `land_stroke`, `ocean_from`, `ocean_to`, `line_color` | Customize other colors | see `ham-rotator-card.js` |

If the card doesn't appear automatically in the resource list, add it
manually via **Settings → Dashboards → Resources**:

- URL: `/ham_rotator_files/ham-rotator-card.js`
- Type: JavaScript module

## Services / automations

The integration uses the standard `number.set_value` service, so you can
drive the azimuth directly from automations too:

```yaml
action: number.set_value
target:
  entity_id: number.ham_rotator_azimuth
data:
  value: 123.4
```

## Map data

The world data (continents) comes from [Natural Earth](https://www.naturalearthdata.com/)
(110m resolution, public domain) and is bundled locally — no external data
is fetched at runtime.

## Troubleshooting

`tools/pstrotator_query_test.py` is a standalone script (stdlib only) that
sends the position query the PstRotator software expects and prints
exactly what comes back, useful for checking connectivity/firewalls
independently of Home Assistant:

```
python3 tools/pstrotator_query_test.py <pstrotator-host> [port]
```

## Branding

The integration ships its own icon/logo in `custom_components/ham_rotator/brand/`
(`icon.png`, `icon@2x.png`, `logo.png`, `logo@2x.png`). Since Home Assistant
2026.3, local brand images like these are picked up automatically and take
priority over the [home-assistant/brands](https://github.com/home-assistant/brands)
CDN — no separate submission needed.

## License

MIT, see [LICENSE](LICENSE).

<div align="center">

<img src="brand/adventurelog.png" alt="AdventureLog logo" width="110" />

# Karl's AdventureLog

**A self-hosted diary for hikes, climbs and travels.**

A personal fork of [AdventureLog](https://github.com/seanmorley15/AdventureLog) that adds Garmin sync, photos on the trail, multi-day epics, a climbing logbook and a summit log.

[What this fork adds](#what-this-fork-adds) · [Run it](#run-it) · [What comes from AdventureLog](#what-comes-from-adventurelog) · [Credits](#credits-and-license)

</div>

## What this fork adds

|     | Feature | What you get |
| --- | --- | --- |
| 🥾 | **Activity diary** | Every hike, run, ride and climb in one list, with totals, search and filters. Drop in any number of GPX, FIT, TCX, KML or KMZ files: each makes its own place and visit, and a recording you already have is not added twice. |
| ⌚ | **Garmin Connect sync** | New activities arrive every hour, through Garmin's own Personal API. You choose the start date and the kinds of sport. |
| 🏔️ | **Epics** | Group activities of any sport and over any number of days into one adventure, with one map, one set of charts and all its photos. Each day has its color, and can be looked at alone. |
| 📸 | **Photos on the trail** | Finds the Immich photos and videos taken during an activity and puts them where they were taken. Photos without a location can be placed by hand, on the map. |
| 🖥️ | **Presentation mode** | The map in full screen, with the charts folded into a corner. Move along the trail to see what you photographed there, in a window you can move, resize, pin, and page through with the arrow keys or the wheel. |
| 📈 | **Charts that read at a glance** | Elevation, heart rate in five zones with the time in each, and speed, in step with the map. |
| 🧗 | **Climbing** | Crags with sectors and routes, topos (photos of the wall with the routes drawn on them), ascents, projects and statistics. French grades by default; UIAA, YDS and others are accepted. |
| ⛰️ | **Peaks** | A summit log. It finds the peaks a recording went over, and can look them up on OpenStreetMap. |
| 🖼️ | **Cover photos** | Choose the photo an activity, a place or an epic is shown with. |
| 🤖 | **For AI assistants** | An [MCP server](mcp/README.md) with 64 tools, for any assistant that speaks the open standard. Each API key can read, also add and change, or do everything. |

There are smaller things too: a start and finish sign on every track, a heart rate maximum and photo size in the preferences, and backups that hold all of the above.

## Run it

You need Linux with Docker.

```bash
git clone -b development https://github.com/lkarltv/KarlsAdventureLog.git
cd KarlsAdventureLog/deploy
cp .env.example .env      # then set POSTGRES_PASSWORD in it
docker compose up -d --build
```

Open <http://localhost:8015> and sign in as `admin`. The password is printed once:

```bash
docker compose logs app | grep -A3 "Admin username"
```

[`deploy/README.md`](deploy/README.md) covers other devices on your network, TrueNAS SCALE and HexOS, and updating.

> The one-line installer and the images in AdventureLog's own documentation install the original, without the features above.

**Then connect what you use**, under **Settings > Integrations**:

- **Immich**: the address of your server and an API key.
- **Garmin Connect**: a personal API key from Garmin Connect on the web. See [the guide](documentation/docs/configuration/garmin_integration.md).
- **An AI assistant**: make a key under **Settings > Security**, then follow [`mcp/README.md`](mcp/README.md).

## What comes from AdventureLog

Everything else, and it is a lot: places and visits, trip planning day by day, a world map with the countries, regions and cities you have been to, sharing, and printable trip books. Strava, Endurain, Wanderer and Google Maps work as they do there. Its [documentation](https://adventurelog.app) holds for all of that.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="brand/screenshots/map-dark.webp" />
    <img src="brand/screenshots/map-light.webp" alt="World map with the places visited" width="100%" />
  </picture>
  <br />
  <em>The world map, from AdventureLog</em>
</p>

<table>
  <tr>
    <td width="50%" align="center">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="brand/screenshots/trip-dark.webp" />
        <img src="brand/screenshots/trip-light.webp" alt="Trip planner with the days of a trip" width="100%" />
      </picture>
      <br />
      <em>Trip planning</em>
    </td>
    <td width="50%" align="center">
      <picture>
        <source media="(prefers-color-scheme: dark)" srcset="brand/screenshots/world-dark.webp" />
        <img src="brand/screenshots/world-light.webp" alt="Countries visited" width="100%" />
      </picture>
      <br />
      <em>World travel</em>
    </td>
  </tr>
</table>

## About this fork

It is made for one person's use and shared as it is. It branched off AdventureLog's `development`, and the work is on the `development` branch here. Most of it was written with an AI coding agent; [`HANDOFF.md`](HANDOFF.md) says what was built and why, how to run the tests, and what is still open.

Garmin sync and the MCP server have been tested against stand-ins, not yet for long with real accounts. Keep backups (**Settings > Your data**).

Something wrong with a feature listed above? [Open an issue here](https://github.com/lkarltv/KarlsAdventureLog/issues), not at AdventureLog.

## Credits and license

AdventureLog is made by [Sean Morley](https://seanmorley.com) and its [contributors](https://github.com/seanmorley15/AdventureLog/graphs/contributors). If it is useful to you, [support the original project](https://seanmorley.com/sponsor).

- Logo by [jacobaulin](https://github.com/jacobaulin)
- World geography from [dr5hn/countries-states-cities-database](https://github.com/dr5hn/countries-states-cities-database)
- Peaks and maps from [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors

This fork is not affiliated with AdventureLog, Garmin or Immich. Like the original, it is under the [GNU General Public License v3.0](LICENSE).

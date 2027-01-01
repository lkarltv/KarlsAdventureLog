# Handoff

For whoever works on this next, person or agent. Written on 1 January 2027. `git log` and the pull requests (from #1 on) hold the detail; each pull request text says what changed and why.

## What this is

A fork of AdventureLog (SvelteKit frontend, Django REST + PostGIS backend) that also does what Karl's earlier app "Wanderer" did: a diary of hikes, via ferrata and climbs, with Immich photos on the trail. The **Wanderer integration** in the settings is something else: it came with AdventureLog and talks to wanderer.to.

It branched off upstream's `development`, for its new interface. `development` is also the main branch here.

## What Karl decided

- AdventureLog's own features stay as they are. New things are native to it, not bolted on.
- Immich v4 has to work. Obsidian is dropped. Nothing is migrated from the old app.
- Climbing grades: French by default, others accepted.
- The MCP server belongs to no particular agent. He uses Hermes and may switch.
- It will run on TrueNAS SCALE (with HexOS). For now he tries it in Docker on a Linux machine.
- Epics replaced traverses, and an activity is part of one epic at most.
- No unofficial Garmin login: only Garmin's Personal API.
- He tries things with real data and reports what he sees, often with a screenshot. Explain in plain words and say how to update.

## What was built

| Area                                                    | Where to look                                                                                                          |
| ------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------- |
| Import of GPX, FIT, TCX, KML; makes the place and visit | `backend/server/adventures/services/activity_import.py`, `services/activities/`                                        |
| Activity list and page, charts, map                     | `frontend/src/routes/activities/`, `frontend/src/lib/components/activities/`                                           |
| Presentation mode (map in full screen), photo window    | `TrackMap.svelte`, `trackChart.ts`, `TrackPhotoMarker.svelte`, `shared/FloatingWindow.svelte`, `lib/wheelSteps.ts`     |
| Immich photos on the track, geotag tray                 | `backend/server/integrations/services/track_photos.py`, `frontend/src/routes/photos/`                                  |
| Cover photos                                            | `adventures/services/gallery.py`, `Location.cover_image`, `ImageDisplayModal.svelte`                                   |
| Garmin sync, hourly                                     | `integrations/services/garmin_connect.py` (client), `garmin_sync.py`, `integrations/tasks.py`, `GarminSettings.svelte` |
| Climbing: crags, topos, routes, ascents                 | `backend/server/mountains/`, `frontend/src/routes/climbing/`                                                           |
| Peaks and summit log                                    | `backend/server/mountains/`, `frontend/src/routes/peaks/`                                                              |
| Epics                                                   | `mountains/services/epics.py`, `frontend/src/lib/epics.ts`, `frontend/src/routes/epics/`                               |
| MCP server, 64 tools                                    | `mcp/` (see its README)                                                                                                |
| API keys with scopes `read`, `edit`, `full`             | `backend/server/users/key_scopes.py`                                                                                   |
| Running it at home                                      | `deploy/` (see its README)                                                                                             |

Read `backend/server/ARCHITECTURE.md` before touching the backend and `backend/server/API.md` before adding an endpoint. `lint-imports` enforces the layers. `adventures` must not import `mountains`: it reaches epics only through the relation name `epic_part`, and `mountains` adds itself to backups through `adventures/services/backup/extensions.py`.

## Running it

To use it: `deploy/README.md`. The app is on port 8015, MCP on 8017.

```bash
cd deploy && git pull && docker compose up -d --build
```

## Checks before a pull request

These are what CI runs (`.github/workflows/backend-test.yml`, `frontend-test.yml`, `mcp-test.yml`). The versions there are Python 3.13, Node 22 and pnpm 10.32.1.

Backend, with GDAL installed. The environment variables it needs are in `backend-test.yml`:

```bash
docker compose -f docker/docker-compose.database.yml up -d
cd backend/server
pip install -r requirements-dev.txt          # in a virtual environment
flake8 --config .flake8 . && PYTHONPATH=. lint-imports
python manage.py makemigrations --check --dry-run
python manage.py test --parallel auto
```

Frontend:

```bash
cd frontend
pnpm install --frozen-lockfile
pnpm run lint && pnpm run check && pnpm run test:unit && pnpm run build
pnpm exec playwright install chromium && pnpm run test:component
```

MCP:

```bash
cd mcp && pip install -r requirements.txt pytest pyyaml && python -m pytest
```

**After any change to the API**, regenerate both files and commit them, or CI fails:

```bash
cd backend/server && python manage.py spectacular --file openapi/schema.yaml --validate --fail-on-warn
cd ../../frontend && pnpm run api:types
```

`svelte-check` has 0 errors and 0 warnings. Keep it that way.

CI also runs the end-to-end tests, a compose smoke test and a security scan. A push to `development` builds the images `ghcr.io/lkarltv/karlsadventurelog` and `-mcp`. The workflow "AdventureLog Bot" is switched off here on purpose.

## Traps

- **README.md** is this fork's own, so it conflicts whenever upstream changes theirs: keep ours. Add new features to its table.
- **Texts**: new ones go only into `frontend/src/locales/en.json`. A test fails on keys that are used but missing.
- **MCP tools**: each needs a call in `mcp/tests/test_tools.py`, which is checked against the OpenAPI schema. Keep the tool count in `mcp/README.md` right.
- **Who may see what**: new fields on the user go into `PRIVATE_USER_FIELDS` in `users/serializers.py` unless everyone may see them.
- **Map markers**: a rule gives every marker the same `z-index`. Only the class `map-pin-active` lifts one.
- **The open photo window** follows the cursor in an effect. Several photos can share one spot on the line, so `active` in `TrackMap.svelte` keeps to the one that is open. Without that, stepping back skips photos.
- **Layout**: a map or chart has a fixed width, so a grid around it needs `grid-cols-1` or it does not shrink on a phone.
- **Immich with "Copy Images Locally"**: copies are recognised by `source_url = https://my.immich.app/photos/<id>`. Do not put the user's own server there; a bare host name is not a valid URL to Django.
- **Garmin**: the tests use `integrations/tests/garmin/fake.py`. To try the screens without an account, serve that class over HTTP and set `GARMIN_API_URL`. A key is shown once and lasts a year at most.
- **Background work** needs the Procrastinate worker. The app image starts it; a bare `runserver` does not.
- **Without internet**, two backend tests fail on DNS (`test_https_connects_to_the_checked_address_too`, `test_normalize_server_url_strips_trailing_slash`). They pass in CI.

## Not tried for real yet

- Garmin sync against a real account. Its calls follow what others published about the Personal API. Karl's would be the first real run.
- The MCP server with a real Hermes, and the app on TrueNAS.
- Immich works with Karl's own server.

## Open

1. **Upstream is 11 commits ahead** (fixes to world data updates and visit dates, translations). A trial merge on 1 January 2027 had no conflicts. Offered to Karl, not decided.
2. **Images on GitHub** may still be private. TrueNAS can only download them once he makes both packages public (steps in `deploy/README.md`).
3. Ideas he has heard and not asked for: OpenBeta import for climbing routes, logging without a connection, translations of the new texts, picking an activity's cover by itself (Immich favourites, or the photo nearest the highest point).
4. A Garmin recording without GPS, such as gym climbing, is left out of the sync and listed in the settings. Giving it a place there would be the next step.

## Working with Karl

He decides what is merged; ask, and say in one line what it brings. He merges everything into `development` and updates from there. Before a change to the database, remind him to make a backup in **Settings > Your data**.

# Running it at home

## On a Linux machine with Docker

```bash
git clone -b development https://github.com/lkarltv/KarlsAdventureLog.git
cd KarlsAdventureLog/deploy
cp .env.example .env      # then set POSTGRES_PASSWORD in it
docker compose up -d --build
```

`--build` makes the images from the checkout. Once GitHub has built them, `docker compose pull && docker compose up -d` downloads them instead.

Open <http://localhost:8015>. The first start imports the world's countries and cities, so give it a few minutes. Sign in as `admin`; the password is printed once:

```bash
docker compose logs app | grep -A3 "Admin username"
```

To reach it from other devices, set `SITE_URL` in `.env` to the address they use, for example `http://192.168.1.20:8015`.

## On TrueNAS SCALE or HexOS

1. The image has to be downloadable. After the first **Build fork image** run on GitHub, open your GitHub profile > **Packages** and set **karlsadventurelog** and **karlsadventurelog-mcp** to public under **Package settings**.
2. Make two datasets, one for photos and one for the database.
3. In TrueNAS: **Apps > Discover Apps > Install via YAML**. Paste [`truenas.yaml`](truenas.yaml) and change the values its first lines name.

The admin password is in the app container's log, as above.

## An AI assistant

The `mcp` service lets an assistant such as Hermes read and fill AdventureLog. Make a key for it under **Settings > Security > API keys** (read only, add and change, or everything), then see [`../mcp/README.md`](../mcp/README.md).

## Updating

```bash
docker compose pull && docker compose up -d
```

Take a backup in **Settings** first. A database that a newer version has changed cannot be opened by an older one.

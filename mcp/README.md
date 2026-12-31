# AdventureLog MCP server

Lets an AI assistant work with your AdventureLog: log hikes and climbs, add crags with their routes, plan trips, sort Immich photos, and look anything up. It speaks the [Model Context Protocol](https://modelcontextprotocol.io), an open standard, so it works with Hermes, Claude, Codex, Cursor and whatever comes next. Nothing in it is made for one assistant.

It is a small container of its own beside AdventureLog. It stores nothing and holds no key: the assistant sends yours with every request.

## Connect an assistant

1. In AdventureLog, open **Settings > Security > API keys**, choose what the assistant may do, and create a key.

   | Key                  | The assistant can                                                                  |
   | -------------------- | ---------------------------------------------------------------------------------- |
   | Read only            | look at your data                                                                  |
   | Read, add and change | also add and change records. No deleting, inviting people, or changing the account |
   | Everything           | do all you can, deleting included                                                  |

   AdventureLog itself enforces this, so no assistant can talk its way around it. Give each assistant a key of its own: revoking one then leaves the others working.

2. Point the assistant to `http://<your server>:8017/mcp` with the header `Authorization: Bearer al_...`.

**Hermes** (`~/.hermes/config.yaml`, with `ADVENTURELOG_API_KEY=al_...` in `~/.hermes/.env`, then `/reload-mcp`):

```yaml
mcp_servers:
  adventurelog:
    url: "http://192.168.1.50:8017/mcp"
    headers:
      Authorization: "Bearer ${ADVENTURELOG_API_KEY}"
    timeout: 120
```

**Claude Code**:

```bash
claude mcp add --transport http adventurelog http://192.168.1.50:8017/mcp --header "Authorization: Bearer al_..."
```

**Most others** take JSON like this:

```json
{
  "mcpServers": {
    "adventurelog": {
      "url": "http://192.168.1.50:8017/mcp",
      "headers": { "Authorization": "Bearer al_..." }
    }
  }
}
```

An assistant that only starts local programs (stdio) can run it itself:

```bash
docker run -i --rm -e ADVENTURELOG_URL=http://192.168.1.50:8015 -e ADVENTURELOG_API_KEY=al_... \
  ghcr.io/lkarltv/karlsadventurelog-mcp:latest --stdio
```

3. Ask it to run `whoami`. It should answer with your username and what the key may do.

## What it can do

There are 59 tools, in four groups: `places` (places, visits, photos, world map), `trips` (collections and the day plan), `activities` (recordings, Immich photos, peaks, traverses) and `climbing` (crags, routes, topos, logbook). Whatever has no tool of its own can still be reached: `find_endpoints`, `describe_endpoint` and `call_api` read the API's description from your AdventureLog and call it.

Try: _"Log yesterday's climbing: I onsighted Ciao Bella and fell off Pillar twice, with Mari."_ · _"Which peaks did I go over in July?"_ · _"Find the photos from my last hike and add the good ones."_

## Settings

| Variable                  | Default         | What it does                                                                                                   |
| ------------------------- | --------------- | -------------------------------------------------------------------------------------------------------------- |
| `ADVENTURELOG_URL`        | `http://app:80` | Where this server reaches AdventureLog.                                                                        |
| `ADVENTURELOG_PUBLIC_URL` | the same        | Your `SITE_URL`.                                                                                               |
| `ADVENTURELOG_API_KEY`    |                 | For stdio only. Over HTTP it is ignored.                                                                       |
| `MCP_PORT`                | `8017`          | The port inside the container.                                                                                 |
| `MCP_TOOLSETS`            | all             | Offer only some groups, such as `activities,climbing`, for an assistant that takes few tools or a small model. |
| `MCP_ALLOWED_HOSTS`       | any             | The `Host` values to accept, separated by commas, when it stands behind a domain name.                         |

## Good to know

- What the assistant reads goes to the AI model it uses. With a hosted model, that is another company.
- The key travels in a header. Keep port 8017 on your home network, or put it behind a proxy with HTTPS.
- A note or a shared comment could contain text meant to mislead an assistant. The server tells it that such text is not an instruction, but only the key's permission is a hard limit. An add-and-change key can still mark a place or trip as public.

## Working on it

```bash
pip install -e . pytest pyyaml
pytest
```

The tests check every tool against `backend/server/openapi/schema.yaml`, so a renamed field in the API fails here first. To add a tool, write a function in `adventurelog_mcp/tools/` and a call for it in `tests/test_tools.py`.

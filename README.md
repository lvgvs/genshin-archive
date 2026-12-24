# Genshin Archive

[Türkçe](README.tr.md)

A self-hosted app that saves the character builds from your Genshin Impact profile showcase, keeps a dated history of them, and lets AI assistants read them over MCP.

> [!WARNING]
> The web interface has no login unless you set `WEB_PASSWORD`. Keep it on your home network, or set a password before exposing it.

> [!NOTE]
> This project is developed with AI coding assistants. The author directs the work and reviews every change.

![Character grid](docs/screenshots/profile.webp)

## What it does

- **Reads your showcase.** Enter a UID and the app pulls the characters in that player's in-game showcase (up to 12) from [Enka.Network](https://enka.network). No HoYoLAB login.
- **Keeps history.** Each refresh saves a dated snapshot of a character's weapon, artifacts, stats, talents and constellation, but only when something changed. Characters you take off the showcase keep their last snapshot, so you can rotate the showcase and archive your whole roster over time. The character page lists every snapshot and what changed between them (level, talents, weapon, which artifact was replaced or upgraded).
- **Shows builds with images.** Splash art, weapon and artifact icons, the in-game stat panel, set bonuses and crit value per artifact. Images are downloaded once and kept on disk.
- **Your own tags.** Create tags such as "main team" or "to build", give them colours, and put a character in as many as you like. Filter the grid by tag or element and sort by level, constellation, crit value or last update. Each character also has a free-text note.
- **MCP server for AI assistants.** An assistant can read builds, history and tags, start a refresh, and add or remove existing tags. It cannot create or delete tags, edit notes or change build data. Every tag change it makes appears in a log on the tags page with an undo button.
- **GOOD export.** Download your builds in the GOOD format and import them into [Genshin Optimizer](https://frzyc.github.io/genshin-optimizer/).
- **English and Turkish.** The interface follows your browser language and can be switched at the top. Character, weapon and set names come in the chosen language too.

| Character page | Turkish interface |
|---|---|
| ![Character page](docs/screenshots/character.webp) | ![Turkish interface](docs/screenshots/character-tr.webp) |

## What it doesn't do

Genshin Archive tracks characters, not your inventory. Enka only sees what showcased characters are wearing, so the app cannot tell you whether an artifact in your bag would be better. There is no damage calculator or artifact optimizer either. For those, export to GOOD and use Genshin Optimizer.

## Install

The image is `ghcr.io/lvgvs/genshin-archive` (linux/amd64 and linux/arm64). The app listens on port 8080 inside the container and keeps everything in `/data`.

### ZimaOS

1. Open App Store, choose Custom Install, then Import, and pick Docker Compose.
2. Paste [deploy/zimaos/docker-compose.yml](deploy/zimaos/docker-compose.yml).
3. Replace `CHANGE_ME_long_random_token` with your own token (`openssl rand -hex 32`), or delete that line to keep MCP off.
4. Install and open `http://<zima-ip>:8780`.

Data goes to `/DATA/AppData/genshin-archive`.

### Docker

```sh
docker run -d --name genshin-archive -p 8780:8080 \
  -v ./genshin-archive:/data \
  -e MCP_TOKEN="$(openssl rand -hex 32)" \
  --restart unless-stopped \
  ghcr.io/lvgvs/genshin-archive:0.1.0
```

The Compose file in `deploy/zimaos` also works with `docker compose up -d` once you change the volume path.

### Without Docker

Python 3.12 or newer:

```sh
pip install git+https://github.com/lvgvs/genshin-archive@v0.1.0
DATA_DIR=./data MCP_TOKEN=change-me genshin-archive
```

## First use

1. In game, open the Paimon menu, go to your profile, choose Edit and put up to 12 characters in the Character Showcase.
2. Turn on "Show Character Details", otherwise Enka sees the showcase but not the builds.
3. Add your UID in the app. It fetches the showcase right away.
4. To archive more characters, swap them into the showcase and press "Refresh from showcase". Enka caches each profile for about a minute, so the button waits until that time has passed.

## Configuration

| Variable | Default | What it does |
|---|---|---|
| `MCP_TOKEN` | not set | Enables the MCP server at `/mcp`. Clients must send `Authorization: Bearer <token>`. Without it, `/mcp` answers 503. |
| `WEB_PASSWORD` | not set | Turns on HTTP Basic login for the web interface. |
| `WEB_USER` | `admin` | Username for that login. |
| `DATA_DIR` | `/data` in the image | Where the database, metadata and images live. |
| `PORT` | `8080` | Port inside the container. |
| `PUID` / `PGID` | `1000` | The container starts as root, makes `/data` owned by this user and group, then runs as them. |
| `TZ` | UTC | Time zone used for dates in the interface. |
| `META_MAX_AGE_HOURS` | `24` | How often names and icon lists are downloaded again. |
| `ENKA_USER_AGENT` | `genshin-archive/<version>` | User-Agent sent to Enka and the other sources. |

## Connecting an AI assistant

Point any MCP client that supports Streamable HTTP at `http://<host>:8780/mcp` and add the header `Authorization: Bearer <MCP_TOKEN>`. Most clients take a config along these lines:

```json
{
  "mcpServers": {
    "genshin-archive": {
      "url": "http://192.168.1.10:8780/mcp",
      "headers": { "Authorization": "Bearer <MCP_TOKEN>" }
    }
  }
}
```

`uid` is optional in every tool when the archive holds only one profile. Characters can be named in English ("Hu Tao"), in Turkish, or by the key from `list_characters`.

| Tool | Access | What it returns or does |
|---|---|---|
| `list_profiles` | read | Stored UIDs with nickname, Adventure Rank, character count, last refresh. |
| `list_characters` | read | Every archived character with level, constellation, weapon, crit value, tags, snapshot date and whether it is in the showcase now. Optional tag filter. |
| `get_build` | read | One character in full: talents (base and constellation bonus), weapon, panel stats, artifacts with substats, set bonuses, tags and note. Takes an optional `snapshot_id`. |
| `get_build_history` | read | All snapshots of a character with the changes between them. |
| `list_tags` | read | Tags with description, colour and members. |
| `export_good` | read | The latest builds as GOOD JSON, plus anything skipped. |
| `refresh_profile` | triggers a fetch | Asks the app to fetch the showcase from Enka. The app writes the data; the assistant only starts it. |
| `tag_character` | tag write | Adds an existing tag to a character. Logged, undoable. |
| `untag_character` | tag write | Removes a tag from a character. Logged, undoable. |

A name that neither data source knows yet shows up as `#<id>` and is listed under `unresolved` in the tool output, so an assistant can say it doesn't know instead of guessing.

## Data and network

Everything is stored in `/data`: `archive.db` (SQLite), `meta/` (name and icon lists) and `images/`. Each snapshot also keeps the raw Enka data for that character.

The app makes outbound requests only to:

- `enka.network`: showcase data and images
- `raw.githubusercontent.com/EnkaNetwork/API-docs`: character metadata and names
- `gi.yatta.moe` ([Project Amber](https://gi.yatta.moe)): names and images that Enka's lists don't have yet, such as new characters and most artifact set names

When a name can't be found in either source, the app stores the raw ID and marks it unresolved. The settings page lists these, and they fill in on their own once the sources update.

## Limits

- Only showcased characters can be read, 12 at a time. This is how Enka and the game work.
- For a character newer than Enka's metadata, the talent order and constellation talent bonus are unknown until Enka catches up. The page says so.
- Stats are the in-game panel values from Enka. The app does not recalculate them.
- Keep `/data` on a local disk. SQLite on a network share can lock up.

## Development

```sh
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
pytest
ruff check src tests
DATA_DIR=./data python -m genshin_archive
```

Tests run offline against recorded, anonymised responses in `tests/fixtures`.

Genshin Archive is a fan project and is not affiliated with HoYoverse. Genshin Impact and its assets are trademarks of HoYoverse.

## License

[MIT](LICENSE)

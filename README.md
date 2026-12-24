# Genshin Archive

[Türkçe](README.tr.md)

Genshin Archive saves the character builds from a Genshin Impact profile showcase, keeps a dated history of them and lets AI assistants read them over MCP. It runs as a single Docker container on your own machine.

> [!WARNING]
> The web interface has no login unless you set `WEB_PASSWORD`, and anyone who can open it can also create MCP tokens. Keep it on your home network, or set a password before you expose it.

> [!NOTE]
> This project is developed with AI coding assistants. The author directs the work and reviews every change.

![Character grid](docs/screenshots/profile.webp)

## What it does

You enter a UID and the app reads the characters in that player's in-game showcase (up to 12) from [Enka.Network](https://enka.network). There is no HoYoLAB login.

Each refresh saves a dated snapshot of a character's weapon, artifacts, stats, talents and constellation when any of them changed. Characters you take off the showcase keep their last snapshot, so you can swap characters in and out and archive your whole roster over time. The character page lists every snapshot and what changed between them: level, talents, weapon, and which artifact was replaced or upgraded.

The Traveler gets one record per element, because talents and constellations are separate for each element in game. Weapon and artifacts are shared, so they are only up to date on the element of the Traveler's latest snapshot. The page of any other Traveler element names that element and shows the date its own gear is from.

Refreshing is manual unless you turn on auto refresh for a profile on its page, where you also set the interval (10 minutes or more). New profiles start with `AUTO_REFRESH_MINUTES`, 60 by default.

Builds are shown with splash art, weapon and artifact icons, the main stats, set bonuses and the crit value of each artifact. An "All stats" section below lists every stat Enka reports: HP, ATK and DEF split into base and bonus, plus healing, shield strength, cooldown reduction, all DMG bonuses and all resistances. Images are downloaded once and kept on disk.

You define your own tags, such as "main team" or "to build", each with a colour. A character can have any number of them. The grid filters by tag or element and sorts by level, constellation, crit value or last update. Every character also has a free-text note.

The weapons page lists every weapon your archived characters hold, with the number of copies and who has them.

The MCP server lets an AI assistant read builds, history and tags, start a refresh, and add or remove existing tags. It can't create or delete tags, edit notes or change build data. Each tag change it makes shows up in a log on the tags page, with an undo button.

Builds can be exported in the GOOD format and imported into [Genshin Optimizer](https://frzyc.github.io/genshin-optimizer/), or downloaded as JSON with the full stats of every character. The GOOD export is checked against Genshin Optimizer's own key lists: a character, weapon or artifact set it doesn't know yet is left out and listed, because Genshin Optimizer would reject it or import the artifact as a different set.

The interface comes in English and Turkish. It follows your browser language, and you can switch at the top of the page. Character, weapon, set and stat names follow the chosen language.

| Character page | Turkish interface |
|---|---|
| ![Character page](docs/screenshots/character.webp) | ![Turkish interface](docs/screenshots/character-tr.webp) |

## What it doesn't do

Genshin Archive tracks characters, not your inventory. Enka only sees what showcased characters are wearing, so the app can't tell you whether an artifact in your bag would be better. There is no damage calculator or artifact optimizer. For those, export to GOOD and use Genshin Optimizer.

## Install

The image is `ghcr.io/lvgvs/genshin-archive` for linux/amd64 and linux/arm64. Inside the container the app listens on port 8080 and keeps everything in `/data`.

### Docker Compose

Download [compose.yaml](compose.yaml) and run:

```sh
docker compose up -d
```

Open `http://localhost:8780`. Data is written to `./data` next to the file.

On ZimaOS or CasaOS you can paste the same file into Custom Install → Import → Docker Compose. Change the volume to `/DATA/AppData/genshin-archive:/data` so the data sits with your other apps.

### docker run

```sh
docker run -d --name genshin-archive -p 8780:8080 \
  -v ./genshin-archive:/data \
  --restart unless-stopped \
  ghcr.io/lvgvs/genshin-archive:0.2.0
```

### Without Docker

With Python 3.12 or newer:

```sh
pip install git+https://github.com/lvgvs/genshin-archive@v0.2.0
DATA_DIR=./data genshin-archive
```

## First use

1. In game, open the Paimon menu, go to your profile, choose Edit and put up to 12 characters in the Character Showcase.
2. Turn on "Show Character Details". Without it Enka sees the showcase but not the builds.
3. Add your UID in the app. It fetches the showcase right away.
4. To archive more characters, swap them into the showcase and press "Refresh from showcase". Enka caches each profile for about a minute, and the button stays disabled until that time has passed.

## Configuration

| Variable | Default | What it does |
|---|---|---|
| `WEB_PASSWORD` | not set | Turns on HTTP Basic login for the web interface. |
| `WEB_USER` | `admin` | Username for that login. |
| `DATA_DIR` | `/data` in the image | Where the database, game data and images are stored. |
| `PORT` | `8080` | Port inside the container. |
| `PUID` / `PGID` | `1000` | The container starts as root, gives `/data` to this user and group, then runs as them. |
| `TZ` | UTC | Time zone for dates in the interface. |
| `META_MAX_AGE_HOURS` | `24` | How often names and icon lists are downloaded again. |
| `ENKA_USER_AGENT` | `genshin-archive/<version>` | User-Agent sent to Enka and the other sources. |
| `AUTO_REFRESH_MINUTES` | `60` | Starting auto refresh interval for profiles that haven't set their own. At least 10. |

## Connecting an AI assistant

MCP is closed until you create a token. On the settings page, under MCP access, give the token a name and tick the profiles it may see. The token is shown once; copy it then. Later you can tick or untick profiles, renew the token (the old one stops working at once) or delete it. Profiles you add afterwards aren't given to existing tokens.

![MCP tokens in the settings page](docs/screenshots/settings-mcp.webp)

Then point an MCP client that supports Streamable HTTP at `http://<host>:8780/mcp` with the header `Authorization: Bearer <token>`. Most clients take a config like this:

```json
{
  "mcpServers": {
    "genshin-archive": {
      "url": "http://192.168.1.10:8780/mcp",
      "headers": { "Authorization": "Bearer <token>" }
    }
  }
}
```

Every tool takes an optional `profile`: a UID or the in-game name. When the token sees one profile it can be left out. With several, the assistant gets each profile's UID, name, Adventure Rank and character count and can ask you which one you mean. If two profiles share a name, it uses the UID and tells them apart by those details. Characters can be named in English ("Hu Tao"), in Turkish, or by the key from `list_characters`. The Traveler is named with its element, for example "Traveler (Anemo)"; plain "Traveler" means the element of the latest snapshot.

| Tool | Access | What it returns or does |
|---|---|---|
| `list_profiles` | read | Profiles this token can see: UID, in-game name, Adventure Rank, character count, last refresh and auto refresh. |
| `list_characters` | read | Every archived character with level, constellation, weapon, crit value, tags, whether it's in the showcase now, when it was last seen there and when its build last changed. Optional tag filter. |
| `get_build` | read | One character in full: talents (base and constellation bonus), weapon, every stat Enka reports, artifacts with substats, set bonuses, tags and note. Optional `snapshot_id`. |
| `get_build_history` | read | All snapshots of a character with the changes between them. |
| `list_tags` | read | Tags with description, colour and members. |
| `list_weapons` | read | Weapons on archived characters with the number of copies, owners, level and refinement. |
| `export_good` | read | The latest builds as GOOD JSON, plus anything that was skipped. |
| `refresh_profile` | starts a fetch | Asks the app to fetch the showcase from Enka. The app writes the data; the assistant only starts the fetch. |
| `tag_character` | tag write | Adds an existing tag to a character. Logged and undoable. |
| `untag_character` | tag write | Removes a tag from a character. Logged and undoable. |

A name that neither data source knows yet appears as `#<id>` and is listed under `unresolved` in the tool output, so the assistant can say it doesn't know the item.

## Data and network

Everything lives in `/data`: `archive.db` (SQLite), `meta/` (name and icon lists) and `images/`. Each snapshot also keeps the raw Enka data for that character.

The settings page can download the database as one backup file and restore it later, for example after moving to another machine. Images and name lists aren't in the backup; the app downloads them again.

The app only sends requests to these hosts:

- `enka.network` for showcase data and images
- `raw.githubusercontent.com/EnkaNetwork/API-docs` for character metadata and names
- `gi.yatta.moe` ([Project Amber](https://gi.yatta.moe)) for names and images missing from Enka's lists. New characters and most artifact set names come from here.
- `raw.githubusercontent.com/frzyc/genshin-optimizer` for Genshin Optimizer's key lists, used to check the GOOD export

If neither source has a name, the app stores the raw ID and marks it unresolved. The settings page lists these, and the names fill in once the sources update.

## Limits

- Only showcased characters can be read, 12 at a time. Enka and the game work this way.
- For a character newer than Enka's metadata, talent order and constellation talent bonus stay unknown until Enka updates. The character page says so.
- Stats are the in-game values reported by Enka. The app doesn't recalculate them. A stat Enka leaves out is shown as 0.
- Keep `/data` on a local disk. SQLite on a network share can lock up.

## Development

```sh
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
pytest
ruff check src tests
DATA_DIR=./data python -m genshin_archive
```

Tests run offline against recorded, anonymised responses in `tests/fixtures`. They also check that the English and Turkish interface files have the same keys and placeholders, and that both READMEs have the same headings, tables and code blocks. `tests/test_good.py` checks the GOOD export against Genshin Optimizer's import rules. A weekly workflow runs `scripts/check_good_keys.py`, which compares export keys for every known character, weapon and set with Genshin Optimizer's lists and fails when a spelling differs.

Genshin Archive is a fan project and is not affiliated with HoYoverse. Genshin Impact and its assets are trademarks of HoYoverse.

## License

[MIT](LICENSE)

# Genshin Archive

[Türkçe](README.tr.md)

> [!NOTE]
> This project is developed with AI coding assistants. The author directs the work and reviews every change.

Genshin Archive keeps a dated history of your Genshin Impact account: every build your characters have worn, what changed between them and when, and your artifact, weapon and material inventory. You can browse it in the app, export it to Genshin Optimizer, or connect an AI assistant that reads it and answers questions about your characters. Everything stays on your own machine.

It reads from three sources:

- [Enka.Network](https://enka.network) reads the characters in your in-game showcase, up to 12 at a time, without any login. It refreshes when you ask or on a timer. Each change is saved as a new snapshot, and characters you take off the showcase keep their last one.
- HoYoLAB reads every character on your account at once: level, constellation, talents, weapon, artifacts and stats. This import is experimental.
- A GOOD file from Irminsul, another inventory scanner or Genshin Optimizer adds every artifact, weapon and material in your bag, not only what your characters wear.

With that you can follow each character's build over time, filter your artifacts by slot, set and main stat, compare what levelling a character or weapon takes with the materials you have, tag characters, write notes and export everything to Genshin Optimizer. An assistant connected over MCP reads the same data, searches your artifacts by the substats that matter for a character, compares them with that character's pieces, works out upgrade costs and manages your tags.

There are two ways to run it, with the same app and the same features:

- **Always on, on your server: Docker.** One container on a home server or NAS, reachable from every device at home. It can refresh your showcase around the clock. See [Docker](#docker).
- **Open and close on your computer: Desktop.** A program for Windows, macOS and Linux that opens its own window. It runs while the window is open and stops when you close it. See [Desktop](#desktop).

> [!WARNING]
> In Docker the web interface has no login unless you set `WEB_PASSWORD`. Anyone who can open it can see/edit/delete your archive of builds and create AI assistant tokens. Keep it on your home network, or set a password before you open it to the internet. The desktop app shows its interface only on the computer it runs on.

![Profile summary](docs/screenshots/profile.webp)

## What you get

Add your UID and the app reads your showcase right away. You don't give it any password. Logging in to HoYoLAB is only needed for the optional import described below.

Every time a character's weapon, artifacts, stats, talents or constellation change, the app saves a dated snapshot. Rotating characters through the showcase builds up your whole roster over time. Each character page lists the snapshots and what changed between them: level, talents, weapon, and which artifact you swapped or levelled.

A build shows splash art, weapon and artifact icons, the main stats, set bonuses and the crit value of each artifact. Open "All stats" for the full list you see on the game's character details screen: HP, ATK and DEF split into base and bonus, healing, shield strength, cooldown reduction, every DMG bonus and every resistance.

The Traveler gets a separate page for each element, because talents and constellations are separate for each element in game. Weapon and artifacts are shared, so only the element from your latest refresh shows your current gear. The other elements say which element was in the latest refresh and show the date their own gear is from.

Each profile opens on a summary: your in-game name with the profile picture you picked in game, UID, server, Adventure Rank and World Level, then counts for your characters, weapons, artifacts and materials, your tags and the characters updated most recently. The name, rank and picture follow your latest refresh. From there the Characters, Weapons, Artifacts, Inventory, Calculator and Tags pages hold the full lists.

You can tag characters with your own labels, such as "main team" or "to build", each with its own colour and a short description, and write a note on any character. A connected assistant learns what a tag means from its description, so it's worth writing one. The Characters page filters by tag, star rating or element and sorts by level, constellation, crit value or last update. A character without art in the name lists, such as one just added to the game, gets a placeholder picture until the lists catch up.

The weapons page lists the weapons your characters hold and who holds each one. To see your whole inventory there, bag included, upload a GOOD file (see below). The page then lists every copy from that file with its refinement, level and who holds it in the file. Upload a new file when your inventory changes.

![Weapons](docs/screenshots/weapons.webp)

The artifacts page lists every artifact your characters wear in their latest snapshot, and who wears it. You can filter by rarity, slot, set, main stat, character, lock and whether someone wears the piece, and sort by crit value, level, set or character. The page shows 5-star pieces unless you pick another rarity or all of them. Each page shows 50 pieces.

Only a GOOD file says whether a piece is locked. Locked pieces get a small lock on their icon. A worn piece the file doesn't have gets a "?", because its lock is unknown. A piece below +4 can have a fourth substat that the next upgrade turns on; GOOD files list it, and the card shows it dimmed. It doesn't count in crit value.

Enka and HoYoLAB only show equipped artifacts and weapons, and no materials. To see your bag as well, upload a GOOD file on the artifacts, weapons or inventory page. [Irminsul](https://github.com/konkers/irminsul), other inventory scanners and Genshin Optimizer (Database → Export) make one. Upload the file from any of these pages to update all three. Each upload replaces the previous one; a file with only some of the sections replaces only those lists. The same data is available to your AI assistant and included in GOOD exports. Equipped artifacts that match an archived piece appear only once. Character levels, talents and builds still come from Enka and HoYoLAB; the app ignores the file's character section. If the file is newer than a character's latest snapshot and puts other artifacts on that character, the character page says which slots differ and how to update the character. Some scanners export only 5-star pieces by default (Irminsul does); to see 4-star pieces too, change that setting in the scanner.

You decide when the app checks your showcase: press "Refresh from showcase", or turn on auto refresh on the profile page and choose how often it runs. A refresh, manual or automatic, reads only the characters in your showcase at that moment.

You can export your builds to [Genshin Optimizer](https://frzyc.github.io/genshin-optimizer/) (GOOD format) or download them as JSON with every stat. Weapons and artifacts from your GOOD upload that no snapshot shows go into the GOOD file unequipped, so Genshin Optimizer can use them too. If Genshin Optimizer doesn't know a new character, weapon or artifact set yet, the export leaves it out and tells you, because Genshin Optimizer would reject it or import the artifact as a different set. A character left out keeps its weapon and artifacts in the file, unequipped. Once Genshin Optimizer adds it, it's included in your next export.

The inventory page shows the materials from your GOOD file in two sections, Character Development and Materials. Tiers that craft 3 to 1, such as Slime Condensate, Secretions and Concentrate, stay together on one card. Under the higher tiers a grey number shows the most you could have of that tier by crafting every lower tier up to it. Food, gadgets, quest items and other things you don't farm aren't listed, but they stay in the GOOD export.

The calculator page shows what it takes to level a character, a weapon or both. Pick one of your characters or any character in the game, then a weapon from Your Weapons or All Weapons; you can also pick only a weapon. Each slider has two handles: where you start, the current state by default, and the target. A copy from Your Weapons starts at its current level and a weapon from All Weapons starts from scratch. The Traveler is a single entry; pick it, then the element. Each material shows as what you have / what you need and turns red when even crafting lower tiers won't cover it. The Mora total is on top. GOOD files don't include Masterless Stella Fortuna, so for levels 95 and 100 the calculator shows only how many you need. Manekin and Manekina aren't listed, since the game levels them up for free. Each character page links to the calculator. Random refunds from passives such as Mona's or Xingqiu's aren't counted.

The interface is in English and Turkish. It follows your browser language, and you can switch at the top of the page. Character, weapon, set and stat names follow the language you choose.

| Character page | All stats |
|---|---|
| ![Character page](docs/screenshots/character.webp) | ![All stats](docs/screenshots/all-stats.webp) |

## What it doesn't do

Genshin Archive tracks characters. Enka and HoYoLAB only see what your characters are wearing; your bag is only known if you upload a GOOD file, and the app can't tell you whether an artifact in it would be better. It has no damage calculator or artifact optimizer. For that, export to Genshin Optimizer.

## Install

### Docker

The image is `ghcr.io/lvgvs/genshin-archive` and runs on linux/amd64 and linux/arm64.

#### Docker Compose

Download [compose.yaml](compose.yaml) and run:

```sh
docker compose up -d
```

Open `http://localhost:8780`. Your data goes to the `data` folder next to the file.

On ZimaOS or CasaOS, paste the same file into Custom Install → Import → Docker Compose, and change the volume to `/DATA/AppData/genshin-archive:/data` so the data sits with your other apps.

If Docker reports `port is already allocated`, another program uses 8780 on that machine. Change the left side of the port mapping, for example `8781:8080`, and open that port instead.

#### docker run

```sh
docker run -d --name genshin-archive -p 8780:8080 \
  -v ./genshin-archive:/data \
  --restart unless-stopped \
  ghcr.io/lvgvs/genshin-archive:3.0.2
```

#### Updating Docker

Change the version in the image name, then run `docker compose pull && docker compose up -d`. If a database update is needed, the app applies it on first start. Download a backup from the settings page first if you want a way back.

### Desktop

Download the file for your system from the [latest release](https://github.com/lvgvs/genshin-archive/releases/latest). There is nothing to install.

| System | File |
|---|---|
| Windows x64 (Intel or AMD) | [genshin-archive-desktop-windows-x64.exe](https://github.com/lvgvs/genshin-archive/releases/latest/download/genshin-archive-desktop-windows-x64.exe) |
| Windows ARM64 | [genshin-archive-desktop-windows-arm64.exe](https://github.com/lvgvs/genshin-archive/releases/latest/download/genshin-archive-desktop-windows-arm64.exe) |
| macOS ARM64 (Apple silicon, M1 and later) | [genshin-archive-desktop-macos-arm64.zip](https://github.com/lvgvs/genshin-archive/releases/latest/download/genshin-archive-desktop-macos-arm64.zip) |
| Linux x64 (Intel or AMD) | [genshin-archive-desktop-linux-x64.AppImage](https://github.com/lvgvs/genshin-archive/releases/latest/download/genshin-archive-desktop-linux-x64.AppImage) |
| Linux ARM64 | [genshin-archive-desktop-linux-arm64.AppImage](https://github.com/lvgvs/genshin-archive/releases/latest/download/genshin-archive-desktop-linux-arm64.AppImage) |

The files aren't signed, so your system warns you the first time:

- **Windows:** SmartScreen says "Windows protected your PC". Click "More info", then "Run anyway". Put the `.exe` in a folder of its own, such as Documents, because updates replace the file where it is. The window uses Microsoft Edge WebView2, which Windows 11 includes.
- **macOS:** Unzip the file and move "Genshin Archive" to Applications before you open it. Updates don't work while it runs from Downloads. The first time, macOS refuses to open it. Click "Done" in that message, then go to System Settings → Privacy & Security and click "Open Anyway" next to Genshin Archive.
- **Linux:** Make the file executable (`chmod +x genshin-archive-desktop-linux-x64.AppImage`) and run it. It's built on Ubuntu 22.04; much older distributions may not run it.

On Windows and macOS the interface opens in the app's own window. On Linux a small window says Genshin Archive is running and opens the interface in your browser. Keep that window open; closing it stops the app. Its "Open the interface" button opens the browser again, and EN/TR switches the window's language.

| Windows | Linux |
|---|---|
| ![Genshin Archive Desktop on Windows](docs/screenshots/desktop-windows.webp) | ![The Linux status window](docs/screenshots/desktop-linux.webp) |

What's different from Docker:

- The interface opens only on the computer the app runs on, so there's no login page. AI assistants on other computers can still reach MCP with a token (see [Connecting an AI assistant](#connecting-an-ai-assistant)).
- The first time, Windows asks whether to allow the app on your networks. Allow it if an assistant on another computer should connect. If you don't, everything still works on this computer. If the macOS firewall is on, macOS asks the same.
- Auto refresh only runs while the app is open.
- Your data is in your user folder: `%APPDATA%\Genshin Archive` on Windows, `~/Library/Application Support/Genshin Archive` on macOS and `~/.local/share/genshin-archive` on Linux. It's separate from any Docker install. Use a backup from the settings page to move between them.

The app uses port 8780, like the Docker example. If another program already uses it, the app says so and offers two buttons. "Use another port" picks the next free port from 8781, keeps it for later starts and shows the new MCP address. "Quit Genshin Archive" closes the app. If the app is already open, it tells you instead.

#### Desktop updates

Every time it starts, the app asks GitHub for the latest release. If there's a newer one, it shows "Updating" with progress, checks the download against the checksum GitHub lists for the file and copies your database next to it (`archive.db.bak-<old version>`, only the newest copy is kept). Then it replaces itself and restarts. The new version shows which version you came from and links to the release notes.

If the new version doesn't start, the app puts the old version and the database copy back, opens as before and says so, with a link to the releases page. It doesn't try that version again; the next one is installed as usual. Without an internet connection the app opens normally. Updates can't be turned off; if you want to stay on one version, use Docker.

The app can't replace itself when it runs from a folder it can't write to, or on macOS from Downloads. It then tells you what to do and opens as usual.

Each download includes `LICENSE` and `THIRD-PARTY-NOTICES.txt` with the licenses of the libraries inside.

### Without Docker or Desktop

With Python 3.12 or newer:

```sh
pip install git+https://github.com/lvgvs/genshin-archive@v3.0.2
DATA_DIR=./data genshin-archive
```

## First use

1. In game, open the Paimon menu, go to your profile, choose Edit and put up to 12 characters in the Character Showcase.
2. Turn on "Show Character Details". Without it the app sees which characters you showcase but not their builds.
3. Add your UID in the app. It reads your showcase right away.
4. To archive more characters, put them in the showcase and press "Refresh from showcase". Enka keeps each profile for about a minute, so the button waits until that time has passed.
5. If you want the app to check on its own, tick "Auto refresh" on the profile page and set the interval, 10 minutes or longer.

## Importing all characters from HoYoLAB (experimental)

The showcase holds 12 characters. To archive the rest without rotating them through it, you can read every character on your account once from HoYoLAB: level, constellation, talents, weapon, artifacts and stats. After that, characters update from Enka as usual whenever you put them in the showcase.

> [!WARNING]
> HoYoLAB has no public API. The import calls the addresses the HoYoLAB website itself uses, through the [genshin.py](https://github.com/thesadru/genshin.py) library, and stops working when HoYoLAB changes them. HoYoLAB's [terms of service](https://www.hoyolab.com/agreement) (section 6 c) say its services may not be "downloaded, scraped [...] without COGNOSPHERE express prior written permission". Using the import is your decision and your risk.

You don't need to add a UID first.

1. On the home page, press "Import all characters from HoYoLAB" (also under Settings). The page explains how to copy your HoYoLAB cookie from the browser.
2. Paste the cookie and press "Test connection". The page lists the Genshin accounts on that login. If you play on several servers, each server's account is listed separately.
3. Tick the accounts you want and press "Import selected". Each account becomes its own profile, created if it doesn't exist yet. A character whose build is already in the archive gets no new snapshot. Right after the import, the app reads each profile's showcase from Enka once.

The app uses the cookie to read your accounts and import the ones you select. It stays in the page so you can import another account without pasting it again, but isn't saved to the server or browser storage. Treat it like a password and paste it only into the app.

What differs from Enka:

- HoYoLAB doesn't say whether a character standing at a level cap (20, 40, 50, 60, 70 or 80) has been ascended. The app works it out by comparing the character's base HP with [Project Amber](https://gi.yatta.moe)'s growth tables. If it can't, ascension stays unknown until Enka sends the character.
- Enka sends stats unrounded and the app rounds them for display; HoYoLAB sends them already rounded, and HP, ATK and DEF aren't split into flat and percent bonuses. The character page says so on these snapshots. When Enka later sends the same build, the app replaces the snapshot's values with Enka's exact ones without adding a new snapshot.
- HoYoLAB only shows the Traveler's current element.

## Container settings

These apply to Docker. You set them in `compose.yaml` or with `-e` on `docker run`. Everything else is set in the app.

| Setting | Default | What it does |
|---|---|---|
| `WEB_PASSWORD` | empty | Turns on the sign-in page. See [Web login](#web-login). |
| `WEB_USER` | `admin` | Username for that login. |
| `TZ` | UTC | Time zone for dates in the interface, for example `Europe/Istanbul`. |
| `PUID` / `PGID` | `1000` | User and group that own the files in the data folder. |
| `DATA_DIR` | `/data` in the image | Where the app keeps its data. |
| `PORT` | `8080` | Port inside the container. Change the left side of the port mapping instead if 8780 is taken. |
| `AUTO_REFRESH_MINUTES` | `60` | Interval a profile starts with when you first turn on auto refresh. You can change it per profile in the app. |
| `FORWARDED_ALLOW_IPS` | `127.0.0.1` | Proxies the app trusts to report the visitor's IP address. See [Web login](#web-login). |

## Web login

This is for Docker; the desktop app has no login because its interface opens only on its own computer. If you set `WEB_PASSWORD`, the app shows a sign-in page. You stay signed in on that browser for 30 days, and **Sign out** is in the top menu. Changing `WEB_USER` or `WEB_PASSWORD` signs out every browser.

After 10 wrong attempts within 15 minutes, sign-in from that IP address is locked for 15 minutes. From outside, all devices on one home network usually share the same IP address, so a lock hits all of them at once. The sign-in page counts down from 5 attempts left, so the lock doesn't catch you off guard. Restarting the container resets the count, which is also the way back in if you lock yourself out. The limit makes guessing slow, but pick a long password anyway.

Scripts can send the same username and password as HTTP Basic (`curl -u admin:password`). Wrong attempts there count toward the same limit. AI assistants use their own tokens and don't need the password.

If you forget the password, look at the `WEB_PASSWORD` line in your `compose.yaml` (or the `-e WEB_PASSWORD=` part of your `docker run` command). Empty the line and recreate the container (`docker compose up -d`) to turn the login off, or put a new password there the same way.

If the app runs behind a reverse proxy or Cloudflare Tunnel, it sees every request as coming from the proxy. One person's wrong attempts would then lock out everyone, you included. Set `FORWARDED_ALLOW_IPS` to the proxy's IP address so the app reads the visitor's address from the proxy's `X-Forwarded-For` header. Use `*` only if nothing but the proxy can reach the app's port; otherwise anyone can fake that header and get around the limit.

## Connecting an AI assistant

An AI assistant that supports MCP can read your builds, their history, your notes, tags, weapons and artifacts, refresh a profile, and manage your tags: create, rename, recolour and delete them, and add characters to them or remove them. It can't edit notes or change build data. Every tag change, yours or the assistant's, appears in the history on the tags page with who made it and an undo button. Undoing a deletion brings the tag back with its colour, description and characters.

1. Open the settings page and go to MCP access.
2. Give the new token a name, tick the profiles the assistant may see and create it.
3. Copy the token. It's shown only once.
4. Add the server to your assistant. The address is `http://<host>:8780/mcp`, and the token goes in the header `Authorization: Bearer <token>`. Keep the word `Bearer` and the space after it; without them the app answers 401. [Assistant setup](#assistant-setup) has the steps for Codex, Claude Code, Antigravity and Hermes.

With the desktop app, an assistant on the same computer uses `http://127.0.0.1:8780/mcp`, the address the settings page shows. An assistant on another computer uses this computer's address on your home network instead of `127.0.0.1`; the Linux status window shows it. If the app moved to another port, use that port.

![MCP tokens in the settings page](docs/screenshots/settings-mcp.webp)

You can come back to change which profiles a token sees, renew it if it leaked (the old one stops working at once) or delete it. A profile you add later isn't given to existing tokens until you tick it.

If a token sees one profile, the assistant uses it without asking. If it sees several, you can name the profile by its in-game name or UID. When it isn't clear which one you mean, for example two accounts with the same name, the assistant gets each profile's UID, name, Adventure Rank and character count and can ask you. Characters can be named in English ("Hu Tao") or Turkish. The Traveler is named with its element, for example "Traveler (Anemo)"; plain "Traveler" means the element from your latest refresh.

The assistant gets these tools:

| Tool | Access | What it does |
|---|---|---|
| `list_profiles` | read | Profiles the token can see: UID, in-game name, server, Adventure Rank, World Level, signature, character count, last refresh and auto refresh. |
| `list_characters` | read | Every archived character with level, constellation, weapon, crit value, tags, whether it's in the showcase now, when it was last seen there and when its build last changed. Can filter by one or more tags and by star rating. |
| `get_build` | read | One character in full: talents, weapon, every stat, artifacts with substats and how many times each was upgraded, set bonuses, tags and note. Can read an older snapshot. With a GOOD upload it also lists the materials the character's levels and talents use and how many you have. |
| `get_build_history` | read | All snapshots of a character and what changed between them. |
| `list_tags` | read | Your tags with description, colour and members. |
| `list_artifacts` | read | Searches the artifacts your characters wear and the pieces from your GOOD upload. Filters by slot, set, main stat, required and useful substats, level, lock and whether someone wears the piece. Counts each piece's useful substats in rolls and ranks by that count. Can compare against a character's current pieces. Returns the best 50 matches with the total, or a count per set when no filter is given. |
| `list_weapons` | read | Your weapons. With a GOOD upload: every copy, bag included, with refinement, level and who holds it in that file. Without one: weapons your characters hold and who holds them. |
| `list_inventory` | read | Materials from your GOOD upload, per section or by name. Crafting families come together, with the most you could have of each tier after crafting and which of your characters use it. |
| `upgrade_cost` | read | Materials, EXP items and Mora to level a character (up to 100), its talents and a weapon, with what you have, what crafting covers and what's missing. Works for characters and weapons you don't own too. |
| `export_good` | read | Prepares a GOOD file of your latest builds, with the weapons and artifacts from your GOOD upload that no snapshot shows. Returns what the file holds, what was left out and the link to download it from the web interface. |
| `refresh_profile` | starts a refresh | Asks the app to read the showcase again. The app saves the data; the assistant can't write builds. |
| `tag_character` | tag change | Adds one of your tags to one or more characters. If a name isn't found, nothing changes. |
| `untag_character` | tag change | Removes a tag from one or more characters, with the same rule. |
| `create_tag` | tag change | Creates a tag with a name, and optionally a colour and description. |
| `update_tag` | tag change | Renames a tag or changes its colour or description. Its characters stay. |
| `delete_tag` | tag change | Deletes a tag and removes it from every character. The assistant is told to ask you first. |

Every tag change from these tools shows in the tag history as made by the AI, and you can undo it there.

The assistant decides which substats matter for a character; the app only filters and counts. Ask which goblet you could level to beat Xiao's, and the assistant requests unlevelled goblets with crit substats that nobody wears and compares them with Xiao. It gets back only the pieces that would pass Xiao's goblet if every remaining upgrade went into those substats. Nothing is predicted: the count uses each piece's current values and the upgrades it has left, so pieces from a GOOD file work the same as pieces from the showcase.

If a name isn't known yet (a character from a new update, for example), the assistant sees `#<id>` and is told the item is unresolved, so it can say it doesn't know it instead of guessing.

### Assistant setup

In the examples below, replace `genshin_archive_ip`, `genshin_archive_port` and `GENSHIN_ARCHIVE_MCP_TOKEN` with your own values. After adding the server to Codex, Claude Code or Antigravity, quit the app completely and open it again. They load MCP tools only when they start.

#### Codex

1. Go to Settings → Plugins → MCPs → Add → Add MCP server.
2. Under Type, choose Streamable HTTP. The other option, STDIO, is for programs that run on your computer.
3. Set the URL to `http://genshin_archive_ip:genshin_archive_port/mcp`.
4. Leave the bearer token environment variable field empty. It takes the name of an environment variable, not the token itself.
5. Under Headers, add the key `Authorization` with the value `Bearer GENSHIN_ARCHIVE_MCP_TOKEN`.
6. Save.

![Codex MCP server form with the placeholders filled in (Turkish interface)](docs/screenshots/mcp-codex.webp)

#### Claude Code

Claude Code has no field for the header, so open a terminal once and run:

```
claude mcp add --transport http --scope user genshin-archive http://genshin_archive_ip:genshin_archive_port/mcp --header "Authorization: Bearer GENSHIN_ARCHIVE_MCP_TOKEN"
```

`--scope user` makes the server available in every project. `claude mcp list` shows whether it connected.

The custom connector screen in the Claude app won't work here. It needs an https address, and Anthropic's servers make the connection, so they can't reach an address on your home network.

#### Antigravity

Antigravity reads its servers from `mcp_config.json`.

1. Go to Plugins → Installed → MCP Servers. Click MCP Servers, then the copy icon that appears on the right. It copies the path of the file, which on Windows is `C:\Users\<user>\.gemini\config\mcp_config.json`.
2. Open the file. On a new install it's empty, so paste this. If it already lists servers, add only the `genshin-archive` entry under `mcpServers`.

```json
{
  "mcpServers": {
    "genshin-archive": {
      "url": "http://genshin_archive_ip:genshin_archive_port/mcp",
      "headers": { "Authorization": "Bearer GENSHIN_ARCHIVE_MCP_TOKEN" }
    }
  }
}
```

3. Save and refresh the MCP Servers list.

#### Hermes

1. Open Connections and press `+`.
2. Leave "Paste a command or a snippet" empty.
3. Name: `genshin-archive`
4. Type: Streamable HTTP
5. URL: `http://genshin_archive_ip:genshin_archive_port/mcp`
6. Leave Headers empty.
7. Auth: Bearer token
8. Bearer token: `GENSHIN_ARCHIVE_MCP_TOKEN`. Write only the token here, without the word `Bearer`; Hermes adds it.
9. Save, then start a new chat.

Or run this on the machine where Hermes runs:

```
hermes mcp add genshin-archive --url http://genshin_archive_ip:genshin_archive_port/mcp --auth header
```

When it asks whether the server needs authentication, answer yes and paste the token at the hidden prompt. Hermes keeps the token in its `.env` file, not in `config.yaml`. `hermes mcp test genshin-archive` checks the connection and lists the tools.

#### Other assistants

Most assistants that support remote MCP servers take a config like this:

```json
{
  "mcpServers": {
    "genshin-archive": {
      "url": "http://genshin_archive_ip:genshin_archive_port/mcp",
      "headers": { "Authorization": "Bearer GENSHIN_ARCHIVE_MCP_TOKEN" }
    }
  }
}
```

### Companion skill

[Genshin Archive Companion](https://github.com/lvgvs/genshin-archive-companion) is a separate skill that teaches an assistant how to use this data for advice on teams, builds, weapons, artifacts and investment. It checks the date of every record it reads, compares the gear you already own before suggesting a farm, and has the assistant run all calculations in code. It reads character groups such as favorites from your tags and, when you mention a new one, offers to add a tag for it. With your permission it saves preferences such as language, spoiler limits and spending approach to a private file, so new conversations can use them too. It doesn't install or change Genshin Archive.

Connect the MCP server first. The assistant also needs a code execution tool for calculations and web access for game mechanics. The [skill's setup steps](https://github.com/lvgvs/genshin-archive-companion#setup) cover Codex, Claude Code, Antigravity and Hermes.

## Backup and moving

The settings page downloads your whole archive as one backup file: profiles, snapshots, tags, notes, MCP tokens and the artifacts and weapons read from your GOOD upload. To move to another machine, or between Docker and the desktop app, install the app there, open the settings page and restore the file. Images and name lists aren't in the backup; the app downloads them again.

To start over, use "Reset the app" at the bottom of the settings page. It shows how many profiles, snapshots, tags, notes, GOOD-uploaded weapons and artifacts and MCP tokens will be deleted and asks you to confirm.

## Your data and the network

Everything stays in the data folder on your machine. Each snapshot also keeps the raw Enka or HoYoLAB data for that character.

The app only connects to these sites:

- `enka.network` for your showcase and images
- `raw.githubusercontent.com/EnkaNetwork/API-docs` for character data and names
- `gi.yatta.moe` ([Project Amber](https://gi.yatta.moe)) for names and images Enka doesn't have yet, such as new characters and most artifact set names, and for material names and upgrade costs
- `raw.githubusercontent.com/frzyc/genshin-optimizer` for Genshin Optimizer's lists, used to check the export
- HoYoLAB (`*.hoyolab.com`), only when you test a cookie or run the HoYoLAB import
- The desktop app also asks `api.github.com` for the latest release at every start and downloads updates from `github.com`

If no source knows a name yet, the app shows the raw ID and lists it on the settings page. The name fills in by itself once the sources update.

## Limits

- Enka reads only showcased characters, 12 at a time. The HoYoLAB import reads all of them once, but it can break without notice.
- For a character newer than Enka's data, the talent order and constellation talent bonus stay unknown until Enka updates. The character page says so.
- Enka doesn't report the element you picked for Manekin or Manekina. The app learns it from a HoYoLAB import and keeps it through later showcase refreshes; until then the character page shows "? Element".
- Stats are the values from the game's character details screen. Effects that only apply in combat aren't included, and the app doesn't recalculate anything. A stat the game reports as zero is shown as 0.
- Keep the data folder on a local disk. The database can lock up on a network share.

## Development

```sh
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
pytest
ruff check src tests desktop
DATA_DIR=./data python -m genshin_archive
```

The desktop app runs from source with `python -m genshin_archive.desktop`. To build it, install `.[dev,desktop]` and run:

```sh
python desktop/notices.py build/THIRD-PARTY-NOTICES.txt
pyinstaller desktop/genshin-archive.spec
```

GitHub Actions builds all five desktop files on their own systems. Before each one is published it starts the built file, checks that the interface answers only on that computer, installs a real update from a local test release and checks that a broken update rolls back. If any build or check fails, the release isn't published, Docker image included.

Level EXP tables, EXP item values and the names of fish, bait and Dust of Enlightenment come with the app in `src/genshin_archive/data/static.json` and aren't downloaded. `python scripts/build_static_data.py` rebuilds that file from [AnimeGameData](https://github.com/DimbreathBot/AnimeGameData) and [genshin-db](https://github.com/theBowja/genshin-db) (MIT, its licence text is inside the file).

Tests run offline against recorded, anonymised responses in `tests/fixtures`. They also check that the English and Turkish interface files and READMEs stay in step, and that the GOOD export follows Genshin Optimizer's import rules. A weekly workflow compares export keys for every known character, weapon and set with Genshin Optimizer's current lists.

Genshin Archive is a fan project and is not affiliated with HoYoverse. Genshin Impact and its assets are trademarks of HoYoverse.

## License

[MIT](LICENSE)

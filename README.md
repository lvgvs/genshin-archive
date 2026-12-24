# Genshin Archive

[Türkçe](README.tr.md)

A self-hosted app that saves the character builds from your Genshin Impact profile showcase, keeps a dated history of them, and lets AI assistants read them over MCP.

> [!NOTE]
> This project is developed with AI coding assistants. The author directs the work and reviews every change.

## Status

Early development. Nothing runs yet and there is no release. This README describes what the first version will do.

## What it does

- Enter your UID and the app reads the characters in your in-game showcase (up to 12) from [Enka.Network](https://enka.network). No HoYoLAB login.
- Each refresh saves a dated snapshot of a character's weapon, artifacts, stats, talents and constellation, but only when something changed. Characters you take off the showcase keep their last snapshot, so you can rotate the showcase and build up your whole roster over time.
- Character, weapon and artifact images are downloaded once and served from local storage.
- You create your own tags ("main team", "to build", anything) and put characters in as many as you like.
- An MCP server gives AI assistants read access to builds, history and tags. An assistant can also start a refresh and add or remove existing tags. It cannot edit build data, notes or the tag list itself, and every tag change it makes is logged and can be undone from the UI.
- Export to the GOOD format to open your builds in [Genshin Optimizer](https://frzyc.github.io/genshin-optimizer/).
- English and Turkish interface.

## What it doesn't do

Genshin Archive tracks characters, not your inventory. Enka only sees what the showcased characters are wearing, so the app cannot tell you which artifacts in your bag would be better. It also has no damage calculator or artifact optimizer. For those, export to GOOD and use Genshin Optimizer.

## Running it

The app will ship as a single Docker container with an image on GHCR and a Compose file you can paste into ZimaOS or run anywhere Docker runs. Setup steps will be added with the first release.

## Data sources

- [Enka.Network API](https://api.enka.network) for showcase data
- [EnkaNetwork/API-docs](https://github.com/EnkaNetwork/API-docs) for character metadata and names
- [Project Amber (gi.yatta.moe)](https://gi.yatta.moe) for names and images missing from Enka, such as newly released characters and artifact set names

When a name can't be found in any source, the app stores the raw ID and marks it as unresolved instead of guessing.

Genshin Archive is a fan project and is not affiliated with HoYoverse. Genshin Impact and its assets are trademarks of HoYoverse.

## License

[MIT](LICENSE)

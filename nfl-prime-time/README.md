# NFL Prime Time

**NFL Prime Time was made by drew 2121.**

A 2026 NFL mod for **All-Pro Football 2K8** on a Windows PC.

> **Bring your own files.** Nothing here contains the game. You need:
> 1. your own All-Pro Football 2K8 (Xbox 360) disc files: `default.xex`, `0A`, `0B`, `1A`, `1B`;
> 2. the base mod: your own download of *Legacy Edition* **v0.8.0**. It is a separate fan mod by another author, which NFL Prime Time is
>    installed on top of. It is not included here, and its author has no part in NFL Prime Time.

## Still in the works

NFL Prime Time is not finished yet. These are being worked on:

- **Career mode**
- **The draft**
- **The players**, which still need a little work

## The grass

**The standing grass blades are what make this mod.** The field is no longer a flat picture: it is covered in real 3 cm blades,
and each blade takes the color painted at its root, so the lines, numbers and logos are made of grass too.
Made for NFL Prime Time by drew 2121.

- On by default, and it works with the ray tracing option off.
- It needs a graphics card with DirectX ray tracing 1.1, such as a GeForce RTX or a Radeon RX 6000 or newer. On other cards the field stays flat.
- To turn it off, set `npt_grass = 0` in `bin\video.toml`.

## What it does

- 2026 teams, head coaches and stadium names, and seasons 2021 to 2026 with 18 weeks and 17 games
- Season fixes: simulating a week no longer closes the game, Play Game opens the right matchup, season games are played in the real stadium
- Its own main menu, pause menu, play-call screen, title screen and launcher
- Madden-style controls: turbo, juke, truck, step back
- White towels (plain cloth here), weather choice (clear, rain, snow), 60 fps replays
- Optional ray tracing (DXR 1.1): shadows, bounced light, helmet reflections. Off by default
- Its own gameplay sliders and 300 player hair styles
- Franchise office (`../franchise`): contracts, free agency, create-a-player, historical years, and a draft that is still being worked on

## Install

1. Extract a fresh copy of the base mod to a short path such as `C:\Games\NFL Prime Time`.
2. Put your own game files in its `assets` folder.
3. Install Python 3, then run this from this folder:

   ```
   python install.py "C:\Games\NFL Prime Time"
   ```

   It checks every file first and changes nothing if the version does not fit. Whatever it replaces is kept in `_before_prime_time`.
   `--check` only looks, `--no-sliders` keeps your sliders, `--video` also uses Drew's graphics settings (made for an RX 9070 XT).
4. In that same folder, run:

   ```
   powershell -ExecutionPolicy Bypass -File build_prime_time.ps1
   ```

   The game is recompiled on your PC from your own `default.xex`. The base mod's readme lists the free build tools this needs.
5. Start `NFL Prime Time.exe`.

## Your own player faces

No player faces are included, but the game shows any that you add:

```
python -m pip install Pillow xxhash
python add_face.py "C:\Games\NFL Prime Time" "First Last" face.png --tone 3
```

- `face.png` must be a finished face map: the whole face laid out flat in a square, the way the game's heads use it. An ordinary photo will not line up.
- The name must be the one in your roster. `--tone` (0 to 5) sets the color of his arms and legs; leave it out to keep them.
- The faces go into `bin\textures\packs\Real Faces`. Faces made with the base mod's NFL 2K5 importer are not used by NFL Prime Time.

## What is in this folder

| Path | What it is |
|---|---|
| `files/` | Everything written for this mod: source, shaders, menus, art, schedules, launcher, tools |
| `changes.json` | The edits to the base mod's own files, as line numbers and new lines. None of its original text is in it |
| `settings/` | Sliders, hair styles and graphics settings |
| `loading.png` | The loading screen |
| `add_face.py` | Gives a player a face picture of your own |
| `install.py`, `build_prime_time.ps1` | Put it together on your PC |

## Not included, and why

- **All-Pro Football 2K8 files**, the built game `.exe`, rosters (`.ROS`) and saves: these are the game or are made from it.
- **The base mod**: it belongs to its author.
- **Team uniforms, helmets, the 29 Madden 17 stadiums, field and snow pictures**: made from Madden or 2K files. The scripts that make them from your own games are in `files/tools`; they were written for one PC, so expect to edit paths.
- **Player face photos and music**: they belong to other people. Put your own MP3s in the `music` folder.

Without those, the game uses the base mod's own looks and roster.

## Status

A hobby project, tested on one PC. The installer was checked against a clean v0.8.0 download and gives the same source as the original build; the build script itself has not yet been tried on a second PC.

## Credits

- NFL Prime Time: drew 2121
- The base mod, Legacy Edition v0.8.0: its own author, not part of this project
- ReXGlue SDK: Tom Clay, with parts from the Xenia project
- `files/tools/h7a.c` and the roster knowledge: 2K Football Mod Tools / 2K5 Mod Studio (MIT, see `THIRD_PARTY.txt`)
- Schedules: nflverse/nfldata
- Barlow Condensed font: SIL Open Font License, see `files/bin/data/menu`

Not made or endorsed by 2K, EA, the NFL, any team, the NFLPA or any broadcaster. Names, logos and trademarks belong to their owners and are not covered by this repository's licence.

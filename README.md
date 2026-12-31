# All-Pro PC

Fan-made tools for playing **All-Pro Football 2K8** on a Windows PC through a ReXGlue recompiled port, with a franchise mode and roster tools built around it.

> **Bring your own game.** You must have your own copy of All-Pro Football 2K8 to use any of this.
> This repository contains **no game files**: no game program or disc data, no recompiled game code, no roster files,
> no textures taken from a game, no music and no broadcast graphics. The fan-made menu and launcher art in
> `nfl-prime-time/` shows team and league marks, which belong to their owners. Nothing here helps you obtain the game.
> This project is not made, endorsed or supported by 2K, the NFL, any NFL team, the NFLPA or any broadcaster.
> All names and trademarks belong to their owners.

## What is in here

| Folder | What it is |
|---|---|
| [`nfl-prime-time/`](nfl-prime-time/README.md) | **NFL Prime Time** by drew 2121: the 2026 NFL mod, with an installer that adds it to your own copy of the base mod and your own game files |
| `franchise/` | A franchise mode that runs beside the game: reads your Season save, keeps history, runs the offseason (aging, retirements, a 3-round draft) and writes the result into **your own** roster file |
| `roster_tools/` | Python scripts that read and edit an APF 2K8 `Roster.ROS` you already have: players, teams, colours, names, appearance |
| `port/` | The small app shell (settings dialog, crash report) for a ReXGlue port of your own game dump, with its CMake files |

## How to use it

For the full mod, follow [`nfl-prime-time/README.md`](nfl-prime-time/README.md). For the separate tools:

1. Have your own All-Pro Football 2K8 disc dump.
2. Build your own port with the ReXGlue SDK from that dump (`port/` holds the app-side sources; the recompiled code is produced on your PC from your game and is not shared here).
3. Franchise: run `franchise\START FRANCHISE.bat` (Python 3 needed), or `Franchise.vbs` to open it as its own window.
4. Roster tools: each script prints its usage; they work on a copy of your own `Roster.ROS` and never ship one.

## Honest status

A hobby project, tested on one PC. The franchise app and roster scripts are working tools from a longer modding session; some roster scripts expect data files (for example a ratings export) that are not included, and will tell you what they need.

## Licence

The code in this repository is released under the MIT licence (see `LICENSE`). The roster layout knowledge builds on *APF 2K8 Mod Studio* (MIT).

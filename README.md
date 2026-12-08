# pstcoop: co-op multiplayer for Planescape: Torment EE

Two players, each with their own Nameless One, in the same game of
Planescape: Torment: Enhanced Edition (v3.1.4, Windows).

PST:EE runs on the Infinity Engine EE, which still contains the multiplayer code
used by Baldur's Gate EE; PST simply never shipped the menus for it. This mod
turns it back on:

- **Menus**: ports BG2:EE's multiplayer menus (lobby, connection, permissions,
  character arbitration) into PST's `UI.menu`, with PST art and a Multiplayer
  button on the start screen.
- **Engine fixes**: `TormentCoop.exe`, a patched copy of `Torment.exe`, fixes the
  crashes and the PST-only engine code that assumed one Nameless One.
  `Torment.exe` itself is never changed.
- **Game data**: dialogues, area scripts and cutscenes are adjusted so a second
  Nameless One can talk, level, die and come back, and move through the story.

Status: **0.37**. It has been tested with two copies on
one PC; over the internet and in combat it is barely tested.

Players: see [`package/README.txt`](package/README.txt), the file that ships in
the zip. It covers installing, connecting, hosting, saving and known issues.
This file is for building and working on the mod.

## Requirements

- PST:EE **v3.1.4** (GOG and Steam builds are identical). Every exe patch checks
  the original bytes first, so another version gets the menus and data changes
  but no engine fixes.
- **BG2:EE**, installed, at build time only. The multiplayer menus and their UI
  strings are read from it while building. Nothing from BG2:EE is stored in this
  repo.
- Python 3 (standard library only for building; some research tools need extra
  packages, listed with each tool below).

The repo is meant to sit inside the PST:EE game folder (`<game>/pstcoop`); the
tools use the parent folder as the game folder by default.

## Building

```
python -I tools/build.py --install                  # build and copy into <game>/override
python -I tools/build.py --bg2 "<BG2:EE folder>"     # BG2:EE somewhere other than the default
python -I tools/patchexe.py ..                       # create ../TormentCoop.exe
python -I tools/package.py                           # all of the above + dist/pstcoop-<version>.zip
```

`build.py` options: `--pst DIR` (game folder, default `..`), `--bg2 DIR` (default:
`COOP_BG2_DIR`, else the standard Steam and GOG folders on any drive),
`--out DIR` (default `build/`), `--install`. `build.py` does not touch the exe;
run `patchexe.py` (or `package.py`) after changing an engine patch.

It writes into `build/`:

| File | What it is |
|---|---|
| `UI.menu` | PST's UI + the ported multiplayer menus |
| `M_COOP.lua` | support Lua and the UI strings the ported menus need |
| `*.DLG` | dialogues retargeted from Player1 to whoever is talking (`dlgpatch.py`) |
| `AR*.BCS`, `COOPREZ.SPL` | rebirth for extra Nameless Ones (`rebirth.py`) |
| `1201CS*.BCS`, `AR1204.BCS` | Fortress of Regrets relic scenes and the ending (`cutscenes.py`) |

The version lives in one place: `coopVersion` at the top of `lua/M_COOP.lua`.
`package.py` names the zip from it and also regenerates
`package/exepatch.txt`, the byte diff the end-user installer applies (players
don't need Python).

### Debug builds

Environment variables switch on test hooks in `build.py`. Never ship a zip
built with any of them set.

| Variable | Effect |
|---|---|
| `COOP_TEST_CMD=1` | command channel: each copy runs `coopCmd()` from `coopcmd-host.lua` / `coopcmd-join.lua` in the game folder when `coopCmdSeq` changes; the result shows top-left on the action bar |
| `COOP_TEST_KILL=1` | host kills Player2 shortly after loading (rebirth test) |
| `COOP_SCRIPT_DEBUG=1` | debug globals in the rebirth scripts |
| `COOP_PAUSE_PROBE=1` | log every pause-state change |
| `COOP_WORLD_PROBE=1` | log party size and MP state while a conversation is open |
| `COOP_PROBE=1` | log clicks on the multiplayer lobby |
| `COOP_POPUP_PROBE=1` | first Multiplayer click shows the "session terminated" popup |

The mod logs to the `[Coop Debug]` section of
`Documents\Planescape Torment - Enhanced Edition\Baldur.lua` (host side).

## Layout

```
lua/M_COOP.lua       support Lua: shims for engine calls PST lacks, pause and
                     dialogue behaviour in MP, the test command channel
tools/build.py       builds the override files (see above)
tools/patchexe.py    builds TormentCoop.exe; the PATCHES table lists every engine fix
tools/dlgpatch.py    dialogue retargeting (Player1 -> LastTalkedToBy / Protagonist)
tools/rebirth.py     death and rebirth for Nameless Ones in party slots 2-6
tools/cutscenes.py   Fortress relic scenes and the ending in multiplayer
tools/package.py     release zip
package/             what goes in the zip: install.bat, uninstall.bat,
                     Play Co-op.bat, apply_exe_patch.ps1, exepatch.txt, README.txt
dist/                built zips
```

### Engine patches

All engine fixes are in `PATCHES` in `tools/patchexe.py`, one named entry per fix
with a comment on the bug it fixes. Each entry is a list of
`(file offset, original bytes, new bytes)`; larger fixes jump to code caves in
`.text` slack or in `.rdata` slack (which `patchexe.py` marks executable).
Addresses are for the v3.1.4 Windows `Torment.exe`.

When adding one:

1. Find the logic in the Linux build first (`Torment64` keeps its C++ symbol
   names): `elfdis.py`, `xref.py`, `strrefs.py`.
2. Match it to the stripped Windows function: `pedis.py`, `winfuncs.py`.
3. Add the patch with its original bytes, so a mismatch is refused instead of
   corrupting the exe.

### Tools

| Tool | Purpose |
|---|---|
| `iekey.py` | extract resources from `chitin.key` + BIFFs (override first) |
| `bcsdump.py` | print a compiled `.BCS` script as IF/THEN with IDS names |
| `checklua.py` | syntax-check the Lua in a built `UI.menu` / `M_COOP.lua` (needs `luaparser`) |
| `checkfuncs.py` | list Lua functions the ported menus call but nothing defines |
| `elfdis.py`, `xref.py`, `strrefs.py` | read the Linux `Torment64` binary (need `pyelftools`, `capstone`) |
| `pedis.py`, `winfuncs.py` | disassemble the Windows exe around an address |
| `dumpinfo.py`, `dump_ctx.py`, `dump_mem.py`, `dump_stk.py` | read crash dumps (need `minidump`) |
| `additem.py` | give items back to a party member, written as a new save |
| `fixsave.py` | put a dropped player-2 Nameless One back in a save's party (pre-0.22 saves) |

## Testing on one PC

Two copies of the game can play together on one machine over `127.0.0.1`. The
PowerShell drivers only click and screenshot when the target game window is in
front, and use 1024x768 menu coordinates, so any window size works.

```
powershell -File tools/twotest.ps1 <screenshot dir>               # new game: chargen for both
powershell -File tools/twotest.ps1 <screenshot dir> -Load -SaveSlot 2
```

`twotest.ps1` starts a host (left window) and a joiner (right window), gives
slot 2 to the joiner, readies both and starts the game, then prints both pids.
Pass a pid to the other drivers with `-GamePid`:

| Script | Purpose |
|---|---|
| `screen.ps1` | `launch`, `quit`, `place`, `shot`, `click`, `uiclick`, `type`, `focus` |
| `hosttest.ps1` | host only: start screen to lobby (new game or `-Load`) |
| `dialogclick.ps1` | click through a conversation (first red reply, repeatedly) |
| `pausetime.ps1` | measure pause sync delay between the two windows |
| `dbgview.ps1` | capture the game's `OutputDebugString` / `SDL_Log` output |

With a `COOP_TEST_CMD=1` build, drive either copy from a script by writing its
command file, for example `coopcmd-host.lua`:

```lua
coopCmdSeq = 12
function coopCmd()
	C:MoveToArea("AR0202")
	return 'moved'
end
```

Notes:

- The console (`C:...`) only moves the local player's characters. To move both
  players, run the command on both sides.
- Player 2 sees only what the host's game sends. Check every fix in the joiner's
  window, not only the host's.
- Multiplayer saves are in `Documents\Planescape Torment - Enhanced Edition\mpsave`;
  crash dumps in `Documents\Infinity Engine - Enhanced Edition\crash`.

## Releasing

1. Bump `coopVersion` in `lua/M_COOP.lua`.
2. Add a "NEW IN" section and update "KNOWN ISSUES" in `package/README.txt`.
3. Build with no `COOP_*` variables set: `python -I tools/package.py`.
4. Test the zip on a clean copy: unzip it into the game folder, run
   `install.bat`, and check that it reports the exe patch as applied.

## Uninstall (development copy)

Run `uninstall.bat` from an installed copy, or delete `TormentCoop.exe` and the
files `build/` installed into `<game>/override`.

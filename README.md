# MirrorMod

Mirror another player's emotes, jumps, crouches and voice lines on Mordhau community servers that allow client mods. You can follow one player for movement and another for voice lines.

## Install

1. Close Mordhau and make sure the [ClientSide Mod AutoLoader](https://mordhau.mod.io/clientside-mod-autoloader) is installed.
2. Download the Windows or macOS ZIP from [Releases](https://github.com/froot42/mordhau-mirror-mod/releases). Extract the entire ZIP and open the `MirrorMod` folder.
3. Run the installer for your platform.
   - **Windows** — Double-click `Install.bat`. If prompted, enter the path to the game folder containing `Mordhau\Content`.
   - **macOS with CrossOver** — Double-click `Install.command`. You'll need Python 3.9 or later and a CrossOver bottle named `Steam`.

## Controls

Aim at a player until their name appears. On Mac, you may need to hold **fn** while pressing a function key.

| Key | What it mirrors |
| --- | --- |
| **F6** | Emotes, jumps and crouches |
| **F7** | Voice lines |

Once local chat confirms your selection, you can look away. Press the same key while aiming at another player to switch, or at the current player or empty space to stop. Each key works independently.

Equip the same voice as the other player for the closest match. **Yield 1, Yield 2 and Jester can make you drop held items.**

## Update or uninstall

Close Mordhau. To update, run the new release's installer. To uninstall, run `Uninstall.bat` on Windows or `Uninstall.command` on macOS. Both installers back up `Game.ini` as `Game.ini.before-MirrorMod`.

MirrorMod is experimental and targets Mordhau 4.26.2. If the game crashes on startup, run the uninstaller before restarting.

[CrossOver troubleshooting](docs/troubleshooting.md) · [Building, testing and releasing](docs/development.md)

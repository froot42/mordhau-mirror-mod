# Developing MirrorMod

## Build and test

Run these commands from the repository root with Python 3.9 or later. The build uses only the standard library. On Windows, use `python` in place of `python3`.

```sh
python3 -m src.build
python3 -m unittest -v
python3 -m scripts.package_release
```

Build first. The tests and installers use `dist/MirrorMod.pak` and `dist/manifest.json`. The manifest supplies the version and AutoLoader entry to both installers. To try the build locally, open the launcher in `installers/windows/` or `installers/macos/`.

The tests read the distributed archive, check hashes, package offsets, bytecode sizes and jumps, and run the decoded Tick logic with simulated game functions. No game assets are bundled. The installer tests use temporary game folders. Windows installer tests require Windows PowerShell or `pwsh` and are skipped if neither is available.

## Release

Local builds use `dev`. To test a release version, set `MIRRORMOD_VERSION` in your shell before running all three commands. For example, use `export MIRRORMOD_VERSION=v1.0.0-beta.1` in zsh or `$env:MIRRORMOD_VERSION = 'v1.0.0-beta.1'` in PowerShell.

Packaging creates a ZIP for each platform and `SHA256SUMS.txt` in `release/`. Each ZIP includes the platform's installer files, the contents of `dist/` needed at runtime and [the player guide](README.release.md) as `README.md`. Git ignores both output directories.

Pushing a tag like `v1.0.0` runs the [release workflow](../.github/workflows/release.yml) on Windows. The workflow uses the tag for the version in the game log, installer messages and ZIP names. It builds, tests and packages the mod before publishing both ZIPs and their checksums to GitHub Releases. A tag containing a hyphen, such as `v1.0.0-beta.1`, produces a prerelease.

## How the mod is built

1. `src/build.py` defines the AutoLoader actor and the viewport widget. It assembles the instructions that Unreal’s Blueprint virtual machine executes, including calls to Mordhau’s existing functions.
2. `src/ue426.py` writes each Blueprint as a pair of cooked files for the Windows game. The `.uasset` contains the package tables and the `.uexp` holds the exported objects and bytecode.
3. The same writer packs the four files into `dist/MirrorMod.pak` with an index and SHA-1 hashes. The game supplies its existing animations at runtime.

The writer targets the UE 4.26.2 build tested here. A game update that changes serialization or the available functions may require changes to the writer or the mod.

## Mirroring behavior

F6 copies a held crouch immediately. If you were already crouching, standing up is still up to you. Jumps trigger once when the target leaves the ground moving upward. Selecting someone midair or walking off a ledge won't trigger a jump. If you can't jump at takeoff, the mod skips it.

Look away to keep following. Press the same key over a different player to switch that feature to them. Press it over its current target or empty space to stop that feature. If a target dies, only the features following that player stop.

The local chat box confirms each selection and stop. For example, **F7** shows `Mirroring voice lines of <player>` or `Stopped mirroring voice lines`. If voice mirroring is active, **F6** shows `Mirroring emotes of <player>` or `Stopped mirroring emotes`. These messages stay on your client.

F7 tries to match the exact phrase when both players use the same voice. Your character keeps its own voice, so a different voice can produce a different phrase. Only changes to the replicated command trigger playback. Consecutive identical values cannot be detected separately.

The first request respects the game's cooldown and never queues a line. If the game starts the right command with the wrong variation, the mod stops that line and temporarily clears the cooldown to try again in the same frame. This follows the approach used by [Voicehau v1.8](https://github.com/Nodal921/Voicehau/releases/tag/cheeks). At 128 total attempts the mod keeps the last variation. If it cannot check the audio parameters, it leaves playback alone.

**Yield 1, Yield 2 and Jester can drop held items.** Yield 1 and Yield 2 (IDs 15 and 17) flag both hands, and Jester (35) flags the left hand. Mordhau handles these effects as it would for a manually selected emote.

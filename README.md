# EmoteMirror

Experimental client mod for Mordhau 4.26.2 on community servers that allow client mods. Requires an existing ClientSide Mod AutoLoader setup.

**Diagnostic build D11 has not been tested in Mordhau.** If the game crashes on startup, close it and run the uninstaller before restarting.

## Install

1. Close Mordhau. Download the Windows or macOS ZIP from [Releases](https://github.com/rollix/mordhau-emote-mirror/releases) and extract the entire folder.
2. On **Windows**, double-click `Install.bat`. It uses Windows PowerShell, checks Steam libraries and Epic Games manifests, then asks for the game folder if needed. Choose the folder containing `Mordhau\Content`. No Python installation is needed.
3. On **macOS with CrossOver**, double-click `Install.command`. This requires Python 3.9 or later and the Steam bottle described below.

Run the new version's installer to upgrade. Both installers back up `Game.ini` as `Game.ini.before-EmoteMirror`. To remove the mod, close the game and run `Uninstall.bat` on Windows or `Uninstall.command` on macOS. Other mods and later settings changes are preserved.

## Controls

When you join a community server that allows client mods, a reminder appears in your local chat.

> EmoteMirror: F6 to mirror emotes, F7 for voice lines

Aim at a player until their name appears. Press **F6** to mirror their emotes, jumps and crouches or **F7** to mirror their voice commands. The keys work independently, so you can follow the same player for both or choose two different players.

F6 copies a held crouch immediately. If you were already crouching, standing up is still up to you. Jumps trigger once when the target leaves the ground moving upward. Selecting someone midair or walking off a ledge won't trigger a jump. If you can't jump at takeoff, the mod skips it.

Look away to keep following. Press the same key over a different player to switch that feature to them. Press it over its current target or empty space to stop that feature. If a target dies, only the features following that player stop.

The local chat box confirms each selection and stop. For example, **F7** shows `Mirroring voice lines of <player>` or `Stopped mirroring voice lines`. If voice mirroring is active, **F6** shows `Mirroring emotes of <player>` or `Stopped mirroring emotes`. These messages stay on your client.

F7 tries to match the exact phrase when both players use the same voice. Your character keeps its own voice, so a different voice can produce a different phrase. Only changes to the replicated command trigger playback. Consecutive identical values cannot be detected separately.

The first request respects the game's cooldown and never queues a line. If the game starts the right command with the wrong variation, the mod stops that line and temporarily clears the cooldown to try again in the same frame. This follows the approach used by [Voicehau v1.8](https://github.com/Nodal921/Voicehau/releases/tag/cheeks). At 128 total attempts the mod keeps the last variation. If it cannot check the audio parameters, it leaves playback alone.

**Yield 1, Yield 2 and Jester can drop held items.** Yield 1 and Yield 2 (IDs 15 and 17) flag both hands, and Jester (35) flags the left hand. Mordhau handles these effects as it would for a manually selected emote.

## Debugging D11 on CrossOver

1. Quit Mordhau and run `Install.command`. The installer recognizes previous releases through D10 by SHA-256. On upgrade it replaces the previous AutoLoader entry and removes the old package so only one actor runs. It leaves unknown packages untouched.
2. Double-click `Debug.command` to watch the local game log, then launch Mordhau. The watcher may show the previous session first. Look for the new session separator. You can also run `python3 debug.py` after the test for a snapshot.
3. Join a community server that allows client mods and spawn. Hold **Right Shift** for a second, then release it. This tests input without selecting a player. Aim at a player with a visible name and hold **F6** or **fn + F6** for a second. Release it before the next press.
4. If following starts, have the player perform a sustained gesture. Press **Right Shift** again during the gesture to sample their reported motion. Have them switch gestures without stopping first, then cancel. Test F6 on another player and then on empty space.
5. Equip the same voice as a second player. Aim at them and press **F7** or **fn + F7**. Have them use Hello several times, waiting for each response to finish. Compare the words both players hear, especially when the log shows multiple attempts. Repeat with Battlecry. Press **F6** on a different player and confirm both targets work. Stop each separately by aiming away and pressing its key.

The last `[EmoteMirror D11]` line helps locate the failure. Debug messages go to Mordhau's local console and log. The watcher reads the log and does not send anything.

| What the log shows | What to check next |
|---|---|
| Mount only | AutoLoader actor startup or logging itself is unconfirmed. |
| ReceiveBeginPlay without Construct | Look for a widget creation error. |
| Tick only on the menu map | Check widget recreation during loading. |
| Character level but no key detected | Check input focus and controller polling. |
| Right Shift detected without F6 | Try fn + F6 and check macOS function key settings. |
| F6 detected | Read the next line for the server check, HUD lookup or selection result. |
| Following without Remote MotionParam0 | Sample with Right Shift during the gesture to check motion detection. |
| RequestJump, StartCrouching or StopCrouching | Check that your character follows each movement once. Stop F6 during a mirrored crouch and check that you stand back up. |
| Voice mirroring enabled without Remote ReplicatedVoiceCommand | Press Right Shift before and after a new line to compare the reported values. |
| Voice request declined | The cooldown did not advance. Try again after your current line and cooldown have ended. |
| Voice variant unconfirmed | The audio component or its Type and SubType parameters could not confirm the requested command. No further attempts were made. |
| Matched voice variant | Compare with Target voice variant and check Voice attempts. A match confirms local audio parameters only. Ask the other player which phrase they heard. |
| Voice retry limit | The requested variation did not play within 128 attempts. Check that both players use the same voice and save the log. |
| Direct replacement | Expect RequestEmote in the same frame and a matching Local MotionParam0 shortly afterward. |
| Replacement not observed | The previous local motion was still active after 50 ms. Check whether RequestFeint cleared it. |

## Test in CrossOver

1. Quit Mordhau. Double-click `Install.command` in Finder or run `python3 install.py` from this folder. This expects the Steam bottle and an existing AutoLoader setup. It adds `dist/EmoteMirror.pak` to `Mordhau/Content/CustomPaks` and registers one actor in the existing AutoLoader section. It saves the original settings as `Game.ini.before-EmoteMirror` alongside `Game.ini`.
2. Start a community match with client mods enabled. With the HUD on, aim at a nearby player until their name is visible. Press **F6** (or **fn + F6**). Check for `Mirroring <player>` in your chat box. Aim away to confirm the selection stays locked.
3. Have them start and cancel a sustained gesture, repeat it, and switch to another. Check that the copied gesture is visible to them. Test a manual interruption and press **F6** while aiming away from players to stop following.
4. To remove the mod, quit Mordhau and double-click `Uninstall.command` or run `python3 install.py --remove`. This removes the mod's own entry and matching package. It preserves later edits to other settings.

The default bottle is `~/Library/Application Support/CrossOver/Bottles/Steam`. Pass `--bottle /path/to/bottle` to use another one. Run `python3 install.py --check` to check paths and registration settings without writing. If loading fails, check `drive_c/users/crossover/AppData/Local/Mordhau/Saved/Logs/Mordhau.log` inside the bottle for EmoteMirror, load errors and Blueprint warnings.

## Building and releasing

Run `python3 build.py` from the repository root. The build uses only Python’s standard library.

After building and testing, run `python3 package_release.py v1.0.0` to create the two ZIPs and `SHA256SUMS.txt` in `release/`. Pushing a tag like `v1.0.0` runs the [release workflow](.github/workflows/release.yml) on Windows. It builds, tests, packages and publishes the files to GitHub Releases. Use a tag like `v1.0.0-beta.1` for a prerelease.

1. `build.py` defines the AutoLoader actor and the viewport widget. It assembles the instructions that Unreal’s Blueprint virtual machine executes, including calls to Mordhau’s existing functions.
2. `ue426.py` writes each Blueprint as a pair of cooked files for the Windows game. The `.uasset` contains the package tables and the `.uexp` holds the exported objects and bytecode.
3. The same writer packs the four files into `dist/EmoteMirror.pak` with an index and SHA-1 hashes. The game supplies its existing animations at runtime.

The writer targets the UE 4.26.2 build tested here. A game update that changes serialization or the available functions may require changes to the writer or the mod.

## Verification

After building, run `python3 -m unittest -v`. The tests read the distributed archive, check hashes, package offsets, bytecode sizes and jumps, and run the decoded Tick logic with simulated game functions. No game assets are bundled.

The D4 test log showed 29 same-frame cancel and start attempts with no confirmed replacements. D5 uses a single RequestEmote for a direct switch and checks for a new local motion ID, including when the same gesture repeats. If the previous mirrored emote is still active after 50 ms, D5 requests cancellation of that copy. A remote stop still triggers cancellation immediately. D5 tracks pending starts for up to 250 ms and retries cancellation once after 150 ms if the same local motion is still active.

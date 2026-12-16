# Troubleshooting on macOS with CrossOver

Use the extracted macOS release folder for the steps below. From a source checkout, [build the mod](development.md) first, then open `installers/macos/`.

## Watch the game log

1. Quit Mordhau and run `Install.command`.
2. Double-click `Debug.command` to watch the local game log, then launch Mordhau. The watcher may show the previous session first. Look for the new session separator. You can also run `python3 debug.py` after the test for a snapshot.
3. Join a community server that allows client mods and spawn. Hold **Right Shift** for a second, then release it. This tests input without selecting a player. Aim at a player with a visible name and hold **F6** or **fn + F6** for a second. Release it before the next press.
4. If following starts, have the player perform a sustained gesture. Press **Right Shift** again during the gesture to sample their reported motion. Have them switch gestures without stopping first, then cancel. Test F6 on another player and then on empty space.
5. Equip the same voice as a second player. Aim at them and press **F7** or **fn + F7**. Have them use Hello several times, waiting for each response to finish. Compare the words both players hear, especially when the log shows multiple attempts. Repeat with Battlecry. Press **F6** on a different player and confirm both targets work. Stop each separately by aiming away and pressing its key.

Find the last line starting with `[MirrorMod <version>]`. Local builds use `[MirrorMod dev]`. Debug messages go to Mordhau's local console and log. The watcher reads the log and does not send anything.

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

1. Quit Mordhau. Double-click `Install.command` in Finder or run `python3 install.py` from this folder. This expects the Steam bottle and an existing AutoLoader setup. It adds `dist/MirrorMod.pak` to `Mordhau/Content/CustomPaks` and registers one actor in the existing AutoLoader section. It saves the original settings as `Game.ini.before-MirrorMod` alongside `Game.ini`.
2. Start a community match with client mods enabled. With the HUD on, aim at a nearby player until their name is visible. Press **F6** (or **fn + F6**). Check for `Mirroring <player>` in your chat box. Aim away to confirm the selection stays locked.
3. Have them start and cancel a sustained gesture, repeat it, and switch to another. Check that the copied gesture is visible to them. Test a manual interruption and press **F6** while aiming away from players to stop following.
4. To remove the mod, quit Mordhau and double-click `Uninstall.command` or run `python3 install.py --remove`. This removes the mod's own entry and matching package. It preserves later edits to other settings.

The default bottle is `~/Library/Application Support/CrossOver/Bottles/Steam`. Pass `--bottle /path/to/bottle` to use another one. Run `python3 install.py --check` to check paths and registration settings without writing. If loading fails, check `drive_c/users/crossover/AppData/Local/Mordhau/Saved/Logs/Mordhau.log` inside the bottle for MirrorMod, load errors and Blueprint warnings.

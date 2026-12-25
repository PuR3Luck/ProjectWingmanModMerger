# Wingman Hangar

A small, offline Project Wingman mod builder for the Steam 2.x release with Frontline 59. This independent tool takes inspiration from Project Sicario. It combines player loadouts, weapon settings and Conquest presets into one UE4 package. It can import selected weapon edits from other mods. It does not read Sicario patch scripts or merge arbitrary Unreal assets.

## Start

1. Install Python 3.10 or newer with Tk. No pip packages are needed. On Windows, open **Open_Hangar.cmd** or run `python editor.py`.
2. Select the game’s **ProjectWingman/Content/Paks** folder containing the original pakchunk0-WindowsNoEditor.pak.
3. Choose the preset and select **Refresh**. Use **Save as** to keep named JSON profiles. **Open profile** restores them.
4. Close the game. Back up your saves and move conflicting mods outside Content/Paks. **Export .pak** generates a standalone file. **Apply to game** updates ~mods/~Hangar_P.pak and, if present, three BetterPW.ini settings. It keeps old versions in a timestamped backups folder beside the editor. Export alone does not configure DLLs.
5. For standalone play choose **Enhanced squads** or **Stock** under Allies. For tactical orders, install [Better Project W 1.1](https://www.nexusmods.com/projectwingman/mods/932) separately and select **Better Project W**. Only the external mod supplies real-time AI decisions. Its DLLs, original archives and game data are excluded here.

## Default profile

- 600 STDM rounds before mission modifiers, dual lock, 3x other ammunition, 45% reload times for weapons with at least a one-second reload and 1.35x ordinary lock range. The double rack has a separate reserve. The default sets it to at least half the standard reserve.
- STDM and single-rack MLAA use the existing HMAA weapon class for agility. This can change model, damage and behaviour, including against ground targets. Turn it off to restore their original classes.
- Experimental guided targeting for conventional bomb and rocket rows uses the game's guided bomb and ground missile filters at 4.8 and 3.8 km. Some original names still say unguided. The large bomb keeps its native blast and the URS salvo setting increases to ten. The package cannot tune projectile turn rates, explosive radius or direct damage independently. A targeting flag alone does not guarantee homing.
- 21 campaign aircraft and three Conquest Mk.II variants. The Frontline 59 table uses main-campaign models, skins and stats. Existing hardpoint counts remain in place, including empty rails. The primary slot is STDM. Each active special slot gets 41 IDs including racks, internal guns, railguns, BML-U and experimental weapons. Aircraft with fixed loadouts are experimental. Some weapons may clip or fail to fire. Cut airframes are opt-in. Existing saves may override purchase and unlock flags.
- The two-crew flag allows existing dialogue where the mission supports it. It adds neither new dialogue nor physical cockpit models.
- **Mixed** caps late fighter and ace counts, reduces common ground clutter and delays airships to Alert 10. **Ace patrol**, **Fleet hunt**, **Ground attack** and **Turkey shoot** change normal spawn budgets. These are independent presets. They do not include the assets or bespoke encounters of Conquest Redone or ICE. Special mission objectives and Alert 0 can still use their original spawns.
- Better Project W owns the allied tables when selected. With Num Lock on, use numpad 1 for attack target, 2 for cover, 3 for free hunt, 4 for ground attack and 5 for mission objectives. The default editor profile requests a 60-second special cooldown, two allies per target and 35% retreat health. These orders may also affect campaign scripts. See the mod author's troubleshooting notes if needed.

## Merge and edit

In **Per weapon**, choose a weapon ID, enter the desired values and click **Set override**. Blank fields inherit global settings. **Clear override** removes the selected exception. The preview shows the resulting numbers.

Use **Merge weapon .pak** for trusted, standalone table mods below 64 MiB. The importer compares DWeaponDB to the original and merges ammunition, lock range and reload deltas by matching row and ID. The conflict prompt shows overlapping individual overrides. Accept to let the latest changes win. The importer ignores other assets, custom classes and new rows. It supports the uncompressed v3 layout and compatible v11 packages. Avoid loading the original imported mod alongside the export.

## Verification and recovery

Run `python -m unittest -v`. Set PW_PAKS to your Content/Paks directory if automatic detection fails. Tests read the installed archive and build in memory or temporary storage. Run Python without optimisation so binary checks stay enabled. The reference build is Steam 16671873. The reader is specific to these cooked tables and does not support encrypted packages.

Verify the hangar, both air and ground locks, WSO callouts and Conquest in game. Check BetterPW.log and BetterPW_Fix.log in ProjectWingman/Binaries/Win64 after launch. Passing format checks does not establish in-game compatibility.

To revert, close the game, move ~Hangar_P.pak outside Content/Paks and restore previous mods. For the optional AI, move its XINPUT1_3.dll, BetterPW_Fix.dll, BetterPW.ini and generated ~mods/ZZ_Better_Project_W folder out of the game. Keep unrelated files intact. Restore saved games only if needed.

Keep generated packages, extracted assets, archives, third-party DLLs and saves out of source control.


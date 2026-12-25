# Wingman Hangar

A small, offline Project Wingman mod builder for the Steam 2.x release with Frontline 59. This independent tool takes inspiration from Project Sicario. It combines player loadouts, weapon settings and Conquest presets into one UE4 package. It can import selected weapon edits from other mods. It does not read Sicario patch scripts or merge arbitrary Unreal assets.

## Start

1. Install Python 3.10 or newer with Tk. No pip packages are needed. On Windows, open **Open_Hangar.cmd** or run `python editor.py`.
2. Select the game’s **ProjectWingman/Content/Paks** folder containing the original pakchunk0-WindowsNoEditor.pak.
3. Choose the preset and select **Refresh**. Use **Save as** to keep named JSON profiles. **Open profile** restores them.
4. Close the game. Back up your saves and move conflicting mods outside Content/Paks. When upgrading, move the old `~Hangar_P.pak` outside Paks first. **Export .pak** generates a standalone file. **Apply to game** updates ~mods/~Hangar_1_P.pak and, if present, three BetterPW.ini settings. It keeps old versions in a timestamped backups folder beside the editor. Export alone does not configure DLLs.
5. For standalone play choose **Enhanced squads** or **Stock** under Allies. For tactical orders, install [Better Project W 1.1](https://www.nexusmods.com/projectwingman/mods/932) separately and select **Better Project W**. Only the external mod supplies real-time AI decisions. Its DLLs, original archives and game data are excluded here.

## Default profile

- 400 STDM rounds and 250 STDM-2 rounds before mission modifiers, dual lock, 3x other ammunition and 45% reload times for weapons with at least a one-second reload. The two reserves are independent fields on the Weapons tab. Older profiles keep their saved STDM count and default to 250 for STDM-2 when the field is absent. Per-weapon overrides still take priority.
- **Lock range** sets maximum acquisition distances. STDM and STDM-2 get 20,000 m, BML-U gets 50,000 m, other special missiles get 40,000 m, and guided conventional bombs and rockets get 10,000 m. Close targets remain eligible. Old profiles retain the legacy multiplier until you select separate ranges. Weapon overrides take priority. Guns, unguided standoff weapons, EUFB and railguns retain their original targeting.
- STDM and single-rack MLAA keep their native classes by default. The optional HMAA swap changes the model, damage and behaviour, including against ground targets. Leave it unchecked for the gentler guidance profile. Older saved profiles may still have it enabled.
- Experimental guided targeting for conventional bombs and rockets uses the game's guided bomb and ground missile filters. Some original names still say unguided. URS salvo size increases to ten. The package alone changes targeting eligibility. See the optional flight script for steering and damage.
- 21 campaign aircraft and three Conquest Mk.II variants. The Frontline 59 table uses main-campaign models, skins and stats. Existing hardpoint counts remain in place, including empty rails. The primary slot is STDM. Each active special slot gets 41 IDs including racks, internal guns, railguns, BML-U and experimental weapons. Aircraft with fixed loadouts are experimental. Some weapons may clip or fail to fire. Cut airframes are opt-in. Existing saves may override purchase and unlock flags.
- The two-crew flag allows existing dialogue where the mission supports it. It adds neither new dialogue nor physical cockpit models.
- **Mixed** caps late fighter and ace counts, reduces common ground clutter and delays airships to Alert 10. **Ace patrol**, **Fleet hunt**, **Ground attack** and **Turkey shoot** change normal spawn budgets. These are independent presets. They do not include the assets or bespoke encounters of Conquest Redone or ICE. Special mission objectives and Alert 0 can still use their original spawns.
- Conquest hiring uses the original limits and normal repeat price increases on every encounter preset. Rookie, Competent and Mercenary Pilots each cap at six, Frontline and Infamous Aces at three each and War Heroes at two. You can buy one each of the Anura, Arcion, Littoria and 205 Class airships, then upgrade them normally. The mod does not edit saves or dismiss existing hires.
- Keep the numbered `_1_P.pak` suffix so the hiring table takes priority over Better Project W's unlimited hire package. Better Project W still supplies the allied squadron upgrades when selected. With Num Lock on, use numpad 1 for attack target, 2 for cover, 3 for free hunt, 4 for ground attack and 5 for mission objectives. The default editor profile requests a 60-second special cooldown, two allies per target and 35% retreat health. These orders may also affect campaign scripts. See the mod author's troubleshooting notes if needed.

On an Xbox-compatible controller, hold **View / Back first**, then press D-pad Up to attack, Down to cover, Left to hunt freely, Right for ground targets or Y for objectives. The active order appears above the radar when the Better Project W HUD is enabled.

## Optional experimental flight script

The Lua script is separate from the package and the AI mod. It uses the same player hooks across modes. Live compatibility with each campaign, Conquest and other mods still needs flight testing.

1. Close the game. Back up any existing loader and mods. For a clean install, extract the standard [UE4SS 4.0.0 release](https://github.com/UE4SS-RE/RE-UE4SS/releases/tag/v4.0.0) into `ProjectWingman/Binaries/Win64`. Keep `dwmapi.dll` and the `ue4ss` directory together. Avoid overwriting another loader.
2. Copy `guidance.lua` to `ue4ss/Mods/WingmanGuidance/Scripts/main.lua`. Add `WingmanGuidance : 1` to `ue4ss/Mods/mods.txt`. A clean setup can set each bundled mod to 0, including Keybinds. Keep your own mod entries if using an existing setup.
3. Edit the configuration at the top of the installed `main.lua` with the game closed. Restart after editing. The editor only changes package settings and selected AI options. Keep the script's search bounds in sync with your package ranges. Set `guidedGround = false` when disabling the guided bomb and rocket option.

| Setting | Default | Intended effect |
|---|---:|---|
| bmlRange | 50,000 m | Scan in all directions after launch, share targets across the salvo and reacquire on loss |
| bmlCount / bmlInterval | 48 / 0.025 s | Set idle BML-U pods to 48 projectiles and cap the delay between launches |
| lockCooldown | 0.08 s | Cap observed decreasing numeric lock and targeting cooldowns. Boolean flags and increasing timers are left alone. HUD acquisition can take longer |
| angleScale / guidanceScale | 1.95 / 1.35 | Widen supported angle fields up to 90 degrees and scale available guidance coefficients. Regular missiles use 1.15x guidance |
| accelScale | 1.25x | Scale native steering input and interpolation. Regular missiles use 1.10x |
| missileMode | `"bearing"` | PN-style steering for player missiles. Use `"prediction"` for the previous aim-point model |
| missileLife | 60 s per class | Set each projectile class independently in the installed Lua script |
| leadSeconds | 4 s | Used by bombs, rockets and optional prediction mode. Regular missiles override this with 2 seconds in prediction mode |
| distantBml / distantInterval | 1,500 m / 0.05 s | Distant BML-U rounds update at most 20 times per second. Close rounds use the normal 25 ms interval. Missiles share candidate positions within a single update |
| retention / retrySeconds | 1.25 / 0.075 s | Coast through brief tracking loss, then retry acquisition. Destroyed, immune and friendly targets are excluded |
| bmlDamage | 2x | Scale native direct damage where available |
| bmlFuse / bmlSplash | 18 / 35 m | Trigger one extra burst near the primary. Secondary hostile targets take up to 55% of scaled damage, falling to zero at the edge |
| bombDamage / rocketDamage / blastScale | 1.6x / 1.5x / 1.4x | Scale exposed damage and blast fields where present |

**Missile lifetime and tracking**

In `main.lua`, change individual entries under `missileLife` and restart the game. For example, `MSSL=45` changes the standard missile timer while `QAAM=60` stays at a minute. Both BML-U variants have separate entries (`MISSILE_MICRO` and `MISSILE_MICRO_PLAYER`). Launchers sharing a projectile class share its timer. Missing or invalid values fall back to the profile life.

Bearing mode uses the change in target direction between game updates. It steers directly during initial acquisition, wide turns, interrupted tracking or when distance stops decreasing. It reuses existing position samples and skips the three prediction iterations. Native game steering still runs. Test both modes against crossing aircraft in Free Mission.

Edit the four entries under `profiles` in the installed script. Turn and acceleration are limits on the additional steering per axis. Speed is a one-time launch boost where the game exposes motion data. Missile life defaults to 60 seconds at launch. Rockets and bombs retain their minimum lifetimes. Impacts and scripted destruction can still end a flight early. The fuse multiplier applies to the native detonation distance where available. Blast radius determines how far damage spreads.

| Profile | Turn (°/s) | Acceleration (°/s²) | Speed | Life | Fuse |
|---|---:|---:|---:|---:|---:|
| BML-U | 285 | 2,200 | 1.15x | 60 s | 1.30x |
| Other missiles including STDM | 105 | 780 | 1.08x | 60 s | 1.15x |
| Guided rockets | 95 | 760 | 1.10x | 36 s | 1.25x |
| Guided bombs | 85 | 670 | 1.08x | 45 s | 1.25x |

**BML-U free fire** is enabled by default in Weapons. The package uses the original unguided rocket targeting filter to request manual launch with the normal fire button. It keeps the BML-U launcher and sets the salvo lock limit to 48. The script sets the actual pod count independently of reserve ammo. Select BML-U and fire even with no target box. Air, ship and ground targets in any direction become eligible after launch. Missiles search again when no targets are available. They do not add HUD boxes. Uncheck free fire and rebuild to restore native targeting, especially if playing without the script.

**BML-U reload** defaults to 6 seconds on the Weapons tab. This value is independent of the global reload multiplier. A per-weapon reload override takes priority.

Manual firing, pod count and guidance need live testing. Check for `BML-U pod count: 48` in the UE4SS log. Terrain, speed, target availability and native guidance can limit hits. The script skips unknown classes and uses player ownership or rack references. Projectiles with different movement systems may ignore rotation or lack tunable properties. Angle units are inferred from field values.

Run `lua test_guidance.lua` with Lua 5.4 from this directory to simulate launches without the game. For a flight check, look for `[WingmanGuidance]` in `ue4ss/UE4SS.log` after spawning and firing each type. Try free mission mode first. Confirm a rear target receives missiles, then check a turning air target and a moving ground target.

To disable the script, close the game and change its entry to `WingmanGuidance : 0`. To bypass a clean UE4SS install entirely, move its `dwmapi.dll` and `ue4ss` directory outside Win64. Leave Better Project W's files in place to keep orders.

## Merge and edit

In **Per weapon**, choose a weapon ID, enter the desired values and click **Set override**. Blank fields inherit global settings. **Clear override** removes the selected exception. The preview shows the resulting numbers.

Use **Merge weapon .pak** for trusted, standalone table mods below 64 MiB. The importer compares DWeaponDB to the original and merges ammunition, lock range and reload deltas by matching row and ID. The conflict prompt shows overlapping individual overrides. Accept to let the latest changes win. The importer ignores other assets, custom classes and new rows. It supports the uncompressed v3 layout and compatible v11 packages. Avoid loading the original imported mod alongside the export.

## Verification and recovery

Run `python -m unittest -v`. Set PW_PAKS to your Content/Paks directory if automatic detection fails. Tests read the installed archive and build in memory or temporary storage. Run Python without optimisation so binary checks stay enabled. The reference build is Steam 16671873. The reader is specific to these cooked tables and does not support encrypted packages.

Verify the hangar, both air and ground locks, WSO callouts and Conquest in game. Check BetterPW.log and BetterPW_Fix.log in ProjectWingman/Binaries/Win64 after launch. Passing format checks does not establish in-game compatibility.

To revert, close the game, move ~Hangar_1_P.pak outside Content/Paks and restore previous mods. For the optional AI, move its XINPUT1_3.dll, BetterPW_Fix.dll, BetterPW.ini and generated ~mods/ZZ_Better_Project_W folder out of the game. Keep unrelated files intact. Restore saved games only if needed.

Keep generated packages, extracted assets, archives, third-party DLLs and saves out of source control.


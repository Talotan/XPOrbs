# Changelog

This file covers the current feature release and its patches. For older versions, see the
[CurseForge files](https://www.curseforge.com/wow/addons/xp-orbs/files) or the
[GitHub releases](https://github.com/Talotan/XPOrbs/releases).

## 1.5.0 (2026-11-30)

### Before you update

- Your settings move into profiles: what you have now becomes the **Default** profile. If you ever go back to 1.4.3,
  it shows default settings (your profiles are kept and return when you update again), but pressing Reset on 1.4.3
  deletes every profile. To be safe, back up `WTF\Account\<account>\SavedVariables\XPOrbs.lua` with the game closed.

### Added

- **Profiles:** a Profile dropdown at the top of the General tab, with New, Copy from... and Delete. Each character
  remembers its profile, and new characters start on Default. The minimap button, zoom calibration and debug log are
  the same in every profile.
- **Secondary Colour** in the Look tab mixes a second colour in with your primary one, and **Secondary share** sets
  how many orbs use it. Off by default.
- **Landing point** in the Arrival tab: aim the orbs at a corner, an edge or the centre of the XP bar frame (standard
  anchoring), or leave it on Auto. **Set Landing Point** shows an orb where they will land, and **Test Glow**
  flashes the glow there.
- **Glow height** in the Arrival tab. Auto follows the bar's height.
- **Orb layer** in the Arrival tab draws the orbs above or below other windows.
- `/xporbs status` (or **Copy status** in the General tab) opens a window you can copy into a bug report.
  `/xporbs status chat` still prints it in chat.
- The minimap icon turns grey while the orbs are off.

### Changed

- **Reset this profile** and `/xporbs reset` reset only the profile you are using.
- The arrival glow on a bar stays inside the bar and matches its height.
- Orbs fly into XP bars near the top of the screen more gently, and no longer flip sides suddenly.
- While you pick the XP bar frame, the options step out of the way and a notice says what to do. Right-click cancels.
- The colour rows are now Primary Colour, Secondary Colour and Rested Orb Colour.

### Fixed

- The XP bar setup window is no longer offered while a dialogue addon hides the UI.
- The preview's orbs keep animating smoothly while you change a setting.
- A corpse you kept targeted no longer takes the pop from another kill.
- No stray burst of orbs at login.
- Fixed a possible error when the game hides threat or rested XP from addons.

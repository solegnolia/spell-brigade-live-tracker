@echo off
if not exist "%~dp0release\SpellBrigadeTracker.exe" (
  echo SpellBrigadeTracker.exe was not found.
  echo Download the portable package from GitHub Releases instead of the source-code ZIP.
  start "" "https://github.com/solegnolia/spell-brigade-live-tracker/releases/latest"
  pause
  exit /b 1
)
start "Spell Brigade Live Tracker" "%~dp0release\SpellBrigadeTracker.exe"

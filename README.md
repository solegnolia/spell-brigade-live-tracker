# The Spell Brigade Live Tracker

A local, read-only dashboard for tracking hero rank progress, XP and gold
during a run in *The Spell Brigade*.

## Download for Windows

[**Download the portable app (ZIP)**](https://github.com/solegnolia/spell-brigade-live-tracker/releases/latest/download/SpellBrigadeLiveTracker-1.0.0.zip)

Do **not** use GitHub's **Code → Download ZIP** button to run the tracker.
That archive contains source code only. Download the portable ZIP above, then:

1. Extract the ZIP anywhere on your computer.
2. Run `Start_Live_Tracker.cmd`.
3. The dashboard opens automatically in your default browser.

Python and Node.js are not required.

## Features

- Live hero rank and current rank XP progress
- XP and gold earned during the current run
- XP rate, gold rate and cumulative XP charts
- Rank milestones and a projected path to rank 10
- Russian and English interface languages
- Local-only operation: the dashboard does not send data over the internet

## Download and run

If the browser does not open automatically, go to `http://127.0.0.1:8766/`.

## Safety

The tracker opens the game process with read-only permissions. It does not
write to game memory, save files, the registry, or the network.

## Development

```powershell
python rank_dashboard.py
```

Then open `http://127.0.0.1:8766/`.

## Disclaimer

This is an unofficial community project and is not affiliated with
Bolt Blaster Games.

## Development note

This project was created with assistance from ChatGPT.

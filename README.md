# The Spell Brigade Live Tracker

A local, read-only dashboard for tracking hero rank progress, XP and gold
during a run in *The Spell Brigade*.

## Features

- Live hero rank and current rank XP progress
- XP and gold earned during the current run
- XP rate, gold rate and cumulative XP charts
- Rank milestones and a projected path to rank 10
- Russian and English interface languages
- Local-only operation: the dashboard does not send data over the internet

## Run the tracker

1. Start `release/SpellBrigadeTracker.exe`.
2. The dashboard opens automatically in your default browser.
3. If needed, open `http://127.0.0.1:8766/` manually.

The packaged application does not require Python or Node.js.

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

# ⚛ Chain Reaction — LAN Multiplayer

A Python implementation of the classic **Chain Reaction** board game with local multiplayer (2–4 players on one machine) and **LAN multiplayer** (2 players over a network). Built entirely with Python's standard library — no external dependencies required.

---

## 🎮 What is Chain Reaction?

Chain Reaction is a strategic turn-based game played on a grid. Players take turns placing orbs into cells. When a cell accumulates enough orbs to reach its **critical mass**, it explodes — sending orbs into all neighbouring cells and converting them to the current player's colour, potentially triggering a chain of explosions. The last player with orbs remaining on the board wins.

**Critical mass rules:**
- Corner cells → 2 orbs
- Edge cells → 3 orbs
- Inner cells → 4 orbs

---

## ✨ Features

- **Local multiplayer** — 2, 3, or 4 players on the same machine
- **LAN multiplayer** — 2 players over a local network (or localhost)
- **Responsive layout** — board and fonts scale automatically to fit any screen size
- **Animated explosions** — chain reactions with particle effects and sparks
- **Pulsing orbs** — the active player's orbs glow and pulse
- **Undo support** — step back one move (local and network play)
- **Fireworks win screen** — with auto-return to menu
- **Robust networking** — auto-retries ports 55555–55564 if the default is busy
- **No dependencies** — uses only Python's standard library (`tkinter`, `socket`, `threading`, `json`)

---

## 🖥️ Requirements

- Python **3.7+**
- `tkinter` (included with most Python installations)
- `DejaVu Sans Mono` font (standard on Ubuntu/Debian; comes with most Linux distros)

### Install tkinter if missing

**Ubuntu / Debian:**
```bash
sudo apt install python3-tk
```

**Fedora / RHEL:**
```bash
sudo dnf install python3-tkinter
```

**macOS** (via Homebrew):
```bash
brew install python-tk
```

**Windows:** tkinter is bundled with the official Python installer from python.org.

---

## 🚀 Running the Game

```bash
python3 chain_reaction_lan.py
```

Or on Windows:
```bash
python chain_reaction_lan.py
```

---

## 🌐 LAN Multiplayer Setup

### Hosting a game

1. Run the game and click **Host Game**
2. A dialog will display your **local IP address** and **port**
3. Share that IP with the other player
4. Wait for them to connect — the game starts automatically

### Joining a game

1. Run the game and click **Join Game**
2. Enter the host's IP address when prompted
3. The game starts once the connection is established

> Both players must be on the **same local network** (home Wi-Fi, office LAN, or both on localhost for testing).

### Port already in use?

If you see `Address already in use`, the previous session's port hasn't been released yet. Fix it with:

```bash
fuser -k 55555/tcp
```

The game also automatically tries ports **55555–55564** as fallback, so in most cases it recovers on its own.

---

## 🕹️ How to Play

| Action | How |
|---|---|
| Place an orb | Click any empty cell, or any cell you already own |
| Trigger explosion | A cell auto-explodes when it hits critical mass |
| Win | Be the last player with orbs on the board |
| Undo | Click **UNDO** to revert your last move |
| Restart | Click **RESTART** to reset the board |

---

## 📁 Project Structure

```
chain_reaction_lan.py   # Single-file game — everything is here
README.md               # This file
```

---

## ⚙️ Configuration

At the top of `chain_reaction_lan.py` you can tweak:

| Constant | Default | Description |
|---|---|---|
| `ROWS` | `9` | Number of rows on the board |
| `COLS` | `6` | Number of columns on the board |
| `PORT` | `55555` | Default TCP port for LAN play |
| `ANIM_DELAY` | `40` | Explosion animation speed (ms per frame) |
| `FONT_FAMILY` | `"DejaVu Sans Mono"` | UI font (change if not available on your system) |

Board size and layout scale automatically — changing `ROWS`/`COLS` just works.

---

## 🐛 Known Issues & Troubleshooting

| Problem | Fix |
|---|---|
| `X Error: BadLength (RenderAddGlyphs)` on Linux | The font `Courier New` triggers an Xlib bug on some systems. This build uses `DejaVu Sans Mono` to avoid it. |
| `OSError: [Errno 98] Address already in use` | Run `fuser -k 55555/tcp` to free the port, or the game will auto-fallback to 55556–55564. |
| Game window too large / too small | The layout auto-scales to your screen. Minimum supported resolution is roughly 800×600. |
| Can't connect on LAN | Ensure both machines are on the same network and no firewall is blocking port 55555. |

---

## 📜 License

MIT License — free to use, modify, and distribute.

---

## 🙏 Credits

Inspired by the classic **Chain Reaction** mobile game. Built with Python and `tkinter`.

# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

`visualizer.py` is a terminal-based ASCII music visualizer. Press keyboard keys to play musical notes; the terminal renders an animated waveform using curses.

## Running the App

```bash
python3 visualizer.py
```

**Dependencies:**
- `numpy` — waveform generation
- `pygame` — audio playback (optional; app runs without it, but silently)

```bash
pip3 install numpy pygame
```

## Architecture

The script is single-file with two concurrent concerns:

- **Audio thread** (`play_note` via `threading.Thread`): generates a stereo int16 numpy array with attack/decay envelope and plays it via `pygame.sndarray`.
- **Main loop** (`run` inside `curses.wrapper`): redraws the terminal at ~33 fps. Each frame, it reads `active_notes` (protected by `wave_lock`) and superposes per-note sine waves into a 2D `grid`, then maps amplitude to characters from `CHARS = ' ·∘○◉●'`.

`wave_buffer` and `active_notes` are the shared state; all writes use `wave_lock`.

## Key Bindings

| Keys | Notes |
|------|-------|
| `a s d f g h j k` | ド レ ミ ファ ソ ラ シ ド (white keys) |
| `w e t y u` | sharps / black keys |
| `q` | quit |

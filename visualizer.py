#!/usr/bin/env python3
"""
ASCII Music Visualizer
キーボードで音を弾くと、ターミナルに波形がアニメーション表示される。

Controls:
  a s d f g h j k  → ド レ ミ ファ ソ ラ シ ド (白鍵)
  w e   t y u      → 黒鍵 (半音)
  q                → 終了
"""

import sys
import os
import curses
import math
import time
import threading
import numpy as np

try:
    import pygame
    import pygame.sndarray
    PYGAME_OK = True
except ImportError:
    PYGAME_OK = False

# --- 音程設定 ---
BASE_FREQ = 261.63  # C4 (ド)
KEY_NOTE_MAP = {
    'a': ('ド',   0),
    'w': ('ド#',  1),
    's': ('レ',   2),
    'e': ('レ#',  3),
    'd': ('ミ',   4),
    'f': ('ファ', 5),
    't': ('ファ#',6),
    'g': ('ソ',   7),
    'y': ('ソ#',  8),
    'h': ('ラ',   9),
    'u': ('ラ#', 10),
    'j': ('シ',  11),
    'k': ('ド↑', 12),
}

SAMPLE_RATE = 44100
WAVE_DURATION = 0.8  # seconds

# --- 波形データ ---
wave_lock = threading.Lock()
wave_buffer = []     # (amplitude, freq, phase_offset)
active_notes: list[tuple[float, str]] = []  # (time, note_name)


def freq_of(semitone: int) -> float:
    return BASE_FREQ * (2 ** (semitone / 12))


def generate_wave(freq: float, duration: float = WAVE_DURATION) -> np.ndarray:
    t = np.linspace(0, duration, int(SAMPLE_RATE * duration), endpoint=False)
    wave = (
        0.5 * np.sin(2 * np.pi * freq * t) +
        0.25 * np.sin(2 * np.pi * freq * 2 * t) +
        0.15 * np.sin(2 * np.pi * freq * 3 * t)
    )
    # エンベロープ (attack/decay)
    attack = int(SAMPLE_RATE * 0.01)
    envelope = np.ones(len(t))
    envelope[:attack] = np.linspace(0, 1, attack)
    envelope[int(SAMPLE_RATE * 0.3):] *= np.linspace(1, 0, len(t) - int(SAMPLE_RATE * 0.3))
    wave = wave * envelope
    wave = (wave * 32767).astype(np.int16)
    return np.column_stack([wave, wave])  # stereo


def play_note(freq: float) -> None:
    if not PYGAME_OK:
        return
    try:
        wave = generate_wave(freq)
        sound = pygame.sndarray.make_sound(wave)
        sound.play()
    except Exception:
        pass


# --- ビジュアライザー ---
CHARS = ' ·∘○◉●'
BAR_CHARS = '▁▂▃▄▅▆▇█'


def compute_wave_row(t_offset: float, freq: float, width: int) -> list[float]:
    """1行分の波形振幅を返す"""
    cols = []
    for x in range(width):
        phase = (x / width) * 2 * math.pi * 3 + t_offset * freq * 0.05
        val = math.sin(phase) * math.exp(-t_offset * 0.8)
        cols.append(val)
    return cols


def run(stdscr: "curses._CursesWindow") -> None:
    curses.curs_set(0)
    stdscr.nodelay(True)
    stdscr.timeout(30)

    # カラー設定
    curses.start_color()
    curses.use_default_colors()
    curses.init_pair(1, curses.COLOR_CYAN,    -1)
    curses.init_pair(2, curses.COLOR_GREEN,   -1)
    curses.init_pair(3, curses.COLOR_YELLOW,  -1)
    curses.init_pair(4, curses.COLOR_MAGENTA, -1)
    curses.init_pair(5, curses.COLOR_RED,     -1)
    curses.init_pair(6, curses.COLOR_WHITE,   -1)

    if PYGAME_OK:
        pygame.mixer.init(frequency=SAMPLE_RATE, size=-16, channels=2, buffer=512)

    start_time = time.time()

    piano_keys = "  a  w  s  e  d  f  t  g  y  h  u  j  k"
    note_names = " ド ド# レ レ# ミ ファ ファ# ソ ソ# ラ ラ# シ ド↑"

    while True:
        now = time.time() - start_time
        height, width = stdscr.getmaxyx()
        stdscr.erase()

        # タイトル
        title = "🎹  ASCII Music Visualizer  🎹"
        try:
            stdscr.addstr(0, max(0, (width - len(title)) // 2), title,
                          curses.color_pair(6) | curses.A_BOLD)
        except curses.error:
            pass

        # 波形描画エリア
        viz_rows = height - 8
        mid_row = viz_rows // 2 + 1

        with wave_lock:
            notes_snapshot = list(active_notes)

        # 各ノートの波を重ね合わせて描画
        grid: list[list[float]] = [[0.0] * width for _ in range(viz_rows)]

        for note_time, note_name in notes_snapshot:
            age = now - note_time
            if age > WAVE_DURATION:
                continue
            freq_match = next(
                (freq_of(s) for k, (n, s) in KEY_NOTE_MAP.items() if n == note_name), None
            )
            if freq_match is None:
                continue
            cols = compute_wave_row(age, freq_match, width)
            color_idx = int(age / WAVE_DURATION * (viz_rows // 2))
            for x, val in enumerate(cols):
                row = mid_row + int(val * (viz_rows // 2 - 1))
                row = max(1, min(viz_rows - 1, row))
                grid[row][x] += abs(val)

        # グリッド描画
        for row in range(1, viz_rows):
            for col in range(width - 1):
                v = min(grid[row][col], 1.0)
                if v < 0.05:
                    ch = ' '
                    color = 1
                else:
                    idx = int(v * (len(CHARS) - 1))
                    ch = CHARS[idx]
                    color = 1 + int(v * 4)
                try:
                    stdscr.addch(row, col, ch, curses.color_pair(color))
                except curses.error:
                    pass

        # 中央ライン
        try:
            stdscr.addstr(mid_row, 0, '─' * (width - 1), curses.color_pair(1))
        except curses.error:
            pass

        # 現在の音名表示
        with wave_lock:
            recent = [n for t, n in active_notes if now - t < 0.5]
        note_display = '  '.join(recent[-5:]) if recent else '---'
        try:
            stdscr.addstr(viz_rows + 1, 2,
                          f"♪ {note_display:<30}", curses.color_pair(3) | curses.A_BOLD)
        except curses.error:
            pass

        # ピアノキーガイド
        try:
            stdscr.addstr(height - 4, 2, piano_keys, curses.color_pair(6))
            stdscr.addstr(height - 3, 2, note_names,  curses.color_pair(2))
            stdscr.addstr(height - 2, 2,
                          "Press keys to play notes  |  q = quit",
                          curses.color_pair(1))
        except curses.error:
            pass

        stdscr.refresh()

        # キー入力
        try:
            key = stdscr.getkey()
        except curses.error:
            key = None

        if key == 'q':
            break

        if key and key in KEY_NOTE_MAP:
            note_name, semitone = KEY_NOTE_MAP[key]
            freq = freq_of(semitone)
            threading.Thread(target=play_note, args=(freq,), daemon=True).start()
            with wave_lock:
                active_notes.append((now, note_name))
                # 古いノートを削除
                active_notes[:] = [(t, n) for t, n in active_notes
                                   if now - t < WAVE_DURATION + 0.1]

        # 古いノートをクリーンアップ
        with wave_lock:
            active_notes[:] = [(t, n) for t, n in active_notes
                               if now - t < WAVE_DURATION + 0.1]

    if PYGAME_OK:
        pygame.mixer.quit()


def main() -> None:
    if not PYGAME_OK:
        print("Warning: pygame not available. Sound will be disabled.")
        print("Install with: pip3 install pygame")
        time.sleep(1)

    os.environ.setdefault('TERM', 'xterm-256color')
    curses.wrapper(run)
    print("Bye! 🎵")


if __name__ == '__main__':
    main()

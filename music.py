"""An original backing track, generated from scratch so there is nothing to license.

120 beats per minute, so one beat is exactly 15 video frames.
"""
import wave

import numpy as np

RATE = 44100
BEAT = 0.5
# Root, third, fifth and octave of A minor, F, C and G.
CHORDS = [(220.0, 261.63, 329.63, 440.0), (174.61, 220.0, 261.63, 349.23),
          (261.63, 329.63, 392.0, 523.25), (196.0, 246.94, 293.66, 392.0)]


def track(path, beats, drop_beat, reveal_beats):
    """drop_beat: the music stops for two beats, then lands on the #1 reveal.
    reveal_beats: where each price appears, marked with a rising chime."""
    out = np.zeros(int(beats * BEAT * RATE), dtype=np.float64)
    random = np.random.default_rng(7)

    def add(beat, sound, volume):
        start = int(beat * BEAT * RATE)
        end = min(len(out), start + len(sound))
        if end > start:
            out[start:end] += volume * sound[:end - start]

    def seconds(length):
        return np.arange(int(length * RATE)) / RATE

    def tone(frequency, length, decay, harmonics=(1, 0.35, 0.12)):
        t = seconds(length)
        wave_ = sum(level * np.sin(2 * np.pi * frequency * (i + 1) * t) for i, level in enumerate(harmonics))
        return wave_ * np.exp(-decay * t) * np.minimum(1, t * 250)

    t = seconds(0.32)
    kick = np.sin(2 * np.pi * (48 * t + 9 * (1 - np.exp(-28 * t)))) * np.exp(-11 * t)
    t = seconds(0.18)
    clap = np.diff(random.standard_normal(len(t) + 1)) * np.exp(-26 * t)
    t = seconds(0.05)
    hat = np.diff(random.standard_normal(len(t) + 1)) * np.exp(-90 * t)

    for beat in range(beats):
        if drop_beat <= beat < drop_beat + 2:
            continue
        chord = CHORDS[beat // 4 % 4]
        opening = beat < 4
        if not opening:
            add(beat, kick, 0.75)
            if beat % 2:
                add(beat, clap, 0.10)
            add(beat, tone(chord[0] / 2, 0.45, 5), 0.24)
        for half in (0, 0.5):
            add(beat + half, hat, 0.03 if half == 0 else 0.06)
            add(beat + half, tone(chord[int(beat * 2 + half * 2) % 4] * 2, 0.5, 8), 0.10)

    # A rising sweep into the first card and into the #1 reveal.
    for target in (4, drop_beat + 2):
        t = seconds(2 * BEAT)
        sweep = np.sin(2 * np.pi * (180 * t + 260 * t ** 2)) * (t / t[-1]) ** 2
        add(target - 2, sweep, 0.10)
    for i, beat in enumerate(reveal_beats):
        for step, frequency in enumerate((659.25, 783.99, 1046.5)):
            add(beat + step * 0.12, tone(frequency * 2 ** (i / 12), 0.7, 6), 0.13)
    for frequency in CHORDS[2]:
        add(drop_beat + 2, tone(frequency, 1.6, 2.2), 0.14)
    add(drop_beat + 2, kick, 0.5)

    fade = int(0.8 * RATE)
    out[-fade:] *= np.linspace(1, 0, fade)
    out = np.tanh(out * 1.2)
    pcm = (out / np.abs(out).max() * 0.8 * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as file:
        file.setnchannels(2)
        file.setsampwidth(2)
        file.setframerate(RATE)
        file.writeframes(np.column_stack([pcm, pcm]).tobytes())

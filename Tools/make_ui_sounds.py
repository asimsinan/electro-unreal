# U51: the HUD's sounds (import_ui_sounds.py takes them into /Game/UI/Sounds): the hand-over's chime, as a driving
# game's "done": two bell notes a fifth apart (C6 then G6), each with its octave and a soft fifth over it, struck and
# dying away (0.9 s), mono 44.1 kHz 16-bit. Written as Import/ui/sound_delivered.wav.
# Run: python3 Tools/make_ui_sounds.py
import math
import os
import struct
import wave

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "Import", "ui")
os.makedirs(OUT, exist_ok=True)
RATE, LEN = 44100, 0.9
samples = [0.0] * int(RATE * LEN)
for start, f in ((0.0, 1046.5), (0.11, 1568.0)):
    for k, (mul, amp) in enumerate(((1.0, 1.0), (2.0, .35), (3.0, .12))):
        for i in range(int(start * RATE), len(samples)):
            t = i / RATE - start
            env = min(1.0, t / .004) * math.exp(-t * (5.5 + 3 * k))  # (a quick strike, the higher partials dying sooner)
            samples[i] += .32 * amp * env * math.sin(2 * math.pi * f * mul * t)
peak = max(abs(s) for s in samples)
with wave.open(os.path.join(OUT, "sound_delivered.wav"), "wb") as w:
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(RATE)
    w.writeframes(b"".join(struct.pack("<h", int(32000 * .8 * s / peak)) for s in samples))
print("UI_SOUNDS", sorted(f for f in os.listdir(OUT) if f.startswith("sound_")))

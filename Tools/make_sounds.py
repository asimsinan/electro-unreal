# U50.2b: the world's sounds, synthesised (no recordings to license), 44.1 kHz mono WAV in Import/sound/:
#   city   a 40 s loop: the far traffic's low hum and rumble (U60: alone; its loudness the cars within 200 m)
#   city_busy  a 40 s loop: short car passes (tyres and engine, pitch falling), horns, scooters: heard only with
#          cars near by (the game sets its loudness by the cars within 60 m of the camera; none there, silent)
#   sea    a 40 s loop: the Bosphorus lapping at the quay (U62.4: low, soft: a slow wash under 300 Hz and small laps
#          under 900 Hz; before, swells of 150-3000 Hz noise, "çok rahatsız edici"), a gull far off now and then
#   ev_motor  a 6 s loop: an electric motor's whine (200 Hz and its harmonics, the inverter's faint 2.4 kHz); the game
#          raises its pitch with the speed and its loudness as the motor pulls or brakes (U62.5)
#   ev_road   a 10 s loop: the tyres' and the road's roar, low noise; the game raises it with the speed
#   horn   a ferry's horn: one 3.5 s blast at 110 Hz with its harmonics
# Run: uv run --with numpy python Tools/make_sounds.py
import os
import wave

import numpy as np

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Import", "sound")
SR = 44100
rng = np.random.default_rng(1453)


def lowpass(x, fc):
    """One-pole low-pass filter."""
    a = np.exp(-2 * np.pi * fc / SR)
    y = np.empty_like(x)
    acc = 0.0
    for i, v in enumerate(x):
        acc = (1 - a) * v + a * acc
        y[i] = acc
    return y


def band(x, lo, hi):
    return lowpass(x, hi) - lowpass(x, lo)


def loop(x, fade=2.0):
    """Cross-fade the end into the start so the loop has no seam."""
    n = int(fade * SR)
    w = np.linspace(0, 1, n)
    x[:n] = x[:n] * w + x[-n:] * (1 - w)
    return x[:-n]


def write(name, x, peak=.8):
    os.makedirs(OUT, exist_ok=True)
    x = x / max(np.max(np.abs(x)), 1e-9) * peak
    with wave.open(os.path.join(OUT, name + ".wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((x * 32767).astype("<i2").tobytes())
    print("SOUND", name, round(len(x) / SR, 1), "s")


T = 42.0
n = int(T * SR)
t = np.arange(n) / SR
# the city: a low engine hum and rumble, short car passes (tyres, 1-2.5 s, rising and falling in pitch as they go
# by: no long swells, which sound like surf), horns, a scooter now and then
brown = np.cumsum(rng.standard_normal(n))
brown -= lowpass(brown, 8)  # no drift
city = lowpass(brown, 180) * .015
hum = sum(np.sin(2 * np.pi * f * t + rng.uniform(0, 6)) * w for f, w in ((47, 1), (94, .5), (141, .25)))
city += hum * (.6 + .4 * np.sin(2 * np.pi * .07 * t)) * .02
busy = np.zeros(n)
for _ in range(34):
    c, d = rng.uniform(0, T), rng.uniform(1.0, 2.5)
    env = np.exp(-((t - c) / (d / 4)) ** 2)
    m = np.abs(t - c) < d
    tyre = np.zeros(n)
    tyre[m] = band(rng.standard_normal(m.sum()), 500, 2600)
    eng = np.zeros(n)
    f = rng.uniform(70, 130) * (1 + .06 * np.tanh(-(t[m] - c) * 3))  # the engine's note drops as it passes
    eng[m] = np.sign(np.sin(2 * np.pi * np.cumsum(f) / SR)) * .3
    busy += (tyre * .5 + lowpass(eng, 600)) * env * rng.uniform(.3, .7)
for _ in range(9):
    c, d, f = rng.uniform(1, T - 1), rng.uniform(.12, .6), rng.uniform(380, 520)
    env = lowpass(((t > c) & (t < c + d)) * 1.0, 30)
    busy += (np.sign(np.sin(2 * np.pi * f * t)) * .5 + np.sin(2 * np.pi * f * 1.26 * t) * .5) * env * .06
for _ in range(3):  # a scooter: a buzzing two-stroke going by
    c = rng.uniform(2, T - 4)
    env = np.exp(-((t - c) / .9) ** 2)
    f = 160 * (1 + .1 * np.tanh(-(t - c) * 2))
    busy += lowpass(np.sign(np.sin(2 * np.pi * np.cumsum(f) / SR)), 1500) * env * .08
write("city", loop(city), .5)
write("city_busy", loop(busy), .5)

# the sea: water lapping at the quay: a slow low wash, small laps, a gull far off
wash = lowpass(brown, 300)
sea = wash / np.sqrt((wash ** 2).mean()) * (.6 + .4 * np.sin(2 * np.pi * t / 7.0)) * .5  # (each part by its own loudness)
laps = np.zeros(n)
pos = 0.0
while pos < T - 1:
    d = rng.uniform(.35, .7)
    env = np.clip((t - pos) / .06, 0, 1) * np.exp(-np.clip(t - pos - .06, 0, None) / (d * .5))
    m = (t >= pos) & (t < pos + 3 * d)
    lap = np.zeros(n)
    lap[m] = band(rng.standard_normal(m.sum()), 250, rng.uniform(600, 900))
    laps += lap * env * rng.uniform(.6, 1.)
    pos += rng.uniform(.8, 2.5)
sea += laps / np.sqrt((laps ** 2).mean()) * .45
for _ in range(2):
    c = rng.uniform(1, T - 2)
    for k in range(rng.integers(2, 4)):  # a gull's call, soft and far: a few falling cries
        c0, d = c + k * .5, rng.uniform(.25, .4)
        m = (t > c0) & (t < c0 + d)
        u = (t[m] - c0) / d
        f = 2000 - 700 * u
        ph = 2 * np.pi * np.cumsum(f) / SR
        sea[m] += (np.sin(ph) + .25 * np.sin(2 * ph)) * np.sin(np.pi * u) ** .8 * .08
write("sea", loop(lowpass(sea, 2500)), .5)

# the ferry's horn
th = np.arange(int(4.2 * SR)) / SR
env = np.clip(th / .25, 0, 1) * np.clip((3.6 - th) / .5, 0, 1)
f0 = 110 * (1 + .004 * np.sin(2 * np.pi * 5 * th))
ph = 2 * np.pi * np.cumsum(f0) / SR
horn = sum(np.sin(k * ph) / k ** .9 for k in range(1, 12)) * env
write("horn", lowpass(horn, 1800), .8)

# U62.5, U62.18: the electric van, as one sounds inside: nearly silent; a soft high whine from the motor and its
# inverter (800 Hz and two faint overtones, every partial a whole number of cycles in the 6 s loop: no seam), the game
# raising its pitch to 40 km/h and then holding it; the tyres on the road a low, smooth roar (no hiss), the game raising
# it to 60 km/h and then holding it. (U62.5's 200 Hz motor with strong harmonics was "çok yüksek ve rahatsız edici")
TM = 6.0
tm = np.arange(int(TM * SR)) / SR
motor = np.sin(2 * np.pi * 800 * tm) + .2 * np.sin(2 * np.pi * 1600 * tm + 1.) + .06 * np.sin(2 * np.pi * 2400 * tm + 2.)
write("ev_motor", motor, .5)
TR = 11.0
br = np.cumsum(np.random.default_rng(63).standard_normal(int(TR * SR)))
br -= lowpass(br, 8)
road = lowpass(br, 350)
road = road / np.sqrt((road ** 2).mean())
mid = band(np.random.default_rng(64).standard_normal(int(TR * SR)), 350, 900)
road += mid / np.sqrt((mid ** 2).mean()) * .12
write("ev_road", loop(lowpass(road, 1200), 1.0), .5)

#!/usr/bin/env python3
"""
Semana 3 — Sync Long e correção de offset de frequência.

Experiências (todas em simulação, com o modelo de scripts/wifi_sim.py):

  1. Varredura de CFO: aplica-se um desvio conhecido à trama transmitida e
     comparam-se as estimativas do Sync Short (lag 16) e do Sync Long (lag 64)
     com o valor real, até a descodificação do SIGNAL deixar de funcionar.
  2. Efeito da entrada atrasada: o ramo COPY do Sync Long lê a segunda entrada.
     Desloca-se a trama de (sync_length - delay) amostras para mostrar o que
     acontece quando o atraso não é igual a sync_length (= 240 no flowgraph).
  3. |corr| do filtro emparelhado LONG: os quatro picos, o par separado de 64
     amostras e a estimativa df = arg(first*conj(second))/64 (eq. 6 e 7).

Saídas: results/w3_freq_offset.csv, results/w3_long_corr.png,
        results/w3_freq_offset.png, results/w3_delay.csv
"""

import csv
import os
import sys

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wifi_sim as w

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results")
os.makedirs(OUT, exist_ok=True)

RAD_TO_HZ = w.FS / (2 * np.pi)


def ber(a, b):
    n = min(len(a), len(b))
    return float(np.mean(np.asarray(a[:n]) != np.asarray(b[:n])))


def run_frame(df_hz=0.0, snr_db=None):
    np.random.seed(2)
    fr = w.make_frame(100)
    s = w.apply_cfo(fr["samples"], df_hz)
    if snr_db is not None:
        s = w.add_noise(s, snr_db)
    rx = w.receive(s)
    if not rx["ok"]:
        return fr, None
    data = w.decode_data(rx["symbols"][1:], fr["encoding"])
    rx["ber"] = ber(data, fr["scrambled_bits"])
    return fr, rx


# --------------------------------------------------------------------------- #
# 1. Varredura de CFO
# --------------------------------------------------------------------------- #
DF_KHZ = [-1200, -800, -600, -400, -300, -150, -75, -40, 0, 40, 75, 150,
          300, 400, 600, 800, 1200]
rows = []
print("=== 1. offset de frequencia ===")
print(f"{'df real':>9} {'df short':>10} {'df long':>10} {'total':>10} "
      f"{'SIGNAL':>7} {'len':>5} {'BER':>6}")
for df_khz in DF_KHZ:
    df = df_khz * 1e3
    fr, rx = run_frame(df)
    if rx is None:
        rows.append((df_khz, np.nan, np.nan, np.nan, False, 0, np.nan))
        print(f"{df_khz:>9} {'--':>10} {'--':>10} {'--':>10} {'nao':>7}")
        continue
    d_short = rx["df_short"] * RAD_TO_HZ
    d_long = rx["df_long"] * RAD_TO_HZ
    total = d_short + d_long
    sig = rx["signal"]
    rows.append((df_khz, d_short, d_long, total, bool(sig["parity_ok"]),
                 sig["length"], rx["ber"]))
    print(f"{df_khz:>9} {d_short/1e3:>9.1f}k {d_long/1e3:>9.1f}k {total/1e3:>9.1f}k "
          f"{str(bool(sig['parity_ok'])):>7} {sig['length']:>5} {rx['ber']:>6.3f}")

with open(os.path.join(OUT, "w3_freq_offset.csv"), "w", newline="") as f:
    wr = csv.writer(f)
    wr.writerow(["df_real_khz", "df_short_hz", "df_long_hz", "df_total_hz",
                 "signal_ok", "length", "ber_scrambled"])
    for r in rows:
        wr.writerow(r)

# --- figura: estimativa vs real e erro ---
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.2))
real = np.array([r[0] for r in rows], dtype=float)
est = np.array([r[3] / 1e3 for r in rows], dtype=float)
ok = np.array([r[4] for r in rows], dtype=bool)
ax1.plot(real, real, "k--", lw=1, label="ideal")
ax1.plot(real[ok], est[ok], "o", label="estimado (short + long)")
if (~ok).any():
    ax1.plot(real[~ok], est[~ok], "x", label="SIGNAL nao descodifica")
ax1.set_xlabel("desvio aplicado (kHz)")
ax1.set_ylabel("desvio estimado (kHz)")
ax1.set_title("Sync Short + Sync Long")
ax1.grid(alpha=0.3)
ax1.legend()
ax2.plot(real, est - real, "o-")
ax2.axhline(0, color="k", lw=1)
ax2.axvline(625, color="r", ls=":", lw=1)
ax2.axvline(-625, color="r", ls=":", lw=1)
ax2.set_xlabel("desvio aplicado (kHz)")
ax2.set_ylabel("erro (kHz)")
ax2.set_title("erro da estimativa (limite do lag 16: +-625 kHz)")
ax2.grid(alpha=0.3)
fig.tight_layout()
fig.savefig(os.path.join(OUT, "w3_freq_offset.png"), dpi=130)
plt.close(fig)

# --------------------------------------------------------------------------- #
# 2. |corr| do filtro emparelhado para um CFO de 100 kHz
# --------------------------------------------------------------------------- #
fr, rx = run_frame(100e3)
corr = rx["corr"]
fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 6), sharex=True)
ax1.plot(np.abs(corr), lw=1)
for p in rx["peaks"]:
    ax1.axvline(p, color="r", ls="--", lw=1)
ax1.set_ylabel("|corr|")
ax1.set_title(f"Sync Long, CFO = 100 kHz: par de picos {rx['peaks']} "
              f"(df = {rx['df_long']*RAD_TO_HZ/1e3:.1f} kHz)")
ax1.grid(alpha=0.3)
ax2.plot(np.angle(corr), lw=1)
ax2.set_xlabel("amostra dentro da janela de sync_length")
ax2.set_ylabel("arg(corr) (rad)")
ax2.grid(alpha=0.3)
fig.tight_layout()
fig.savefig(os.path.join(OUT, "w3_long_corr.png"), dpi=130)
plt.close(fig)

# --------------------------------------------------------------------------- #
# 3. Efeito da entrada atrasada (Delay: 240 no flowgraph)
# --------------------------------------------------------------------------- #
print("\n=== 2. atraso da segunda entrada (sync_length = 240) ===")
np.random.seed(2)
fr = w.make_frame(100)
s = w.apply_cfo(fr["samples"], 40e3)
frames, _ = w.sync_short(s)
t0, df_short = frames[0]
x = s[t0:] * np.exp(-1j * df_short * np.arange(len(s) - t0))
sl = w.sync_long(x)
true_start = fr["lts_start"] - t0 + 32          # corpo do 1.o LTS, relativo a x

delay_rows = []
print(f"{'delay':>6} {'desvio':>7} {'inicio*':>9} {'SIGNAL':>7} {'EVM':>7}")
for delay in [0, 40, 64, 80, 120, 160, 200, 224, 240, 256, 280, 320]:
    # o ramo COPY le x[frame_start - delay]; com o atraso certo
    # (delay = sync_length) o desvio e zero.
    delta = 240 - delay
    y = w.sync_long_copy(x, sl["frame_start"] + delta, sl["df"])
    syms = w.strip_cp(y)
    eq, met, H = w.frame_equalizer(syms)
    sig = w.decode_signal((eq[0].real < 0).astype(int))
    ref = np.sign(eq[0].real)
    evm = float(np.sqrt(np.mean(np.abs(eq[0] - ref) ** 2) /
                        np.mean(np.abs(ref) ** 2)))
    delay_rows.append((delay, delta, sl["frame_start"] + delta,
                       bool(sig["parity_ok"]), sig["length"], evm))
    print(f"{delay:>6} {delta:>7} {sl['frame_start']+delta:>9} "
          f"{str(bool(sig['parity_ok'])):>7} {evm:>7.3f}")

with open(os.path.join(OUT, "w3_delay.csv"), "w", newline="") as f:
    wr = csv.writer(f)
    wr.writerow(["delay_amostras", "desvio_amostras", "inicio_trama",
                 "signal_ok", "length", "evm_signal"])
    for r in delay_rows:
        wr.writerow(r)

print(f"\ninicio verdadeiro do corpo do LTS (relativo a x): {true_start}")
print("ficheiros:", ", ".join(sorted(os.listdir(OUT))))

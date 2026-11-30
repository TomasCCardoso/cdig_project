#!/usr/bin/env python3
"""
Semana 6 — Equalização (LS) e Signal Field (secções 2.6 e 2.7).

O equalizador LS estima o canal nos dois símbolos de treino longos,
    H[k] = (Y1[k] + Y2[k]) / (2 * LONG[k])
e divide cada subportadora de dados por H[k]. A SNR estimada é a de ls.cc:
    snr = 10*log10( (sum|Y1+Y2|^2 / sum|Y1-Y2|^2) / 2 )

O SIGNAL é sempre BPSK 1/2: 48 símbolos igualizados -> decisão dura ->
desentrelaçamento -> Viterbi (K=7) -> 24 bits: 4 de taxa (MSB primeiro na
transmissão), 1 reservado, 12 de comprimento (LSB primeiro), paridade e 6 de
cauda.

Experiências:

  1. As 8 taxas: gera-se uma trama de cada taxa (rate_field do transmissor) e
     verifica-se que o SIGNAL descodifica a taxa e o comprimento certos.
  2. Rugosidade residual do canal: mostra-se H[k] estimado para um canal com
     multipath e o SIGNAL equalizado. Como o LS divide subportadora a
     subportadora, um canal selectivo é corrigido, mas a SNR estimada por
     ls.cc assume que |Y1-Y2| é só ruído.
  3. Varredura de SNR: quando é que o SIGNAL deixa de descodificar?

Saídas: results/w6_rates.csv, results/w6_snr.csv, results/w6_equalizer.png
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


def run(s, fr):
    frames, _ = w.sync_short(s)
    if not frames:
        return None
    t0, df_short = frames[0]
    x = s[t0:] * np.exp(-1j * df_short * np.arange(len(s) - t0))
    sl = w.sync_long(x)
    y = w.sync_long_copy(x, sl["frame_start"], sl["df"])
    eps0 = (df_short - sl["df"]) * w.FS / (2 * np.pi * 5.18e9)
    syms = w.strip_cp(y)
    eq, met, H = w.frame_equalizer(syms, eps0=eps0)
    sig = w.decode_signal((eq[0].real < 0).astype(int))
    return dict(eq=eq, H=H, signal=sig, metrics=met)


# --------------------------------------------------------------------------- #
# 1. O SIGNAL das oito taxas (trama sem dados)
# --------------------------------------------------------------------------- #
print("=== SIGNAL para as oito taxas ===")
print(f"{'encoding':>10} {'rate TX':>8} {'rate RX':>8} {'n_dbps':>7} "
      f"{'len':>5} {'ok':>3}")
rate_rows = []
for name, (rf, n_bpsc, n_cbps, n_dbps) in w.ENCODINGS.items():
    np.random.seed(5)
    s = w.add_noise(w.make_signal_frame(rf, 100), 30)
    r = run(s, None)
    sig = r["signal"]
    ok = bool(sig["parity_ok"] and sig["length"] == 100
              and sig["encoding"] == name)
    rate_rows.append((name, rf, sig["rate_field"], n_dbps, sig["length"], ok))
    print(f"{name:>10} {rf:>8} {sig['rate_field']:>8} {n_dbps:>7} "
          f"{sig['length']:>5} {str(ok):>3}")

# --- payload nas modulações de taxa 1/2 (o modelo não implementa puncturing) ---
print("\n=== payload (taxas 1/2) ===")
for name in ("BPSK_1_2", "QPSK_1_2", "QAM16_1_2"):
    np.random.seed(6)
    fr = w.make_frame(100, encoding_name=name)
    s = w.add_noise(fr["samples"], 30)
    r = run(s, fr)
    data = w.decode_data(r["eq"][1:], name)
    n = min(len(data), len(fr["scrambled_bits"]))
    ber = float(np.mean(data[:n] != fr["scrambled_bits"][:n]))
    print(f"{name:>10}: {fr['n_data_syms']} simbolos, {n} bits, BER {ber:.3f}, "
          f"SIGNAL {bool(r['signal']['parity_ok'])}")

with open(os.path.join(OUT, "w6_rates.csv"), "w", newline="") as f:
    wr = csv.writer(f)
    wr.writerow(["encoding", "rate_field_tx", "rate_field_rx", "n_dbps",
                 "length_descodificado", "ok"])
    for r in rate_rows:
        wr.writerow(r)

# --------------------------------------------------------------------------- #
# 2. H estimado com multipath
# --------------------------------------------------------------------------- #
taps = np.zeros(12, dtype=complex)
taps[0] = 1.0
taps[3] = 0.45 * np.exp(1j * 1.1)
taps[7] = 0.25 * np.exp(-1j * 2.0)

np.random.seed(5)
fr = w.make_frame(100)
s = w.apply_channel(fr["samples"], taps)
s = w.add_noise(s, 25)[: len(fr["samples"])]
r = run(s, fr)
k = np.arange(64) - 32
mask = (k >= -26) & (k <= 26) & (k != 0)
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.4))
ax1.plot(k[mask], np.abs(r["H"][mask]), "o-", ms=3)
ax1.set_xlabel("subportadora k")
ax1.set_ylabel("|H[k]|")
ax1.set_title("canal estimado (taps em 0, 3 e 7 amostras)")
ax1.grid(alpha=0.3)
ax2.plot(r["eq"][0].real, r["eq"][0].imag, "o", ms=4, alpha=0.7)
ax2.axhline(0, color="k", lw=0.5)
ax2.axvline(0, color="k", lw=0.5)
ax2.set_xlabel("I")
ax2.set_ylabel("Q")
ax2.set_title("48 símbolos do SIGNAL depois da equalização")
ax2.grid(alpha=0.3)
fig.suptitle(f"Semana 6: H estimado e constelação do SIGNAL "
             f"(SNR do canal, 25 dB; length = {r['signal']['length']})", fontsize=10)
fig.tight_layout()
fig.savefig(os.path.join(OUT, "w6_equalizer.png"), dpi=130)
plt.close(fig)
print(f"\nmultipath: length={r['signal']['length']} "
      f"parity={bool(r['signal']['parity_ok'])} "
      f"encoding={r['signal']['encoding']}")

# --------------------------------------------------------------------------- #
# 3. Varredura de SNR
# --------------------------------------------------------------------------- #
print("\n=== SNR: descodificacao do SIGNAL ===")
snr_rows = []
print(f"{'SNR':>4} {'SIGNAL ok':>10} {'length ok':>10} {'taxa ok':>8}")
for snr in [30, 20, 15, 12, 10, 8, 6, 4, 2]:
    n_sig = n_len = n_enc = 0
    trials = 10
    for trial in range(trials):
        np.random.seed(2000 + trial)
        fr = w.make_frame(100)
        s = w.add_noise(fr["samples"], snr)
        r = run(s, fr)
        if r is None:
            continue
        sig = r["signal"]
        n_sig += int(bool(sig["parity_ok"]))
        n_len += int(sig["length"] == fr["length"])
        n_enc += int(sig["encoding"] == fr["encoding"])
    snr_rows.append((snr, n_sig / trials, n_len / trials, n_enc / trials))
    print(f"{snr:>4} {n_sig:>7}/{trials} {n_len:>7}/{trials} {n_enc:>5}/{trials}")

with open(os.path.join(OUT, "w6_snr.csv"), "w", newline="") as f:
    wr = csv.writer(f)
    wr.writerow(["snr_db", "taxa_paridade_ok", "taxa_length_ok", "taxa_encoding_ok"])
    for r in snr_rows:
        wr.writerow(r)

print("\nresultados em results/: w6_rates.csv, w6_snr.csv, w6_equalizer.png")

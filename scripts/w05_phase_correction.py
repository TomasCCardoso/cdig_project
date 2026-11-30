#!/usr/bin/env python3
"""
Semana 5 — Correção de fase (secção 2.5).

O frame_equalizer estima em cada símbolo a fase comum `beta` a partir dos
quatro pilotos e roda o símbolo por exp(-j*beta):

    beta = arg(p*s11 + p*s39 + p*s25 - p*s53),  p = POLARITY[(n-2) % 127]

Estima também o desvio de frequência residual `er`, comparando os pilotos com
os do símbolo anterior, e integra-o com alpha = 0,1.

Experiência: parte-se dos símbolos já alinhados e aplica-se um CFO residual
conhecido (o que sobra quando a estimativa do Sync Long não é exata). Com a
correção de fase ligada, beta segue esse desvio e o SIGNAL equaliza; sem ela,
a constelação roda símbolo a símbolo.

Saídas: results/w5_phase.png, results/w5_phase.csv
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


def evm_bpsk(sym):
    ref = np.sign(np.real(sym))
    ref[ref == 0] = 1
    return float(np.sqrt(np.mean(np.abs(sym - ref) ** 2) /
                         np.mean(np.abs(ref) ** 2)))


def add_residual_cfo(symbols, df):
    """Multiplica o símbolo n por exp(j*2*pi*df*n*80/FS): desvio residual."""
    out = []
    for n, s in enumerate(symbols):
        k = np.arange(len(s))
        out.append(s * np.exp(1j * 2 * np.pi * df * (n * 80 + k) / w.FS))
    return out


DFS_KHZ = [0, 3, 8, 15, 30]
rows = []
fig, axes = plt.subplots(len(DFS_KHZ), 2, figsize=(11, 2.2 * len(DFS_KHZ)))
print(f"{'CFO residual':>13} {'SIGNAL com':>11} {'SIGNAL sem':>11} "
      f"{'EVM com':>8} {'EVM sem':>8} {'beta final':>11}")

for i, df_khz in enumerate(DFS_KHZ):
    np.random.seed(5)
    fr = w.make_frame(100)
    syms = add_residual_cfo(w.strip_cp(fr["samples"][192:]), df_khz * 1e3)

    eq_on, met, H = w.frame_equalizer(syms, track_phase=True)
    eq_off, _, _ = w.frame_equalizer(syms, track_phase=False)

    beta = np.degrees(np.unwrap([m["beta"] for m in met]))
    er_hz = np.array([m["er"] for m in met]) * 2 * np.pi * 5.18e9
    evm_on = [evm_bpsk(e) for e in eq_on]
    evm_off = [evm_bpsk(e) for e in eq_off]
    sig_on = w.decode_signal((eq_on[0].real < 0).astype(int))
    sig_off = w.decode_signal((eq_off[0].real < 0).astype(int))

    rows.append((df_khz, bool(sig_on["parity_ok"]), bool(sig_off["parity_ok"]),
                 float(np.mean(evm_on)), float(np.mean(evm_off)), beta[-1]))
    print(f"{df_khz:>10} kHz {str(bool(sig_on['parity_ok'])):>11} "
          f"{str(bool(sig_off['parity_ok'])):>11} {np.mean(evm_on):>8.3f} "
          f"{np.mean(evm_off):>8.3f} {beta[-1]:>9.1f}o")

    ax0, ax1 = axes[i]
    ax0.plot(beta, "o-", ms=3, label="beta medido")
    ax0.plot(np.degrees(2 * np.pi * df_khz * 1e3 * np.arange(len(beta)) * 80 / w.FS),
             "k--", lw=1, label="2*pi*df*n*80/FS")
    ax0.set_ylabel("beta (o)")
    ax0.set_title(f"CFO residual {df_khz} kHz", fontsize=9)
    ax0.grid(alpha=0.3)
    if i == 0:
        ax0.legend(fontsize=8)
    ax1.plot(evm_on, lw=1, label="com correção")
    ax1.plot(evm_off, lw=1, ls="--", label="sem correção")
    ax1.set_title(f"EVM: {np.mean(evm_on):.2f} / {np.mean(evm_off):.2f}", fontsize=9)
    ax1.grid(alpha=0.3)
    if i == 0:
        ax1.legend(fontsize=8)

for ax in axes[-1]:
    ax.set_xlabel("símbolo (0 = SIGNAL)")
fig.suptitle("Semana 5: fase comum dos pilotos e EVM por símbolo", fontsize=11)
fig.tight_layout()
fig.savefig(os.path.join(OUT, "w5_phase.png"), dpi=130)
plt.close(fig)

with open(os.path.join(OUT, "w5_phase.csv"), "w", newline="") as f:
    wr = csv.writer(f)
    wr.writerow(["cfo_residual_khz", "signal_ok_com_correcao",
                 "signal_ok_sem_correcao", "evm_medio_com", "evm_medio_sem",
                 "beta_final_graus"])
    for r in rows:
        wr.writerow(r)

print("\nresultados em results/: w5_phase.png, w5_phase.csv")

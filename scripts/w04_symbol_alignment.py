#!/usr/bin/env python3
"""
Semana 4 — Alinhamento de símbolos (secção 2.4, eq. 6-8).

Experiências:

  1. Réplica da Fig. 3: |c[n]| do Sync Short e |corr| do Sync Long, com os
     quatro picos do filtro emparelhado e o par separado de 64 amostras.
  2. Precisão do início de trama com ruído: para cada SNR, mede-se o erro
     entre o frame_start encontrado e a posição verdadeira do 1.o LTS, mais a
     taxa de descodificação correta do SIGNAL.
  3. Erro de relógio de amostragem (ppm): o alinhamento mantém-se, mas a fase
     deriva ao longo da trama (é o que a Semana 5 corrige).

Saídas: results/w4_alignment.png, results/w4_snr.csv, results/w4_clock.csv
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


def measure(s, fr):
    """Devolve (t0, frame_start_abs, erro, signal_ok, ber) para uma captura."""
    frames, (a, p, c) = w.sync_short(s)
    if not frames:
        return None
    t0, df_short = frames[0]
    x = s[t0:] * np.exp(-1j * df_short * np.arange(len(s) - t0))
    sl = w.sync_long(x)
    abs_start = t0 + sl["frame_start"]
    # o pico do filtro emparelhado cai uma amostra antes do corpo do LTS
    erro = abs_start - (fr["lts_start"] + 31)
    y = w.sync_long_copy(x, sl["frame_start"], sl["df"])
    eq, met, H = w.frame_equalizer(w.strip_cp(y))
    sig = w.decode_signal((eq[0].real < 0).astype(int))
    data = w.decode_data(eq[1:], fr["encoding"])
    n = min(len(data), len(fr["scrambled_bits"]))
    ber = float(np.mean(data[:n] != fr["scrambled_bits"][:n]))
    return dict(t0=t0, df_short=df_short, frame_start=sl["frame_start"],
                abs_start=abs_start, erro=erro, c=c, corr=sl["corr"],
                peaks=sl["peaks"], signal=sig, ber=ber)


# --------------------------------------------------------------------------- #
# 1. Fig. 3 (sem ruído)
# --------------------------------------------------------------------------- #
np.random.seed(3)
fr = w.make_frame(100)
m = measure(fr["samples"], fr)
fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 6.4))
ax1.plot(np.abs(m["c"]), lw=1)
ax1.axhline(0.8, color="r", ls="--", lw=1, label="threshold = 0,8")
ax1.axvline(m["t0"], color="g", ls=":", lw=1.5, label=f"deteção t0 = {m['t0']}")
ax1.set_ylabel("|c[n]|")
ax1.set_title("Sync Short: patamar da STF (periodicidade de 16 amostras)")
ax1.legend(loc="lower right")
ax1.grid(alpha=0.3)
ax2.plot(np.abs(m["corr"]), lw=1)
for p in m["peaks"]:
    ax2.axvline(p, color="r", ls="--", lw=1)
ax2.set_xlabel("amostra")
ax2.set_ylabel("|corr|")
ax2.set_title(f"Sync Long: picos {m['peaks']} (separados de "
              f"{abs(m['peaks'][1]-m['peaks'][0])}), frame_start = {m['frame_start']}")
ax2.grid(alpha=0.3)
fig.tight_layout()
fig.savefig(os.path.join(OUT, "w4_alignment.png"), dpi=130)
plt.close(fig)
print(f"sem ruido: t0={m['t0']} frame_start={m['frame_start']} "
      f"erro={m['erro']:+d} amostras signal_ok={bool(m['signal']['parity_ok'])} "
      f"ber={m['ber']:.3f}")

# --------------------------------------------------------------------------- #
# 2. Precisão com ruído
# --------------------------------------------------------------------------- #
SNRS = [30, 25, 20, 17, 14, 12, 10, 8, 6, 4]
TRIALS = 8
snr_rows = []
print("\n=== precisao com ruido (8 realizacoes por ponto) ===")
print(f"{'SNR':>4} {'detecao':>8} {'erro medio':>11} {'erro max':>9} "
      f"{'SIGNAL ok':>10} {'BER':>6}")
for snr in SNRS:
    errs, n_ok, n_sig, bers = [], 0, 0, []
    for trial in range(TRIALS):
        np.random.seed(1000 + trial)
        fr = w.make_frame(100)
        s = w.add_noise(fr["samples"], snr)
        r = measure(s, fr)
        if r is None:
            continue
        n_ok += 1
        errs.append(r["erro"])
        n_sig += int(bool(r["signal"]["parity_ok"]))
        bers.append(r["ber"])
    if not errs:
        snr_rows.append((snr, 0, np.nan, np.nan, 0.0, np.nan))
        print(f"{snr:>4} {0:>8} {'--':>11} {'--':>9} {0.0:>10} {'--':>6}")
        continue
    snr_rows.append((snr, n_ok / TRIALS, float(np.mean(errs)),
                     float(np.max(np.abs(errs))), n_sig / TRIALS,
                     float(np.mean(bers))))
    print(f"{snr:>4} {n_ok}/{TRIALS:<6} {np.mean(errs):>+11.2f} "
          f"{np.max(np.abs(errs)):>9.0f} {n_sig}/{TRIALS:<8} {np.mean(bers):>6.3f}")

with open(os.path.join(OUT, "w4_snr.csv"), "w", newline="") as f:
    wr = csv.writer(f)
    wr.writerow(["snr_db", "taxa_deteccao", "erro_medio_amostras",
                 "erro_max_abs", "taxa_signal_ok", "ber_scrambled"])
    for r in snr_rows:
        wr.writerow(r)

# --------------------------------------------------------------------------- #
# 3. Erro de relógio de amostragem
# --------------------------------------------------------------------------- #
print("\n=== erro de relogio de amostragem ===")
clock_rows = []
print(f"{'ppm':>5} {'frame_start':>12} {'SIGNAL':>7} {'BER':>6} {'drift beta':>11}")
for ppm in [0, 10, 20, 40, 80, 160]:
    np.random.seed(3)
    fr = w.make_frame(100)
    s = w.apply_clock_offset(fr["samples"], ppm)
    r = measure(s, fr)
    if r is None:
        clock_rows.append((ppm, -1, False, np.nan, np.nan))
        print(f"{ppm:>5} {'--':>12}")
        continue
    y = w.sync_long_copy(
        s[r["t0"]:] * np.exp(-1j * r["df_short"] * np.arange(len(s) - r["t0"])),
        r["frame_start"], 0.0)
    eq, met, H = w.frame_equalizer(w.strip_cp(y))
    drift = met[-1]["beta"] - met[0]["beta"] if met else np.nan
    clock_rows.append((ppm, r["abs_start"], bool(r["signal"]["parity_ok"]),
                       r["ber"], drift))
    print(f"{ppm:>5} {r['abs_start']:>12} "
          f"{str(bool(r['signal']['parity_ok'])):>7} {r['ber']:>6.3f} "
          f"{np.degrees(drift):>10.1f}o")

with open(os.path.join(OUT, "w4_clock.csv"), "w", newline="") as f:
    wr = csv.writer(f)
    wr.writerow(["ppm", "inicio_trama_abs", "signal_ok", "ber_scrambled",
                 "drift_beta_rad"])
    for r in clock_rows:
        wr.writerow(r)

print("\nficheiros em results/: w4_alignment.png, w4_snr.csv, w4_clock.csv")

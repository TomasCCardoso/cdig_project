#!/usr/bin/env python3
"""
Semana 2 — OFDM Sync Short: limiares de deteção e um caso de falha.

O critério do bloco (`lib/sync_short.cc`) é o dos dois estados:

    SEARCH: uma amostra conta quando c[n] > threshold; são precisas
            MIN_PLATEAU amostras consecutivas e a amostra seguinte insere a
            tag `wifi_start` (linhas 74-90).
    COPY:   continua a procurar; só aceita outra trama depois de ter copiado
            mais de MIN_GAP = 480 amostras (linha 105), e regressa a SEARCH
            ao fim de MAX_SAMPLES = 540*80 = 43200 amostras (linha 124).

Experiências:

  1. Varrimento de `threshold` (0,3 a 0,95) e `min_plateau` (1, 2, 3) a várias
     SNR, com 6 tramas separadas por silêncio. Uma deteção conta como acerto se
     cair dentro do STF da trama (160 amostras); as restantes são espúrias. O
     erro é o jitter do índice detetado face à posição de referência (a de uma
     trama limpa).
  2. Caso de falha: um sinal periódico de 16 amostras que não é um preâmbulo
     802.11a produz c[n] ≈ 1 e é detetado. Mostra-se também o que acontece no
     fim abrupto de um burst não periódico: como c[n] = |a[n]|/p[n] e só o
     denominador cai, o rácio explode (Cauchy-Schwarz).

O modelo `wifi_sim.sync_short` implementa apenas o estado SEARCH; aqui replica-se
também o COPY, porque é ele que decide o número de tags por trama.

Saídas: results/w2_thresholds.csv, results/w2_thresholds.png,
        results/w2_false_alarm.csv, results/w2_false_alarm.png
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

N_WIN = 48          # window_size do flowgraph
STF = 160           # janela em que a deteção é atribuída a uma trama
MIN_GAP = 480       # sync_short.cc:25
MAX_SAMPLES = 540 * 80   # sync_short.cc:26


# --------------------------------------------------------------------------- #
# Réplica dos estados SEARCH/COPY de sync_short.cc sobre uma sequência c[n]
# --------------------------------------------------------------------------- #
def detect(c, threshold, min_plateau, min_gap=MIN_GAP, max_samples=MAX_SAMPLES):
    tags = []
    state, plateau, copied = "SEARCH", 0, 0
    for i in range(len(c)):
        if c[i] > threshold:
            if plateau < min_plateau:
                plateau += 1
            elif state == "SEARCH":
                tags.append(i)
                state, copied, plateau = "COPY", 0, 0
            elif copied > min_gap:
                tags.append(i)
                copied, plateau = 0, 0
        else:
            plateau = 0
        if state == "COPY":
            copied += 1
            if copied >= max_samples:
                state, plateau, copied = "SEARCH", 0, 0
    return tags


# --------------------------------------------------------------------------- #
# Sinal de teste: várias tramas separadas por silêncio + ruído
# --------------------------------------------------------------------------- #
def multiframe(n_frames=6, psdu_len=100, gap=4000, snr_db=20.0, seed=1):
    rng = np.random.default_rng(seed)
    frame = w.make_frame(psdu_len)["samples"]
    total = n_frames * (len(frame) + gap)
    s = np.zeros(total, dtype=complex)
    starts = []
    for f in range(n_frames):
        i = f * (len(frame) + gap)
        s[i:i + len(frame)] = frame
        starts.append(i)
    p_noise = 1.0 / 10 ** (snr_db / 10.0)           # potência da trama ≈ 1
    s += np.sqrt(p_noise / 2) * (rng.standard_normal(total) +
                                 1j * rng.standard_normal(total))
    return s, starts


def offsets_of_detection():
    """
    Deslocamento entre o início verdadeiro da trama e o índice detetado, para
    cada (threshold, min_plateau). Depende do limiar porque c[n] sobe ao longo
    de ~60 amostras: um limiar mais baixo cruza-o mais cedo.
    """
    frame = w.make_frame(100)["samples"]
    s = np.zeros(1000 + len(frame) + 1000, dtype=complex)
    s[1000:1000 + len(frame)] = frame
    _, _, c = w.autocorr_coeff(s, N_WIN)
    return {(thr, mp): detect(c, thr, mp)[0] - 1000
            for thr in [0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95]
            for mp in [1, 2, 3]}


# --------------------------------------------------------------------------- #
# Experiência 1 — varrimento dos limiares
# --------------------------------------------------------------------------- #
def one_run(c, starts, thr, mp, off):
    """Deteções dentro do STF de cada trama contam como acerto; as restantes são espúrias."""
    tags = np.array(detect(c, thr, mp), dtype=int)
    matched, errors = 0, []
    for st in starts:
        cand = tags[(tags >= st) & (tags <= st + STF)]
        if len(cand):
            matched += 1
            errors.append(float(cand[0] - (st + off)))   # jitter assinado
    spurious = sum(1 for i in tags
                   if not any(st <= i <= st + STF for st in starts))
    return matched, spurious, (float(np.mean(errors)) if errors else np.nan)


def sweep(offsets, n_real=4):
    """Média de `n_real` realizações de ruído por ponto (sementes 1..n_real)."""
    rows = []
    for snr in [4, 6, 8, 12, 20]:
        signals = [multiframe(snr_db=snr, seed=seed) for seed in range(1, n_real + 1)]
        corrs = [w.autocorr_coeff(s, N_WIN)[2] for s, _ in signals]
        for thr in [0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95]:
            for mp in [1, 2, 3]:
                off = offsets[(thr, mp)]
                m, sp, er = [], [], []
                for (s, starts), c in zip(signals, corrs):
                    a, b, e = one_run(c, starts, thr, mp, off)
                    m.append(a)
                    sp.append(b)
                    er.append(e)
                rows.append(dict(snr_db=snr, threshold=thr, min_plateau=mp,
                                 deslocamento=off,
                                 tramas_detetadas=float(np.mean(m)),
                                 falsos_positivos=float(np.mean(sp)),
                                 erro_medio=float(np.nanmean(er)) if not np.all(np.isnan(er)) else float("nan")))
    return rows


def plot_sweep(rows, path):
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    thrs = sorted({r["threshold"] for r in rows})
    snrs = sorted({r["snr_db"] for r in rows})
    cmap = plt.get_cmap("viridis")
    for k, snr in enumerate(snrs):
        sub = sorted([r for r in rows if r["snr_db"] == snr and r["min_plateau"] == 2],
                     key=lambda r: r["threshold"])
        axes[0].plot(thrs, [r["tramas_detetadas"] for r in sub], "o-",
                     color=cmap(k / max(len(snrs) - 1, 1)), label=f"{snr} dB")
        axes[1].semilogy(thrs, [max(r["falsos_positivos"], 0.5) for r in sub], "o-",
                         color=cmap(k / max(len(snrs) - 1, 1)), label=f"{snr} dB")
    axes[0].set(xlabel="threshold", ylabel="tramas detetadas (média de 4)",
                title="Deteções dentro do STF (min_plateau = 2)", ylim=(-0.2, 6.4))
    axes[1].set(xlabel="threshold", ylabel="deteções espúrias",
                title="Falsos positivos / fragmentação")
    for ax in axes:
        ax.grid(alpha=0.3, which="both")
        ax.legend(fontsize=8)
    fig.suptitle("Sync Short: threshold vs SNR (N_win = 48, 6 tramas de 100 bytes)")
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


# --------------------------------------------------------------------------- #
# Experiência 2 — casos de falha
# --------------------------------------------------------------------------- #
def periodic_interferer(n=6000, period=16, seed=2):
    """Sinal periódico de 16 amostras: não é um preâmbulo 802.11a."""
    rng = np.random.default_rng(seed)
    pat = rng.standard_normal(period) + 1j * rng.standard_normal(period)
    pat /= np.sqrt(np.mean(np.abs(pat) ** 2))
    s = np.tile(pat, n // period + 1)[:n]
    return s + 1e-4 * (rng.standard_normal(n) + 1j * rng.standard_normal(n))


def abrupt_burst(n_burst=3000, n_total=9000, seed=3):
    """Burst de ruído (não periódico) que termina abruptamente."""
    rng = np.random.default_rng(seed)
    s = np.zeros(n_total, dtype=complex)
    s[2000:2000 + n_burst] = rng.standard_normal(n_burst) + \
        1j * rng.standard_normal(n_burst)
    s += 1e-6 * (rng.standard_normal(n_total) + 1j * rng.standard_normal(n_total))
    return s, (2000, 2000 + n_burst)


def false_alarm():
    rows = []
    s_int = periodic_interferer()
    s_burst, burst = abrupt_burst()
    for name, s in [("periodico", s_int), ("fim_de_burst", s_burst)]:
        _, _, c = w.autocorr_coeff(s, N_WIN)
        tags = detect(c, 0.8, 2)
        rows.append(dict(caso=name, c_max=float(np.max(c)),
                         c_max_pos=int(np.argmax(c)), deteccoes=len(tags),
                         primeira_deteccao=int(tags[0]) if tags else -1))
    return rows, s_int, s_burst, burst


def plot_false_alarm(s_int, s_burst, burst, path):
    fig, axes = plt.subplots(2, 1, figsize=(11, 6))
    for ax, (name, s, vline) in zip(
            axes, [("periódico de 16 amostras", s_int, None),
                   ("burst de ruído com fim abrupto", s_burst, burst[1])]):
        _, _, c = w.autocorr_coeff(s, N_WIN)
        ax.plot(c, lw=0.7)
        ax.axhline(0.8, color="r", ls="--", lw=1, label="threshold = 0,8")
        tags = detect(c, 0.8, 2)
        if tags:
            ax.plot(tags, [c[t] for t in tags], "rx", ms=7,
                    label=f"tags wifi_start: {len(tags)}")
        if vline is not None:
            ax.axvline(vline, color="k", ls=":", lw=1, label="fim do burst")
        ax.set(title=name, ylabel="c[n]")
        ax.grid(alpha=0.3)
        ax.legend(fontsize=8, loc="upper right")
    axes[1].set_xlabel("amostra")
    fig.suptitle("Sync Short: sinais que não são preâmbulos e passam na mesma o critério")
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


# --------------------------------------------------------------------------- #
def main():
    offsets = offsets_of_detection()
    rows = sweep(offsets)
    with open(os.path.join(OUT, "w2_thresholds.csv"), "w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        wr.writeheader()
        for r in rows:
            wr.writerow({k: (f"{v:.3f}" if isinstance(v, float) else v)
                         for k, v in r.items()})
    plot_sweep(rows, os.path.join(OUT, "w2_thresholds.png"))

    print("deslocamento deteção - início da trama, por limiar (min_plateau = 2):")
    print("  " + "  ".join(f"{thr:.2f}:{offsets[(thr, 2)]:+d}"
                            for thr in [0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95]))
    print(" SNR  thr  mp  tramas/6  espúrias  erro médio")
    for r in rows:
        print(f"{r['snr_db']:3d} {r['threshold']:5.2f} {r['min_plateau']:2d} "
              f"{r['tramas_detetadas']:9.2f} {r['falsos_positivos']:9.2f} "
              f"{r['erro_medio']:11.2f}")

    fa_rows, s_int, s_burst, burst = false_alarm()
    with open(os.path.join(OUT, "w2_false_alarm.csv"), "w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=list(fa_rows[0].keys()))
        wr.writeheader()
        for r in fa_rows:
            wr.writerow({k: (f"{v:.3f}" if isinstance(v, float) else v)
                         for k, v in r.items()})
    plot_false_alarm(s_int, s_burst, burst, os.path.join(OUT, "w2_false_alarm.png"))

    print("\ncaso              c_max  posição  tags  primeira")
    for r in fa_rows:
        print(f"{r['caso']:16s} {r['c_max']:10.2f} {r['c_max_pos']:8d} "
              f"{r['deteccoes']:5d} {r['primeira_deteccao']:9d}")
    print("\nresultados em results/: w2_thresholds.csv/.png, w2_false_alarm.csv/.png")


if __name__ == "__main__":
    main()

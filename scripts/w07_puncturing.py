#!/usr/bin/env python3
"""
Semana 7 (complemento) — puncturing para as taxas 3/4 e 2/3.

O código convolucional é sempre de taxa 1/2. As restantes taxas obtêm-se
descartando bits codificados segundo um padrão (`utils.cc::puncturing`):

    PUNCTURE_1_2 = { 1, 1 }              -> taxa 1/2 (nenhum bit descartado)
    PUNCTURE_2_3 = { 1, 1, 1, 0 }        -> 3 de cada 4 bits (1/2 * 4/3 = 2/3)
    PUNCTURE_3_4 = { 1, 1, 1, 0, 0, 1 }  -> 4 de cada 6 bits (1/2 * 6/4 = 3/4)

O recetor reinsere os bits descartados como rasuras (`base.cc:44-56` marca-as
com o valor 2) e o Viterbi não as usa na métrica. É por isso que o depuncture
não pode inserir zeros: um zero seria tratado como um bit recebido.

Experiências:

  1. Os três padrões e a invertibilidade puncture -> depuncture -> Viterbi.
  2. As oito taxas do 802.11a: símbolos, payload e FCS com o modelo completo.
  3. Penalização em SNR: a mesma constelação com 1/2, 2/3 e 3/4.

Saídas: results/w7_punct_rates.csv, results/w7_punct_snr.csv,
        results/w7_punct.png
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
from w07_payload import decode_at, bytes_to_bits

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "results")
os.makedirs(OUT, exist_ok=True)

# curvas da experiência 3: mesma constelação, taxas diferentes
CURVES = [
    ("QPSK_1_2", [6, 9, 12, 15, 18, 21, 24]),
    ("QPSK_3_4", [6, 9, 12, 15, 18, 21, 24]),
    ("QAM16_1_2", [12, 15, 18, 21, 24, 27, 30]),
    ("QAM16_3_4", [12, 15, 18, 21, 24, 27, 30]),
    ("QAM64_2_3", [18, 21, 24, 27, 30, 33, 36]),
    ("QAM64_3_4", [18, 21, 24, 27, 30, 33, 36]),
]


# --------------------------------------------------------------------------- #
# 1. Padrões e invertibilidade
# --------------------------------------------------------------------------- #
def patterns():
    rows = []
    bits = np.random.default_rng(0).integers(0, 2, 600)
    coded = w.conv_encode(bits)
    for enc in ["BPSK_1_2", "QAM64_2_3", "QPSK_3_4"]:
        p = w.puncture(coded, enc)
        d = w.depuncture(p, enc)
        dec = w.viterbi_decode(d)                    # melhor estado final
        period = w.puncture_period(enc)
        rows.append(dict(encoding=enc, padrao="".join(map(str, w.PUNCTURE_PATTERNS[period])),
                         taxa=f"{w.ENCODINGS[enc][3] / w.ENCODINGS[enc][2]:.3f}",
                         codificados=len(coded), transmitidos=len(p),
                         razao=f"{len(p) / len(coded):.3f}",
                         rasuras=int(np.sum(d == w.ERASURE)),
                         recuperado=bool(np.array_equal(dec, bits))))
    return rows


# --------------------------------------------------------------------------- #
# 2. As oito taxas
# --------------------------------------------------------------------------- #
def all_rates(snr_db=45.0):
    rows = []
    for enc in w.ENCODINGS:
        res = decode_at(snr_db, enc, psdu_len=100, seed=0)
        if not res["ok"]:
            rows.append(dict(encoding=enc, simbolos=None, payload_ok=False, fcs_ok=False))
            continue
        d = res["dec"]
        rf, n_bpsc, n_cbps, n_dbps = w.ENCODINGS[enc]
        rows.append(dict(encoding=enc, bits_por_simbolo=n_dbps,
                         simbolos=res["fr"]["n_data_syms"],
                         periodo=w.puncture_period(enc),
                         payload_ok=res["payload_ok"], fcs_ok=d["fcs_ok"],
                         ber=res["ber"]))
    return rows


# --------------------------------------------------------------------------- #
# 3. SNR: mesma constelação, taxas diferentes
# --------------------------------------------------------------------------- #
def sweep(n_real=20):
    """Ruído independente por curva: a mesma semente nas duas taxas correlacionava
    as realizações (o prefixo do ruído era igual) e escondia a diferença de ~1,8 dB."""
    rows = []
    for c, (enc, snrs) in enumerate(CURVES):
        for snr in snrs:
            ber, fcs = [], 0
            for k in range(n_real):
                res = decode_at(snr, enc, psdu_len=100, seed=1000 * c + k)
                ber.append(res["ber"] if res["ok"] else 0.5)
                fcs += int(res["ok"] and res["dec"]["fcs_ok"])
            rows.append(dict(encoding=enc, snr_db=snr,
                             ber=float(np.mean(ber)), fcs_ok=fcs / n_real))
    return rows


def plot(rows, path):
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    cmap = plt.get_cmap("viridis")
    for i, (enc, _) in enumerate(CURVES):
        sub = sorted([r for r in rows if r["encoding"] == enc], key=lambda r: r["snr_db"])
        ls = "--" if enc.endswith("3_4") else ("-." if enc.endswith("2_3") else "-")
        axes[0].semilogy([r["snr_db"] for r in sub],
                         [max(r["ber"], 1e-4) for r in sub], ls, marker="o",
                         ms=4, color=cmap(i / (len(CURVES) - 1)), label=enc)
        axes[1].plot([r["snr_db"] for r in sub], [r["fcs_ok"] for r in sub], ls,
                     marker="o", ms=4, color=cmap(i / (len(CURVES) - 1)), label=enc)
    axes[0].set(xlabel="SNR (dB)", ylabel="BER do payload",
                title="Bits do payload errados (piso 1e-4)")
    axes[1].set(xlabel="SNR (dB)", ylabel="fração de FCS correto",
                title="CRC-32 aceita a trama", ylim=(-0.05, 1.05))
    for ax in axes:
        ax.grid(alpha=0.3, which="both")
        ax.legend(fontsize=7)
    fig.suptitle("Puncturing: 1/2 (—), 2/3 (–·) e 3/4 (--) na mesma constelação")
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def main():
    pat = patterns()
    print("1) padrões e invertibilidade")
    print("  codificação  padrão        razão  codificados  transmitidos  rasuras  recuperado")
    for r in pat:
        print(f"  {r['encoding']:11s}  {r['padrao']:11s} {r['razao']:>6} "
              f"{r['codificados']:11d} {r['transmitidos']:13d} {r['rasuras']:8d} "
              f"{str(r['recuperado']):>10s}")

    rates = all_rates()
    with open(os.path.join(OUT, "w7_punct_rates.csv"), "w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=list(rates[0].keys()))
        wr.writeheader()
        for r in rates:
            wr.writerow({k: (f"{v:.4f}" if isinstance(v, float) else v) for k, v in r.items()})
    print("\n2) as oito taxas (PSDU de 100 bytes, 45 dB)")
    print("  codificação  bits/símbolo  símbolos  período  payload  FCS")
    for r in rates:
        print(f"  {r['encoding']:11s} {r['bits_por_simbolo']:12d} {r['simbolos']:9d} "
              f"{r['periodo']:8d} {str(r['payload_ok']):>8s} {str(r['fcs_ok']):>5s}")

    rows = sweep()
    with open(os.path.join(OUT, "w7_punct_snr.csv"), "w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        wr.writeheader()
        for r in rows:
            wr.writerow({k: (f"{v:.4f}" if isinstance(v, float) else v) for k, v in r.items()})
    plot(rows, os.path.join(OUT, "w7_punct.png"))
    print("\n3) SNR -> BER / FCS (20 realizações)")
    print("  codificação   SNR   BER     FCS ok")
    for r in rows:
        print(f"  {r['encoding']:11s} {r['snr_db']:4d} {r['ber']:7.4f} {r['fcs_ok']:6.2f}")

    print("\nresultados em results/: w7_punct_rates.csv, w7_punct_snr.csv, w7_punct.png")


if __name__ == "__main__":
    main()

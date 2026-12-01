#!/usr/bin/env python3
"""
Semana 7 — payload completo: desentrelaçamento, descrambling e CRC.

Cadeia do recetor (`decode_mac.cc`), a partir dos 48 símbolos por símbolo OFDM
que o `frame_equalizer` entrega:

    decisão dura -> deinterleave() -> Viterbi -> descramble() -> SERVICE+PSDU
                 -> FCS (CRC-32) sobre o PSDU com o FCS incluído

Notas de implementação que vêm do código:

  * `reset_tail_bits` (utils.cc:151) põe os 6 bits de cauda a zero **depois** do
    scrambling, na posição 16 + 8*L, e não no fim do bloco (o padding vem
    depois da cauda).
  * O scrambler é multiplicativo: o SERVICE é transmitido a zeros, portanto os
    7 primeiros bits scramblerizados são o próprio feedback do LFSR. O recetor
    lê-os como estado inicial e descrambleriza a partir do bit 7
    (decode_mac.cc:189-206).
  * O CRC é o CRC-32/ISO-HDLC (boost::crc_32_type) e a verificação do módulo é
    por resíduo: CRC sobre o PSDU *incluindo* o FCS tem de dar 0x2144DF1C
    (decode_mac.cc:142-145).

Experiências:

  1. Descodificação de uma trama (30 dB) nas três modulações de taxa 1/2:
     payload byte a byte, FCS e estado do LFSR.
  2. Varredura de SNR: BER do payload e taxa de FCS correto.
  3. O que acontece se o descrambling for esquecido; e o CRC como detetor de
     erros (nunca aceita uma trama errada?).
  4. Efeito do comprimento do PSDU (20 a 1500 bytes).

Saídas: results/w7_snr.csv, results/w7_lengths.csv,
        results/w7_snr.png, results/w7_lengths.png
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

MODS = ["BPSK_1_2", "QPSK_1_2", "QAM16_1_2"]


def bytes_to_bits(data):
    return np.unpackbits(np.asarray(data, dtype=np.uint8)[:, None], axis=1)[:, ::-1].ravel()


def decode_at(snr_db, encoding="BPSK_1_2", psdu_len=100, seed=0):
    """Gera uma trama com FCS, passa-a pela cadeia e devolve o resultado."""
    np.random.seed(seed)
    fr = w.make_frame(psdu_len, encoding, with_fcs=True)
    s = w.add_noise(fr["samples"], snr_db)

    rx = w.receive(s)
    if not rx["ok"] or not rx["symbols"]:
        return dict(ok=False, fr=fr)
    payload_len = psdu_len - 4
    dec = w.decode_psdu(rx["symbols"][1:], encoding, psdu_len)
    if dec["psdu"] is None:
        return dict(ok=False, fr=fr)

    # o mesmo, mas sem descramblerizar: os bits saem do Viterbi como estão
    bits = np.concatenate([w.demap(e, w.ENCODINGS[encoding][1])
                           for e in rx["symbols"][1:]])
    deint = w.interleave(bits, *w.ENCODINGS[encoding][1:3], reverse=True)
    dep = w.depuncture(deint, encoding) if w.puncture_period(encoding) > 1 else deint
    raw = w.viterbi_decode(dep[:(len(dep) // 2) * 2])
    raw_bits = raw[16:16 + 8 * psdu_len]
    raw_bytes = np.packbits(raw_bits.reshape(-1, 8)[:, ::-1], axis=1).ravel()
    raw_bytes = raw_bytes[:payload_len]      # sem o FCS, para comparar com o payload

    payload, decoded = fr["payload"], dec["payload"]
    return dict(ok=True, fr=fr, dec=dec, payload_len=payload_len,
                ber=float(np.mean(bytes_to_bits(payload) != bytes_to_bits(decoded))),
                payload_ok=bool(np.array_equal(payload, decoded)),
                ber_raw=float(np.mean(bytes_to_bits(payload) != bytes_to_bits(raw_bytes))),
                raw=raw_bytes)


# --------------------------------------------------------------------------- #
# 1. Uma trama descodificada de ponta a ponta
# --------------------------------------------------------------------------- #
def single_frame(snr_db=30.0):
    rows = []
    for enc in MODS:
        r = decode_at(snr_db, enc)
        d = r["dec"]
        rows.append(dict(encoding=enc, symbols=r["fr"]["n_data_syms"],
                         payload_ok=r["payload_ok"], fcs_ok=d["fcs_ok"],
                         service_ok=d["service_ok"], lfsr_state=d["lfsr_state"],
                         ber=r["ber"], ber_sem_descramble=r["ber_raw"],
                         hex_decodificado=bytes(d["payload"][:16]).hex(),
                         hex_transmitido=bytes(r["fr"]["payload"][:16]).hex()))
    return rows


# --------------------------------------------------------------------------- #
# 2. Varredura de SNR
# --------------------------------------------------------------------------- #
def sweep_snr(snrs, n_real=10):
    rows = []
    for enc in MODS:
        for snr in snrs:
            ber, ok, fcs, raw = [], 0, 0, []
            for k in range(n_real):
                r = decode_at(snr, enc, seed=k)
                if not r["ok"]:
                    ber.append(0.5)
                    raw.append(0.5)
                    continue
                ber.append(r["ber"])
                raw.append(r["ber_raw"])
                ok += int(r["payload_ok"])
                fcs += int(r["dec"]["fcs_ok"])
            rows.append(dict(encoding=enc, snr_db=snr,
                             ber=float(np.mean(ber)),
                             fcs_ok=fcs / n_real,
                             payload_ok=ok / n_real,
                             ber_sem_descramble=float(np.mean(raw))))
    return rows


def plot_snr(rows, path):
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    for enc in MODS:
        sub = sorted([r for r in rows if r["encoding"] == enc], key=lambda r: r["snr_db"])
        axes[0].semilogy([r["snr_db"] for r in sub],
                         [max(r["ber"], 1e-4) for r in sub], "o-", label=enc)
        axes[1].plot([r["snr_db"] for r in sub], [r["fcs_ok"] for r in sub], "o-",
                     label=enc)
    axes[0].set(xlabel="SNR (dB)", ylabel="BER do payload",
                title="Bits do payload errados (piso 1e-4)")
    axes[1].set(xlabel="SNR (dB)", ylabel="frações de tramas com FCS correto",
                title="CRC-32 aceita a trama", ylim=(-0.05, 1.05))
    for ax in axes:
        ax.grid(alpha=0.3, which="both")
        ax.legend(fontsize=8)
    fig.suptitle("Semana 7: payload completo (PSDU de 100 bytes, taxa 1/2)")
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


# --------------------------------------------------------------------------- #
# 3. Descrambling e o CRC como detetor
# --------------------------------------------------------------------------- #
def scramble_study(snr=30.0, n_real=10):
    r = decode_at(snr, "BPSK_1_2", seed=0)
    rows = [dict(caso="30 dB, com descrambling", ber=r["ber"],
                 fcs_ok=int(r["dec"]["fcs_ok"])),
            dict(caso="30 dB, sem descrambling", ber=r["ber_raw"], fcs_ok=0)]
    # o CRC aceita alguma trama errada? varrer SNR baixas, onde há muitos erros
    aceites, testadas = 0, 0
    for snr_db in [4, 6, 8, 10]:
        for k in range(n_real):
            d = decode_at(snr_db, "BPSK_1_2", seed=k)
            if not d["ok"]:
                continue
            testadas += 1
            if d["dec"]["fcs_ok"] and not d["payload_ok"]:
                aceites += 1
    return rows, aceites, testadas


# --------------------------------------------------------------------------- #
# 4. Comprimento do PSDU
# --------------------------------------------------------------------------- #
def sweep_length(lengths, snr_db=12.0, n_real=10):
    rows = []
    for L in lengths:
        ber, fcs = [], 0
        for k in range(n_real):
            r = decode_at(snr_db, "BPSK_1_2", psdu_len=L, seed=k)
            if not r["ok"]:
                ber.append(0.5)
                continue
            ber.append(r["ber"])
            fcs += int(r["dec"]["fcs_ok"])
        rows.append(dict(psdu_bytes=L, simbolos=int(np.ceil((16 + 8 * L + 6) / 24)),
                         ber=float(np.mean(ber)), fcs_ok=fcs / n_real))
    return rows


def plot_lengths(rows, path):
    fig, ax = plt.subplots(figsize=(6.5, 4))
    ax.semilogx([r["psdu_bytes"] for r in rows], [max(r["ber"], 1e-4) for r in rows],
                "o-", label="BER do payload")
    ax2 = ax.twinx()
    ax2.plot([r["psdu_bytes"] for r in rows], [r["fcs_ok"] for r in rows], "s--",
             color="tab:orange", label="FCS correto")
    ax.set(xlabel="bytes do PSDU (LENGTH)", ylabel="BER do payload",
           title="Semana 7: efeito do comprimento (BPSK 1/2, 12 dB)")
    ax2.set_ylabel("fração de FCS correto")
    ax2.set_ylim(-0.05, 1.05)
    ax.grid(alpha=0.3, which="both")
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


# --------------------------------------------------------------------------- #
def main():
    fr_rows = single_frame()
    print("1) trama descodificada a 30 dB")
    for r in fr_rows:
        print(f"  {r['encoding']:10s} símbolos {r['symbols']:3d}  "
              f"payload ok {r['payload_ok']}  FCS {r['fcs_ok']}  "
              f"SERVICE {r['service_ok']}  LFSR {r['lfsr_state']:#04x}  "
              f"BER {r['ber']:.3f}")
        print(f"     TX {r['hex_transmitido']}")
        print(f"     RX {r['hex_decodificado']}")

    snr_rows = sweep_snr([2, 6, 10, 12, 15, 18, 21, 24, 30])
    with open(os.path.join(OUT, "w7_snr.csv"), "w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=list(snr_rows[0].keys()))
        wr.writeheader()
        for r in snr_rows:
            wr.writerow({k: (f"{v:.4f}" if isinstance(v, float) else v)
                         for k, v in r.items()})
    plot_snr(snr_rows, os.path.join(OUT, "w7_snr.png"))

    print("\n2) SNR -> BER / FCS (10 realizações)")
    print("  modulação   SNR   BER payload   FCS ok   BER sem descramble")
    for r in snr_rows:
        print(f"  {r['encoding']:10s} {r['snr_db']:4d} {r['ber']:12.4f} "
              f"{r['fcs_ok']:8.2f} {r['ber_sem_descramble']:20.3f}")

    rows, aceites, testadas = scramble_study()
    print("\n3) descrambling e deteção de erros")
    for r in rows:
        print(f"  {r['caso']:26s} BER {r['ber']:.3f}  FCS {r['fcs_ok']}")
    print(f"  CRC aceitou trama errada em {aceites} de {testadas} tramas com erros "
          f"(esperado ~{testadas * 2 ** -32:.1e})")

    len_rows = sweep_length([20, 100, 500, 1500])
    with open(os.path.join(OUT, "w7_lengths.csv"), "w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=list(len_rows[0].keys()))
        wr.writeheader()
        for r in len_rows:
            wr.writerow({k: (f"{v:.4f}" if isinstance(v, float) else v)
                         for k, v in r.items()})
    plot_lengths(len_rows, os.path.join(OUT, "w7_lengths.png"))
    print("\n4) comprimento (BPSK 1/2, 12 dB)")
    print("  PSDU  símbolos   BER   FCS ok")
    for r in len_rows:
        print(f"  {r['psdu_bytes']:4d} {r['simbolos']:9d} {r['ber']:6.4f} {r['fcs_ok']:7.2f}")

    print("\nresultados em results/: w7_snr.{csv,png}, w7_lengths.{csv,png}")


if __name__ == "__main__":
    main()

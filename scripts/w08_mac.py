#!/usr/bin/env python3
"""Semana 8 — do PSDU ao cabeçalho MAC e ao `.pcap` que o Wireshark abre.

Até à Semana 7 a cadeia terminava nos bytes do PSDU. Falta o que o MAC diz: tipo
de trama, endereços, número de sequência, SSID do beacon, e o que o Wireshark
mostraria. Este script fecha isso e o caminho over the air:

  1. constrói tramas MAC a sério (um *beacon* de um AP e tramas de dados com
     LLC/SNAP + IPv4/UDP) e passa-as pela cadeia completa do modelo;
  2. descodifica o PSDU e interpreta o cabeçalho 802.11: `Frame Control`,
     duração, `addr1/2/3`, controlo de sequência, IEs do beacon e, nas tramas de
     dados, o LLC/SNAP e o IP;
  3. escreve as tramas aceites pelo FCS num `.pcap` com radiotap
     (`results/w8_frames.pcap`) — o formato que o Wireshark abre como 802.11;
  4. mede, por SNR e por modulação, quantas tramas chegam ao fim com o FCS e os
     campos do MAC iguais aos transmitidos;
  5. `--capture FICHEIRO.bin` faz o mesmo sobre uma captura real (complex64 do
     `pluto_capture.py`): deteta, descodifica e exporta as tramas que passarem o
     CRC. É o caminho over the air; sem AP à vista o resultado é "0 tramas".

O cabeçalho MAC do 802.11 (24 bytes, sem os 4 do FCS):

    offset 0   Frame Control (2 B, LE)   protocolo:2  tipo:2  subtipo:4  flags:8
    offset 2   Duration (2 B)
    offset 4   addr1 (6 B)  destinatário / BSSID
    offset 10  addr2 (6 B)  transmissor
    offset 16  addr3 (6 B)  BSSID / origem
    offset 22  Sequence Control (2 B)    fragmento:4  sequência:12
    offset 24  corpo (IEs num beacon; LLC/SNAP+IP nos dados) ... FCS no fim

O `.pcap` é escrito por `gr-wifi-extra/python/pcap_writer.py`, o mesmo código que
o bloco `wifi_pcap_sink` usa no GNU Radio (ver wiki/Novo-bloco.md).

Experiências, saídas e resultados: docs/wiki/Week-08.md.
Saídas: results/w8_snr.csv, results/w8_snr.png, results/w8_frames.pcap
"""

import argparse
import csv
import os
import struct
import sys

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "gr-wifi-extra", "python"))

import wifi_sim as w                      # noqa: E402
import w02_sync_short as w02               # noqa: E402  (detect com SEARCH/COPY)
from pcap_writer import PcapWriter         # noqa: E402

OUT = os.path.join(HERE, "..", "results")
os.makedirs(OUT, exist_ok=True)

BROADCAST = bytes.fromhex("ffffffffffff")
# um AP e uma estação inventados, endereços localmente administrados (bit 1 do
# primeiro byte), para não colidir com nenhuma OUI real
BSSID = bytes.fromhex("020000000001")
STA = bytes.fromhex("0200000000aa")
GATEWAY = bytes.fromhex("0200000000bb")
SSID = "cdig-lab"

MGMT_SUBTYPES = {0: "Association Request", 1: "Association Response",
                 2: "Reassociation Request", 3: "Reassociation Response",
                 4: "Probe Request", 5: "Probe Response", 8: "Beacon", 9: "ATIM",
                 10: "Disassociation", 11: "Authentication",
                 12: "Deauthentication", 13: "Action"}
CTRL_SUBTYPES = {4: "Beamforming Report Poll", 5: "VHT NDP Announcement",
                 8: "Block Ack Request", 9: "Block Ack", 10: "PS-Poll", 11: "RTS",
                 12: "CTS", 13: "ACK", 14: "CF-End", 15: "CF-End + CF-Ack"}
DATA_SUBTYPES = {0: "Data", 1: "Data + CF-Ack", 2: "Data + CF-Poll",
                 3: "Data + CF-Ack + CF-Poll", 4: "Null (no data)",
                 5: "CF-Ack (no data)", 6: "CF-Poll (no data)", 7: "CF-Ack + CF-Poll",
                 8: "QoS Data", 12: "QoS Null", 14: "QoS CF-Poll", 15: "QoS CF-Ack"}

IE_NAMES = {0: "SSID", 1: "Supported rates", 3: "DS Parameter set", 5: "TIM",
            7: "Country", 45: "HT capabilities", 48: "RSN", 50: "Extended rates",
            61: "HT operation", 221: "Vendor specific"}

IP_PROTOS = {1: "ICMP", 6: "TCP", 17: "UDP"}


# --------------------------------------------------------------------------- #
# 1. Construir tramas MAC (o que um AP transmite)
# --------------------------------------------------------------------------- #
def ie(iid: int, value: bytes) -> bytes:
    """Um elemento de informação: id, comprimento, valor."""
    return bytes([iid, len(value)]) + bytes(value)


def checksum16(data: bytes) -> int:
    """Soma de complemento de um para o cabeçalho IPv4."""
    if len(data) % 2:
        data += b"\x00"
    s = sum(struct.unpack(">%dH" % (len(data) // 2), data))
    while s >> 16:
        s = (s & 0xFFFF) + (s >> 16)
    return ~s & 0xFFFF


def ipv4_udp(payload: bytes, src="10.0.0.2", dst="10.0.0.1",
             sport=5000, dport=5000) -> bytes:
    """IPv4 + UDP com o checksum do cabeçalho correto (o do UDP fica a 0)."""
    total = 20 + 8 + len(payload)
    ip = bytearray(struct.pack(">BBHHHBBH4s4s", 0x45, 0, total, 0x1234, 0, 64, 17, 0,
                               bytes(map(int, src.split("."))),
                               bytes(map(int, dst.split(".")))))
    ip[10:12] = struct.pack(">H", checksum16(bytes(ip)))
    return bytes(ip) + struct.pack(">HHHH", sport, dport, 8 + len(payload), 0) + payload


def build_header(fc: int, duration: int, addr1: bytes, addr2: bytes, addr3: bytes,
                 seq: int, frag: int = 0) -> bytes:
    """Cabeçalho MAC de 24 bytes (o caso sem addr4, sem QoS, sem HT control)."""
    return (struct.pack("<HH", fc, duration) + addr1 + addr2 + addr3
            + struct.pack("<H", ((seq & 0xFFF) << 4) | (frag & 0xF)))


def build_beacon(seq=0, channel=36, interval=100, ssid=SSID, bssid=BSSID) -> bytes:
    """Beacon 802.11a: cabeçalho + campos fixos + SSID/rates/DS/TIM (sem FCS)."""
    body = struct.pack("<QHH", 0, interval, 0x0401)      # timestamp, intervalo, capability
    body += ie(0, ssid.encode())
    body += ie(1, bytes([0x8c, 0x12, 0x98, 0x24, 0xb0, 0x48, 0x60, 0x6c]))
    body += ie(3, bytes([channel]))
    body += ie(5, bytes([0, 1, 0, 0]))                  # TIM: AID 0, 1 byte de bitmap
    return build_header(0x0080, 0, BROADCAST, bssid, bssid, seq) + body


def build_data(seq: int, payload: bytes, src=STA, dst=GATEWAY, bssid=BSSID,
               to_ds=True) -> bytes:
    """Trama de dados de uma estação para o AP (ToDS), com LLC/SNAP + IPv4/UDP."""
    # tipo 2 (dados) = bits 2-3 = 0b10 = 0x0008, subtipo 0 (bits 4-7 a zero);
    # ToDS é o bit 8. Usar 0x0208 punha também o FromDS (bit 9) e o cabeçalho
    # passava a ter 30 bytes que não existiam — o LLC lia-se desviado.
    fc = 0x0008 | (0x0100 if to_ds else 0x0000)
    addr1, addr2, addr3 = (bssid, src, dst) if to_ds else (dst, src, bssid)
    return (build_header(fc, 0, addr1, addr2, addr3, seq)
            + b"\xaa\xaa\x03\x00\x00\x00\x08\x00" + payload)


def lab_frames(encoding="BPSK_1_2", seed=0):
    """Um beacon e três tramas de dados, prontas a transmitir com o modelo."""
    np.random.seed(seed)
    plan = [(0, "beacon", build_beacon(seq=0))]
    for k in range(1, 4):
        body = ipv4_udp(f"cdig seq={k}: fim-a-fim ok\n".encode())
        plan.append((k, "data", build_data(seq=k, payload=body)))
    out = []
    for seq, kind, mac in plan:
        psdu = np.frombuffer(w.append_fcs(mac), dtype=np.uint8)
        fr = w.make_frame(psdu=psdu, encoding_name=encoding, with_fcs=True)
        out.append(dict(seq=seq, kind=kind, mac=mac, psdu=bytes(psdu), fr=fr,
                        samples=fr["samples"]))
    return out


# --------------------------------------------------------------------------- #
# 2. Ler o cabeçalho MAC (o que o Wireshark mostra)
# --------------------------------------------------------------------------- #
def mac_str(addr: bytes) -> str:
    return ":".join(f"{b:02x}" for b in addr)


def parse_ies(data: bytes) -> list[dict]:
    """Lista de IEs: id, nome, valor e o que interessa mostrar (SSID, rates, canal)."""
    out, i = [], 0
    while i + 2 <= len(data):
        iid, ln = data[i], data[i + 1]
        val = data[i + 2:i + 2 + ln]
        if len(val) < ln:
            break
        item = dict(id=iid, name=IE_NAMES.get(iid, "?"), len=ln, value=val)
        if iid == 0:
            item["text"] = val.decode("utf-8", "replace")
        if iid in (1, 50) and val:
            item["rates_mbps"] = [(b & 0x7F) * 0.5 for b in val]
        if iid == 3 and val:
            item["channel"] = val[0]
        out.append(item)
        i += 2 + ln
    return out


def parse_ipv4(data: bytes) -> dict:
    """O suficiente do IPv4/UDP para a tabela: versão, protocolo, endereços, portas."""
    if len(data) < 20 or data[0] >> 4 != 4:
        return {}
    ihl = (data[0] & 0xF) * 4
    proto = data[9]
    res = dict(version=4, ihl=ihl, proto=proto,
               proto_name=IP_PROTOS.get(proto, str(proto)),
               src=".".join(str(b) for b in data[12:16]),
               dst=".".join(str(b) for b in data[16:20]),
               total=int.from_bytes(data[2:4], "big"))
    if proto == 17 and len(data) >= ihl + 8:
        sport, dport, ulen = struct.unpack_from(">HHH", data, ihl)
        res.update(sport=sport, dport=dport, udp_len=ulen,
                   ports=f"{sport}->{dport}",
                   text=bytes(data[ihl + 8:ihl + ulen]).decode("latin-1"))
    return res


def parse_mac(psdu) -> dict:
    """Interpreta um PSDU (com FCS) como trama MAC 802.11."""
    psdu = bytes(psdu)
    if len(psdu) < 14:
        return dict(error=f"{len(psdu)} bytes: nem um ACK")
    fc, duration = struct.unpack_from("<HH", psdu, 0)
    ftype, subtype = (fc >> 2) & 0x3, (fc >> 4) & 0xF
    names = (MGMT_SUBTYPES, CTRL_SUBTYPES, DATA_SUBTYPES)
    res = dict(fc=fc, protocol=fc & 0x3, type=ftype,
               type_name={0: "management", 1: "control", 2: "data"}.get(
                   ftype, f"type {ftype}"),
               subtype=subtype,
               subtype_name=names[ftype].get(subtype, f"subtipo {subtype}")
               if ftype < 3 else f"subtipo {subtype}",
               duration=duration, flags=dict(
                   to_ds=bool(fc & 0x0100), from_ds=bool(fc & 0x0200),
                   more_frag=bool(fc & 0x0400), retry=bool(fc & 0x0800),
                   pwr_mgmt=bool(fc & 0x1000), more_data=bool(fc & 0x2000),
                   protected=bool(fc & 0x4000), order=bool(fc & 0x8000)))

    if ftype == 1:                                        # controlo: sem corpo
        hdr = 10 if subtype in (12, 13) else 16           # CTS/ACK vs RTS/BlockAck
    else:
        hdr = 24 + (6 if (fc & 0x0100) and (fc & 0x0200) else 0)
        if ftype == 2 and subtype & 0x8:                  # QoS: +2 bytes
            hdr += 2
        if ftype == 2 and fc & 0x8000:                    # HT control
            hdr += 4
    if len(psdu) < hdr + 4:
        res["error"] = f"{len(psdu)} bytes: menos que {hdr} de cabeçalho + 4 de FCS"
        return res

    res.update(addr1=psdu[4:10], addr2=psdu[10:16] if hdr >= 16 else None,
               addr3=psdu[16:22] if hdr >= 24 else None,
               addr4=psdu[24:30] if hdr == 30 else None,
               seq=struct.unpack_from("<H", psdu, 22)[0] >> 4 if hdr >= 24 else None,
               frag=struct.unpack_from("<H", psdu, 22)[0] & 0xF if hdr >= 24 else None,
               header_len=hdr)
    res["addr1_str"] = mac_str(res["addr1"])
    res["addr2_str"] = mac_str(res["addr2"]) if res["addr2"] else None
    res["addr3_str"] = mac_str(res["addr3"]) if res["addr3"] else None

    body, fcs = psdu[hdr:-4], psdu[-4:]
    res.update(body=body, fcs=int.from_bytes(fcs, "little"),
               fcs_ok=(w.crc32(psdu) == w.FCS_RESIDUE))

    # corpo por tipo: IEs na gestão, LLC/SNAP + IP nos dados
    fixed = {8: 12, 5: 12, 4: 0, 0: 4, 1: 6, 2: 10, 3: 6}.get(subtype, 0) if ftype == 0 else 0
    if ftype == 0:
        res["ies"] = parse_ies(body[fixed:])
        for item in res["ies"]:
            if item["id"] == 0:
                res["ssid"] = item.get("text")
            if item["id"] == 3:
                res["channel"] = item.get("channel")
            if item["id"] == 1:
                res["rates_mbps"] = item.get("rates_mbps")
    elif ftype == 2:
        if body[:3] == b"\xaa\xaa\x03":                   # LLC/SNAP
            res["ethertype"] = int.from_bytes(body[6:8], "big")
            res["llc"] = "SNAP " + body[3:6].hex()
            if res["ethertype"] == 0x0800:
                res["ip"] = parse_ipv4(body[8:])
                if res["ip"].get("ports"):
                    res["ports"] = res["ip"]["ports"]
                    res["text"] = res["ip"].get("text", "").strip()
    return res


# --------------------------------------------------------------------------- #
# 3. Captura -> tramas (o caminho que serve para o ar e para a simulação)
# --------------------------------------------------------------------------- #
def synthesize_capture(frames, snr_db=None, df_hz=12000.0, taps=None,
                       gap=1500, lead=800, seed=0):
    """Uma "captura": silêncio, tramas separadas por silêncio, CFO, canal e ruído."""
    np.random.seed(seed)
    parts = [np.zeros(lead, dtype=complex)]
    for fr in frames:
        parts += [fr["samples"], np.zeros(gap, dtype=complex)]
    s = np.concatenate(parts)
    s = w.apply_cfo(s, df_hz)
    if taps is not None:
        s = w.apply_channel(s, taps)
    if snr_db is not None:
        s = w.add_noise(s, snr_db)
    return s


def scan_capture(s, threshold=0.8, min_plateau=2, max_frames=12,
                 max_samples=None, window=45000, n_win=48, freq=5.18e9):
    """Deteta tramas na captura, descodifica-as e devolve as que derem PSDU."""
    if max_samples:
        s = s[:max_samples]
    a, _, c = w.autocorr_coeff(s, n_win)
    tags = w02.detect(c, threshold, min_plateau)
    found = []
    for t0 in tags[:max_frames]:
        if len(s) - t0 < 240 + 80:
            continue
        rx = w.receive(s[t0:t0 + window], freq=freq,
                       detected_start=(0, np.angle(a[t0]) / w.LAG))
        if not rx.get("signal") or not rx["signal"]["parity_ok"]:
            continue
        sig = rx["signal"]
        enc, length = sig.get("encoding"), sig.get("length")
        if enc is None or not 10 <= length <= 4095:
            continue
        n_sym = int(np.ceil((16 + 8 * length + 6) / w.ENCODINGS[enc][3]))
        if len(rx["symbols"]) - 1 < n_sym:
            continue
        dec = w.decode_psdu(rx["symbols"][1:1 + n_sym], enc, length)
        if dec["psdu"] is None:
            continue
        found.append(dict(t0=t0, signal=sig, dec=dec, mac=parse_mac(dec["psdu"])))
    return found, c, len(tags)


def hexdump(data, width=16) -> str:
    lines = []
    for i in range(0, len(data), width):
        chunk = data[i:i + width]
        hexs = " ".join(f"{b:02x}" for b in chunk)
        text = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
        lines.append(f"  {i:04x}  {hexs:<{width * 3}} |{text}|")
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# 4. Experiências
# --------------------------------------------------------------------------- #
def describe_frame(tx: dict, mac: dict, dec: dict) -> dict:
    """Uma linha da tabela: o que o Wireshark mostraria nesta trama."""
    row = dict(tipo=mac.get("subtype_name", "?"), addr2=mac.get("addr2_str"),
               seq=mac.get("seq"), bytes=len(dec["psdu"]), fcs=mac.get("fcs_ok"),
               info="")
    if tx["kind"] == "beacon":
        row["info"] = (f"SSID '{mac.get('ssid')}', canal {mac.get('channel')}, "
                       f"rates {mac.get('rates_mbps')}")
    else:
        ip = mac.get("ip", {})
        row["info"] = (f"IP {ip.get('src')}->{ip.get('dst')} "
                       f"{mac.get('ports')} '{mac.get('text', '')}'")
    return row


def exp_single(snr_db=30.0):
    """1) Uma trama limpa de cada tipo, descodificada e interpretada."""
    print(f"\n1) Tramas MAC descodificadas pela cadeia completa ({snr_db:g} dB)")
    rows = []
    for fr in lab_frames("QPSK_1_2"):
        s = w.add_noise(fr["samples"], snr_db)
        found, _, _ = scan_capture(s, max_frames=3)
        if not found:
            print(f"  {fr['kind']}: não descodificou")
            continue
        f = found[0]
        tx_mac = parse_mac(fr["psdu"])
        rows.append(describe_frame(fr, f["mac"], f["dec"]))
        print(f"  [{fr['kind']}] {f['mac']['type_name']}/"
              f"{f['mac']['subtype_name']}  {len(f['dec']['psdu'])} B  "
              f"FCS {'ok' if f['mac']['fcs_ok'] else 'FALHOU'}  "
              f"PSDU igual ao transmitido: {bytes(f['dec']['psdu']) == fr['psdu']}")
        print(f"        addr1={f['mac']['addr1_str']} addr2={f['mac']['addr2_str']} "
              f"addr3={f['mac']['addr3_str']} seq={f['mac']['seq']} "
              f"flags={f['mac']['flags']}")
        if fr["kind"] == "beacon":
            for item in f["mac"]["ies"]:
                extra = item.get("text") or item.get("channel") or item.get("rates_mbps")
                print(f"        IE {item['id']:3d} {item['name']:<22} {item['len']:2d} B"
                      f"  {extra}")
        else:
            ip = f["mac"].get("ip", {})
            print(f"        LLC {f['mac'].get('llc')}  ethertype "
                  f"0x{f['mac'].get('ethertype', 0):04x}  IP "
                  f"{ip.get('src')}->{ip.get('dst')} proto {ip.get('proto_name')} "
                  f"{mac_ports(f)}")
        if tx_mac.get("ssid") or tx_mac.get("ethertype"):
            print(f"        campos iguais ao TX: {fields_equal(tx_mac, f['mac'])}")
        print(hexdump(fr["psdu"][:48]))
    return rows


def mac_ports(mac: dict) -> str:
    ip = mac.get("ip", {})
    return f"{ip.get('sport')}->{ip.get('dport')}" if ip.get("ports") else ""


def fields_equal(tx: dict, rx: dict) -> bool:
    """Os campos que o Wireshark mostra são os que o transmissor pôs?"""
    keys = ("type_name", "subtype_name", "addr1", "addr2", "addr3", "seq", "frag",
            "ssid", "channel", "ethertype", "ports")
    return all(tx.get(k) == rx.get(k) for k in keys)


def exp_pcap(snr_db=25.0, path=None):
    """2) Uma captura inteira -> `.pcap` para abrir no Wireshark."""
    path = path or os.path.join(OUT, "w8_frames.pcap")
    frames = lab_frames("BPSK_1_2")
    taps = np.array([1.0, 0.25 * np.exp(0.8j)])
    s = synthesize_capture(frames, snr_db=snr_db, df_hz=12000.0, taps=taps)
    found, _, n_tags = scan_capture(s)
    writer = PcapWriter(path, freq_hz=5.18e9)
    for i, f in enumerate(found):
        if f["mac"].get("fcs_ok"):
            writer.add_frame(bytes(f["dec"]["psdu"][:-4]), t=i * 2e-3)
    info = writer.close()

    print(f"\n2) Captura de {len(s) / w.FS * 1e3:.1f} ms (4 tramas, 12 kHz de CFO, "
          f"2 percursos, {snr_db:g} dB) -> {path}")
    print(f"  {n_tags} tags do Sync Short, {len(found)} PSDU descodificados, "
          f"{info['frames']} com FCS ok escritos ({info['bytes']} B)")
    print("  tipo               addr2               seq  bytes  FCS   info")
    for f in found:
        row = describe_frame(dict(kind="beacon" if f["mac"].get("ssid") else "data"),
                             f["mac"], f["dec"])
        print(f"  {row['tipo']:<18} {row['addr2']}  {row['seq']:>3}  "
              f"{row['bytes']:>5}  {'ok' if row['fcs'] else 'nao':<4}  {row['info']}")
    print(f"  abrir com: wireshark {os.path.relpath(path)}  "
          f"(ou tshark -r {os.path.relpath(path)})")
    return info


def exp_snr(snrs, n_real=5, encodings=("BPSK_1_2", "QPSK_1_2", "QAM16_1_2")):
    """3) Por SNR: tramas com FCS ok e com os campos do MAC iguais ao TX."""
    rows = []
    for enc in encodings:
        for snr in snrs:
            n_exp = n_ok = n_mac = n_det = 0
            for k in range(n_real):
                frames = lab_frames(enc, seed=k)
                s = synthesize_capture(frames, snr_db=snr, df_hz=12000.0, seed=k)
                found, _, n_tags = scan_capture(s, max_frames=8)
                n_det += n_tags
                n_exp += len(frames)
                got = {(f["mac"].get("addr2"), f["mac"].get("seq")): f
                       for f in found if f["mac"].get("fcs_ok")}
                for fr in frames:
                    tx = parse_mac(fr["psdu"])
                    hit = got.get((tx["addr2"], tx["seq"]))
                    if hit:
                        n_ok += 1
                        n_mac += int(fields_equal(tx, hit["mac"]))
            rows.append(dict(encoding=enc, snr_db=snr, tramas=n_exp,
                             fcs_ok=n_ok / n_exp, mac_ok=n_mac / n_exp,
                             tags=n_det / n_real))
    return rows


def plot_snr(rows, path):
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    for enc in sorted({r["encoding"] for r in rows}):
        sub = sorted([r for r in rows if r["encoding"] == enc], key=lambda r: r["snr_db"])
        x = [r["snr_db"] for r in sub]
        axes[0].plot(x, [r["fcs_ok"] for r in sub], "o-", label=enc)
        axes[1].plot(x, [r["tags"] for r in sub], "o-", label=enc)
    axes[0].set(xlabel="SNR (dB)", ylabel="fração",
                title="Tramas aceites pelo FCS (de 4)", ylim=(-0.05, 1.05))
    axes[1].plot([rows[0]["snr_db"], rows[-1]["snr_db"]], [4, 4], "k--",
                 label="4 tramas transmitidas")
    axes[1].set(xlabel="SNR (dB)", ylabel="tags por captura",
                title="Tags do Sync Short: 4 tramas + espúrias")
    for ax in axes:
        ax.grid(alpha=0.3)
        ax.legend(fontsize=8)
    fig.suptitle("Semana 8: do PSDU ao cabeçalho MAC (4 tramas por captura)")
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def exp_capture(path, max_samples=4_000_000, threshold=0.8, min_plateau=2,
                max_frames=12, freq=5.18e9, n_win=48):
    """4) Amostras I/Q de um ficheiro -> tramas -> `.pcap`."""
    print(f"\n4) Captura I/Q: {path}")
    s = np.fromfile(path, dtype=np.complex64, count=max_samples)
    if s.size == 0:
        print("  ficheiro vazio")
        return None
    print(f"  {s.size} amostras ({s.size / w.FS * 1e3:.1f} ms @ 20 Msps), "
          f"pico {np.abs(s).max():.3f}, rms {np.sqrt(np.mean(np.abs(s) ** 2)):.3f}")
    found, c, n_tags = scan_capture(s, threshold=threshold, min_plateau=min_plateau,
                                    max_frames=max_frames, freq=freq, n_win=n_win)
    print(f"  c[n]: piso {np.mean(c[c < threshold]) if np.any(c < threshold) else 0:.3f}, "
          f"{n_tags} tags")
    ok = [f for f in found if f["mac"].get("fcs_ok")]
    print(f"  {len(found)} PSDU descodificados, {len(ok)} aceites pelo FCS")
    out = os.path.join(OUT, "w8_air.pcap")
    writer = PcapWriter(out, freq_hz=freq)
    for f in ok:
        writer.add_frame(bytes(f["dec"]["psdu"][:-4]), t=f["t0"] / w.FS)
    info = writer.close()
    for f in found:
        print(f"  t0={f['t0']:>8}  {f['mac'].get('type_name')}/"
              f"{f['mac'].get('subtype_name')}  seq={f['mac'].get('seq')}  "
              f"FCS {'ok' if f['mac'].get('fcs_ok') else 'falhou'}  "
              f"{f['mac'].get('ssid') or f['mac'].get('ports') or ''}")
    if info["frames"]:
        print(f"  -> {out} ({info['frames']} tramas): wireshark {os.path.relpath(out)}")
    else:
        print("  nenhuma trama válida: sem AP a transmitir 802.11a legacy nesse canal, "
              "ou piso/limiar a pedir ajuste (Semana 2)")
    return info


# --------------------------------------------------------------------------- #
def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--capture", metavar="BIN",
                    help="complex64 do pluto_capture.py: descodifica e exporta as "
                         "tramas aceites para results/w8_air.pcap")
    ap.add_argument("--max-samples", type=int, default=4_000_000,
                    help="amostras a varrer com --capture (default 4 M = 200 ms)")
    ap.add_argument("--threshold", type=float, default=0.8, help="limiar do Sync Short")
    ap.add_argument("--min-plateau", type=int, default=2, help="min_plateau do Sync Short")
    ap.add_argument("--max-frames", type=int, default=12,
                    help="tramas a tentar por captura (default 12)")
    ap.add_argument("--window", type=int, default=48, help="janela em amostras")
    ap.add_argument("--freq", type=float, default=5.18e9,
                    help="frequência para o radiotap do .pcap (default 5.18e9)")
    args = ap.parse_args(argv)

    if args.capture:
        if min(args.max_samples, args.window, args.max_frames) < 1:
            ap.error("--max-samples, --window e --max-frames devem ser positivos")
        info = exp_capture(args.capture, args.max_samples, args.threshold,
                           args.min_plateau, args.max_frames, args.freq, args.window)
        return 0 if info and info["frames"] else 1

    exp_single()
    exp_pcap()

    snrs = [6, 9, 12, 15, 18, 21, 24, 30]
    rows = exp_snr(snrs)
    with open(os.path.join(OUT, "w8_snr.csv"), "w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        wr.writeheader()
        for r in rows:
            wr.writerow({k: (f"{v:.4f}" if isinstance(v, float) else v)
                         for k, v in r.items()})
    plot_snr(rows, os.path.join(OUT, "w8_snr.png"))

    print("\n3) SNR -> tramas aceites e campos do MAC (4 tramas x 5 realizações)")
    print("  modulação   SNR  FCS ok  MAC ok  tags/captura")
    for r in rows:
        print(f"  {r['encoding']:10s} {r['snr_db']:4d} {r['fcs_ok']:7.2f} "
              f"{r['mac_ok']:7.2f} {r['tags']:13.1f}")

    print("\nresultados em results/: w8_snr.{csv,png}, w8_frames.pcap")
    print("Página: docs/wiki/Week-08.md")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

"""Escritor de `.pcap` com radiotap mínimo — sem GNU Radio nem dependências.

É o núcleo do bloco `wifi_pcap_sink` (ver `wifi_pcap_sink.py`) e o mesmo código
que o `scripts/w08_mac.py` usa para gerar `results/w8_frames.pcap`: assim o que
está testado no relatório é exatamente o que o bloco grava no GNU Radio.

Formato (libpcap clássico, little-endian):

  * cabeçalho global: magic 0xa1b2c3d4, versão 2.4, snaplen, linktype 127
    (`LINKTYPE_IEEE802_11_RADIOTAP`) — é o que o Wireshark mostra como 802.11;
  * cada registo: `ts_sec`, `ts_usec`, `incl_len`, `orig_len` e os bytes.

O radiotap é o mínimo que faz sentido: 8 bytes de cabeçalho + o campo "Channel"
(frequência em MHz e flags), para o Wireshark mostrar o canal e OFDM. Não há
TSFT, taxa nem sinal — são opcionais e um valor errado só engana quem lê.
"""

from __future__ import annotations

import struct
import time

PCAP_MAGIC = 0xA1B2C3D4
PCAP_VERSION = (2, 4)
LINKTYPE_IEEE802_11_RADIOTAP = 127
SNAPLEN = 65535

# radiotap: it_present bit 3 = Channel
RADIOTAP_CHANNEL = 0x00000008
# flags do canal (radiotap.h): 0x0040 OFDM, 0x0080 2 GHz, 0x0100 5 GHz
CHAN_OFDM = 0x0040
CHAN_2GHZ = 0x0080
CHAN_5GHZ = 0x0100


def radiotap_header(freq_hz: float) -> bytes:
    """Cabeçalho radiotap de 12 bytes: versão, tamanho, present e o canal."""
    freq_mhz = int(round(freq_hz / 1e6))
    flags = CHAN_OFDM | (CHAN_5GHZ if freq_mhz >= 4000 else CHAN_2GHZ)
    return (struct.pack("<BBHI", 0, 0, 12, RADIOTAP_CHANNEL)
            + struct.pack("<HH", freq_mhz, flags))


class PcapWriter:
    """Escreve tramas 802.11 (sem FCS) num `.pcap` que o Wireshark abre."""

    def __init__(self, path: str, freq_hz: float = 5.18e9, append: bool = False):
        self.path = path
        self.freq_hz = float(freq_hz)
        self.radiotap = radiotap_header(self.freq_hz)
        self.count = 0
        self.bytes = 0
        self.t0 = time.time()
        mode = "ab" if append else "wb"
        self.fh = open(path, mode)
        if not append:
            self._write_global_header()

    def _write_global_header(self) -> None:
        self.fh.write(struct.pack("<IHHiIII", PCAP_MAGIC, *PCAP_VERSION, 0, 0,
                                  SNAPLEN, LINKTYPE_IEEE802_11_RADIOTAP))
        self.fh.flush()

    def add_frame(self, frame: bytes, t: float | None = None,
                  with_radiotap: bool = True) -> None:
        """Acrescenta uma trama (MAC, sem FCS) com o instante `t` (segundos)."""
        data = (self.radiotap if with_radiotap else b"") + bytes(frame)
        t = time.time() if t is None else self.t0 + t
        sec = int(t)
        usec = int(round((t - sec) * 1e6))
        if usec >= 1000000:                      # arredondamento para o segundo
            sec, usec = sec + 1, usec - 1000000
        self.fh.write(struct.pack("<IIII", sec, usec, len(data), len(data)))
        self.fh.write(data)
        self.fh.flush()
        self.count += 1
        self.bytes += len(data)

    def close(self) -> dict:
        if not self.fh.closed:
            self.fh.close()
        return {"path": self.path, "frames": self.count, "bytes": self.bytes}


def write_pcap(path: str, frames, freq_hz: float = 5.18e9) -> dict:
    """Atalho: `frames` é uma lista de bytes (MAC, sem FCS)."""
    w = PcapWriter(path, freq_hz=freq_hz)
    for i, fr in enumerate(frames):
        w.add_frame(fr, t=i * 1e-3)
    return w.close()

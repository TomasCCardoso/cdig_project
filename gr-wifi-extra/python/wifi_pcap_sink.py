"""Bloco de GNU Radio: PDU com uma trama MAC -> `.pcap` para o Wireshark.

Porque é que este bloco existe: o `flowgraphs/projeto.grc` termina num
`Socket PDU`, e um socket PDU não é um `.pcap` — o que sai é a serialização
`pmt`, com metadados. O `wireshark_connector` do `gr-foo` resolve isso, mas
obriga a mais uma dependência. Este bloco faz só o que falta: escrever o
cabeçalho global do pcap, o radiotap mínimo (canal e OFDM) e cada trama que
chega ao porto de mensagens.

Uso no GRC: ligar a saída de mensagens do `ieee802_11_parse_mac` ao porto `in`
deste bloco (o `parse_mac` já entrega a trama MAC **sem** FCS; se o teu PDU
ainda trouxer os 4 bytes do FCS, liga `strip_fcs`).

O escritor do ficheiro está em `pcap_writer.py`, sem dependências do GNU Radio,
para poder ser testado à parte — é o mesmo código que o `scripts/w08_mac.py`
usa para gerar `results/w8_frames.pcap`.
"""

import pmt
from gnuradio import gr

from .pcap_writer import PcapWriter


class wifi_pcap_sink(gr.basic_block):
    """Escreve as tramas 802.11 que chegam ao porto `in` num ficheiro `.pcap`.

    Parâmetros
    ----------
    file : str
        ficheiro de saída (`frames.pcap`); é reaberto/truncado no arranque,
        salvo se `append=True`.
    channel_freq : float
        frequência em Hz que vai no radiotap (só informativa, não mexe em nada).
    strip_fcs : bool
        retirar os últimos 4 bytes (FCS) antes de escrever.
    append : bool
        acrescentar ao ficheiro em vez de o truncar (o cabeçalho global não é
        reescrito).
    """

    def __init__(self, file="frames.pcap", channel_freq=5.18e9,
                 strip_fcs=False, append=False):
        gr.basic_block.__init__(self, name="wifi_pcap_sink",
                                in_sig=None, out_sig=None)
        self.pcap = PcapWriter(file, freq_hz=channel_freq, append=append)
        self.strip_fcs = bool(strip_fcs)
        self.file = file
        self.message_port_register_in(pmt.intern("in"))
        self.set_msg_handler(pmt.intern("in"), self.handle_msg)

    def handle_msg(self, msg):
        """PDU `(metadata . u8vector)` ou só `u8vector` -> uma trama no pcap."""
        if pmt.is_pair(msg):
            blob = pmt.cdr(msg)
        else:
            blob = msg
        if not pmt.is_u8vector(blob):
            return
        frame = bytes(pmt.u8vector_elements(blob))
        if self.strip_fcs and len(frame) > 4:
            frame = frame[:-4]
        if frame:
            self.pcap.add_frame(frame)

    def stop(self):
        info = self.pcap.close()
        print(f"[wifi_pcap_sink] {info['frames']} tramas em {info['path']} "
              f"({info['bytes']} B) — abrir com: wireshark {info['path']}")
        return True

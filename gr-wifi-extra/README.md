# gr-wifi-extra — `wifi_pcap_sink`

Módulo *out-of-tree* do GNU Radio com um bloco só: pega nas tramas MAC que o
`ieee802_11_decode_mac` valida e escreve-as num `.pcap` com radiotap, que
o Wireshark abre como 802.11.

## Porquê

O `flowgraphs/projeto.grc` termina num `Socket PDU`, e um socket PDU não é um
`.pcap`: o que sai é a serialização `pmt`, com metadados. O `wireshark_connector`
do `gr-foo` faz a conversão, mas obriga a mais uma dependência. Este bloco faz
exatamente o que falta e nada mais — 12 bytes de radiotap (canal e OFDM), o
cabeçalho do pcap e as tramas, à medida que chegam.

## Instalar

```bash
cd gr-wifi-extra
mkdir build && cd build
cmake -DCMAKE_INSTALL_PREFIX=$(gnuradio-config-info --prefix) ..
sudo make install
sudo ldconfig
```

O `cmake` instala o pacote Python `wifi_extra` em
`$(gnuradio-config-info --prefix)/lib/python3.X/.../gnuradio/wifi_extra` e a definição do
bloco em `share/gnuradio/grc/blocks`. Não há C++ para compilar.

Se o GRC não mostrar o bloco na categoria **[wifi_extra]**, o prefixo do `cmake`
não é o do GNU Radio: vê `gnuradio-config-info --prefix` e
`GRC_BLOCKS_PATH`.

## Usar

No `flowgraphs/projeto_pcap.grc`, à saída do `ieee802_11_decode_mac`:

```
ieee802_11_decode_mac ──(msg)──> wifi_pcap_sink   file=frames.pcap  channel_freq=5.18e9
```

O `decode_mac` já verifica e retira os 4 bytes do FCS, por isso `Strip FCS` fica
em `No`. A ligação direta preserva as tramas de controlo curtas que o `parse_mac` descarta.

No fim do flowgraph o bloco imprime o total:

```
[wifi_pcap_sink] 3 tramas em frames.pcap (251 B) — abrir com: wireshark frames.pcap
```

## O que está verificado (e o que não está)

- `python/pcap_writer.py` **não depende do GNU Radio** e é o mesmo código que o
  `scripts/w08_mac.py` usa: o `results/w8_frames.pcap` foi gerado por ele e
  lido de volta pelo `scapy` (beacon com SSID e IEs, tramas de dados com
  IPv4/UDP, canal no radiotap).
- `scripts/check_block.py` valida a definição do bloco (chaves, parâmetros,
  `make`, classe e portos) sem instalar o GRC.
- O compilador GRC 3.10.12 gerou o flowgraph com o bloco instalado.
  O flowgraph escreveu três PDUs no PCAP a partir de IQ sintético.
  O ensaio com um AP está descrito no [guião da demonstração](../docs/wiki/Demonstracao.md).

# Um bloco novo para o GRC: `wifi_pcap_sink`

## 1. Porquê

O `flowgraphs/projeto.grc` termina num `Socket PDU`, e um socket PDU não é um
`.pcap`: o que sai é a serialização `pmt` do PDU, com metadados, e o Wireshark
não a abre. A solução habitual é o `wireshark_connector` do `gr-foo` — mais uma
dependência para uma conversão de 30 linhas. A Semana 8 precisava exatamente
desse `.pcap`, por isso a tentativa foi escrever o bloco que falta, em vez de
instalar mais um módulo.

O bloco chama-se `wifi_pcap_sink`, vive em `gr-wifi-extra/` e faz só isto: pega
nas tramas 802.11 que chegam ao porto de mensagens e escreve-as num ficheiro
libpcap com radiotap.

## 2. O bloco

| Parâmetro | Tipo | Omissão | O que é |
|---|---|---|---|
| `file` | ficheiro | `frames.pcap` | saída (truncada no arranque) |
| `channel_freq` | real | `5.18e9` | frequência que vai no radiotap |
| `strip_fcs` | bool | `False` | tirar os últimos 4 bytes antes de escrever |
| `append` | bool | `False` | acrescentar em vez de truncar |

Porto de entrada: **`in`** (mensagem). Aceita um PDU `(metadata . u8vector)` ou
um `u8vector` direto; o que não for vetor de bytes é ignorado. No `stop()` escreve
o resumo:

```
[wifi_pcap_sink] 3 tramas em frames.pcap (251 B) — abrir com: wireshark frames.pcap
```

A lógica de dados é toda de `gr.basic_block` (porto de mensagem, sem streams),
o que faz do bloco um *sink* de mensagens: não tem saída e não bloqueia o
flowgraph.

### Porque é que o `strip_fcs` está em `No`

O `decode_mac` do módulo entrega `psdu_size − 4` bytes, ou seja a trama MAC
**sem** o FCS (Semana 7): o `parse_mac` a jusante também só vê essa parte. Num
`.pcap` com `linktype` 127/105 a trama é a que o MAC vê, sem CRC — logo, com o
flowgraph do projeto, não há nada a tirar. A opção existe para quem ligue o bloco
a uma fonte que ainda traga os 4 bytes.

## 3. Como está feito

```
gr-wifi-extra/
├── CMakeLists.txt              find_package(Gnuradio 3.10), instala python/ e grc/
├── python/
│   ├── __init__.py             exporta a classe (o GRC chama wifi_extra.wifi_pcap_sink)
│   ├── pcap_writer.py          escrita do pcap + radiotap, sem GNU Radio
│   └── wifi_pcap_sink.py       o bloco (gr.basic_block + pmt)
└── grc/
    └── wifi_pcap_sink.block.yml   definição para o GRC (3.10)
```

Duas decisões que valem a pena:

- **O escritor está separado do bloco** (`pcap_writer.py` não importa
  `gnuradio`). Assim o mesmo código que corre dentro do GNU Radio é o que o
  `scripts/w08_mac.py` usa para gerar `results/w8_frames.pcap`, e o que está
  verificado no relatório é o que o bloco grava.
- **Radiotap mínimo e verdadeiro**: 12 bytes, com o campo *Channel* (frequência
  em MHz, flags OFDM + 2 GHz/5 GHz). Sem TSFT, taxa ou sinal — são opcionais e
  um valor inventado só metia números falsos no Wireshark.

O radiotap do primeiro pacote do `results/w8_frames.pcap`, em bytes:

```
00 00 0c 00 08 00 00 00 3c 14 40 01
│  │  │     │           │     └─ flags 0x0140 = OFDM + 5 GHz
│  │  │     │           └─────── frequência em MHz (uint16 LE): 0x143c = 5180
│  │  │     └─────────────────── it_present: bit 3 = Channel
│  │  └───────────────────────── tamanho do radiotap: 12 bytes
│  └──────────────────────────── padding
└─────────────────────────────── versão 0
```

## 4. Instalar e usar

```bash
cd gr-wifi-extra
mkdir build && cd build
cmake -DCMAKE_INSTALL_PREFIX=$(gnuradio-config-info --prefix) ..
sudo make install && sudo ldconfig
```

O `cmake` instala o pacote `wifi_extra` no `site-packages` do GNU Radio e o
`wifi_pcap_sink.block.yml` em `share/gnuradio/grc/blocks`. Não há C++.

No GRC, o bloco aparece em **[wifi_extra] → WiFi PCAP sink**. Basta ligá-lo à
saída de mensagens do `ieee802_11_parse_mac`, no lugar (ou ao lado) do
`Socket PDU`:

```
ieee802_11_parse_mac ──(msg)──> wifi_pcap_sink    file=frames.pcap
                                                   channel_freq=5.18e9
                                                   strip_fcs=No
```

Se o GRC não mostrar a categoria, o prefixo do `cmake` não é o do GNU Radio: ver
`gnuradio-config-info --prefix` e `GRC_BLOCKS_PATH` (é o mesmo problema descrito
em [Flowgraphs §5](Flowgraphs.md)).

## 5. O que está verificado (e como)

Sem GNU Radio neste ambiente, a verificação foi feita em três frentes:

**a) A definição do bloco.** `scripts/check_block.py` lê o `.block.yml` e o
Python e verifica o que impede o bloco de aparecer ou de instanciar:

```
$ python3 scripts/check_block.py -v
ok   gr-wifi-extra/grc/wifi_pcap_sink.block.yml
1 bloco(s) sem erros
```

Valida `id` = nome do ficheiro, `file_format: 1`, parâmetros com
`id`/`label`/`dtype`, `options` de um bool, `templates.imports`/`make`, os
`${parâmetros}` usados no `make`, a classe que o módulo define, a exportação no
`__init__.py` e os portos. Um teste negativo (com `file_format: 2`, `${channel}`
por declarar e o ficheiro com outro nome) dá os três erros esperados.

**b) A lógica do bloco, com `gnuradio`/`pmt` falsos.** Com dois módulos de teste
no lugar do GNU Radio, o `handle_msg` real recebeu um PDU `(metadata . u8vector)`
e um `u8vector` direto, e escreveu um pcap que se lê de volta:

```
pcap magic=0xa1b2c3d4 v2.4 link=127 (127 = radiotap)
  48 B: radiotap 12 B canal 2437 MHz flags 0x00c0 | trama 36 B 080100000000...
  41 B: radiotap 12 B canal 2437 MHz flags 0x00c0 | trama 29 B 800000000000...
```

(`0x00c0` = OFDM + 2 GHz, coerente com os 2437 MHz pedidos; o `u8vector` vazio
foi ignorado, como devia.)

**c) O ficheiro, por um descodificador independente.** O `.pcap` da Semana 8 é
lido pelo `scapy`, que mostra os mesmos campos que o Wireshark mostra (SSID,
IEs, endereços, IP/UDP, canal) — ver [Semana 8 §5](Week-08.md).

## 6. O que não está verificado

- **O bloco dentro do GNU Radio**: aparecer na categoria, arrancar sem exceção,
  receber PDUs reais do `parse_mac` e fechar o ficheiro no `stop()`. Não há GNU
  Radio aqui, e um `block.yml` válido não prova que o GRC o carrega.
- **O `cmake`**: o `CMakeLists.txt` segue o modelo dos OOT (GrPython +
  `install(FILES … DESTINATION share/gnuradio/grc/blocks)`), mas não foi
  corrido.
- **O `strip_fcs`**: o caminho `False` é o do projeto e está testado; o `True`
  não tem, hoje, nenhuma fonte no flowgraph que o justifique.

## 7. Problemas e soluções

- **O `id` do bloco tem de ser o nome do ficheiro.** `wifi_pcap_sink` num
  ficheiro `wifi_pcap_sink.block.yml`; o primeiro `check_block.py` comparava
  `splitext` (que só tira o `.yml`) e acusava `wifi_pcap_sink.block`. O
  verificador é que estava errado.
- **`from gnuradio import wifi_extra` + `make: wifi_extra.x(...)`.** O nome que
  tem de casar com o `make` é o que o `import` liga no namespace (`wifi_extra`),
  não o módulo de origem (`gnuradio`). O GRC injeta o `imports` no topo do
  `.py` gerado e depois chama `make`.
- **A classe tem de estar exportada no `__init__.py`.** O `.py` gerado chama
  `wifi_extra.wifi_pcap_sink(...)`, ou seja o atributo do pacote — que só existe
  porque o `__init__.py` faz `from .wifi_pcap_sink import wifi_pcap_sink`.
- **Nome do pacote vs nome da pasta.** A pasta é `gr-wifi-extra` (nome do
  módulo, com hífen, como manda a convenção) e o pacote Python é `wifi_extra`:
  o `cmake` instala os ficheiros em `…/wifi_extra/`.
- **PDU com metadados ou sem.** O `parse_mac` entrega um *pair* `(metadata,
  u8vector)`; um `epy_block` ou um teste podem entregar só o vetor. O
  `handle_msg` aceita os dois — foi o que o teste com `pmt` falso exercitou.

## 8. Conclusão

O bloco existe, está empacotado como um OOT de GNU Radio, aparece descrito na
categoria certa e a sua lógica de escrita está testada contra um leitor
independente. O que falta é a parte que só o GNU Radio pode dar: carregá-lo e
ver as tramas aparecerem no Wireshark. É uma tentativa honesta: 30 linhas de
bloco, 100 de escritor, e um validador que apanha os erros de definição — não um
módulo C++ com bindings, que seria o passo seguinte se o bloco crescer (por
exemplo, escrever também o `radiotap` com taxa e sinal, lidos das tags do
`frame_equalizer`).

Alternativa que continua válida: o `wireshark_connector` do `gr-foo`, já usado
pelo exemplo do módulo. Para quem não quer compilar nada, é o caminho; para o
`.pcap` mínimo deste projeto, este bloco evita a dependência.

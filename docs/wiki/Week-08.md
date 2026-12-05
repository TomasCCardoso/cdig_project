# Semana 8 — Do PSDU ao cabeçalho MAC e ao Wireshark (secção 2.8, 3)

## 1. Objetivos

- Interpretar o PSDU como trama MAC: `Frame Control`, endereços, sequência e os
  elementos de informação de um *beacon*.
- Escrever as tramas descodificadas num `.pcap` que o Wireshark abre como 802.11.
- Medir, por SNR e por modulação, quantas tramas chegam ao MAC com o FCS e os
  campos iguais aos transmitidos.
- Deixar pronto o caminho *over the air*: uma captura do Pluto entra no script e
  sai como `.pcap` com o que o CRC aceitar.
- Fechar a lacuna do `.pcap` no GNU Radio com um bloco novo
  ([Novo-bloco](Novo-bloco.md)).

O que **não** se pode fazer aqui: não há USRP nem AP à vista, portanto a
comparação com o Wireshark a correr sobre tráfego real fica para quem tiver a
captura. O que está medido é a cadeia completa do modelo e um `.pcap` real (lido
de volta por um descodificador independente, o `scapy`).

## 2. O que o módulo faz depois do FCS

| Passo | O que faz | Onde |
|---|---|---|
| `decode_mac` entrega o PSDU | `psdu_size − 4` bytes — a trama MAC **sem** o FCS | `decode_mac.cc:155` (Semana 7) |
| `parse_mac` lê o cabeçalho | tipo/subtipo, endereços, sequência; acrescenta tags (`frame bytes`, endereços) e entrega o PDU ao MAC | bloco `ieee802_11_parse_mac` |
| Saída | `Socket PDU` (TCP) ou um sink que escreva um `.pcap` | `flowgraphs/projeto.grc` |

É este último passo que faltava: o `Socket PDU` serializa `pmt`, não é um `.pcap`,
e o `wireshark_connector` do `gr-foo` obriga a mais uma dependência. O bloco
[wifi_pcap_sink](Novo-bloco.md) faz só essa conversão.

## 3. O cabeçalho, campo a campo

Trama 802.11 sem QoS, sem addr4 (24 bytes) mais o corpo e o FCS:

| Offset | Campo | Notas |
|---:|---|---|
| 0 | `Frame Control` (2 B, LE) | protocolo (2 bits), tipo (2), subtipo (4), 8 flags |
| 2 | `Duration` (2 B) | 0 nestas tramas |
| 4 | `addr1` (6 B) | destinatário; num *beacon* é o broadcast |
| 10 | `addr2` (6 B) | transmissor |
| 16 | `addr3` (6 B) | BSSID / origem |
| 22 | `Sequence Control` (2 B) | fragmento (4 bits) + sequência (12 bits) |
| 24 | corpo | IEs na gestão; LLC/SNAP + IP nos dados |
| fim | FCS (4 B) | CRC-32, little-endian |

As oito flags do `Frame Control`, por ordem: ToDS, FromDS, more fragments, retry,
power management, more data, protected, order. `type` 0 = gestão, 1 = controlo,
2 = dados; os subtipos usados aqui são 8 (*beacon*), 13 (ACK) e 0 (dados).

Duas consequências que se vêem nos endereços: numa trama de dados de uma estação
para o AP (`ToDS`), `addr1` é o BSSID, `addr2` é a estação e `addr3` é o
destinatário; num *beacon*, `addr2` e `addr3` são o BSSID e `addr1` é o
broadcast. É esta a leitura que o Wireshark mostra nas colunas *Source* e
*Destination*.

## 4. Experiência 1 — um beacon e três tramas de dados de ponta a ponta

Script: `scripts/w08_mac.py`. Constrói um *beacon* de um AP (`cdig-lab`, BSSID
`02:00:00:00:00:01`, canal 36) e três tramas de dados de uma estação
(`02:00:00:00:00:aa`) com LLC/SNAP + IPv4/UDP (10.0.0.2 → 10.0.0.1, portas 5000),
passa-as pela cadeia completa a 30 dB e volta a ler o PSDU:

| Trama | PSDU (bytes) | FCS | PSDU igual ao transmitido | Campos do MAC iguais |
|---|---:|---|---|---|
| Beacon | 69 | ok | sim | sim |
| Data (seq 1) | 89 | ok | sim | sim |
| Data (seq 2) | 89 | ok | sim | sim |
| Data (seq 3) | 89 | ok | sim | sim |

O *beacon* lido de volta, IE a IE:

| IE | Nome | Bytes | Conteúdo |
|---:|---|---:|---|
| 0 | SSID | 8 | `cdig-lab` |
| 1 | Supported rates | 8 | 6, 9, 12, 18, 24, 36, 48, 54 Mbit/s |
| 3 | DS Parameter set | 1 | canal 36 |
| 5 | TIM | 4 | AID 0, bitmap `01` |

Os primeiros 48 bytes do *beacon* (`80 00` = gestão + subtipo 8; `ff…ff` = broadcast;
`02 00 00 00 00 01` duas vezes = BSSID; sequência 0; `64 00` = intervalo 100 TU;
`01 04` = capability ESS + short slot):

```
0000  80 00 00 00 ff ff ff ff ff ff 02 00 00 00 00 01  |................|
0010  02 00 00 00 00 01 00 00 00 00 00 00 00 00 00 00  |................|
0020  64 00 01 04 00 08 63 64 69 67 2d 6c 61 62 01 08  |d.....cdig-lab..|
```

E os de uma trama de dados (`08 01` = dados + ToDS; `10 00` = sequência 1;
`aa aa 03 00 00 00 08 00` = LLC/SNAP para IPv4; `45` = IPv4, IHL 5):

```
0000  08 01 00 00 02 00 00 00 00 01 02 00 00 00 00 aa  |................|
0010  02 00 00 00 00 bb 10 00 aa aa 03 00 00 00 08 00  |...... .........|
0020  45 00 00 35 12 34 00 00 40 11 54 82 0a 00 00 02  |E..5.4..@.T.....|
```

## 5. Experiência 2 — o `.pcap` e o Wireshark

Uma "captura" de 0,9 ms com as quatro tramas separadas por silêncio, 12 kHz de
CFO, dois percursos e 25 dB: o Sync Short dá 7 tags, saem 4 PSDU e os 4 passam o
CRC. O script escreve-os em `results/w8_frames.pcap` — 456 bytes no total: 24 de
cabeçalho do ficheiro, 4 × 16 de registos e 368 de pacotes (4 × 12 de radiotap +
65 do *beacon* + 3 × 85 das tramas de dados, sem FCS).

O ficheiro é libpcap clássico com `linktype` 127 (`LINKTYPE_IEEE802_11_RADIOTAP`)
e um radiotap de 12 bytes: versão, comprimento, o campo *Channel* (frequência em
MHz e as flags OFDM + 2 GHz/5 GHz). Sem TSFT, taxa nem sinal — esses campos são
opcionais e um valor inventado só engana quem lê.

Lido de volta pelo `scapy` (descodificador independente, o mesmo formato que o
Wireshark usa):

```
0: type=0 subtype=8 addr1=ff:ff:ff:ff:ff:ff addr2=02:00:00:00:00:01 addr3=02:00:00:00:00:01
   SC=0 SSID=b'cdig-lab' interval=100 | chan=5180MHz
1: type=2 subtype=0 addr1=02:00:00:00:00:01 addr2=02:00:00:00:00:aa addr3=02:00:00:00:00:bb
   SC=16 IP 10.0.0.2->10.0.0.1 proto=17 len=53 UDP 5000->5000 b'cdig seq=1: fim-a-fim '
2: ... SC=32 ... b'cdig seq=2: fim-a-fim '
3: ... SC=48 ... b'cdig seq=3: fim-a-fim '
```

Os quatro IEs do *beacon* também saem encadeados (`0`, `1`, `3`, `5`), com o
SSID `cdig-lab` e o canal 36 no IE 3. É a prova de que o ficheiro não é "um pcap
que abre": é um pcap cujo conteúdo é interpretado corretamente por outro
descodificador.

Abrir: `wireshark results/w8_frames.pcap` (ou `tshark -r …`). O `scapy` foi só
usado para verificar; não é dependência do projeto.

No GNU Radio, o mesmo ficheiro sai do `flowgraphs/projeto_pcap.grc`: é o
`projeto.grc` com o bloco `wifi_pcap_sink` ligado à saída de mensagens do
`parse_mac`, a par do `Socket PDU` (o original não foi alterado). Requer o
módulo `gr-wifi-extra` instalado e escreve em `results/wifi_frames.pcap` — os
detalhes estão em [Flowgraphs §2.1](Flowgraphs.md), o bloco em
[Novo-bloco](Novo-bloco.md).

## 6. Experiência 3 — quantas tramas chegam ao MAC, por SNR

Quatro tramas por captura, cinco realizações por ponto (20 tramas), com 12 kHz
de CFO e sem multipercurso:

| Codificação | 6 dB | 9 dB | 12 dB | 15 dB | 18 dB | 21 dB | 24 dB | 30 dB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| BPSK 1/2 | 0,00 | 0,10 | 0,60 | 0,95 | 1,00 | 1,00 | 1,00 | 1,00 |
| QPSK 1/2 | 0,00 | 0,00 | 0,15 | 0,80 | 1,00 | 1,00 | 1,00 | 1,00 |
| 16-QAM 1/2 | 0,00 | 0,00 | 0,00 | 0,00 | 0,30 | 0,80 | 1,00 | 1,00 |

(valores = fração das 20 tramas com FCS correto; `results/w8_snr.csv`)

![Tramas aceites pelo FCS e tags por captura](../../results/w8_snr.png)

Leitura:

- **O joelho é o da Semana 7**, com +6 dB por duplicação de bits por
  subportadora: ~12–15 dB em BPSK, ~15–18 dB em QPSK e ~21–24 dB em 16-QAM. O
  MAC não muda nada disto; só acrescenta o que se lê depois do CRC.
- **Os campos do MAC nunca estão errados quando o FCS passa.** Em todos os 24
  pontos (480 tramas), a fração com campos iguais à transmissão é exatamente a
  fração com FCS ok. É a consequência esperada do CRC como porta: ou a trama
  está inteira, ou não chega ao MAC. Não há um único caso de "PSDU aceite com
  endereços trocados".
- **As tags não são as tramas.** A 12 dB saem 4 tags para 4 tramas, mas a
  30 dB saem 8: cada trama dá a tag do STF e o pico de `c[n]` no fim da trama
  (o falso positivo já descrito na [Semana 2](Week-02.md)), que a 12 dB se
  desfaz no ruído. A contagem não é o número de tramas em nenhum dos extremos —
  só o FCS o diz.
- **A 6 dB continuam a sair 4 tags e nenhuma trama válida**: a deteção do
  `Sync Short` funciona com muito menos SNR do que o payload, e é o FCS que
  separa. É o mesmo desequilíbrio que a Semana 7 mediu no CRC.

## 7. Experiência 4 — o caminho *over the air*

`--capture` faz o mesmo sobre uma captura: `c[n]`, deteção com os estados
SEARCH/COPY, descodificação de cada deteção (`Sync Long` → equalizador → SIGNAL
→ PSDU), FCS, e as tramas válidas vão para `results/w8_air.pcap`.

Testado com uma captura sintética de 13 201 amostras (0,7 ms, QPSK 1/2, 18 dB,
−7 kHz de CFO, dois percursos):

```
4) Captura real: /tmp/synth.bin
  13201 amostras (0.7 ms @ 20 Msps), pico 3.161, rms 0.738
  c[n]: piso 0.126, 7 tags
  5 PSDU descodificados, 4 aceites pelo FCS
  t0=     857  management/Beacon  seq=0  FCS ok  cdig-lab
  t0=    2212  control/Block Ack Request  seq=None  FCS falhou
  t0=    3717  data/Data  seq=1  FCS ok  5000->5000
  t0=    6897  data/Data  seq=2  FCS ok  5000->5000
  t0=   10077  data/Data  seq=3  FCS ok  5000->5000
```

A quinta deteção é o que a Semana 2 previa: uma tag onde não há trama. O
descodificador "lê" um `Block Ack Request` de 16 bytes a partir de ruído, mas o
CRC rejeita-o — e o `--capture` só escreve no `.pcap` o que passa. É a
demonstração de ponta a ponta do FCS como filtro, agora com um parser de MAC a
jusante.

Numa captura do Pluto:

```bash
python3 scripts/pluto_capture.py --freq 2437e6 --seconds 3
python3 scripts/w08_mac.py --capture captures/pluto_2437MHz_20msps_b0.bin \
    --max-samples 4000000
```

Cuidados: a captura tem de ser `complex64` (o que o `pluto_capture.py` grava);
4 M amostras = 200 ms, porque a deteção em Python é o passo lento; o canal 6 está
cheio de 802.11g/n, e **só as tramas legacy passam** — os *beacons* de um AP em
modo misto são legacy (descodificáveis), mas o tráfego de dados pode ser HT, que
a cadeia não descodifica (Semana 6, limitações).

## 8. Problemas e soluções

- **`0x0208` para "dados" punha um `FromDS` fantasma.** O tipo são os bits 2–3:
  dados = `0b10` = `0x0008`, não `0x0200` (`0x0200` é o bit 9, `FromDS`). Com os
  dois bits de DS ligados o parser esperava 30 bytes de cabeçalho (com `addr4`),
  lia o LLC/SNAP seis bytes à frente e dava `ethertype 0x0000` e `IP None`. O
  hexdump foi o que denunciou: o `aa aa 03` estava no offset 24.
- **Comparar `bytes` com `np.uint8` dá um vetor de `False`.** `psdu == fr["psdu"]`
  com um `ndarray` de um lado compara elemento a elemento; é preciso
  `bytes(psdu) == fr["psdu"]`. A primeira versão da tabela dizia
  "PSDU igual: [False False …]", que parece uma falha da cadeia e é só um tipo.
- **`sync_short` do modelo só tem o estado SEARCH.** A varrer uma captura, o
  mesmo patamar gera uma deteção a cada `min_plateau + 1` amostras (é a
  fragmentação da Semana 2). Para varrer capturas usa-se o
  `w02_sync_short.detect`, que replica SEARCH/COPY com `MIN_GAP = 480`.
- **O `.pcap` não leva o FCS.** O `linktype` 127/105 descreve a trama MAC tal
  como o MAC a vê; os 4 bytes do CRC fazem o Wireshark marcar o fim da trama
  como bytes a mais. O `w08_mac.py` escreve `psdu[:-4]`.
- **Radiotap mínimo, mas verdadeiro.** 12 bytes com o campo *Channel* bastam para
  o Wireshark mostrar o canal e OFDM. Preencher TSFT, taxa ou sinal com valores
  inventados só criaria números errados no ecrã.
- **`scapy` como verificador.** Sem Wireshark no ambiente, o `scapy` lê o mesmo
  ficheiro e mostra os mesmos campos (SSID, IEs, endereços, IP/UDP, canal). Se o
  descodificador independente concorda, o pcap está bem formado.

## 9. Conclusão

A cadeia fecha-se no MAC. Um PSDU descodificado pelo modelo é interpretado como
trama 802.11 — *beacon* com SSID, *rates* e canal, ou dados com LLC/SNAP, IPv4 e
UDP — e sai num `.pcap` que outro descodificador lê sem avisos. Em simulação, o
FCS e os campos do MAC coincidem sempre (480 tramas em 24 pontos), o que
confirma que o CRC é a única porta fiável da cadeia.

O que falta é o que precisa de hardware e de um AP: abrir o `.pcap` no Wireshark
num PC, correr o `--capture` sobre uma captura do Pluto e comparar os endereços
com os de um telefone associado à mesma rede. O bloco
[wifi_pcap_sink](Novo-bloco.md) deixa essa comparação a um *drag and drop* no
`projeto.grc`.

## 10. Ficheiros

- Script: `scripts/w08_mac.py` (`--capture` para o ar; sem argumentos faz as
  experiências 1–3)
- Modelo: `scripts/wifi_sim.py` — `make_frame(psdu=…)` transmite bytes já
  construídos, com o LENGTH do tamanho deles
- Escritor do pcap: `gr-wifi-extra/python/pcap_writer.py` (o mesmo do bloco)
- Bloco: `gr-wifi-extra/` — ver [Novo-bloco](Novo-bloco.md)
- Validador do bloco: `scripts/check_block.py`
- Figuras e dados: `results/w8_snr.{csv,png}`, `results/w8_frames.pcap`
- No GNU Radio: `flowgraphs/projeto_pcap.grc` (o `projeto.grc` com o bloco
  ligado ao `parse_mac`) — [Flowgraphs §2.1](Flowgraphs.md)
- Código do módulo citado: `lib/decode_mac.cc:155` (entrega sem FCS),
  bloco `ieee802_11_parse_mac`

## Checklist

- [x] Cabeçalho MAC interpretado: tipo/subtipo, endereços, sequência, IEs.
- [x] *Beacon* e tramas de dados descodificados de ponta a ponta.
- [x] `.pcap` com radiotap escrito e verificado por um descodificador independente.
- [x] Fração de tramas com FCS e com campos do MAC corretos, por SNR.
- [x] Caminho `--capture` para uma captura real, com o FCS a filtrar deteções falsas.
- [ ] Correr `--capture` sobre uma captura do Pluto com um AP a transmitir.
- [ ] Abrir o `.pcap` no Wireshark e comparar com a rede real.
- [x] Bloco novo de GRC para o `.pcap` ([Novo-bloco](Novo-bloco.md)).

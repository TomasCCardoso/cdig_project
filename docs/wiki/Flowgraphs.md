# O flowgraph do projeto (`projeto.grc`)

`flowgraphs/projeto.grc` é o flowgraph do projeto: lê uma captura IQ de
`captures/` e corre a cadeia do módulo do princípio ao fim, até às tramas MAC.
`flowgraphs/projeto.py` é o Python que o GRC gera a partir dele, e as
experiências de cada semana estão nas páginas [Week-01](Week-01.md) …
[Week-08](Week-08.md), medidas com o modelo NumPy.

Há um segundo `.grc`, para a captura: `flowgraphs/pluto_rx.grc` (bloco
`PlutoSDR Source`, 20 MHz, 2,4 GHz ou 5,18 GHz, escreve
`captures/pluto_rx.bin`) — descrito em
[Pluto](Pluto.md#51-alternativa-o-mesmo-com-o-grc-pluto_rxgrc).

E há uma variante do flowgraph do projeto: `flowgraphs/projeto_pcap.grc`, a
mesma cadeia com o bloco `wifi_pcap_sink` ligado à saída do `decode_mac`, que
escreve as tramas num `.pcap` que o Wireshark abre (§2.1). O `projeto.grc`
original não foi alterado.

## 1. Como correr

1. Abre `flowgraphs/projeto.grc` no GNU Radio Companion 3.10 (ou corre
   `python3 flowgraphs/projeto.py`, já gerado).
2. O `File Source` lê `captures/Sample1_20MHz_Channel36.bin` (caminho relativo à
   raiz do projeto, tipo `complex`, 20 MSPS). Para usares outra captura — por
   exemplo uma tua do ADALM-PLUTO — muda só o campo `File` desse bloco.
3. Corre com F6 (ou o `projeto.py`). As opções do flowgraph estão em `no_gui`:
   não abre janelas, escreve em ficheiro e fala por socket.

Saídas:

| Saída | O que é |
|---|---|
| `results/c_gr.bin` (`File Sink`, float) | `c[n]` = `\|a[n]\| / p[n]`, a saída do `Divide` |
| `Socket PDU` (TCP servidor, porta 12345) | as tramas que o `parse_mac` entrega ao MAC |
| `results/wifi_frames.pcap` (só no `projeto_pcap.grc`) | as mesmas tramas, num `.pcap` com radiotap, para o Wireshark |

Para ver as tags (`wifi_start`, `frame bytes`, `encoding`, `snr`, `beta`, …)
acrescenta um `Tag Debug` (`blocks_tag_debug`) ao ponto que te interessa e volta
a gerar. É a forma de ler, no GNU Radio, o que o modelo NumPy estimou.

## 2. Blocos, por secção

| Secção | Blocos |
|---|---|
| Entrada | `blocks_file_source` → `blocks_throttle2` (a `samp_rate`) |
| Autocorrelação `a[n]` (eq. 1) | `blocks_delay`(16) → `blocks_conjugate_cc` → `blocks_multiply_xx` → `fir_filter_xxx` (taps `[1]*window_size`) |
| Potência `p[n]` (eq. 2) | `blocks_complex_to_mag_squared` → `fir_filter_xxx` (mesma janela) |
| Coeficiente `c[n]` (eq. 3) | `blocks_complex_to_mag` (de `a`) e `blocks_divide_xx` → `c[n]` |
| Deteção | `ieee802_11_sync_short` (entradas: amostras, `\|a\|`, `c`) → `ieee802_11_sync_long` (2.ª entrada por `blocks_delay`) |
| OFDM | `blocks_stream_to_vector`(64) → `fft_vxx` (direta, com *shift*) → `ieee802_11_frame_equalizer` |
| MAC | `ieee802_11_decode_mac` → `ieee802_11_parse_mac` → `network_socket_pdu`; no `projeto_pcap.grc` também `wifi_pcap_sink` (as tramas vão para um `.pcap`) |

O mapeamento equação → bloco, com as linhas do código do módulo, está na
[Semana 1, secção 3](Week-01.md#3-blocos-do-flowgraph).

### 2.1 `projeto_pcap.grc` — o mesmo flowgraph com o `.pcap`

O `projeto_pcap.grc` escreve as tramas aceites pelo FCS na saída do
`decode_mac`. O ramo TCP continua a passar pelo `parse_mac`.
O caminho de `pcap_file` é relativo à pasta `flowgraphs/`.

```
ieee802_11_decode_mac ──out──> ieee802_11_parse_mac ──> network_socket_pdu
                      └─────> wifi_pcap_sink (results/wifi_frames.pcap)
```

| Parâmetro do bloco | Valor | Porquê |
|---|---|---|
| `file` | `pcap_file` | `results/wifi_frames.pcap` na raiz do projeto |
| `channel_freq` | `5.18e9` | canal 36, o da captura por omissão (muda com a captura) |
| `strip_fcs` | `No` | o `decode_mac` já entrega a trama sem os 4 bytes do FCS |
| `append` | `No` | cada execução reescreve o ficheiro |

O bloco vem do módulo `gr-wifi-extra/` ([Novo-bloco](Novo-bloco.md)) e **tem de
estar instalado antes de abrir o `.grc`** — senão o GRC diz `Block key
"wifi_pcap_sink" not found`. O `projeto_pcap.py` não está no repositório: o GRC
gera-o ao abrir e correr (ou com *Generate*). No fim, o bloco imprime
`[wifi_pcap_sink] N tramas em …/results/wifi_frames.pcap`, que se abre com
`wireshark results/wifi_frames.pcap`.

Validado sem GRC com `python3 scripts/check_grc.py` (três ficheiros, sem erros);
o que esse validador não prova — que o bloco existe na biblioteca do GRC — está
na [Semana 8](Week-08.md) e em [Novo-bloco](Novo-bloco.md).

## 3. Parâmetros que se mexem

| Bloco | Parâmetro | Valor atual | Para quê |
|---|---|---|---|
| `blocks_file_source` | `file` | `captures/Sample1_20MHz_Channel36.bin` | trocar de captura |
| `blocks_throttle2` | `limit`/taxa | `auto` (a `samp_rate` = 20 MHz) | não estrangular o flowgraph |
| `variable` | `window_size` | 48 | janela da autocorrelação (Semana 1) |
| `ieee802_11_sync_short` | `threshold`, `min_plateau` | 0,8 / 2 | limiar de deteção (Semana 2) |
| `ieee802_11_sync_long` | `sync_length` (+ o `Delay` da 2.ª entrada) | 240 | alinhamento e CFO (Semanas 3 e 4) |
| `ieee802_11_frame_equalizer` | `bw`, `freq`, `log` | 20e6, 5.18e9, `False` | equalização e SIGNAL (Semanas 5 e 6) |
| `ieee802_11_decode_mac` | — | — | payload e FCS (Semana 7) |

## 4. Verificar o `.grc` sem abrir o GNU Radio

```bash
python3 scripts/check_grc.py       # o único .grc do repositório
python3 scripts/check_grc.py -v    # mostra também os avisos
```

O [validador](../../scripts/check_grc.py) lê o YAML e verifica nomes de bloco
únicos, ligações a blocos que existem, portas numeradas de 0 a N-1 sem buracos
nem entradas ligadas duas vezes, blocos pendurados e variáveis usadas mas não
definidas. Não substitui o GRC: não conhece os parâmetros de cada tipo de bloco
nem prova que o flowgraph corre.

## 5. Problemas e soluções

- **`c[n]` sem estrutura nenhuma.** O `File Source` tem de estar em `complex`
  (complex64 intercalado, formato do GNU Radio). Um ficheiro de 16 bits (`short`,
  como o que sai do Pluto em `cs16`) lido como `complex` dá ruído: converte-o
  primeiro (`python3 scripts/pluto_capture.py --from-cs16`).
- **A captura não é de 20 MSPS.** Toda a numeração do 802.11a — lag 16, FFT 64,
  prefixo 16 — assume 20 MSPS. A outra taxa o `Sync Short` não encontra nada.
- **`file_sink_base :error: [::open] …: No such file or directory` (ou `can't
  open file`).** O GRC corre o `.py` com o *working directory* em `flowgraphs/`,
  não na raiz: um caminho relativo como `captures/x.bin` vai parar a
  `flowgraphs/captures/`. Usa um caminho absoluto (é o que o
  [`pluto_rx.grc`](../../flowgraphs/pluto_rx.grc) faz, calculado a partir do
  próprio script) ou cria a pasta que o caminho relativo implica.
- **O `Throttle` a 200 kS/s.** Era um dos problemas encontrados na Semana 1
  (secção 4): estrangula o flowgraph a 1 % da taxa e muda o que se vê no tempo.
- **O `Socket PDU` não dá um `.pcap` directamente.** O que sai é a serialização
  `pmt` do PDU, com metadados; para abrir no Wireshark é preciso converter ou
  usar o `wireshark_connector` do `gr-foo`. Para não trazer essa dependência,
  este projeto tem o bloco `wifi_pcap_sink`: liga-se à saída do `decode_mac` e
  escreve o `.pcap` — ver [Novo-bloco](Novo-bloco.md).
- **Nenhuma trama chega ao MAC.** Antes de mais, confirma que o `c[n]` tem
  patamares: se a deteção falha, o resto da cadeia nunca arranca. Depois olha
  para o limiar do `Sync Short` (Semana 2).

## 6. Limitações

- O GNU Radio Companion 3.10.12 gerou os três flowgraphs. O
  `projeto_pcap.grc` correu com a captura do Moodle e exportou 80 tramas
  verificadas também no TShark. O `pluto_rx.grc` ainda precisa de um ensaio
  com o rádio ligado. Ver [Demonstração](Demonstracao.md).
- Trabalha sobre uma captura: não há canal, nem ruído, nem CFO ajustáveis — para
  isso usa o modelo (`scripts/wifi_sim.py`) ou impõe as condições na captura
  (com o ADALM-PLUTO, ver [Pluto](Pluto.md)).
- Só descodifica 802.11a/g legacy; tramas HT/VHT de um AP em modo misto param no
  SIGNAL legacy.

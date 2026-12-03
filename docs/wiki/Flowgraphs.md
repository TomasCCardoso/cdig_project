# Flowgraphs por semana (GNU Radio)

Um flowgraph por semana, para abrir no GNU Radio Companion e mexer no parâmetro
que interessa. Não precisam de USRP nem de captura: **cada um gera a sua própria
trama 802.11a** (MAC → mapper → OFDM → canal) e recebe-a do outro lado, para que
a única coisa a variar seja a que a semana estuda.

Cada ficheiro tem um bloco **Note** (canto inferior esquerdo) com o mesmo texto
que está aqui: o passo a passo, o parâmetro a mexer e o que é suposto ver.

## 1. O que é preciso

- GNU Radio 3.10 (os `.grc` estão no formato YAML dessa versão).
- `gr-ieee802-11` (o módulo do projeto) e `gr-foo` (o `packet_pad` e o
  `wireshark_connector` vêm de lá; o módulo já depende dele).
- Nada de hardware. O `channel_model` faz de canal e o `message_strobe` gera
  tramas a cada `interval` ms.

## 2. Como se usa

1. Abre o `.grc` no GNU Radio Companion.
2. Corre com **F6** (Run → Run).
3. Mexe no parâmetro indicado. Há dois tipos:
   - **slider** (variável Qt, canto inferior esquerdo): muda com o flowgraph a
     correr, sem reiniciar;
   - **variável simples** (painel *Variables*, à esquerda): muda o valor e volta a
     correr com **F6**. É o caso dos parâmetros que só existem no construtor do
     bloco (`threshold`, `min_plateau`, `window_size`, `sync_length`,
     `epsilon`, `taps`, `pdu_length`).
4. Para parar: F7.

Os números absolutos de SNR não são comparáveis aos do modelo NumPy
(`results/w7_snr.png`): aqui o eixo é a tensão de ruído do `channel_model`, com a
normalização do GNU Radio, não a SNR de amostra do modelo.

### 2.1 Verificar os `.grc` sem GNU Radio

O repositório tem um validador que não precisa do GNU Radio instalado, só de
`pyyaml`:

```bash
python3 scripts/check_grc.py       # todos os flowgraphs/*.grc
python3 scripts/check_grc.py -v    # mostra também os avisos
```

O que ele verifica:

| Verificação | Erro que evita |
|---|---|
| o ficheiro é YAML válido, com `options`, `blocks`, `connections` e `metadata.grc_version` | GRC não abre o ficheiro |
| nomes de bloco únicos e identificadores Python válidos | o GRC usa o nome como variável no código gerado |
| ligações com 4 campos, a apontar para blocos que existem | ligação órfã |
| portas numeradas de 0 a N-1, sem buracos, e dentro do número declarado (`ninputs`, `num_inputs`, `num_ports`, `nconnections`) | ligação a uma porta que o bloco não tem |
| a mesma entrada não está ligada duas vezes | o GRC recusa duas ligações à mesma entrada |
| blocos com portas que ficaram pendurados | bloco que nunca corre |
| identificadores usados nas expressões (`window_size`, `max_symbols`, ...) existem como variável | `NameError` ao gerar o flowgraph |

Foi com ele que apareceram, e foram corrigidos, três erros nos `.grc` das
semanas: o `minoutbuf` do `packet_pad` usava um `out_buf_size` que não estava
definido; o `delay 16` do correlacionador estava ligado ao mesmo tempo à saída do
`packet_pad` e à do canal; e o `tag:` de um `pdu_to_tagged_stream` estava sem
aspas. Nenhum destes erros é visível a ler o ficheiro — os três impediam o GRC de
gerar o Python.

O que ele **não** verifica: se o nome de cada parâmetro existe no bloco, se as
portas têm o tipo certo e se o flowgraph corre. Isso exige o GNU Radio (abrir e
carregar em F6).

## 3. O esqueleto comum

Todos os ficheiros têm a mesma espinha dorsal, copiada dos exemplos do módulo
(`examples/wifi_loopback.grc` e `examples/wifi_phy_hier.grc`):

| Parte | Blocos | O que faz |
|---|---|---|
| TX | `message_strobe` → `wifi_mac` → `wifi_mapper` | gera um PSDU de `pdu_length` bytes e codifica-o |
| TX | `packet_headergenerator` + `chunks_to_symbols` (SIGNAL) e `wifi_chunks_to_symbols` (dados) → `tagged_stream_mux` → `ofdm_carrier_allocator` → `fft` (IFFT) → `ofdm_cyclic_prefixer` | monta a trama: STF, LTF, SIGNAL e símbolos de dados |
| TX | `foo_packet_pad2` (`pad_front = 500`) | mete silêncio entre tramas, para se ver o intervalo |
| canal | `channel_model` | ruído, CFO, erro de relógio e multipercurso |
| RX | `delay(16)` + `conjugate` + `multiply` + `moving_average(window_size)` + `|·|²` → `divide` | a autocorrelação `c[n]` da Semana 1 |
| RX | `wifi_sync_short` → `delay(sync_length)` → `wifi_sync_long` → `stream_to_vector(64)` → `fft` → `wifi_frame_equalizer` → `wifi_decode_mac` | a cadeia das Semanas 2 a 7 |

O `equalizer` tem uma porta de mensagens `symbols`: é por ela que se vê a
constelação já equalizada (`pdu_to_tagged_stream` → `const_sink`). O
`decode_mac` só produz mensagens, por isso vai para o `wireshark_connector`,
que escreve um `.pcap` legível no Wireshark.

## 4. Semana a semana

| Semana | Ficheiro | Parâmetro a variar | O que é suposto ver |
|---|---|---|---|
| 1 | `flowgraphs/w01_correlacao.grc` | `window_size` (16, 32, 64, 128) | `c[n]` com patamar ~0,9 durante a STF; janela pequena = ruidoso, janela grande = patamar mais estável e transições mais lentas |
| 2 | `flowgraphs/w02_sync_curto.grc` | `sensitivity` (0,50…0,99) e `min_plateau` | 0,80 detecta todas as tramas; 0,95 não detecta nenhuma (o patamar é ~0,90); 0,50 inventa tramas no silêncio |
| 3 | `flowgraphs/w03_sync_longo_cfo.grc` | `freq_offset` (slider, ±300 kHz) | até ~±50 kHz a constelação fica parada (o Sync Long corrige); a ±300 kHz roda de símbolo para símbolo ou deixa de haver deteção |
| 4 | `flowgraphs/w04_alinhamento.grc` | `epsilon` (1,0 + 50e-6) e `pdu_length` (1500) | a constelação começa limpa e vai abrindo ao longo da trama; o mesmo erro estraga a trama de 1500 bytes e não a de 100 |
| 5 | `flowgraphs/w05_fase.grc` | `freq_offset` residual (slider, 0…60 kHz) | antes do equalizador a constelação roda símbolo a símbolo; depois fica parada (pilotos ±7, ±21) |
| 6 | `flowgraphs/w06_equalizador.grc` | `taps` (`[1.0]` → `[1.0, 0.5, 0.3]`) e `chan_est` (LS/LMS/Linear Comb/STA) | com multipercurso a constelação continua utilizável e as tramas chegam ao `.pcap`; muda o `encoding` e vê o RATE no pacote |
| 7 | `flowgraphs/w07_payload.grc` | `snr` (slider, −5…30 dB) e `encoding` | acima de ~15 dB passa quase tudo, abaixo de ~8 dB quase nada: o joelho do FCS |

Cada ficheiro está ligado, com o parâmetro e o que ver, também na respectiva
página da semana: [Semana 1](Week-01.md#9-flowgraph-da-semana),
[2](Week-02.md#flowgraph-da-semana), [3](Week-03.md#flowgraph-da-semana),
[4](Week-04.md#flowgraph-da-semana), [5](Week-05.md#flowgraph-da-semana),
[6](Week-06.md#flowgraph-da-semana), [7](Week-07.md#flowgraph-da-semana).

### 4.1 Semana 1 — autocorrelação e potência

Os dois time sinks mostram o numerador (`c[n]`, normalizado) e o denominador
(`Σ|r|²`) da estatística de deteção. O atraso de 16 amostras é o período da STF
(0,8 µs a 20 MHz): se o mudares para 32 não há patamar nenhum, porque a STF não
se repete a cada 32.

### 4.2 Semana 2 — o limiar

O `wifi_sync_short` recebe três entradas: as amostras, `|correlação|` (`abs`) e
`c[n]` (`cor`). O limiar compara `c[n]` com `threshold` e exige `min_plateau`
amostras acima dele. Com ruído, o valor de `c[n]` no silêncio anda por 0,1–0,3;
com limiar 0,5 já aparecem falsos positivos.

### 4.3 Semana 3 — CFO

O `log=True` do `wifi_sync_long` imprime a estimativa de desvio de frequência na
consola. Compara esse número com o `freq_offset` que puseste no slider: é a
demonstração de que o bloco mede o CFO e o corrige.

### 4.4 Semana 4 — alinhamento e relógio

O erro de amostragem é cumulativo: 50 ppm são 1 amostra a cada 20 000, ou seja
~0,05 amostras por símbolo OFDM. Numa trama de 100 bytes (18 símbolos) quase não
se vê; numa de 1500 bytes (300 símbolos) são 15 amostras — a constelação abre-se
e o FCS falha. O `sync_length = 320` (= 2 × 160) é o atraso que alinha as duas
metades do LTF; com 240 o `wifi_sync_long` nunca encontra o símbolo.

### 4.5 Semana 5 — fase

O equalizador estima a fase comum de cada símbolo pelos 4 pilotos e retira-a
antes de decidir. Com CFO residual pequeno, a constelação de entrada roda e a de
saída não. Quando a rotação entre símbolos se aproxima de π, os pilotos deixam de
ser suficientes e as tramas falham.

### 4.6 Semana 6 — equalizador e SIGNAL

O `taps` é a resposta ao impulso do canal: `[1.0]` é canal plano e
`[1.0, 0.5, 0.3]` é multipercurso com dois ecos. O `chan_est` escolhe o
algoritmo: `LS` é o do paper (uma estimativa por trama, a partir dos 2 símbolos
de treino), `LMS` e `Linear Comb` adaptam-se símbolo a símbolo, `STA` é o
algoritmo do standard. O RATE que aparece no `.pcap` é o que veio no SIGNAL —
se o `encoding` mudar para 64-QAM 3/4, o RATE passa a 216.

### 4.7 Semana 7 — payload e FCS

Cada trama descodificada é escrita no `.pcap` (`/tmp/wifi_w07.pcap` por omissão;
muda o caminho no bloco `File Sink` se quiseres outro sítio). Como não há
retransmissão, o que se vê é a probabilidade de a trama passar inteira: é o mesmo
efeito de `results/w7_snr.png`, com outra escala de SNR.

## 5. Problemas e soluções

- **Mudei o slider e não aconteceu nada.** Os parâmetros que não têm *setter* no
  bloco (limiar, janela, `sync_length`, `epsilon`, `taps`) só são lidos quando o
  flowgraph arranca. Nesses casos usa a variável e F6. Os únicos controlos que
  actuam a quente são os sliders `freq_offset` (Semanas 3 e 5), `snr` (Semana 7)
  e o chooser `encoding` (todas), que têm *setter* no bloco.
- **Não aparece nenhuma trama.** Confirma que o `gr-foo` está instalado (o
  `packet_pad` e o `wireshark_connector` vêm dele) e que o `gr-ieee802-11` foi
  compilado com o `python3` que o GRC usa.
- **O `.pcap` não abre no Wireshark.** O `wireshark_connector` escreve radiotap
  (DLT 127); se o ficheiro estiver vazio, nenhuma trama passou o FCS — baixa o
  ruído e tenta outra vez.
- **A constelação aparece vazia no início.** O `message_strobe` só dispara ao fim
  de `interval` ms e o `packet_pad` mete 500 amostras de silêncio; dá-lhe um
  segundo.
- **A ordem dos símbolos no `const_sink` não é a da trama.** A porta `symbols`
  entrega os 48 símbolos de dados de cada símbolo OFDM, sem os pilotos.

## 6. Limitações

- **Estes flowgraphs ainda não foram abertos no GNU Radio**: foram escritos num
  ambiente sem GNU Radio, com os blocos, nomes de parâmetros e portas copiados
  literalmente de `examples/wifi_loopback.grc` e `examples/wifi_phy_hier.grc` do
  módulo, e validados só estruturalmente por `scripts/check_grc.py` (secção 2.1),
  que já corrigiu três erros de geração. A primeira execução real é a tua — se
  algum bloco reclamar de um parâmetro que não existe nesta versão do módulo, diz
  qual.
- O canal é o `channel_model` do GNU Radio: ruído gaussiano, CFO constante,
  relógio com erro constante e multipercurso estático. Não há desvanecimento nem
  variação no tempo.
- O recetor é o do módulo, com decisão dura e o equalizador LS; as curvas do
  modelo NumPy não se transportam directamente para aqui.

## 7. Ficheiros

- `flowgraphs/w01_correlacao.grc` — Semana 1
- `flowgraphs/w02_sync_curto.grc` — Semana 2
- `flowgraphs/w03_sync_longo_cfo.grc` — Semana 3
- `flowgraphs/w04_alinhamento.grc` — Semana 4
- `flowgraphs/w05_fase.grc` — Semana 5
- `flowgraphs/w06_equalizador.grc` — Semana 6
- `flowgraphs/w07_payload.grc` — Semana 7
- `flowgraphs/projeto.grc` — o flowgraph único do projeto (offline, lê
  `captures/Sample1_20MHz_Channel36.bin`)
- `scripts/check_grc.py` — o validador dos `.grc` (secção 2.1)

# Relatório do trabalho — Semanas 1 a 8

Documento de síntese do que foi feito no recetor IEEE 802.11a em GNU Radio
(`gr-ieee802-11`, Bloessl et al., SRIF'13): o que foi estudado, o que foi medido,
como se reproduz, o que ficou por confirmar — e um guia prático para repetir
tudo no GNU Radio.

As páginas detalhadas estão na wiki: [Home](wiki/Home.md) e
[Semana 1](wiki/Week-01.md) a [Semana 8](wiki/Week-08.md), mais o bloco novo de
GRC em [Novo-bloco](wiki/Novo-bloco.md). Este documento é a vista de conjunto.

---

## 1. Resumo

| Semana | Tema | O que ficou feito | Estado |
|---|---|---|---|
| 1 | Parâmetros, tags, autocorrelação (sec. 2.1–2.2) | Fig. 2 reproduzida, modelo de `c[n]` validado contra o GNU Radio, varrimento de `N_win`, tabela das tags reais | [x] |
| 2 | Sync Short e limiares | Leitura do código dos estados `SEARCH`/`COPY`, varrimento de `threshold`×`min_plateau`×SNR, dois casos de falha demonstrados | [x] |
| 3 | Sync Long e CFO (sec. 2.3) | Eq. 6–7 no código, papel do `Delay: 240`, limite de ±625 kHz, viés de +2,72 kHz explicado | [x] |
| 4 | Alinhamento de símbolos (sec. 2.4) | Fig. 3, eq. 6–8 mapeadas, precisão do `frame_start` com ruído e com ppm | [x] |
| 5 | Correção de fase (sec. 2.5) | `beta`/`er` no código, linearidade com o CFO residual, EVM com e sem correção | [x] |
| 6 | Equalização e SIGNAL (sec. 2.6–2.7) | Equalizador LS, as 8 taxas descodificadas, canal seletivo, SNR mínima do SIGNAL | [x] |
| 7 | Payload completo (sec. 2.8) | Descrambling, FCS (CRC-32) e PSDU byte a byte; *puncturing* e as oito taxas; BER e aceitação do CRC por SNR | [x] |
| 8 | Over the air + Wireshark (sec. 3) | Cabeçalho MAC e IEs na cadeia completa, `.pcap` verificado por um descodificador independente, `--capture` para capturas reais, bloco de GRC para o `.pcap` | [x] |

Tudo o que está marcado foi medido **em simulação**, com um modelo NumPy que
replica o módulo bloco a bloco, sobre a captura do Moodle
(`Sample1_20MHz_Channel36.bin`, 5,18 GHz). **As tags e o `frame_start` do módulo
a correr ainda não foram comparados com o modelo** — essa é a dívida do trabalho
até à Semana 7 e está listada na secção 7.

A exceção é a Semana 1, que passou a ter uma segunda captura, gravada com
hardware próprio: 10 lotes de 120 ms de um **ADALM-PLUTO** em **2,437 GHz (canal
6)**, 20 MSPS e ganho 40 dB, por USB, com o `scripts/pluto_capture.py`
(2026-12-03). O `c[n]` mostra tramas, mas com um piso de ruído 1,7× mais alto do
que na captura do Moodle (secção 5.1).

**Não foi necessário alterar o `gr-ieee802-11`.** As Semanas 1–6 usam o módulo
como está; o que se acrescenta são `File Sink`s, `QT` sinks, `Tag Debug` e as
flags `debug`/`log` dos blocos. Tudo o que se segue é software de análise em
Python, fora do GNU Radio.

---

## 2. Como foi feito

O guião pede experiências sobre uma captura (`Sample1_20MHz_Channel36.bin`) e um
USRP. Sem USRP, a alternativa honesta é construir um **modelo de referência** do
PHY: gerar a trama 802.11a em NumPy e aplicar-lhe, função a função, o que o
código C++ do módulo faz. Foi o método já usado na Semana 1, onde o modelo de
`c[n]` foi validado contra a saída do flowgraph com erro médio absoluto de
2,9×10⁻⁸ e desfasamento de 0 amostras.

A partir de 2026-12-03 há também capturas próprias: um ADALM-PLUTO a 2,4 GHz
(Pluto, secção 5.1). O que continua a faltar não é a captura, é o `projeto.grc`
corrido sobre ela e as tags lidas no `Tag Debug` (secção 7).

A regra seguida foi simples: **cada número do modelo vem de uma linha do
módulo**, e o modelo não inventa nada que o módulo não faça. As referências estão
citadas nas páginas da wiki e na tabela da secção 4.

Foi tudo baseado no `master` de `bastibl/gr-ieee802-11` (clonado e lido, não
modificado), e não no paper: onde o paper e o código divergem, o relatório segue o
código e diz porquê (o caso mais claro é o dos bits do RATE, secção 6.3).

### 2.1 Limitações do método

- O modelo cobre as **oito taxas** (*puncturing* incluído, ver
  [Puncturing](wiki/Puncturing.md)) e o payload completo com descrambling e FCS;
  as comparações de BER são sobre os bits do payload, não sobre o MAC.
- Decisão dura em todas as constelações; o módulo também, mas um recetor com LLR
  teria outra curva.
- Uma trama isolada por execução: não se replica o preenchimento de zeros do
  estado `RESET` do `Sync Long` nem a cadência real dos buffers.
- Ruído gaussiano ideal e canal estático durante a trama.

Estas limitações não afetam as conclusões qualitativas (onde está o limite, o que
cada parâmetro controla), mas explicam diferenças de alguns dB face ao que se
veria com o módulo.

---

## 3. O que foi construído

### 3.1 Scripts

| Ficheiro | O que faz |
|---|---|
| `scripts/wifi_sim.py` | Modelo completo TX+RX: STF/LTS, SIGNAL, codificação convolucional, entrelaçamento, scrambler, constelações, canal, `sync_short`, `sync_long`, `frame_equalizer`, `decode_signal`. É a biblioteca de todas as experiências |
| `scripts/plot_autocorr.py` | Semana 1: `c[n]` da captura, validação contra a saída do GNU Radio, varrimento de `N_win`; aceita um ficheiro, vários ou um padrão (`'…_b*.bin'`) |
| `scripts/pluto_capture.py` | capturas do ADALM-PLUTO em `complex64` a 20 MSPS, com diagnóstico de saturação/DC e loopback TX→RX opcional |
| `scripts/w02_sync_short.py` | Semana 2: varrimento `threshold`×`min_plateau`×SNR e casos de falha |
| `scripts/w03_long_sync.py` | Semana 3: CFO, atraso da segunda entrada, correlação do filtro emparelhado |
| `scripts/w04_symbol_alignment.py` | Semana 4: Fig. 3, precisão do alinhamento com SNR e com ppm |
| `scripts/w05_phase_correction.py` | Semana 5: fase comum com CFO residual, com e sem correção |
| `scripts/w06_equalization.py` | Semana 6: SIGNAL das 8 taxas, canal seletivo, SNR mínima |
| `scripts/w07_payload.py` | Semana 7: PSDU completo, descrambling, FCS, BER e aceitação do CRC |
| `scripts/w07_puncturing.py` | Puncturing: padrões, invertibilidade, as oito taxas e custo em SNR |
| `scripts/w08_mac.py` | Semana 8: tramas MAC, `.pcap` para o Wireshark e o caminho over the air |
| `scripts/check_block.py` | valida um bloco de GRC (`.block.yml` + módulo Python) sem instalar o GRC |

Todos correm com `python3 scripts/<nome>.py` a partir da raiz do repositório e
escrevem em `results/`. Verificado em 2026-12-01 com numpy 2.5.5 e
matplotlib 3.11.2: os seis scripts que não precisam da captura terminam com
código 0 e regeneram as suas figuras e CSVs (`plot_autocorr.py` é o único que
precisa de `captures/Sample1_20MHz_Channel36.bin`).

### 3.2 Resultados

31 ficheiros na raiz de `results/`: 15 figuras, 15 CSVs (`w1_*` a `w8_*`) com os
números exatos de cada tabela da wiki e um `.pcap` (`w8_frames.pcap`), mais as
figuras e o CSV da captura do Pluto em `results/pluto/` (três figuras e um CSV,
gerados pelo `plot_autocorr.py`).

### 3.3 Documentação

O flowgraph do projeto é `flowgraphs/projeto.grc` (com o `projeto.py` que o GRC
gera): lê a captura de `captures/` e corre a cadeia do módulo até às tramas MAC.
Está descrito em [Flowgraphs](wiki/Flowgraphs.md) e pode ser verificado sem GNU
Radio com `python3 scripts/check_grc.py` (só precisa de `pyyaml`): valida a
estrutura, as ligações, as portas e as variáveis usadas. As capturas próprias, feitas com um
ADALM-PLUTO, e o que fazer com elas em cada semana estão em
[Pluto](wiki/Pluto.md).

`docs/wiki/Week-01.md` … `Week-08.md`, uma por semana, no formato já usado:
objetivos, mapeamento para o código, experiências com tabelas e figuras, problemas
e soluções, conclusão, pontos em aberto e checklist. `Home.md` é o índice;
`docs/PLANO.md` tem o calendário com o estado de cada semana.

O bloco novo de GNU Radio está em `gr-wifi-extra/` e descrito em
[Novo-bloco](wiki/Novo-bloco.md): `gr-wifi-extra/python/pcap_writer.py` (escrita
do `.pcap`, sem dependências do GNU Radio), `gr-wifi-extra/python/wifi_pcap_sink.py`
(o bloco) e `gr-wifi-extra/grc/wifi_pcap_sink.block.yml` (a definição para o
GRC). Verifica-se sem GNU Radio com `python3 scripts/check_block.py`.

---

## 4. O modelo, bloco a bloco

| Bloco do GNU Radio | Onde está no modelo | O que replica |
|---|---|---|
| Autocorrelação (`Delay 16`, `Conjugate`, `Multiply`, `FIR [1]*N`) | `autocorr_coeff` | `a[n]` e `p[n]` causais, `c[n] = \|a\|/p` |
| `WiFi Sync Short` | `sync_short` | `SEARCH`: `c > threshold` durante `min_plateau` → tag `wifi_start` com `arg(a)/16` |
| `WiFi Sync Long` | `sync_long`, `sync_long_copy`, `strip_cp` | `SYNC` com FIR `LONG`, par de picos a 63/64/65, `df = arg(c₁·c₂*)/D`, `COPY` com `exp(j·m·df)` e corte do CP |
| `Stream to Vector(64)` + `FFT(64, shift)` | `np.fft.fftshift(np.fft.fft(...))` | DC no índice 32 |
| `WiFi Frame Equalizer` (LS) | `frame_equalizer` + `LONG_F` | `H[k] = (Y₁+Y₂)/(2·L[k])`, pilotos, `beta`, `er`, equalização |
| `parse_signal()` | `decode_signal` | 24 bits: RATE, LENGTH, paridade, cauda |
| Codificação/entrelaçamento/mapeamento | `conv_encode`, `viterbi_decode`, `interleave`, `map_bits` | TX, com as tabelas de `utils.cc` |

O modelo segue as convenções do módulo: FFT com `shift=True` (DC no índice 32),
pilotos em 11/25/39/53 com o sinal do de +21 invertido (`PILOT_SIGN`), sequência
`POLARITY` de 127 entradas, e a tabela `LONG` do `sync_long.cc` como referência
temporal do filtro emparelhado (que **não** é a IFFT da sequência frequencial —
está desviada de uma amostra, ver secção 6.1).

---

## 5. Resultados por semana

### 5.1 Semana 1 — deteção por autocorrelação

![c[n] na primeira trama da captura](../results/w1_c_zoom.png)

- Com `N_win = 48`, `c[n]` sobe de ≈0,05 (ruído) para ≈0,98 (patamar) em ~60
  amostras, como na Fig. 2 do paper.
- `N_win` é um compromisso: 8 e 16 respondem mais cedo mas são ruidosos e
  fragmentam o patamar (266 900 e 95 690 patamares em 1 s); 96 e 192 são suaves
  mas atrasam a deteção. 48 dá patamar ≈0,92, piso ≈0,16 e latência ≈65 amostras.
- `c[n]` **pode passar de 1** (máximo 2,17 fora dos patamares com `N_win = 48`):
  pela desigualdade de Cauchy-Schwarz `|a[n]| ≤ √(p[n]·p[n−16])`, e a
  normalização usa só `p[n]`.

**A mesma cadeia sobre uma captura própria (ADALM-PLUTO, 2,437 GHz).** Gravaram-se
10 lotes de 120 ms (`usb:1.6.5`, canal 6, 20 MSPS, ganho 40 dB, antenas da caixa)
e o `plot_autocorr.py` leu os primeiros 20 M de amostras (~1 s, oito lotes
completos e 0,8 M do nono). Comparação com a captura do Moodle, `N_win` = 48:

| | Moodle (5,18 GHz) | Pluto (2,437 GHz) |
|---|---:|---:|
| patamares em 1 s | 12 531 | 29 563 |
| largura média (amostras) | 28,7 | 33,1 |
| `c` médio nos patamares | 0,92 | 0,90 |
| `c` médio fora dos patamares | 0,16 | 0,27 |
| desvio-padrão fora | 0,13 | 0,20 |

![c[n] na captura do Pluto](../results/pluto/w1_c_zoom.png)

- **A deteção funciona em hardware próprio.** `c[n]` sobe para ≈0,8 cerca de 60
  amostras depois do início de uma trama e fica em 0,6–0,75 durante ~390
  amostras: há tráfego OFDM no canal 6, apanhado mesmo com uma antena que não
  cobre 2,4 GHz.
- **O piso é 1,7× mais alto**, e o limiar 0,8 passa de 4,9 σ para 2,6 σ acima
  dele. Isso tem duas consequências: os 29 563 patamares incluem muitos falsos
  positivos — a contagem não é o número de tramas (conclusão 3 da Semana 1) — e
  a média nos patamares (0,90) sai inflada, enquanto o patamar verdadeiro anda
  nos 0,6–0,75, contra 0,98 no loopback.
- **Porque o piso sobe:** ganho de 40 dB (4 dos 10 lotes saturaram o ADC, 0,08–
  0,17 % das amostras), ruído do ADC e um canal 2,4 GHz cheio; um transmissor
  independente acrescenta CFO, erro de relógio e multipercurso, que é o que
  torna o patamar irregular.
- **O efeito de `N_win` mantém-se** (8 fragmenta, 192 nunca chega a 0,8, 48 é o
  equilíbrio), mas a descida é mais suave: 93× de `N_win` = 8 para 192, contra
  428× no Moodle.
- **Próximo passo:** repetir com antena de 2,4 GHz e `--gain 30` (piso mais
  baixo), varrer o limiar e passar uma destas capturas pelo `projeto.grc`. Os
  números completos estão em [Semana 1 §5.5](wiki/Week-01.md#5-resultados).

### 5.2 Semana 2 — limiares e falsos positivos

Varrimento com 6 tramas de 100 bytes e 4 realizações de ruído por ponto
(`min_plateau = 2`):

| SNR | 0,3 | 0,4 | 0,5 | 0,6 | 0,7 | 0,8 | 0,9 | 0,95 |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 4 dB | 5,25 | 6,00 | 6,00 | 6,00 | 6,00 | 2,50 | 0,25 | 0,00 |
| 8 dB | 5,25 | 6,00 | 6,00 | 6,00 | 6,00 | 6,00 | 5,00 | 0,50 |
| 20 dB | 5,25 | 6,00 | 6,00 | 6,00 | 6,00 | 6,00 | 6,00 | 6,00 |

![Deteções e falsos positivos em função do limiar](../results/w2_thresholds.png)

![Dois sinais que não são preâmbulos e passam o critério](../results/w2_false_alarm.png)

(valores = tramas detetadas de 6; espúrias por 6 tramas: 25–38 com 0,3; 2–8,5
com 0,4; 0–6 com 0,5–0,6, a subir com a SNR; 0–2,75 com 0,7–0,9).

- **0,8, o valor do flowgraph, é uma boa escolha:** 6/6 até 6 dB e 2,5/6 a 4 dB,
  com deteções espúrias abaixo de uma por trama (2,5 em 6 tramas a 20 dB, dos
  picos de `c[n]` no fim das tramas).
- Baixar para 0,3 não ganha tramas e multiplica as tags (fragmentação: `c[n]`
  fica acima do limiar depois do STF e o `COPY` só exige `MIN_GAP = 480`
  amostras). Subir para 0,9–0,95 perde tramas a baixa SNR.
- `min_plateau` muda pouco (a 12 dB e 0,3: 37,75 → 26,50 espúrias de 1 para 3),
  porque a sua função é filtrar picos isolados, não resolver o limiar.
- A posição da tag desloca-se com o limiar (+25 amostras com 0,3, +57 com 0,8,
  +61 com 0,95) e tem jitter de até ~58 amostras a 4 dB.
- **Falha demonstrada:** um interferente periódico de 16 amostras (que não é um
  preâmbulo) produz `c[n] ≈ 1` e 13 tags em 6 000 amostras; o fim abrupto de um
  burst de ruído leva `c[n]` a 9,4×10⁴ e gera uma tag onde não há trama. O
  critério é necessário mas não suficiente — quem valida é o `Sync Long`.
- **Na captura do Pluto** (200 ms, 2,4 GHz, ganho 40 dB) o mesmo varrimento dá
  29 671 patamares a 0,3, 16 430 a 0,5, 5 500 a 0,8 e 1 472 a 0,95, com
  `min_plateau` = 2; `c[n]` passa de 1 fora dos patamares (1,32 a 0,95). A
  contagem é dominada pela fragmentação e pelo piso de 0,26 — os detalhes estão
  em [Semana 2](wiki/Week-02.md).

### 5.3 Semana 3 — Sync Long e CFO

![Correlação do filtro emparelhado e os quatro picos](../results/w3_long_corr.png)

- A estimativa do `Sync Short` é exata (<1 Hz de erro) até ±600 kHz; a partir de
  ±625 kHz dá a volta (`−800 kHz` lê `+450 kHz`, `−800 + 1250`).
- O `Sync Long` acrescenta um **viés constante de +2 720,5 Hz** mesmo sem CFO.
  Vem do par de picos escolhido: o primeiro pico é a correlação parcial na
  fronteira GI/LTS, cuja fase tem um resíduo de ≈0,055 rad; dividido por 64 dá
  2,7 kHz. O equalizador absorve-o (malha `er`), mas o erro é sistemático.
- `Delay = 240 = sync_length` é obrigatório: EVM do SIGNAL 0,103 com 240 e 3,05
  com `Delay = 0`. Desvios múltiplos de 80 ainda "descodificam", mas com EVM 4,5–4,8.

### 5.4 Semana 4 — alinhamento de símbolos

- Fig. 3 reproduzida: patamar da STF, deteção em `t0 = 57`, picos do filtro
  emparelhado, `frame_start = 134` relativo à janela (191 absoluto, uma amostra
  antes do corpo do LTS em 192).
- Com ruído, `frame_start` é exato até 8 dB (8/8 realizações); a 6 dB salta +24 ou
  +64 amostras e metade das tramas perde-se; a 4 dB só 1/8 é detetada.
- **O critério de aceitação é o par de picos, não a deteção**: a busca só olha
  para as 4 correlações maiores e não valida a plausibilidade do par.
- Erro de relógio (até 160 ppm) não altera o alinhamento; só faz `beta` derivar
  (0,63° ao longo da trama a 160 ppm) — é o que a Semana 5 corrige.

### 5.5 Semana 5 — correção de fase

![Fase comum e EVM por símbolo](../results/w5_phase.png)

| CFO residual | EVM com correção | EVM sem correção | `beta` no fim |
|---:|---:|---:|---:|
| 0 kHz | 0,099 | 0,099 | 0,0° |
| 3 kHz | 0,101 | 0,806 | 161,6° |
| 15 kHz | 0,145 | 0,745 | 807,5° |
| 30 kHz | 0,243 | 0,821 | 1 616,1° |

- `beta = arg(p·s₁₁ + p·s₂₅ + p·s₃₉ − p·s₅₃)` é a estimativa de máxima
  verosimilhança da fase comum **com pilotos de igual magnitude**; a "regressão
  linear" do guião seria a média pesada por `|H_k|`, que só importa com canal
  seletivo.
- `beta` cresce linearmente com o índice do símbolo, com a inclinação
  `2π·Δf·80/Fs` (161,6° aos 3 kHz, 1 616° aos 30 kHz) — confirma a origem no CFO
  residual e permite estimá-lo a partir dos pilotos.
- O SIGNAL descodifica mesmo sem correção (é o primeiro símbolo); são os 35
  símbolos de dados que acumulam a rotação.

### 5.6 Semana 6 — equalização e SIGNAL

![H[k] estimado num canal com multipath e constelação do SIGNAL](../results/w6_equalizer.png)

- As 8 taxas descodificam taxa, comprimento e paridade sem erros a 30 dB.
- **Detalhe que não está no paper:** o transmissor escreve o RATE com o MSB
  primeiro (`signal_field_impl.cc:58-61`) e `parse_signal()` reconstrói com o bit
  0 como LSB, portanto o valor que o recetor vê tem os 4 bits invertidos
  (13→11, 5→10, 7→14, 11→13, 1→8, 3→12). A tabela de `utils.cc` e o `switch` do
  `parse_signal` falam de lados diferentes do enlace; o par é coerente.
- `H[k] = (Y₁+Y₂)/(2·LONG[k])` corrige um canal seletivo subportadora a
  subportadora (demonstrado com 3 percursos), mas não há interpolação nem
  seguimento de canal: a estimativa é assumida constante durante a trama.
- SNR mínima: paridade do SIGNAL passa até ~8 dB (é 1 bit, 50 % por acaso); o
  LENGTH só é fiável a partir de ~15 dB. Sem SIGNAL, o payload é irrecuperável.

### 5.7 Semana 7 — payload completo, descrambling e CRC

A cadeia fecha-se: decisão dura → desentrelaçamento → Viterbi → descrambling →
SERVICE + PSDU → FCS. Numa trama de 100 bytes a 30 dB, o payload sai byte a
byte igual ao transmitido e o CRC aceita-a, nas três modulações de taxa 1/2:

| Codificação | Símbolos | Payload | FCS | Estado do LFSR | BER |
|---|---:|---:|:---:|---:|---:|
| BPSK 1/2 | 35 | igual | ok | 0x36 | 0,000 |
| QPSK 1/2 | 18 | igual | ok | 0x36 | 0,000 |
| 16-QAM 1/2 | 9 | igual | ok | 0x36 | 0,000 |

BER e taxa de tramas aceites pelo CRC (10 realizações por ponto):

| SNR | BPSK BER | BPSK FCS | QPSK BER | QPSK FCS | 16-QAM BER | 16-QAM FCS |
|---:|---:|---:|---:|---:|---:|---:|
| 12 dB | 0,069 | 0,2 | 0,230 | 0,0 | 0,458 | 0,0 |
| 15 dB | 0,003 | 0,8 | 0,058 | 0,1 | 0,398 | 0,0 |
| 18 dB | 0,000 | 1,0 | 0,021 | 0,4 | 0,298 | 0,0 |
| 24 dB | 0,000 | 1,0 | 0,000 | 1,0 | 0,080 | 0,5 |
| 30 dB | 0,000 | 1,0 | 0,000 | 1,0 | 0,000 | 0,9 |

![BER do payload e aceitação do CRC](../results/w7_snr.png)

Três resultados que valem por si:

- **Sem descrambling, metade dos bits saem invertidos** (BER 0,504) e o CRC falha
  sempre; com descrambling, 0,000. O estado do scrambler não é a semente do
  transmissor: os 7 primeiros bits transmitidos são o feedback do LFSR, e o que
  o recetor lê (0x36 para a semente 0x5D) já é o estado depois de 7 desvios.
- **O CRC nunca aceitou uma trama errada:** em 270 tramas medidas, `fcs_ok` e
  `payload_ok` coincidem sempre; nas 35 tramas com erros a SNR baixa, nenhuma
  passou (probabilidade de falso positivo 2⁻³²).
- **O comprimento manda na probabilidade de passar:** a 12 dB, tramas de 20
  bytes passam 60 % das vezes, de 100 bytes 20 %, de 500 ou 1500 nenhuma — com o
  mesmo BER, basta um bit errado em qualquer ponto.

Com o *puncturing* o modelo passou a descodificar as oito taxas: a mesma trama de
100 bytes ocupa 35 símbolos em BPSK 1/2 e apenas 4 em 64-QAM 3/4, com payload e
FCS corretos. O custo teórico de 3/4 face a 1/2 (~1,8 dB, `10·log₁₀(1,5)`) não é
resolvido pelas 20 realizações usadas — as duas curvas sobrepõem-se dentro da
incerteza — o que fica registado como limitação em
[Puncturing](wiki/Puncturing.md).

### 5.8 Semana 8 — do PSDU ao MAC e ao `.pcap`

O PSDU passa a ser lido como trama MAC: `Frame Control`, endereços,
sequência e os IEs de um *beacon*; e o resultado vai para um `.pcap` que o
Wireshark abre. A 30 dB, um *beacon* de 69 bytes e três tramas de dados de 89
bytes (LLC/SNAP + IPv4/UDP) chegam com o PSDU byte a byte igual ao transmitido:

| Trama | PSDU | FCS | PSDU igual | Campos do MAC |
|---|---:|---|---|---|
| Beacon (SSID `cdig-lab`, canal 36) | 69 B | ok | sim | sim |
| Data (seq 1–3, UDP 5000→5000) | 89 B | ok | sim | sim |

Em 24 pontos de SNR e 480 tramas, a fração com os campos do MAC iguais aos
transmitidos é sempre exatamente a fração com FCS ok: o CRC é a porta, e não há
tramas "meio certas". O `results/w8_frames.pcap` foi lido de volta pelo `scapy`,
que mostra o mesmo que o Wireshark — SSID, os quatro IEs, endereços, IP/UDP e o
canal 5180 MHz no radiotap —, o que prova que o ficheiro não se limita a abrir.

![Tramas aceites pelo FCS e tags por captura](../results/w8_snr.png)

Nesta semana há ainda o `--capture`, que faz o mesmo sobre uma captura real
(deteção SEARCH/COPY, `Sync Long`, SIGNAL, PSDU, FCS) e exporta o que passar o
CRC: numa captura sintética de 0,7 ms saíram 5 PSDU, 4 aceites e uma deteção
falsa — um `Block Ack Request` lido de ruído — rejeitada pelo CRC. É o FCS a
fazer o que a Semana 2 já anunciava. E o bloco de GRC `wifi_pcap_sink`
([Novo-bloco](wiki/Novo-bloco.md)), que fecha a lacuna do `.pcap` no flowgraph.

---

## 6. Problemas e soluções

Os cinco bugs que custaram mais tempo, todos do lado do modelo (o módulo está
certo; era o modelo que se afastava dele):

1. **Viterbi guardava o bit em vez do estado anterior.** A reconstrução do caminho
   dava bits trocados a partir do primeiro merge. Corrigido guardando o estado
   anterior (`history[t, nxt] = state`) e recuperando o bit como `state >> 5`.
2. **Segunda permutação do entrelaçador.** Para BPSK/16-QAM (`s = 1`) a segunda
   permutação tem de ser a identidade; a fórmula estava aplicada também ao caso
   `s = 1`, o que trocava posições.
3. **Convenção da FFT.** Faltava `ifftshift`/`fftshift`: o DC tem de cair no
   índice 32 e as subportadoras em `(k+32) % 64`, como no `fft_vcc(shift=True)`.
4. **Geração do LTS.** O transmissor envia `ifft(ifftshift(LONG_F))`; usar a
   tabela `LONG` do `sync_long.cc` como sinal transmitido parte a correlação.
   Verificou-se numericamente que `LONG = roll(8,875·ifft(ifftshift(LONG_F)), −1)`
   (erro relativo <10⁻⁴): a tabela é a referência do filtro emparelhado, desviada
   de uma amostra para compensar o atraso do FIR.
5. **`epsilon0` do equalizador.** O módulo passa `d_freq_offset_short −
   d_freq_offset`; como o `Sync Short` já corrigiu o fluxo, o que sobra para
   compensar é o resíduo medido pelo `Sync Long`. Sem isto, um CFO de 600 kHz dava
   36 % de bits errados apesar de o SIGNAL descodificar.

E um do lado do modelo da Semana 2: **`sync_short` só implementava o estado
`SEARCH`**, o que inflacionava o número de tags em ~40× (228 tags para 6 tramas).
A experiência passou a replicar também o `COPY` (`MIN_GAP = 480`,
`MAX_SAMPLES = 43 200`).

Na Semana 7 apareceram mais dois, ambos invisíveis até se olhar para os bytes:

6. **Os bits de cauda estavam no sítio errado.** O modelo punha a zero os últimos
   6 bits do bloco scramblerizado (que são padding); o módulo põe a zero a
   cauda, na posição `16 + 8·L`, e deixa o padding scramblerizado depois dela
   (`utils.cc:151`). Até à Semana 6 o erro era absorvido pela sorte; a comparação
   byte a byte denunciou-o.
7. **O Viterbi forçava o estado final 0.** Como há padding depois da cauda, o
   codificador não acaba no estado 0; o `viterbi_decoder` do módulo traça o
   caminho a partir do melhor dos 64 estados
   (`viterbi_decoder_generic.cc:303-310`). Com o estado forçado, a cauda saía
   sempre errada (BER 1/140 a 30 dB).

---

## 7. O que falta (e como fechar)

O GNU Radio descodificou a captura do Moodle e nove gravações do Pluto.
O [guião da demonstração](wiki/Demonstracao.md) regista os resultados, os
parâmetros, a exportação PCAP e a visualização no Wireshark durante a reprodução.
Continuam por fechar as comparações detalhadas por tag abaixo e os ensaios
de ganho e receção por rádio durante a demonstração.

| Verificação | Página | Como confirmar no GNU Radio |
|---|---|---|
| Viés de +2,72 kHz na estimativa do `Sync Long` | Semana 3 | `Tag Debug` na saída do `Sync Long`: ler `wifi_start` e converter |
| `frame_start` do modelo = do bloco | Semanas 3, 4 | `Tag Debug` após o `Sync Long`, comparar com `frame_start` do modelo para a mesma amostra |
| `beta` do modelo = do bloco | Semana 5 | `Tag Debug` no `frame_equalizer`: a tag `beta` aparece no símbolo do SIGNAL |
| `frame bytes` = LENGTH descodificado | Semana 6 | `Tag Debug` no `frame_equalizer`: `frame bytes` e `encoding` |
| Inversão dos bits do RATE | Semana 6 | Comparar `encoding` do bloco com a taxa real do pacote (Wireshark) |
| Número de tags do `Sync Short` | Semana 2 | `Tag Debug` à saída do `Sync Short` na captura |
| O `.pcap` abre bem no Wireshark | Semana 8 | confirmado com a captura do Moodle e com uma gravação do Pluto reproduzida por pipe |

O bloco `wifi_pcap_sink` foi instalado e executado no GNU Radio
([Novo-bloco](wiki/Novo-bloco.md)). O ensaio com receção simultânea à
apresentação exige ligar o Pluto a um AP de laboratório. A comparação de
ganho exige novas aquisições em condições comparáveis, porque as nove
gravações foram feitas a 40 dB. Os estados estão em [PLANO.md](PLANO.md).

---

## 8. Guia prático de GNU Radio

Esta secção é para quem vai pegar no GNU Radio e repetir/verificar o trabalho. A
ordem é a de utilização real: instalar, correr, espiar, capturar.

### 8.1 Instalação e primeiro teste

```bash
# 1. GNU Radio (Ubuntu/Debian)
sudo apt install gnuradio gnuradio-dev cmake build-essential libboost-all-dev \
                 liblog4cpp5-dev libuhd-dev uhd-host python3-numpy

# 2. gr-foo — dependência do módulo (Wireshark connector, packet_pad)
git clone https://github.com/bastibl/gr-foo && cd gr-foo
mkdir build && cd build && cmake .. && make -j"$(nproc)" && sudo make install && sudo ldconfig

# 3. gr-ieee802-11
git clone https://github.com/bastibl/gr-ieee802-11 && cd gr-ieee802-11
git checkout master        # maint-3.8/3.9/3.10 conforme a versão do GNU Radio
mkdir build && cd build && cmake .. && make -j"$(nproc)" && sudo make install && sudo ldconfig

# 4. Memória partilhada: o TX guarda a trama inteira em buffers
sudo sysctl -w kernel.shmmax=2147483648

# 5. volk_profile uma vez (faz diferença a 20 Msps)
volk_profile
```

Dois passos que se esquecem sempre:

- A **hierarquia `wifi_phy_hier`** não é instalada pelo `make install`. Abrir
  `examples/wifi_phy_hier.grc` no GNU Radio Companion e gerar; o bloco fica em
  `~/.grc_gnuradio/`.
- Se o GRC disser `Block key "ieee802_11_..." not found`, o prefixo do `cmake` é
  diferente do do GNU Radio — apontar o GRC para o sítio certo em
  `~/.gnuradio/config.conf`.

**Primeiro teste, sem hardware:** abrir `examples/wifi_loopback.grc` e correr. Se
aparecerem pacotes descodificados na consola, a instalação está boa. Só depois
vale a pena ligar o USRP.

### 8.2 O flowgraph do projeto

`flowgraphs/projeto.grc` já está montado para a captura de 20 MHz. Parâmetros
importantes:

| Bloco | Parâmetro | Valor | Porquê |
|---|---|---|---|
| `File Source` | tipo, ficheiro | `complex`, `captures/Sample1_20MHz_Channel36.bin` | caminho relativo à raiz do projeto; para outra captura muda aqui |
| `Throttle` | taxa | `20e6` | A captura é de 20 Msps; throttle baixo abafa a cadeia |
| `Delay` (×2) | atraso | `16` e `240` | 16 = período do STS; 240 = `sync_length` do `Sync Long` |
| `FIR Filter` (×2) | taps | `[1]*window_size` | Soma móvel de 48 amostras (eq. 1–3) |
| `WiFi Sync Short` | `threshold`, `min_plateau` | `0.8`, `2` | Valores do guião (o exemplo do módulo usa 0,56) |
| `WiFi Sync Long` | `sync_length` | `240` | Tem de ser igual ao `Delay` da segunda entrada |
| `Stream to Vector` → `FFT` | 64, `shift=True` | — | Domínio da frequência com DC no índice 32 |
| `WiFi Frame Equalizer` | `algo`, `freq`, `bw` | `LS`, `5.18e9`, `20e6` | `freq` e `bw` só servem para converter fase em erro de amostragem |
| `Socket PDU` | TCP server, porta | `12345` | Saída dos pacotes para o Wireshark |

Cuidado com um detalhe do exemplo do módulo: no `wifi_rx.grc` a soma móvel do
ramo da potência tem `window_size + 16` taps, para que `p[n]` cubra as mesmas
amostras que `|a[n]|` (que é construído a partir da cópia atrasada 16). O
`projeto.grc` usa `[1]*window_size` nos dois ramos e foi assim que o modelo da
Semana 1 foi validado (erro 2,9×10⁻⁸). Se os resultados divergirem, é o primeiro
sítio a olhar.

Correr sem interface gráfica (útil por SSH):

```bash
python3 flowgraphs/projeto.py          # gerado pelo GRC; precisa de DISPLAY só para os QT sinks
```

### 8.3 Ver o que acontece: as três ferramentas

**a) Sinks de tempo e constelação.** `QT GUI Time Sink` (complexo) à saída do
`Sync Short` mostra o STF a entrar; `QT GUI Constellation Sink` à saída do
`frame_equalizer` (48 símbolos por vector) mostra BPSK/QPSK/16-QAM conforme a
taxa. Sem `DISPLAY`, substituir por `File Sink`.

**b) `Tag Debug`.** É a ferramenta mais útil e a menos usada. Liga-se a uma stream
e imprime cada tag com o índice da amostra:

| Onde ligar | O que se vê | Para que serve |
|---|---|---|
| saída do `Sync Short` | `wifi_start` = CFO grosseiro (rad/amostra) | Semana 2/3: quantas deteções, com que valor |
| saída do `Sync Long` | `wifi_start` = resíduo `short − long` | Semana 3: o viés de 2,7 kHz |
| saída do `frame_equalizer` | `frame bytes`, `encoding`, `snr`, `beta`, `frequency offset`, `csi` | Semanas 5 e 6: comparar com o modelo |

Converter para unidades: CFO em Hz = valor × `Fs/(2π)` = valor × 3,183×10⁶.

**c) `Message Debug` + `Socket PDU`.** À saída `out` do `WiFi Decode MAC` (ou na
`Socket PDU`), o `Message Debug` imprime o PDU em hexadecimal. É a forma de ver se
o pacote saiu e de o comparar com o que o Wireshark mostra.

### 8.4 Capturar IQ para o modelo

O modelo aceita qualquer ficheiro `complex64` (intercalado I/Q, 8 bytes por
amostra):

```python
import numpy as np
s = np.fromfile("captures/Sample1_20MHz_Channel36.bin", dtype=np.complex64)
```

Para gravar do USRP, no flowgraph: `UHD: USRP Source` (20 Msps, ganho 30–40 dB,
antena TX/RX, `Center freq` = canal, p.ex. 5,18 GHz para o canal 36) → `File Sink`
(complexo, `unbuffered=True`, sem throttle). Gravar 1–2 s chega (160–320 MB).

Três cuidados que estragam a captura sem dar erro:

- **`samp_rate` tem de ser 20e6.** O módulo assume 20 MHz no `Sync Short`/`Sync
  Long` (o exemplo dele usa 10 MHz para 802.11p); a 10 Msps a trama não alinha.
- **Overflows.** O console imprime `O` quando o computador não acompanha; com
  overflows a captura tem buracos. Fechar os QT sinks durante a gravação.
- **Offset de DC e ruído de fase.** São o que o `Sync Short` vê antes da trama;
  não impedem a descodificação, mas explicam `c[n]` acima do esperado.

### 8.5 Over the air até ao Wireshark

1. `WiFi Decode MAC` → `Wireshark Connector` (gr-foo) → `Socket PDU` (TCP client,
   `127.0.0.1:12345`). O `WiFi Parse MAC` é opcional (imprime endereços).
2. No PC: `nc -l 12345 > captura.pcap` e abrir o ficheiro no Wireshark (ou,
   para ver em direto, ligar o stdin do Wireshark ao socket: `wireshark -k -i -`
   com o `nc` a alimentar a entrada). O conector emite um PDU por pacote, com o
   cabeçalho 802.11 — o Wireshark disseciona-o.
3. Ficar à escuta de um AP próximo, no canal certo (`Center freq` = 5,18 GHz para
   o 36; 2,412 GHz para o 1 em 802.11g).

Se aparecerem pacotes na consola mas nada no Wireshark, o problema é quase sempre
a porta do `Socket PDU` ou o sentido dos conectores.

### 8.6 Como comparar o modelo com o módulo

O procedimento que fecha as verificações da secção 7, para cada figura:

1. No flowgraph, ligar `File Sink` (complexo) à saída do bloco em estudo e
   gravar 2 s de captura processada; ligar `File Sink` (float) ao `Divide` para
   guardar `c[n]`.
2. No Python: `np.fromfile(..., dtype=np.complex64)` e correr a função
   correspondente de `wifi_sim.py` sobre a entrada **do mesmo bloco**.
3. Comparar três números, não as figuras: o índice da primeira deteção, o valor
   da tag (CFO, `beta`, `frame bytes`) e a taxa de tramas descodificadas.

Validação já feita desta forma na Semana 1: `c[n]` do modelo vs do GNU Radio,
erro médio absoluto 2,9×10⁻⁸ e 0 amostras de desfasamento — é o que dá confiança
ao resto.

### 8.7 Problemas frequentes

| Sintoma | Causa provável | Solução |
|---|---|---|
| Nenhuma tag `wifi_start` | captura a 10 MHz, ganho baixo, ficheiro errado | confirmar `samp_rate`, ganho e o caminho do `File Source` |
| Tags mas nenhuma trama | `Delay` ≠ `sync_length`, ou `threshold` alto | pôr `Delay = 240` e `sync_length = 240`; baixar `threshold` para 0,6 |
| `frame bytes` absurdo | SIGNAL mal descodificado (SNR baixa) | ver `snr` na tag; a paridade pode passar por acaso |
| `O` no console | CPU não acompanha 20 Msps | fechar sinks, `volk_profile`, menos blocos de debug |
| `Block key ... not found` | prefixo do `cmake` ≠ do GNU Radio | corrigir `~/.gnuradio/config.conf` |
| `wifi_phy_hier` em falta | hierarquia não gerada | abrir `examples/wifi_phy_hier.grc` no GRC e gerar |
| PDU não chega ao Wireshark | porta/sentido do `Socket PDU` | servidor 12345 no flowgraph, `nc` à escuta no PC |

---

## 9. Ficheiros e comandos

```bash
# ambiente
python3 -m venv .venv && . .venv/bin/activate
pip install numpy matplotlib

# reproduzir todas as experiências (≈2 min; o w07 é o mais lento)
python3 scripts/wifi_sim.py
python3 scripts/w02_sync_short.py
python3 scripts/w03_long_sync.py
python3 scripts/w04_symbol_alignment.py
python3 scripts/w05_phase_correction.py
python3 scripts/w06_equalization.py
python3 scripts/w07_payload.py

# Semana 1 precisa da captura
python3 scripts/plot_autocorr.py --samples captures/Sample1_20MHz_Channel36.bin

# verificar os flowgraphs sem GNU Radio (só precisa de pyyaml)
python3 scripts/check_grc.py -v

# capturas próprias com o ADALM-PLUTO (precisa de pyadi-iio e do rádio ligado)
python3 scripts/pluto_capture.py --repeat 10 --samples 2400000 --gain 40 --uri usb:1.6.5
python3 scripts/plot_autocorr.py --samples 'captures/pluto_2437MHz_20msps_b*.bin' --out results/pluto
python3 scripts/pluto_capture.py --tx-loopback --repeat 5
```

```
docs/RELATORIO.md          este documento
docs/PLANO.md              calendário e estado
docs/wiki/Week-0N.md       páginas por semana
scripts/wifi_sim.py        modelo TX+RX
scripts/w0N_*.py           experiências das semanas 2 a 7
scripts/check_grc.py       validador dos .grc (sem GNU Radio)
scripts/pluto_capture.py   capturas do ADALM-PLUTO em complex64 @ 20 MSPS
results/                   figuras e CSVs citados na wiki
results/pluto/             figuras e CSV da captura do ADALM-PLUTO (2,437 GHz)
flowgraphs/projeto.grc     flowgraph de receção de uma captura
flowgraphs/pluto_rx.grc    captura com o ADALM-PLUTO (20 MHz, 2,4/5,18 GHz)
captures/                  capturas IQ (fora do git)
```

---

## 10. Conclusão

Até à Semana 7 está estudada e medida a cadeia completa de PHY do recetor:
deteção por autocorrelação, confirmação e CFO pelo `Sync Long`, alinhamento de
símbolos, correção de fase pelos pilotos, equalização LS, descodificação do
SIGNAL, e o payload até ao FCS. O que se aprendeu que não está no paper está nas
secções 5.2 (o limiar é um compromisso e o `c[n]` não é limitado a 1), 5.3 (o
viés de 2,7 kHz e a obrigatoriedade de `Delay = sync_length`), 5.6 (a inversão
dos bits do RATE) e 5.7 (a cauda antes do padding, o estado implícito do
scrambler e o CRC por resíduo).

A captura própria já mostrou que a deteção por autocorrelação funciona fora do
modelo: num ~1 s de amostras do Pluto em 2,437 GHz o `c[n]` tem a mesma forma do
Moodle, com um piso mais alto porque o ganho de 40 dB satura o ADC e o canal 2,4
GHz é mais ruidoso (secção 5.1). O que falta é confirmar o resto da cadeia com o
módulo a correr sobre essas amostras — não mais teoria. O guia da secção 8 existe
precisamente para isso: cada verificação da secção 7 tem ali o bloco, o parâmetro
e a tag que a fecham.

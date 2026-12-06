# Guia de iteração — o que é preciso saber

Este documento responde, por semana, a **todas** as perguntas do guia de
iteração (`80211aRxGuide.pdf`). Não substitui a wiki: é o resumo do que é
preciso saber de cor, com a indicação de onde está a prova de cada afirmação.
As páginas [Semana 1](wiki/Week-01.md) a [Semana 8](wiki/Week-08.md) têm a
derivação completa; o [relatório](RELATORIO.md) tem a visão consolidada.

Legenda das fontes:

- **[CSV]** — tabela em `results/`, verificável no repositório.
- **[código]** — ficheiro e linha do módulo `gr-ieee802-11`.
- **[wiki]** — página com a figura e a discussão.
- **[GR]** — validado no GNU Radio 3.10.12 pelo colega em dezembro de 2026;
  os artefactos (PCAPs, CSV) estão numa pasta local fora do Git.
- **[gráfico]** — leitura de figura, sem tabela por trás.

> **Estado dos números (ler antes de apresentar).** Os CSV de `results/` foram
> gerados com o modelo até ao commit `797da84`. O commit seguinte (`df764dc`,
> integração do Wireshark) refez o `wifi_sim.py` e, com ele, **13 de 15 tabelas
> deixam de bater byte a byte** (por exemplo, o `w8_snr.csv` a 12 dB passa de
> 0,95 para 0,70). Os números citados abaixo são os **publicados** nos CSV e na
> wiki. Se perguntarem se se reproduzem hoje, a resposta honesta é: *"o modelo
> foi revisto depois de as tabelas serem geradas; a regeneração está pendente"*
> — e não inventar que bate certo.

---

## 0. O projeto em duas páginas

O trabalho é a **cadeia de receção OFDM do 802.11a** do módulo
`gr-ieee802-11` (Bloessl et al., SRIF'13), estudada bloco a bloco, semana a
semana, com um modelo NumPy próprio (`scripts/wifi_sim.py`) que replica cada
etapa e permite varrer parâmetros que no rádio não se controlam.

### 0.1 Parâmetros do sistema

| Parâmetro | Valor |
|---|---|
| Largura de banda / taxa de amostragem | 20 MHz / 20 Msps |
| FFT / IFFT | 64 pontos |
| Espaçamento entre subportadoras | 312,5 kHz (20 MHz / 64) |
| Subportadoras de dados | 48 |
| Subportadoras piloto | 4 (−21, −7, +7, +21) |
| Símbolo OFDM | 4 µs = 3,2 µs úteis (64) + 0,8 µs de CP (16) = **80 amostras** |
| Preâmbulo curto (STS) | 16 amostras repetidas 10× = 160 = 8 µs |
| Preâmbulo longo (LTS) | 32 de guarda + 2×64 = 160 = 8 µs |
| Preâmbulo total | 320 amostras = 16 µs |
| Modulações | BPSK, QPSK, 16-QAM, 64-QAM, 8 taxas 6–54 Mbit/s |

### 0.2 A cadeia, bloco a bloco

| Etapa | Bloco | O que faz | Semana |
|---|---|---|---|
| 1 | `Sync Short` | deteta a trama pela repetição de 16 amostras do STS e corrige o CFO grosseiro | 1–2 |
| 2 | `Sync Long` | filtra com o LTS, alinha ao símbolo e mede o CFO fino | 3–4 |
| 3 | `Stream to Vector` + `FFT` | um símbolo OFDM por item, para o domínio da frequência | 4 |
| 4 | `Frame Equalizer` | corrige fase/amostragem, estima o canal com os LTS, decide e lê o SIGNAL | 5–6 |
| 5 | `Decode MAC` | desentrelaça, Viterbi, descrambler, CRC-32 — e publica o PSDU como PDU | 7–8 |
| 6 | `Parse MAC` / `wifi_pcap_sink` | interpreta os endereços ou escreve `.pcap` para o Wireshark | 8 |

As tags são o que costura a cadeia: `wifi_start` (CFO), `frame bytes` e
`encoding` (quantos símbolos ler e com que constelação), `snr`, `beta`, `csi`.

### 0.3 Cinco números que resumem o trabalho

| O quê | Valor | Onde |
|---|---|---|
| Modelo NumPy vs GNU Radio para `c[n]` | erro 2,9×10⁻⁸, 0 amostras de desfasamento | [CSV/figura] `w1_validation.png` |
| Patamares na captura do Pluto (`N_win` 48) | 29 563 / s, piso 0,27 | [CSV] `results/pluto/w1_window_stats.csv` |
| Patamares na captura do Moodle (`N_win` 48) | 12 531 / s, piso 0,16, máx 2,17 | [CSV] `results/w1_window_stats.csv` |
| EVM sem / com correção de fase (CFO 3 kHz) | 0,806 / 0,099 | [CSV] `w5_phase.csv` |
| PSDU com FCS correto em 8 taxas × 3 SNR | 480/480, `mac_ok == fcs_ok` | [CSV] `w8_snr.csv` |

---

## 1. Semana 1 — parâmetros e `c[n]`

**1.1 "Procura os parâmetros do sistema OFDM 802.11a."**
A tabela está em §0.1. O que interessa reter: 64 subportadoras, **48 de dados**,
4 piloto, 11 de guarda, 1 DC; símbolo de 80 amostras a 20 Msps; preâmbulo de
320 amostras.

**1.2 "Porque há subportadoras não usadas e onde estão?"**
São 12: a **DC** (índice 0) e **11 de guarda** (−32…−27 e +27…+31). As de guarda
dão margem à transição dos filtros e reduzem a emissão no canal adjacente; a DC
não se usa porque num recetor de conversão direta há *offset* de DC e fuga do
oscilador local exatamente aí — usá-la contaminaria a decisão.

**1.3 "Lê a secção 2.1 — onde estão as tags mencionadas?"**
Uma tag é um `pmt` (chave, valor) preso a um índice de amostra; é assim que o
GNU Radio passa metadados entre blocos. No módulo:

| Tag | Criada por | Valor | Quando |
|---|---|---|---|
| `wifi_start` | `sync_short.cc:143-146` | `arg(a[n])/16` rad/amostra — CFO **grosseiro** | na deteção do patamar |
| `wifi_start` | `sync_long.cc:131-136` | `d_freq_offset_short − d_freq_offset` — o que **falta** corrigir | no `frame_start` |
| `frame bytes`, `encoding`, `snr`, `beta`, `frequency offset`, `csi` | `frame_equalizer_impl.cc:220-244` | — | só se o SIGNAL descodificar |
| `packet_len`, `psdu_len`, `encoding` | `mapper` (lado TX) | — | no início da trama |

Dois detalhes que valem pontos: a tag `wifi_start` aparece **duas vezes com
significados diferentes** (estimativa absoluta e resíduo) e é a segunda que o
equalizador usa como `epsilon0`; e o `decode_mac` **lê** `frame bytes` e
`encoding` em vez de os criar (`decode_mac.cc:78-84`) — é assim que sabe quantos
símbolos consumir.

**1.4 "Identifica os blocos da autocorrelação e da potência. Obtém um gráfico
como a Fig. 2."**

| Equação | Blocos do `projeto.grc` |
|---|---|
| `a[n]` | `Delay 16` → `Complex Conjugate` → `Multiply` → `Decimating FIR` (taps `[1]*48`) |
| `\|a[n]\|` | `Complex to Mag` |
| `p[n]` | `Complex to Mag²` → `Decimating FIR` (taps `[1]*48`) |
| `c[n] = \|a\|/p` | `Divide`, cuja saída entra no porto `cor` do `Sync Short` |

Resultado: `c[n]` sai de ≈0,05 e chega a ≈0,98 em ≈60 amostras (16 do atraso +
48 da janela) e mantém-se no patamar durante o preâmbulo — a Fig. 2 reproduzida
[gráfico; wiki §5.2]. O modelo NumPy dá a mesma curva que o GNU Radio com erro
2,9×10⁻⁸ e desfasamento 0 (`results/w1_validation.png`).

**1.5 "Explora o efeito de variar `N_win`."**
Captura do Pluto, 1 s, limiar 0,8 [CSV `results/pluto/w1_window_stats.csv`]:

| `N_win` | 8 | 16 | 32 | 48 | 96 | 192 |
|---|---:|---:|---:|---:|---:|---:|
| patamares | 278 151 | 149 112 | 56 018 | 29 563 | 8 217 | 3 008 |
| largura média (amostras) | 12,9 | 17,2 | 25,5 | 33,1 | 64,0 | 107,3 |
| `c` fora dos patamares | 0,42 | 0,35 | 0,30 | 0,27 | 0,24 | 0,21 |

Na captura do Moodle (5,18 GHz, 1 s) com `N_win` 48: 12 531 patamares, largura
28,7, `c` fora 0,16, máximo 2,17; com `N_win` 8: 266 900 [CSV
`results/w1_window_stats.csv`].

Frase: *"janela pequena responde mais cedo mas fragmenta e é ruidosa; janela
grande suaviza e atrasa — acima de 160 amostras (o STS) deixa de haver
patamar. 48 é o compromisso."*

---

## 2. Semana 2 — `OFDM Sync Short`

**2.1 "O que faz o bloco?"**
Explora a repetição de 16 amostras do STS. Em `SEARCH` descarta amostras até
`c[n]` passar o limiar durante `min_plateau` amostras; nesse instante publica a
tag `wifi_start` com a estimativa de CFO `arg(a)/16`, corrige as amostras que
encaminha e passa a `COPY`. Em `COPY` continua a reemitir e só aceita nova
deteção depois de `MIN_GAP = 480` amostras; ao fim de
`MAX_SAMPLES = 540·80 = 43 200` volta a `SEARCH`.

**2.2 "Qual é o significado dos limiares?"**
`threshold` = altura mínima do patamar (0,8 no flowgraph, comparação estrita
`>`); `min_plateau` = persistência (2 no flowgraph, logo a deteção ocorre à
**3.ª** amostra consecutiva acima do limiar; uma amostra abaixo reinicia a
contagem). `MIN_GAP` e `MAX_SAMPLES` não são parâmetros do GRC mas governam o
comportamento.

**2.3 "Explora o efeito de mudar os limiares."**
6 tramas de 100 bytes, modelo [CSV `w2_thresholds.csv`]:

| threshold | 0,3 | 0,4 | 0,5 | 0,6 | 0,7 | 0,8 | 0,9 | 0,95 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| deteções (6 dB) | 5,25 | 6 | 6 | 6 | 6 | 6 | 0,5 | 0,25 |
| espúrias (20 dB) | 29,25 | 7,75 | 6 | 5,25 | 2,5 | 2,5 | 1 | 0,75 |

Leitura: 0,8 deteta 6/6 até 6 dB com 0 espúrias até 12 dB; 0,3 dá ~30 tags
espúrias (fragmentação); 0,95 a 8 dB deteta 0,5 de 6 tramas. O **índice da tag**
também desliza com o limiar (+25 amostras a 0,3, +57 a 0,8, +61 a 0,95): por isso
o Sync Short só pode dar um **candidato**, nunca o alinhamento.

**2.4 "Percebe as limitações e demonstra um caso em que falha."**
Duas falhas medidas [CSV `w2_false_alarm.csv`]: (1) um interferente
**periódico de 16 amostras**, sem preâmbulo nenhum, dá `c[n] ≈ 1,000` e **13
tags** a partir da amostra 55 — indistinguível de tramas; (2) o **fim abrupto**
de um burst não periódico faz `c[n]` chegar a **9,36×10⁴**, porque `p[n]` cai
antes de `|a[n]|`. Conclusão: `c[n]` é relativo (não olha à potência absoluta,
apesar da entrada `abs`) e **não está limitado a 1**.

---

## 3. Semana 3 — `OFDM Sync Long` e CFO

**3.1 "Percebe o algoritmo de correção de offset de frequência. Onde está
implementado?"**
Em dois sítios, em série:

1. `sync_short`: estima a rotação por amostra pela fase da autocorrelação,
   `df = arg(a[n])/16` (atraso 16) e corrige o fluxo. É **unívoco só para
   |Δf| < π/16 rad/amostra = ±625 kHz** a 20 Msps.
2. `sync_long`: repete a medição com atraso **64** (o período do LTS),
   `df = arg(c[pico1]·conj(c[pico2]))/64` (`sync_long.cc:217`), e aplica no
   estado `COPY`: `out = in_delayed·exp(j·d_offset·df)` (`sync_long.cc:140`).
   Ambíguo só para ±156,25 kHz, mas muito mais preciso.

O resíduo (`d_freq_offset_short − d_freq_offset`) segue na tag `wifi_start` e é o
`epsilon0` do equalizador; a fase que sobra por símbolo é a Semana 5.
Prova do limite: a −1200 e −800 kHz a cadeia colapsa (LENGTH e BER sem sentido);
até ±600 kHz o `df_long` corrige **+2 720,5 Hz** (o viés constante da estimativa
de 64) e o BER volta a 0 [CSV `w3_freq_offset.csv`].

**3.2 "Que parâmetros podias variar?"**
`sync_length` (240 no flowgraph), o **atraso da segunda entrada** (tem de ser
igual a `sync_length`), `threshold`/`min_plateau` do Sync Short (decidem *quando*
a janela abre, logo onde cai `frame_start`), e `log`/`debug`. A tabela `LONG` de
64 coeficientes não se mexe — é a forma de onda de referência.

**3.3 "Porque há uma entrada atrasada? Podias mudar esse valor e qual seria o
impacto?"**
Porque a decisão precisa de consumir 240 amostras; quando decide, essas amostras
já passaram. O ramo atrasado é a **memória** de onde o `COPY` as relê. Varreu-se
o atraso `D` no modelo, medindo o EVM do SIGNAL [CSV `w3_delay.csv`]:

| `D` | 0 | 80 | 160 | 224 | **240** | 256 | 320 |
|---|---:|---:|---:|---:|---:|---:|---:|
| EVM | 3,05 | 2,40 | 4,55 | 0,81 | **0,10** | 0,68 | 4,77 |

Só `D = 240 = sync_length` alinha. Desvios múltiplos de 80 "descodificam" (o
corte do CP é periódico de 80) mas ficam deslocados e o EVM denuncia-o; desvios
pequenos são absorvidos pelo CP.

---

## 4. Semana 4 — alinhamento de símbolos

**4.1 "Como é feito o alinhamento (lógica)?"**
O Sync Long filtra a entrada com o filtro emparelhado de 64 coeficientes
(`LONG`), guarda 240 correlações e escolhe um **par de picos separados de 63, 64
ou 65** amostras; `frame_start` é o menor dos dois índices. O `COPY` reemite a
partir daí e remove o CP com `rel < 128 || ((rel−128) % 80) > 15`, deixando
passar os **dois** LTS inteiros, que são a base da estimativa de canal. A busca
só olha para as **4 maiores** correlações — é esse o compromisso que falha a
6 dB.

**4.2 "Porque se usa filtro emparelhado no alinhamento e não na deteção?"**
Porque na deteção não se sabe *onde* está a trama nem qual é o CFO. O filtro
emparelhado soma coerentemente 64 amostras: com 625 kHz a fase roda **4π** ao
longo dos 64 taps e a soma **cancela-se**. A autocorrelação com atraso 16 é
imune (as duas cópias rodam igual e a fase comum desaparece) e não precisa de
conhecer a forma de onda transmitida — que na captura real vem filtrada pelo
transmissor. A deteção tem de ser **cega**; o filtro emparelhado entra depois,
numa janela de 240 amostras, já com o CFO grosseiro corrigido, para dar a
resolução de **uma amostra**. Também é mais caro: duas somas móveis de 48 taps
contra ordenar 240 correlações.

**4.3 "Vê o código que implementa a equação 6."**
`sync_long.cc:107`, `d_fir.filterN(...)` com os 64 taps `LONG`, isto é
`c[n] = Σ_{k=0}^{63} s[n+k]·conj(L[k])`.

**4.4 "Porque se soma 64 na expressão 7?"**
Porque os dois LTS são **iguais e distantes de 64 amostras**: há um pico em cada
um (na medição, 191 e 255) e entre eles o sinal rodou `64·df`. Logo
`arg(c₁·conj(c₂))` mede essa rotação e **dividir por 64** devolve `df` em
rad/amostra. O bloco aceita 63 e 65 (divide pelo espaçamento medido) porque com
ruído o máximo pode cair uma amostra ao lado.

**4.5 "O que faz o `Stream to Vector`?"**
Agrupa 64 amostras num item (vetor de 64) para a FFT trabalhar **um símbolo OFDM
por item** — a FFT do GNU Radio consome vetores. Não alinha nada: o Sync Long já
entrega símbolos inteiros desde `frame_start`, e é por isso que a tag
`wifi_start` cai no início de um item.

Precisão do alinhamento [CSV `w4_snr.csv`]: deteção a 100 % e erro de 0 amostras
até 14 dB (o SIGNAL já falha 1 em 8); a 6 dB o alinhamento erra 24 amostras e o
SIGNAL acerta metade; a 4 dB a deteção cai para 1/8.

---

## 5. Semana 5 — correção de fase

**5.1 "Porque é preciso corrigir a fase?"**
Depois do CFO grosseiro sobra uma fase comum que muda **de símbolo para
símbolo** (CFO residual de kHz, erro de relógio, ruído de fase). O SIGNAL é o
primeiro símbolo e ainda passa — a 3 kHz a rotação é ≈4,3° por símbolo
(`2π·Δf·80/Fs`), acumulando 161,6° ao fim dos ~37 símbolos — mas sem correção o
EVM sobe de **0,099 para 0,806** e a constelação roda até perder a decisão [CSV
`w5_phase.csv`].

**5.2 "Encontra o código que estima a fase."**
`frame_equalizer_impl.cc:170-179`:

```
beta = arg( p·s₁₁ + p·s₂₅ + p·s₃₉ − p·s₅₃ )
```

o argumento da soma dos **quatro pilotos** (±7, ±21 → índices 11, 25, 39, 53 com
a DC em 32), já corrigidos da sequência de polaridade `p` (o piloto de +21 entra
com sinal trocado). Como os quatro valem `p`, a soma tem a fase comum: é o
estimador de máxima verossimilhança quando as magnitudes são iguais — a
"regressão linear" do guião com pesos iguais. Logo abaixo (`181-185`) o erro
residual `er` compara os pilotos com os do símbolo anterior.

**5.3 "Como se corrige — que valores são alterados?"**
Três coisas, por símbolo: (1) a fase das 64 amostras,
`current_symbol[i] *= exp(−j·beta)` (`199-203`); (2) a **compensação de
amostragem**, `exp(j·2π·n·80·(ε₀+ε_r)·(i−32)/64)` (`153-158`), que endireita a
rampa de fase dentro do símbolo; (3) o estado `ε_r ← 0,9·ε_r + 0,1·er`
(`205-210`). Só depois se divide por `H[k]` (`213-214`).

---

## 6. Semana 6 — equalizador e SIGNAL

**6.1 "O que faz o `OFDM Equalize Symbols`?"**
Estima o canal com os **dois LTS**, `H[k] = (Y₁[k]+Y₂[k])/(2·L[k])`
(`equalizer/ls.cc:32-47`, `L[k]=±1`), e divide cada subportadora de dados por
`H[k]` (`52-66`), corrigindo um canal seletivo em frequência. Aproveita para
estimar a SNR, `10·log₁₀((Σ|Y₁+Y₂|²/Σ|Y₁−Y₂|²)/2)` — válida só se a diferença
entre os dois LTS for **só** ruído.

**6.2 "Porque é que a implementação está limitada a BPSK e QPSK?"**
O paper di-lo (secção 2.6): a implementação *assume a magnitude das portadoras
com forma de sinc*, o que a restringe a BPSK e QPSK. Nessas, todos os pontos têm
a mesma amplitude e basta acertar na **fase**; em 16-/64-QAM a decisão depende da
**amplitude**, e um `H[k]` estimado em 52 subportadoras, sem interpolação e com
a resposta dos filtros do transmissor por modelar, erra a escala. Acresce que a
decisão é **dura** (sem LLR), o que penaliza muito as constelações densas.

**6.3 "Que outras funções faz o bloco?"**
(1) cancela o CFO residual (`beta`); (2) segue o erro de amostragem (`er`,
`ε_r`); (3) estima a SNR; (4) faz a decisão dura e empacota os bits em bytes
(um byte por subportadora); (5) descodifica o **SIGNAL**, calcula o número de
símbolos de dados a partir do LENGTH e escolhe a constelação; (6) anexa as tags
`frame bytes`, `encoding`, `snr`, `beta`, `frequency offset`, `csi`; (7) não
deixa passar o símbolo do SIGNAL para os dados.

**6.4 "Formato das tramas 802.x e como são transmitidos os primeiros campos."**
A trama MAC (sem QoS, sem addr4) tem 24 bytes de cabeçalho: `Frame Control`
(2 B, LE: protocolo, tipo, subtipo, 8 flags), `Duration`, `addr1` (destino),
`addr2` (transmissor), `addr3` (BSSID/origem), `Sequence Control` (fragmento +
sequência); depois o corpo e o FCS. Numa trama ToDS, `addr1` = BSSID, `addr2` =
estação, `addr3` = destino; num beacon, `addr1` = broadcast e `addr2` = `addr3` =
BSSID. Tudo isto vai no **PSDU** — o PHY não sabe o que é um endereço, entrega
bytes.

**6.5 "Como se delimita uma trama? (Redes de Computadores)"**
As três técnicas clássicas são **contagem de caracteres** (campo de
comprimento), **delimitadores com stuffing** de bytes e **bit stuffing**. O
802.11a usa a primeira, mas no PHY: o campo **LENGTH do SIGNAL** diz quantos
bytes tem o PSDU e o recetor lê exatamente `ceil((16 + 8·L + 6)/n_dbps)`
símbolos. Não há flags de início/fim; o "delimitador" é o preâmbulo (STF+LTS) e
a integridade é o **FCS (CRC-32)** — um LENGTH errado produz um PSDU que falha o
CRC, que é o que se vê a 4–12 dB.

**6.6 "O que é o SIGNAL, que informação leva, porque é necessário e como é
codificado?"**
24 bits, sempre a **BPSK 1/2** (6 Mbit/s), para qualquer recetor o ler antes de
saber a taxa:

| Bits | Conteúdo |
|---|---|
| 0–3 | RATE |
| 4 | reservado (0) |
| 5–16 | LENGTH (12 bits, PSDU em bytes) |
| 17 | paridade (XOR dos 17 primeiros) |
| 18–23 | 6 bits de cauda a zero |

É necessário porque o PHY é **auto-descritivo**: sem taxa e comprimento o recetor
não sabe quantos símbolos ler nem com que constelação. A codificação é a mais
robusta possível (BPSK 1/2, convolucional K=7 com g₀=133₈ e g₁=171₈,
entrelaçamento) e a paridade apanha a maioria dos erros.

Medições [CSV `w6_rates.csv`, `w6_snr.csv`]: as 8 taxas descodificam 8/8 com o
LENGTH certo a 100 B; o **RATE sai invertido bit a bit** entre TX e RX
(13=1101→1011=11; 5=0101→1010=10; 7=0111→1110=14) porque o transmissor escreve
o MSB primeiro e o `parse_signal` reconstrói com o bit 0 como LSB — os
palíndromos (9=1001, 15=1111) não mudam, o que confirma a explicação. O LENGTH
**não** tem inversão. Sensibilidade: paridade correta a 100 % até 15 dB (0,6 a
6 dB e 0,1 a 4 dB); LENGTH certo em 90 % a 15 dB e 100 % a 20 dB [CSV
`w6_snr.csv`].

---

## 7. Semana 7 — descodificar o payload

**7.1 "Que blocos abstratos estão dentro do `OFDM Decode Mac`?"**
Decisão dura (feita no `frame_equalizer`, 48 valores por símbolo),
**desentrelaçador**, **Viterbi K=7**, **descrambler**, corte dos 16 bits de
SERVICE e **verificação do FCS**. No GRC é o bloco hierárquico
`ieee802_11_decode_mac`; dentro dele, `deinterleave`, o descrambling
(`decode_mac.cc:189-206`) e o CRC (`142-145`).

**7.2 "Quantos símbolos de constelação são demodulados de uma vez? Porquê?
Podes mudar? Com que impacto?"**
**Um símbolo OFDM** — 48 subportadoras, `N_CBPS = 48·n_bpsc` bits por chamada (48
em BPSK 1/2, 192 em 16-QAM 1/2). É obrigatório processar por símbolo porque o
**entrelaçador do 802.11a é definido por símbolo OFDM** (as permutações atuam
sobre `N_CBPS` bits). Pode juntar-se vários símbolos no buffer, mas o
desentrelaçamento continua a ser por símbolo e o Viterbi já é contínuo com
*traceback* deslizante: o único efeito é **latência**, não correção. A trama
inteira só fecha no fim porque o CRC é calculado sobre o PSDU todo.

**7.3 "Qual é o processo de demodulação digital? Entrada, saída e conversão."**
Entrada: 48 valores **complexos equalizados** por símbolo (saída `byte` com
`vlen=48`). Conversão: decisão **dura** por subportadora — BPSK olha ao sinal da
parte real, QPSK aos sinais de I e Q, 16-/64-QAM corta I e Q nos limiares das
constelações Gray — e os `n_bpsc` bits são empacotados num byte por subportadora
(`decode_mac.cc:130-135`). Saída: vetor de 48 bytes por símbolo, que se
desempacota em bits para desentrelaçar e entrar no Viterbi. Não há LLR: é a
limitação que explica a diferença face a um recetor ótimo.

**7.4 "Percebe o desentrelaçamento. Vê o vídeo e o código."**
Duas permutações sobre os `N_CBPS` bits de **um** símbolo: a primeira espalha
bits adjacentes por subportadoras (`i = (N_CBPS/16)(k mod 16) + ⌊k/16⌋`), a
segunda espalha-os por posições diferentes na constelação
(`j = s⌊i/s⌋ + (i + N_CBPS − ⌊16i/N_CBPS⌋) mod s`, `s = max(n_bpsc/2,1)`). O
objetivo é transformar um *burst* de erros do canal em erros isolados à entrada
do Viterbi. O desentrelaçador aplica as **permutações inversas**
(`decode_mac.cc::deinterleave`). Sem desentrelaçar, o Viterbi recebe os bits
trocados e o payload sai errado mesmo com SNR alta.

**7.5 "Percebe o descrambling: o que é, porque se usa, e como se descodifica sem
conhecer o estado inicial?"**
É um LFSR `x⁷ + x⁴ + 1` (semente 0x5D) cuja saída se faz XOR com os bits: serve
para **branquear** os dados, evitando longas sequências de 0s ou 1s (riscas
espectrais, dificuldade de recuperação de relógio e AGC, sinal dependente do
conteúdo). O truque: os **16 bits de SERVICE são zeros antes do scrambling**,
por isso os 7 primeiros bits transmitidos são o **próprio feedback do LFSR** — o
recetor lê-os como estado e descrambliza a partir do bit 7
(`decode_mac.cc:191-197`). Não precisa da semente: com ela o estado lido seria
0x36 (a semente 0x5D após 7 desvios), e é esse 0x36 que o modelo usa. Os 9 bits
de SERVICE restantes servem de verificação.

Dois complementos que impressionam: o **FCS verifica-se por resíduo** — o CRC-32
do PSDU *incluindo* o FCS tem de dar `0x2144DF1C` (`decode_mac.cc:142-145`) — e
a cauda de 6 bits é posta a zero em `16 + 8·L` (`utils.cc:151`), **depois** do
scrambling e **antes** do padding, o que faz com que o codificador não termine no
estado 0: o Viterbi tem de traçar a partir do melhor dos 64 estados
(`viterbi_decoder_generic.cc:303-310`). Forçar o estado 0 deu BER 1/140 (medido
antes da correção; está na wiki §8, não num CSV).

Resultado global [CSV `w7_snr.csv`, `w7_lengths.csv`]: 270 tramas
(27 condições × 10 realizações), 35 com erros, **0 falsos aceites**; BER média
0,207 e taxa de FCS 0,36 nessa varredura severa; nas taxas de puncturing,
8/8 com `payload_ok` e `fcs_ok` e BER 0 [CSV `w7_punct_rates.csv`].

---

## 8. Semana 8 — MAC, `.pcap` e interoperabilidade

**8.1 "Percebe a descodificação (secção 2.8)."**
Fechado: PSDU byte a byte, cabeçalho MAC interpretado, `.pcap` gerado e relido
por um descodificador independente (`scapy`). Números: beacon com 69 B de quadro
e dados com 89 B (com FCS), campos do MAC iguais aos transmitidos em **480
tramas** (`mac_ok == fcs_ok` em 24 linhas × 20 realizações) [CSV `w8_snr.csv`];
`.pcap` de **456 bytes** — 24 de cabeçalho global + 4 registos de 16 B + 368 de
pacotes (4 × 12 de radiotap + 65 do beacon + 3 × 85 de dados) — com SSID
`cdig-lab`, 4 IEs e UDP 5000 [artefacto `results/w8_frames.pcap`]. No caminho
sintético: 5 PSDU, 4 aceites pelo CRC e uma deteção falsa corretamente
rejeitada.

**8.2 "Experimenta o recetor com um AP 802.11a real. Vês as tramas? Lê a secção
8 (Interoperabilidade)."**

```bash
python3 scripts/pluto_capture.py --freq 2437e6 --seconds 3
python3 scripts/rx_gnuradio.py --iq captures/pluto_rx.bin --freq 2437e6 \
    --pcap results/ap.pcap          # ou w08_mac.py --capture …
wireshark results/ap.pcap
```

O que esperar e como explicar: um AP em **modo misto** anuncia-se com *beacons*
legacy (6 Mbit/s BPSK 1/2), que esta cadeia descodifica; as tramas de dados
podem ser **HT/VHT** (802.11n/ac), que o módulo **não** descodifica — não é
falha do recetor, é outro PHY (MIMO, 20/40 MHz, outro preâmbulo). Com WPA2 o
payload vai cifrado: cabeçalhos legíveis, conteúdo não. A secção 8 do paper é
exatamente sobre isto — testes com APs comerciais e taxas legacy.

**[GR] O que já foi feito** (dez. 2026, com GNU Radio 3.10.12): a captura do
Moodle (10 s, 200 M amostras) passou **80 tramas** pelo FCS; o TShark
identificou 49 beacons, 5 *probe responses*, 9 Block Ack, 9 RTS, 2 ACK e 6 Null,
com radiotap a 5180 MHz e nenhum registo malformado. Com o bloco ligado ao
`parse_mac` saíam 69 — faltavam 9 RTS e 2 ACK, que o `parse_mac` descarta; ligado
ao `decode_mac` saem as 80. Nove gravações do Pluto (2,437 GHz, 20 MS/s, ganho
40 dB) deram 523/556/452 tramas na Biblioteca, 0/0/0 no Laboratório e 22/35/12 no
Parque, a 0,8/48. Os artefactos estão em pastas locais (`ensaio_moodle/`,
`ensaio_pluto/`), **fora do Git**; a página [Demonstração](wiki/Demonstracao.md)
tem o guião completo e a tabela de limiares do Moodle (34 a 101 tramas entre 0,5
e 0,95).

Ainda **não** feito: receção em direto com um AP de laboratório e a variação de
ganho em condições comparáveis (as nove gravações ficaram todas a 40 dB). Dizer
isto antes que perguntem.

---

## 9. Balanço da iteração

| Iteração | O que fiz | Evidência |
|---|---|---|
| 1 | modelo de `c[n]` validado no GNU Radio; varrimento de `N_win` | erro 2,9×10⁻⁸; 12 531 patamares/s (Moodle), 29 563 (Pluto) |
| 2 | réplica SEARCH/COPY; limiares; dois casos de falha | 6/6 até 6 dB; 13 tags num periódico; `c` = 9,4×10⁴ |
| 3 | CFO em duas fases; papel do `Delay` 240 | exato até ±600 kHz; viés +2 720,5 Hz; EVM 0,10 |
| 4 | Fig. 3; precisão do `frame_start` | 191 e 255; exato até 14 dB |
| 5 | `beta` com pilotos; EVM com/sem | 161,6° a 3 kHz; 0,099 vs 0,806 |
| 6 | equalizador LS; SIGNAL das 8 taxas | 8/8; inversão do RATE; LENGTH 0,9 a 15 dB |
| 7 | payload: entrelaçar, Viterbi, scrambler, CRC | 270 tramas, 0 falsos aceites; 2 bugs |
| 8 | MAC, `.pcap`, `--capture`, bloco novo | 4 tramas / 456 B; 480 MAC==FCS; 80 tramas no Moodle [GR] |

Em todas: o que correu mal está documentado (o `Throttle`, o modelo só com
SEARCH, a cauda no sítio errado, o Viterbi forçado, o `0x0208`); e o que foi
verificado tem sempre um segundo caminho independente (GNU Radio, `scapy`, CRC,
regeneração do CSV).

---

## 10. Armadilhas: o que não dizer

| Não digas | Diz |
|---|---|
| "o `.pcap` tem 368 bytes" | **456**: 368 de pacotes + 24 de cabeçalho + 64 de registos |
| "o bloco PCAP liga ao `parse_mac`" | liga ao **`decode_mac`**, que já validou e retirou o FCS; o `parse_mac` descarta tramas de controlo |
| "deteta sempre" | 6/6 até 6 dB **no modelo**; 0,5 de 6 a 0,95/8 dB; o periódico de 16 engana-o |
| "o limiar mais alto deteta mais" | na captura do Moodle, 0,95 deu **mais** tramas aceites (101 vs 80), porque aceita candidatos mais desalinhados que ainda passam o FCS — a contagem não é PDR |
| "o recetor não funciona com APs" | não descodifica HT/VHT nem decifra WPA2; as beacons legacy vê |
| "medimos o ganho" | as nove gravações estão todas a 40 dB: não há comparação de ganho |
| "os números reproduzem-se" | o modelo foi revisto depois de as tabelas serem geradas (ver a nota do topo) |

---

## 11. Onde está cada coisa

| Preciso de… | Ficheiro |
|---|---|
| parâmetros, cadeia, mapas de equações | [Flowgraphs](wiki/Flowgraphs.md), [RELATORIO](RELATORIO.md) §2–3 |
| a medição de cada semana | `wiki/Week-01.md` … `Week-08.md` |
| estado do plano e o que falta | [PLANO](PLANO.md) |
| demonstração e ensaios [GR] | [Demonstracao](wiki/Demonstracao.md) |
| respostas do guia (este documento) | `docs/GUIA-PERGUNTAS.md` |
| código do modelo | `scripts/wifi_sim.py`, `scripts/w0*.py` |
| código do bloco novo | `gr-wifi-extra/` + [Novo-bloco](wiki/Novo-bloco.md) |
| flowgraphs | `flowgraphs/*.grc`, [Flowgraphs](wiki/Flowgraphs.md) |
| tabelas | `results/*.csv` (W1–W8), `results/pluto/` (capturas do Pluto) |
| reler o `.pcap` | `results/w8_frames.pcap`, `results/demo_gnuradio_sintetica.pcap` |

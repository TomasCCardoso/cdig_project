# Semana 7 — Payload completo: desentrelaçamento, descrambling e CRC (Secção 2.8)

## 1. Objetivos

- Fechar a cadeia do recetor: dos 48 símbolos por símbolo OFDM ao PSDU byte a byte.
- Perceber o scrambler do 802.11a e como o recetor recupera o estado inicial.
- Descodificar o payload completo e validar o FCS (CRC-32).
- Medir BER e taxa de tramas aceites pelo CRC em função da SNR.

## 2. A cadeia completa

| Passo | O que faz | Onde |
|---|---|---|
| Decisão dura | cada um dos 48 valores equalizados dá 1 bit (`n_bpsc` bits por subportadora) | `frame_equalizer` (saída `byte`, vlen 48); `decode_mac.cc:130-135` |
| Desentrelaçamento | inverte as duas permutações do entrelaçador | `decode_mac.cc::deinterleave` |
| Viterbi | K=7, g₀=133₈, g₁=171₈, decisão dura | `viterbi_decoder` (baseado no decoder de Karn) |
| Descrambling | LFSR x⁷+x⁴+1 com o estado lido dos 7 primeiros bits | `decode_mac.cc:189-206` |
| SERVICE + PSDU | 16 bits de SERVICE (7 de estado + 9 a zero) e depois os bytes do PSDU | `decode_mac.cc:191-206` |
| FCS | CRC-32 do PSDU *incluindo* o FCS tem de dar 0x2144DF1C | `decode_mac.cc:142-145` |
| PDU | entrega `psdu_size − 4` bytes (sem FCS) como blob | `decode_mac.cc:155` |

O modelo passou a fazer o mesmo em `wifi_sim.decode_psdu()`, com `crc32()`,
`append_fcs()` e `descramble()`.

## 3. Detalhes do código que não estão no paper

**a) A cauda é posta a zero depois do scrambling, e antes do padding.**
`reset_tail_bits` (`utils.cc:151`) faz

```c
memset(scrambled_data + frame.n_data_bits - frame.n_pad - 6, 0, 6);
```

ou seja, os 6 bits de cauda ficam a zero na posição `16 + 8·L`, e o *padding*
(zeros que completam o último símbolo) é scramblerizado e fica **depois** da
cauda. Duas consequências: o codificador convolucional **não** termina no estado
0, e o descodificador não pode forçar o estado final.

**b) O estado do scrambler é transmitido implicitamente.**
O SERVICE são 16 bits a zero antes do scrambling. Como o scrambler é
multiplicativo (`out = in ⊕ feedback`), os 7 primeiros bits transmitidos são o
próprio feedback do LFSR. O recetor lê-os como estado (`decode_mac.cc:191-197`)
e descrambleriza a partir do bit 7. Com a semente do transmissor (0x5D), o estado
lido é **0x36** — não é a semente, é o estado depois de 7 desvios, e é tudo o que
o recetor precisa.

**c) O CRC é verificado por resíduo.**
`decode_mac.cc:142-145` calcula o CRC-32 sobre o PSDU *com o FCS incluído* e
compara com a constante `558161692` = 0x2144DF1C. É o resíduo do
CRC-32/ISO-HDLC: para qualquer mensagem, `CRC(m ‖ CRC(m)) = 0x2144DF1C`, portanto
é equivalente a recalcular o CRC do payload e compará-lo com os últimos 4 bytes,
mas poupa essa comparação. O transmissor faz o mesmo CRC em `mac.cc:164-169` e no
`append_crc32` (FCS little-endian, como no Ethernet).

**d) O Viterbi faz traceback a partir do melhor estado final.**
`viterbi_decoder_generic.cc:303-310` procura o maior caminho entre os 64 estados

```c
bestmetric = d_mmresult[beststate];
for (i = 0; i < 64; i++) if (d_mmresult[i] > bestmetric) { ... }
```

e traça o caminho a partir daí, numa janela deslizante (`ntraceback` = 5 a 10
passos). Isto é o que permite descodificar corretamente com padding depois da
cauda; forçar o estado 0 estraga os últimos bits (ver secção 8).

## 4. Experiência 1 — uma trama de ponta a ponta

Script: `scripts/w07_payload.py` (30 dB, PSDU de 100 bytes, 96 de payload + 4 de FCS).

| Codificação | Símbolos de dados | Payload igual | FCS | SERVICE | Estado do LFSR | BER |
|---|---:|---:|:---:|:---:|---:|---:|
| BPSK 1/2 | 35 | sim | ok | ok | 0x36 | 0,000 |
| QPSK 1/2 | 18 | sim | ok | ok | 0x36 | 0,000 |
| 16-QAM 1/2 | 9 | sim | ok | ok | 0x36 | 0,000 |

Primeiros 16 bytes, transmitidos e recebidos (idênticos nas três modulações):

```
TX  0b 30 55 7a 9f c4 e9 0e 33 58 7d a2 c7 ec 11 36
RX  0b 30 55 7a 9f c4 e9 0e 33 58 7d a2 c7 ec 11 36
```

O payload é gerado por uma regra determinística
(`byte[i] = (37·i + 11) mod 256`), o que permite comparar byte a byte sem
guardar ficheiros. O FCS dos 96 bytes é `9b 70 d4 f8` e o CRC sobre o PSDU
completo dá o resíduo esperado, 0x2144DF1C.

## 5. Experiência 2 — BER e CRC em função da SNR

10 realizações por ponto, PSDU de 100 bytes, taxa 1/2:

| SNR | BPSK BER | BPSK FCS | QPSK BER | QPSK FCS | 16-QAM BER | 16-QAM FCS |
|---:|---:|---:|---:|---:|---:|---:|
| 2 dB | 0,501 | 0,0 | 0,500 | 0,0 | 0,500 | 0,0 |
| 6 dB | 0,425 | 0,0 | 0,462 | 0,0 | 0,499 | 0,0 |
| 10 dB | 0,154 | 0,0 | 0,347 | 0,0 | 0,476 | 0,0 |
| 12 dB | 0,069 | 0,2 | 0,230 | 0,0 | 0,458 | 0,0 |
| 15 dB | 0,003 | 0,8 | 0,058 | 0,1 | 0,398 | 0,0 |
| 18 dB | 0,000 | 1,0 | 0,021 | 0,4 | 0,298 | 0,0 |
| 21 dB | 0,000 | 1,0 | 0,001 | 0,9 | 0,122 | 0,0 |
| 24 dB | 0,000 | 1,0 | 0,000 | 1,0 | 0,080 | 0,5 |
| 30 dB | 0,000 | 1,0 | 0,000 | 1,0 | 0,000 | 0,9 |

![BER do payload e taxa de FCS correto](../../results/w7_snr.png)

Leitura:

- **A SNR aqui é a do canal (amostra), não E_b/N_0.** À mesma SNR de amostra, o
  BPSK 1/2 leva 1 bit por subportadora e o QPSK leva 2, portanto o QPSK precisa
  de ~3 dB mais para o mesmo E_b/N_0; o 16-QAM (4 bits) precisa de mais ~6 dB.
  É o que se vê: o joelho está em ~15 dB (BPSK), ~21 dB (QPSK) e ~30 dB
  (16-QAM) — sensivelmente +6 dB por duplicação de bits por símbolo.
- **O FCS acompanha sempre o payload:** em todas as 270 tramas, `fcs_ok` e
  `payload_ok` coincidem. Não há uma única trama aceite com bytes errados.
- **A curva é abrupta no fim.** Uma trama de 100 bytes tem 840 bits; basta um
  erro para o CRC falhar. A BER de 0,003 a 15 dB ainda dá 80 % de tramas boas
  porque os erros se concentram em poucas realizações (o Viterbi corrige os
  surtos), mas a 12 dB (BER 0,069) já só 20 % passam.

## 6. Experiência 3 — o descrambling e o CRC como detetor

| Caso (30 dB) | BER do payload | FCS |
|---|---:|---:|
| com descrambling | 0,000 | ok |
| sem descrambling | 0,504 | falha |

Sem o descrambler, metade dos bits saem invertidos — é o esperado, porque o XOR
com o LFSR é essencialmente aleatório e o resultado é ruído binário. O CRC não
tem qualquer hipótese: falha sempre.

O CRC como detetor: em 4 SNRs baixas (4, 6, 8 e 10 dB) e 10 realizações, houve
**35 tramas com erros e nenhuma foi aceite**. A probabilidade de um erro passar
por acaso é 2⁻³² ≈ 2,3×10⁻¹⁰, portanto em ~35 tentativas o valor esperado de
falsos positivos é 8×10⁻⁹. Isto é o que faz do FCS a única verificação fiável no
fim da cadeia: a paridade do SIGNAL pode passar por acaso (1 bit), o CRC não.

## 7. Experiência 4 — comprimento do PSDU

BPSK 1/2, 12 dB, 10 realizações:

| PSDU (bytes) | Símbolos de dados | BER | FCS correto |
|---:|---:|---:|---:|
| 20 | 8 | 0,111 | 0,6 |
| 100 | 35 | 0,069 | 0,2 |
| 500 | 168 | 0,075 | 0,0 |
| 1500 | 501 | 0,183 | 0,0 |

![Efeito do comprimento](../../results/w7_lengths.png)

O BER mantém-se na mesma ordem de grandeza; o que muda é a probabilidade de
**nenhum** bit falhar, que cai depressa com o comprimento (uma trama de 1500
bytes tem 12 000 bits). É a razão prática para as tramas de dados serem
fragmentadas: com o mesmo BER, uma trama curta tem muito mais hipóteses de
passar o CRC.

## 8. Problemas e soluções

- **A cauda estava no sítio errado.** O modelo zerava os últimos 6 bits do bloco
  scramblerizado (que são padding), em vez de `16 + 8·L` (a cauda). Até à
  Semana 6 isso passava despercebido — os bits de cauda iam scramblerizados e o
  Viterbi, forçado ao estado 0, recuperava-os por sorte — mas com o PSDU
  completo a comparação byte a byte denunciou-o. Corrigido para a posição de
  `reset_tail_bits`.
- **Depois dessa correção o BER passou a 1/140 a 30 dB.** Os 6 bits errados eram
  exatamente a cauda: com padding scramblerizado depois dela, o codificador não
  acaba no estado 0 e forçar o *traceback* ao estado 0 corrompe o fim do bloco.
  O `viterbi_decoder` do módulo traça a partir do melhor dos 64 estados
  (`viterbi_decoder_generic.cc:303-310`); o modelo passou a aceitar
  `final_state=None` (melhor estado) e o SIGNAL, que não tem padding, continua a
  forçar o estado 0.
- **O CRC do módulo não recalcula nada.** Compara com `558161692`
  (0x2144DF1C), o resíduo do CRC-32. Perceber isto evita a conclusão errada de
  que o módulo "não verifica o FCS": verifica, só que por uma identidade.
- **O estado do scrambler não é a semente.** Ler 0x36 onde o transmissor usou
  0x5D não é um erro: são 7 desvios de diferença. Foi o primeiro sítio onde se
  perdeu tempo nesta semana.

## 9. Conclusão

A cadeia do recetor fica fechada: os 48 símbolos por símbolo OFDM passam por
decisão dura, desentrelaçamento, Viterbi, descrambling, corte do SERVICE e
verificação do FCS, e saem como PSDU byte a byte. Em simulação, uma trama de 100
bytes descodifica sem erros a partir de ~15 dB (BPSK 1/2), ~21 dB (QPSK 1/2) e
~30 dB (16-QAM 1/2), e o CRC nunca aceitou uma trama errada.

As medições desta página são todas de taxa 1/2. O *puncturing*, que dá as taxas
3/4 e 2/3 a partir do mesmo código, está na página
[Puncturing](Puncturing.md), onde o modelo descodifica as oito taxas do SIGNAL.

### Pontos em aberto (para a Semana 8)

- ~~Implementar *puncturing* e *depuncturing*~~ — feito, ver [Puncturing](Puncturing.md).
- Receber over the air e comparar o PSDU com o que o Wireshark mostra.
- Descodificar o cabeçalho MAC (endereços, tipo, sequência) a partir do PSDU.

## 10. Ficheiros

- Script: `scripts/w07_payload.py`
- Modelo: `scripts/wifi_sim.py` — `crc32`, `append_fcs`, `descramble`,
  `decode_psdu`, `make_frame(..., with_fcs=True)`, `viterbi_decode(final_state=...)`
- Figuras e dados: `results/w7_snr.{png,csv}`, `results/w7_lengths.{png,csv}`
- Código do módulo citado: `lib/decode_mac.cc` (130-155, 189-206),
  `lib/utils.cc:136-156`, `lib/mac.cc:157-169`, `lib/append_crc32_impl.cc`,
  `lib/viterbi_decoder/viterbi_decoder_generic.cc:303-310`

## Checklist

- [x] Desentrelaçamento e Viterbi validados até ao PSDU.
- [x] Descrambling com o estado lido dos 7 primeiros bits.
- [x] FCS (CRC-32) calculado e verificado pelo resíduo.
- [x] BER e taxa de FCS em função da SNR e do comprimento.
- [x] CRC como detetor: nenhuma trama errada aceite.
- [ ] Repetir com uma captura real e comparar os bytes com o Wireshark.
- [x] Implementar *puncturing* para as taxas 3/4 e 2/3 (ver [Puncturing](Puncturing.md)).

## Flowgraph da semana

[`flowgraphs/w07_payload.grc`](../../flowgraphs/w07_payload.grc) — abre no GNU Radio
Companion e corre com **F6**; não precisa de captura nem de USRP. Escreve o `.pcap`
em `/tmp/wifi_w07.pcap` (muda o caminho no bloco `File Sink` se quiseres outro
sítio).

- **A variar:** o slider `snr` (−5…30 dB; o `noise_voltage` do canal é
  `10**(-snr/20.0)`) e o chooser `encoding`, ambos a quente.
- **O que é suposto ver:** acima de ~15 dB quase todas as tramas passam e
  aparecem no `.pcap`; abaixo de ~8 dB quase nenhuma. É o joelho do FCS — a mesma
  forma de `results/w7_snr.png`, mas noutra escala, porque aqui o eixo é a tensão
  de ruído do `channel_model` e não a SNR de amostra do modelo NumPy.

Lista completa em [Flowgraphs](Flowgraphs.md). Para verificar o FCS byte a byte
com tramas tuas, de PSDU e FCS conhecidos, ver
[Capturas com o ADALM-PLUTO](Pluto.md#semana-7).

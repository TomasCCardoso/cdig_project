# Semana 6 — Equalização LS e Signal Field (Secções 2.6 e 2.7)

## 1. Objetivos

- Perceber como o `frame_equalizer` estima o canal com os dois LTS (equalizador LS).
- Descodificar o campo SIGNAL: taxa, comprimento, paridade e bits de cauda.
- Verificar as oito taxas do 802.11a e o que acontece quando a SNR desce.
- Identificar as limitações do equalizador descritas no paper.

## 2. O equalizador LS

O `frame_equalizer` recebe do `Sync Long` símbolos de 64 amostras já sem prefixo cíclico. Antes do bloco há uma FFT de 64 pontos com `shift=True` (no flowgraph, `stream_to_vector` → `fft_vcc`), portanto o bloco trabalha no **domínio da frequência**, com o DC no índice 32.

`lib/equalizer/ls.cc`:

| Símbolo | Linhas | O que faz |
|---|---:|---|
| 0 (primeiro LTS) | 32–33 | `d_H = in` — guarda o primeiro símbolo de treino |
| 1 (segundo LTS) | 35–47 | `d_H[i] = (d_H[i] + in[i]) / (2·LONG[i])`, ignorando DC e guardas; estima também a SNR |
| ≥ 2 (dados) | 52–66 | `symbols[c] = in[i] / d_H[i]` para as 48 subportadoras de dados e decisão dura |

A equação é a do paper:

```
H[k] = (Y₁[k] + Y₂[k]) / (2·L[k])
```

com `L[k]` os ±1 do LTS (`equalizer::base::LONG`, tabela frequencial). A SNR estimada é

```
snr = 10·log₁₀( (Σ|Y₁+Y₂|² / Σ|Y₁−Y₂|²) / 2 )
```

que assume que a diferença entre os dois LTS é **só** ruído — verdade num canal estático, otimista se o canal variar entre os dois símbolos (8 µs).

Notas de implementação:

- A divisão é feita subportadora a subportadora, portanto corrige um canal seletivo em frequência (multipath). O que o módulo **não** faz é interpolação: as guardas e o DC ficam com `d_H` indefinido e nunca são usados.
- `LONG` tem zeros nas guardas e no DC; dividir por esses índices daria divisão por zero. O modelo mascara-os (o código C simplesmente não os visita, porque o ciclo faz `continue`).

## 3. O campo SIGNAL

O SIGNAL é sempre transmitido em BPSK 1/2, independentemente da taxa dos dados. Tem 24 bits (`lib/signal_field_impl.cc`):

| Bits | Conteúdo |
|---|---|
| 0–3 | RATE (4 bits) |
| 4 | reservado, 0 |
| 5–16 | LENGTH (12 bits), comprimento do PSDU em bytes |
| 17 | paridade (XOR dos 17 primeiros) |
| 18–23 | 6 bits de cauda, 0 (forçam o Viterbi ao estado 0) |

O percurso no recetor é: 48 símbolos equalizados → decisão dura BPSK → desentrelaçamento com o padrão de 48 posições → Viterbi (K=7, g₀=133₈, g₁=171₈) → `parse_signal()` (`frame_equalizer_impl.cc`).

**Detalhe que não está no paper:** o transmissor escreve os 4 bits do RATE com o MSB primeiro (`signal_header[0] = get_bit(rate_field, 3)`, `signal_field_impl.cc:58-61`), mas `parse_signal()` reconstrói o valor com o bit 0 como LSB (`r |= 1 << i`). O resultado é que o valor *visto pelo recetor* é o valor do transmissor com os 4 bits invertidos:

| Codificação | `rate_field` no TX | Valor lido no RX | n_dbps |
|---|---:|---:|---:|
| BPSK 1/2 | 13 (0x0D) | 11 | 24 |
| BPSK 3/4 | 15 (0x0F) | 15 | 36 |
| QPSK 1/2 | 5 (0x05) | 10 | 48 |
| QPSK 3/4 | 7 (0x07) | 14 | 72 |
| 16-QAM 1/2 | 9 (0x09) | 9 | 96 |
| 16-QAM 3/4 | 11 (0x0B) | 13 | 144 |
| 64-QAM 2/3 | 1 (0x01) | 8 | 192 |
| 64-QAM 3/4 | 3 (0x03) | 12 | 216 |

É por isso que a tabela de `utils.cc` (`rate_field = 0x0D` para BPSK 1/2) e o `switch` de `parse_signal` (`case 11`) parecem discordar: estão a falar de lados diferentes do enlace. O par TX/RX do módulo é coerente; só não é óbvio a ler um dos ficheiros isoladamente.

O LENGTH é escrito e lido com o bit 0 primeiro (`signal_header[5+i] = get_bit(length, i)` e `d_frame_bytes |= 1 << (i-5)`), portanto esse não tem inversão.

## 4. Experiência 1 — o SIGNAL das oito taxas

Script: `scripts/w06_equalization.py`.
Saídas: `results/w6_rates.csv`, `results/w6_snr.csv`, `results/w6_equalizer.png`.

Gera-se STF + LTS + SIGNAL (sem dados) para cada uma das oito taxas, com 30 dB de SNR, e descodifica-se o SIGNAL.

| Codificação | TX | RX | n_dbps | LENGTH | Correto |
|---|---:|---:|---:|---:|:---:|
| BPSK 1/2 | 13 | 11 | 24 | 100 | sim |
| BPSK 3/4 | 15 | 15 | 36 | 100 | sim |
| QPSK 1/2 | 5 | 10 | 48 | 100 | sim |
| QPSK 3/4 | 7 | 14 | 72 | 100 | sim |
| 16-QAM 1/2 | 9 | 9 | 96 | 100 | sim |
| 16-QAM 3/4 | 11 | 13 | 144 | 100 | sim |
| 64-QAM 2/3 | 1 | 8 | 192 | 100 | sim |
| 64-QAM 3/4 | 3 | 12 | 216 | 100 | sim |

As oito taxas descodificam corretamente: taxa, comprimento e paridade. A partir do comprimento o módulo calcula o número de símbolos de dados, `ceil((16 + 8·L + 6)/n_dbps)`, e o número de bits por subportadora — é assim que o recetor "sabe" o que vem a seguir.

Para os dados, nesta semana o modelo só tinha codificação de taxa 1/2 (o módulo usa *puncturing* para 3/4 e 2/3, implementado depois em [Puncturing](Puncturing.md)); nas três modulações de taxa 1/2 o payload descodifica sem erros:

| Codificação | Símbolos de dados | BER (30 dB) |
|---|---:|---:|
| BPSK 1/2 | 35 | 0,000 |
| QPSK 1/2 | 18 | 0,000 |
| 16-QAM 1/2 | 9 | 0,000 |

## 5. Experiência 2 — canal seletivo e constelação

Com um canal de três percursos (atrasos de 0, 3 e 7 amostras, amplitudes 1, 0,45 e 0,25) e 25 dB:

![H estimado e constelação do SIGNAL](../../results/w6_equalizer.png)

O `|H[k]|` estimado mostra a ondulação típica do multipath (os zeros profundos são os *notches* do canal) e a constelação do SIGNAL, depois da divisão por `H[k]`, volta a dois pontos em fase. É a demonstração de que a equalização por subportadora funciona: cada subportadora é corrigida com a sua própria estimativa.

## 6. Experiência 3 — quando é que o SIGNAL deixa de descodificar

10 realizações por ponto, trama de 100 bytes:

| SNR (dB) | Paridade correta | LENGTH correto | Codificação correta |
|---:|---:|---:|---:|
| 30 | 10/10 | 10/10 | 10/10 |
| 20 | 10/10 | 10/10 | 10/10 |
| 15 | 10/10 | 9/10 | 9/10 |
| 12 | 10/10 | 9/10 | 9/10 |
| 10 | 9/10 | 6/10 | 6/10 |
| 8 | 7/10 | 5/10 | 5/10 |
| 6 | 6/10 | 4/10 | 5/10 |
| 4 | 1/10 | 0/10 | 0/10 |
| 2 | 0/10 | 0/10 | 0/10 |

A paridade é o primeiro a passar (é um único bit, com 50 % de hipóteses de passar por acaso); o LENGTH é o indicador fiável. Abaixo de ~8 dB o SIGNAL deixa de ser utilizável e, sem ele, o payload é irrecuperável mesmo que os símbolos estejam bem equalizados.

## 7. Limitações do equalizador (o que diz o paper)

O paper (secção 2.6) é explícito: *"the current implementation … assumes the magnitude of the carriers to be sinc-shaped … currently restricts our receiver to BPSK and QPSK modulations"*. Em termos práticos:

- `H[k]` é estimado apenas nos 52 subportadoras usadas e assumido constante durante a trama. Um canal que varie durante os 4 µs de um símbolo (ou entre os dois LTS) não é seguido.
- A SNR de `ls.cc` assume que `Y₁ − Y₂` é só ruído. Com CFO residual ou canal variável, essa diferença contém sinal e a SNR é subestimada.
- A decisão é dura (`decision_maker`), sem informação suave para o Viterbi; em 64-QAM a penalização face a um recetor com LLR é grande.
- Nesta semana o modelo NumPy tinha a mesma estrutura mas só taxa 1/2 e sem *descrambler* — daí as comparações de BER serem feitas sobre os bits ainda scramblerizados. Isso foi completado depois: *puncturing* e as oito taxas em [Puncturing](Puncturing.md), payload e FCS na [Semana 7](Week-07.md).

## 8. Conclusão

O `frame_equalizer` fecha a parte de PHY que o projeto cobre até à Semana 6: estima o canal com os dois LTS, corrige fase e amostragem com os pilotos, equaliza as 48 subportadoras e entrega 48 bits por símbolo. O primeiro símbolo útil é o SIGNAL, que diz a taxa e o comprimento da trama; a partir daí o módulo sabe quantos símbolos ler e com que constelação. Em simulação, as oito taxas descodificam corretamente até ~12 dB e o payload de taxa 1/2 sai sem erros a 30 dB.

### Pontos em aberto (para a Semana 7)

- Descodificar o payload completo: *deinterleaving*, Viterbi, *descrambling* e CRC.
- Comparar a SNR estimada pelo `ls.cc` com a SNR real do canal em simulação.
- Verificar se a inversão dos bits do RATE se mantém nas capturas reais (é o tipo de detalhe que só se confirma com o `Tag Debug` a mostrar `encoding`).

## Checklist

- [x] Relacionar `ls.cc` com a equação de estimativa de canal.
- [x] Descodificar o SIGNAL das oito taxas.
- [x] Mostrar a equalização num canal seletivo.
- [x] Medir a SNR mínima de descodificação do SIGNAL.
- [ ] Confirmar com a captura real que o `frame bytes` do módulo coincide com o LENGTH descodificado.

## Flowgraph da semana

[`flowgraphs/w06_equalizador.grc`](../../flowgraphs/w06_equalizador.grc) — abre no GNU
Radio Companion e corre com **F6**; não precisa de captura nem de USRP. Escreve o
`.pcap` em `/tmp/wifi_w06.pcap`.

- **A variar:** `taps` do `channel_model` (`[1.0]` → `[1.0, 0.5, 0.3]`, canal com
  dois ecos), `chan_est` (`LS`, `LMS`, `Linear Comb`, `STA`) e o chooser
  `encoding`, que actua a quente.
- **O que é suposto ver:** com multipercurso a constelação fica mais aberta mas
  continua utilizável e as tramas chegam ao `.pcap`; o `LS` estima uma vez por
  trama (a partir dos dois LTS), o `LMS` e o `Linear Comb` adaptam-se símbolo a
  símbolo. Mudar o `encoding` muda o RATE que o Wireshark mostra no radiotap
  (64-QAM 3/4 = 216).

Lista completa em [Flowgraphs](Flowgraphs.md). Para comparar `LS` e `STA` na mesma
captura de um AP real (com o multipercurso da sala), ver
[Capturas com o ADALM-PLUTO](Pluto.md#semana-6).

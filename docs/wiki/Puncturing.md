# Puncturing: as taxas 3/4 e 2/3

Complemento da [Semana 7](Week-07.md). Até aqui o modelo só descodificava taxa
1/2; esta página fecha as oito taxas do 802.11a.

## 1. Objetivos

- Perceber o *puncturing* como forma de obter 3/4 e 2/3 a partir do código de
  taxa 1/2.
- Implementar `puncture` e `depuncture` no modelo, com o padrão do módulo.
- Descodificar o payload nas oito taxas e medir o custo em SNR.

## 2. O que é

O código convolucional do 802.11a é sempre de taxa 1/2: cada bit de entrada
produz dois bits codificados (g₀ = 133₈, g₁ = 171₈). As restantes taxas obtêm-se
**descartando** bits codificados segundo um padrão periódico:

| Taxa | Padrão | Descarta | Conta |
|---|---|---|---|
| 1/2 | `1 1` | nada | 1 bit de informação / 2 transmitidos |
| 2/3 | `1 1 1 0` | 1 de cada 4 | 2 bits de informação / 3 transmitidos |
| 3/4 | `1 1 1 0 0 1` | 2 de cada 6 | 3 bits de informação / 4 transmitidos |

O ganho é óbvio: a mesma trama ocupa menos símbolos OFDM (uma trama de 100 bytes
passa de 35 símbolos em BPSK 1/2 para 23 em BPSK 3/4). O custo é menos
redundância: a 3/4 só há 1,33 bits codificados por bit de informação, contra 2 na
taxa 1/2.

## 3. No código do módulo

| Passo | Onde | O que faz |
|---|---|---|
| Descarte | `utils.cc::puncturing` | percorre `n_data_bits·2` bits e copia os que o padrão marca, conforme `ofdm.encoding` |
| Uso no TX | `mapper_impl.cc:118-121` | `puncturing(...)` e logo `interleave(...)`: **entrelaça-se o que sobrou**, não o código completo |
| Reinserção | `viterbi_decoder/base.cc:28-61` | `depuncture` insere o valor **2** nos bits descartados |
| Padrão | `base.cc:77-79` | `PUNCTURE_1_2 = {1,1}`, `PUNCTURE_2_3 = {1,1,1,0}`, `PUNCTURE_3_4 = {1,1,1,0,0,1}` |
| Parâmetros por taxa | `viterbi_decoder_generic.cc:388-408` | `d_k` = 1, 2, 3 (metade do período) e `d_ntraceback` = 5, 9, 10 |

Dois detalhes que importam:

- **O depuncture marca rasuras, não zeros.** O Viterbi do módulo usa o valor 2
  como "não sei" — a métrica desse bit não é contabilizada. Se se inserisse um
  zero, o descodificador seria empurrado para o bit errado sempre que o bit
  descartado fosse 1, e a taxa 3/4 perderia a maior parte do ganho.
- **O entrelaçamento é feito depois do descarte.** Por isso o bloco de 48
  subportadoras leva `n_cbps` bits já punctured; no recetor a ordem é a inversa:
  desentrelaçar, depois depuncturar, depois Viterbi.

No modelo, o mesmo em `puncture()`, `depuncture()` e no Viterbi (que trata
`ERASURE = 2` como custo nulo).

## 4. Experiência 1 — padrões e invertibilidade

Script: `scripts/w07_puncturing.py`. 600 bits aleatórios, codificados, punctured,
depunctured e descodificados:

| Codificação | Padrão | Bits codificados | Transmitidos | Razão | Rasuras | Recuperado |
|---|---|---:|---:|---:|---:|---:|
| BPSK 1/2 | `11` | 1 200 | 1 200 | 1,000 | 0 | sim |
| 64-QAM 2/3 | `1110` | 1 200 | 900 | 0,750 | 300 | sim |
| QPSK 3/4 | `111001` | 1 200 | 800 | 0,667 | 400 | sim |

A razão transmitida/codificada é 3/4 e 2/3 — o complemento do descarte — e o
Viterbi recupera os 600 bits originais nos três casos. É a prova de que o padrão
usado no TX e a reinserção de rasuras no RX estão alinhados.

## 5. Experiência 2 — as oito taxas

PSDU de 100 bytes, 45 dB, cadeia completa (Sync Short, Sync Long, equalizador,
SIGNAL, payload, FCS):

| Codificação | Bits por símbolo | Símbolos de dados | Período | Payload | FCS |
|---|---:|---:|---:|:---:|:---:|
| BPSK 1/2 | 24 | 35 | 1 | igual | ok |
| BPSK 3/4 | 36 | 23 | 3 | igual | ok |
| QPSK 1/2 | 48 | 18 | 1 | igual | ok |
| QPSK 3/4 | 72 | 12 | 3 | igual | ok |
| 16-QAM 1/2 | 96 | 9 | 1 | igual | ok |
| 16-QAM 3/4 | 144 | 6 | 3 | igual | ok |
| 64-QAM 2/3 | 192 | 5 | 2 | igual | ok |
| 64-QAM 3/4 | 216 | 4 | 3 | igual | ok |

As oito taxas descodificam o SIGNAL, o payload byte a byte e o FCS. O número de
símbolos confirma o ganho do puncturing: BPSK de 35 para 23 símbolos (−34 %) e
16-QAM de 9 para 6 (−33 %), como `1 − (2/3) = 33 %`.

## 6. Experiência 3 — o custo em SNR

20 realizações por ponto, PSDU de 100 bytes. Formato: BER do payload / fração de
tramas com FCS correto.

| SNR | QPSK 1/2 | QPSK 3/4 | 16-QAM 1/2 | 16-QAM 3/4 | 64-QAM 2/3 | 64-QAM 3/4 |
|---:|---|---|---|---|---|---|
| 12 dB | 0,251 / 0,00 | 0,287 / 0,00 | — | — | — | — |
| 15 dB | 0,103 / 0,05 | 0,104 / 0,20 | 0,346 / 0,00 | 0,385 / 0,00 | — | — |
| 18 dB | 0,017 / 0,55 | 0,014 / 0,65 | 0,250 / 0,00 | 0,218 / 0,00 | 0,474 / 0,00 | 0,490 / 0,00 |
| 21 dB | 0,0003 / 0,95 | 0,000 / 1,00 | 0,141 / 0,20 | 0,100 / 0,25 | 0,422 / 0,00 | 0,449 / 0,00 |
| 24 dB | 0,000 / 1,00 | 0,000 / 1,00 | 0,047 / 0,40 | 0,017 / 0,60 | 0,305 / 0,00 | 0,360 / 0,00 |
| 27 dB | — | — | 0,003 / 0,80 | 0,005 / 0,90 | 0,250 / 0,00 | 0,239 / 0,00 |
| 30 dB | — | — | 0,002 / 0,90 | 0,000 / 1,00 | 0,149 / 0,10 | 0,134 / 0,05 |
| 33 dB | — | — | — | — | 0,132 / 0,35 | 0,051 / 0,35 |
| 36 dB | — | — | — | — | 0,074 / 0,35 | 0,021 / 0,70 |

![BER e FCS para 1/2, 2/3 e 3/4](../../results/w7_punct.png)

O resultado honesto é este: **as curvas de 1/2 e 3/4 sobrepõem-se** dentro da
incerteza da medição. Em teoria, à mesma SNR de amostra e à mesma constelação, a
taxa 1/2 deveria levar ~10·log₁₀(1,5) ≈ **1,8 dB de vantagem** (cada bit de
informação tem 2 bits codificados em vez de 1,33). Com 20 realizações, a
incerteza da fração de FCS é de ±10–12 pontos percentuais e a da BER é maior
ainda, porque os erros se concentram em poucas tramas; a 15 dB, por exemplo,
0,103 e 0,104 são indistinguíveis. Na figura a 3/4 aparece até por vezes *acima* da 1/2 (0,014 contra
0,017 a 18 dB, ou 16-QAM 3/4 melhor que 1/2 de 21 a 30 dB). Essas diferenças são
da ordem da incerteza e não são um ganho de codificação: com decisão dura e
blocos curtos, a vantagem teórica da taxa 1/2 é pequena e fica abaixo do ruído
destas medições.

Para resolver o 1,8 dB seria preciso subir para ~200 realizações por ponto (cerca
de 20 minutos de execução) ou usar decisões suaves no Viterbi, onde a diferença
entre as duas taxas é muito mais nítida. Fica registado como limitação, não como
resultado.

O que a experiência mostra sem ambiguidade é o custo de subir a constelação: cada
duplicação de bits por símbolo pede ~5–6 dB (QPSK → 16-QAM → 64-QAM), e dentro
de cada constelação as três codificações ficam na mesma zona.

## 7. Problemas e soluções

- **O `depuncture` tem de inserir rasuras.** Se se inserirem zeros, o Viterbi
  trata-os como bits recebidos e converge para caminhos errados. Com o valor 2 e
  custo nulo na métrica, o bit descartado não influencia a decisão.
- **O entrelaçador trabalha sobre os bits que sobram.** Puncionar depois de
  entrelaçar (ou desentrelaçar depois de depuncturar) troca as posições todas e
  o resultado é ruído — a ordem correta é `puncture → interleave` no TX e
  `deinterleave → depuncture` no RX.
- **A experiência da Semana 7 deixou de correr para 3/4.** O ramo "sem
  descrambling" dessa experiência desentrelaçava e ia direto ao Viterbi; com
  taxas diferentes de 1/2 os comprimentos deixaram de bater
  (`shapes (768,) (536,)`). Passou a depuncturar também, e a experiência continua
  correta para 1/2 (onde o período é 1 e nada muda).
- **Ruído correlacionado entre curvas.** A primeira versão do varrimento usava a
  mesma semente de ruído para 1/2 e 3/4. Como as tramas têm comprimentos
  diferentes, o prefixo de ruído era comum e as duas curvas ficavam
  artificialmente parecidas (e, pior, com inversões espúrias). Cada curva passou
  a ter sementes próprias.

## 8. Conclusão

O puncturing é o que permite ao 802.11a oferecer oito taxas com um único código
convolucional: descarta-se 1 de cada 4 bits para 2/3 e 2 de cada 6 para 3/4, e o
recetor repõe os bits em falta como rasuras. O modelo passou a descodificar o
payload nas oito taxas, com FCS correto, em 35 a 4 símbolos por trama de 100
bytes. Para a mesma constelação, a passagem de 1/2 para 3/4 reduz em cerca de
um terço o número de símbolos necessários, antes do arredondamento a símbolos
inteiros. Os ensaios desta página não permitem isolar a diferença de SNR
entre taxas de código.

## 9. Ficheiros

- Script: `scripts/w07_puncturing.py`
- Modelo: `scripts/wifi_sim.py` — `puncture`, `depuncture`,
  `puncture_period`, `PUNCTURE_PATTERNS`, `ERASURE`
- Figuras e dados: `results/w7_punct.png`, `results/w7_punct_rates.csv`,
  `results/w7_punct_snr.csv`
- Código do módulo citado: `lib/utils.cc::puncturing`, `lib/mapper_impl.cc:118-121`,
  `lib/viterbi_decoder/base.cc:28-79`,
  `lib/viterbi_decoder/viterbi_decoder_generic.cc:388-408`

## Checklist

- [x] Implementar `puncture`/`depuncture` com os padrões do módulo.
- [x] Verificar a invertibilidade dos três padrões.
- [x] Descodificar o payload nas oito taxas.
- [x] Medir BER e FCS com 1/2, 2/3 e 3/4 na mesma constelação.
- [ ] Resolver o ~1,8 dB com decisões suaves (ou ~200 realizações por ponto).
- [ ] Confirmar as oito taxas com uma captura real.

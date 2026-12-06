# Semana 2 — OFDM Sync Short

## 1. Objetivos para esta semana

- Compreender como o OFDM Sync Short identifica o início de uma possível trama IEEE 802.11a.
- Interpretar os parâmetros de deteção e estudar o seu efeito em simulação.
- Identificar as limitações da deteção por autocorrelação e demonstrar uma delas em simulação.

## 2. O que faz o bloco OFDM Sync Short?

O preâmbulo curto de uma trama 802.11a começa com um padrão de 16 amostras que se repete dez vezes. O OFDM Sync Short usa essa repetição para decidir quando começar a encaminhar as amostras recebidas para o Sync Long. Para tomar essa decisão, observa o coeficiente de autocorrelação normalizado `c[n]`, calculado pelos blocos estudados na [Semana 1](Week-01.md).

No estado `SEARCH`, o bloco descarta as amostras enquanto procura um patamar de autocorrelação. Quando o patamar satisfaz os critérios de deteção, o bloco marca a primeira amostra encaminhada com a tag `wifi_start` e passa ao estado `COPY`. A tag assinala um possível início de trama e transporta uma estimativa do desvio de frequência. O bloco obtém essa estimativa a partir da fase da autocorrelação complexa, `arg(a[n])/16`, e usa-a para corrigir as amostras que encaminha.

## 3. Qual é o significado dos limiares de deteção?

| Parâmetro | Valor no flowgraph | Significado |
|---|---:|---|
| `threshold` | 0,8 | Define a altura mínima do patamar. Uma amostra conta quando o coeficiente normalizado `c[n]` é estritamente superior a 0,8. |
| `min_plateau` | 2 | Define a persistência exigida. Na implementação estudada, o contador tem de atingir 2 antes de a amostra seguinte poder desencadear a deteção. |

Com estes valores, a deteção em `SEARCH` ocorre na **terceira amostra consecutiva** com `c[n] > 0,8`. Se surgir uma amostra com `c[n] ≤ 0,8` antes da deteção, o contador volta a zero.

## 4. Efeito da variação dos limiares de deteção

Script: `scripts/w02_sync_short.py` (modelo de `scripts/wifi_sim.py`).
Saídas: `results/w2_thresholds.csv`, `results/w2_thresholds.png`.
Reproduzido em 2026-12-03: o CSV regenerado dá exatamente os números das duas
tabelas abaixo.

O modelo `wifi_sim.sync_short` implementa apenas o estado `SEARCH`. Para esta
experiência replica-se também o `COPY` (`sync_short.cc:25-26`): uma trama nova só
é aceite depois de `d_copied > MIN_GAP = 480` amostras, e o bloco regressa a
`SEARCH` ao fim de `MAX_SAMPLES = 540·80 = 43 200` amostras. Sem essa regra o
número de tags é cerca de 40 vezes maior do que o bloco produziria.

Sinal de teste: 6 tramas de 100 bytes (BPSK 1/2) separadas por 4 000 amostras de
silêncio, com ruído gaussiano. Uma deteção conta como acerto se cair dentro do
STF da trama (160 amostras); as restantes são espúrias. Cada ponto é a média de
4 realizações de ruído.

**Deteções dentro do STF (de 6 tramas), com `min_plateau = 2`:**

| SNR | 0,3 | 0,4 | 0,5 | 0,6 | 0,7 | 0,8 | 0,9 | 0,95 |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 4 dB | 5,25 | 6,00 | 6,00 | 6,00 | 6,00 | 2,50 | 0,25 | 0,00 |
| 6 dB | 5,25 | 6,00 | 6,00 | 6,00 | 6,00 | 6,00 | 0,50 | 0,25 |
| 8 dB | 5,25 | 6,00 | 6,00 | 6,00 | 6,00 | 6,00 | 5,00 | 0,50 |
| 12 dB | 5,25 | 6,00 | 6,00 | 6,00 | 6,00 | 6,00 | 6,00 | 6,00 |
| 20 dB | 5,25 | 6,00 | 6,00 | 6,00 | 6,00 | 6,00 | 6,00 | 6,00 |

**Deteções espúrias por 6 tramas:**

| SNR | 0,3 | 0,4 | 0,5 | 0,6 | 0,7 | 0,8 | 0,9 | 0,95 |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 4 dB | 32,25 | 2,75 | 0,00 | 0,00 | 0,00 | 0,00 | 0,00 | 0,00 |
| 6 dB | 31,75 | 3,25 | 0,00 | 0,00 | 0,00 | 0,00 | 0,00 | 0,00 |
| 8 dB | 32,75 | 5,00 | 0,25 | 0,00 | 0,00 | 0,00 | 0,00 | 0,00 |
| 12 dB | 32,00 | 7,00 | 3,50 | 0,50 | 0,00 | 0,00 | 0,00 | 0,00 |
| 20 dB | 29,25 | 7,75 | 6,00 | 5,25 | 2,50 | 2,50 | 1,00 | 0,75 |

![Deteções e falsos positivos em função do threshold](../../results/w2_thresholds.png)

O que estes números mostram:

- **O limiar é um compromisso.** Descer para 0,3 deteta quase sempre, mas produz
  30 tags espúrias por 6 tramas: `c[n]` mantém-se acima de 0,3 depois do STF e,
  como cada nova deteção só exige `MIN_GAP` amostras desde a última, o mesmo
  preâmbulo gera várias tags (é a fragmentação já vista na Semana 1). Subir para
  0,9–0,95 corta os falsos positivos mas perde tramas: a 8 dB, 0,95 deteta 0,5
  de 6.
- **A zona robusta é 0,5–0,8.** Com 0,8 — o valor do `projeto.grc` — detetam-se
  6 de 6 tramas até 6 dB e 2,5 de 6 a 4 dB. A 12 dB ou mais, qualquer limiar
  entre 0,4 e 0,9 dá 6 de 6. As espúrias com 0,8 são 0 até 12 dB e 2,5 por 6
  tramas a 20 dB, onde os picos de `c[n]` no fim de cada trama passam o limiar.
- **As espúrias crescem com a SNR para limiares baixos** (0,5–0,6 passam de 0 a
  4–8 dB para 3,5–6 a 20 dB): com menos ruído, os picos de fim de trama deixam de
  ser mascarados. É o preço de baixar o limiar para ganhar deteções a baixa SNR.
- **`min_plateau` muda pouco.** A 12 dB e threshold 0,3, subir de 1 para 3 reduz
  as espúrias de 37,75 para 26,50 sem perder deteções; nos restantes pontos as
  três curvas coincidem. A sua função é filtrar picos isolados, não resolver o
  compromisso do limiar.
- **A posição da tag depende do limiar.** Como `c[n]` sobe ao longo de ~60
  amostras, o índice detetado desloca-se: +25 amostras com 0,3, +33 com 0,5, +57
  com 0,8 e +61 com 0,95 (medido numa trama limpa). As 3 amostras do patamar e as
  48 da janela (mais as 16 do atraso) explicam porque o valor com 0,8 é ≈ 57 e não
  64.

**Jitter do índice detetado** (amostras, face à posição de referência da trama limpa):

| SNR | 0,4 | 0,6 | 0,8 | 0,9 |
|---:|---:|---:|---:|---:|
| 4 dB | +16,8 | +15,7 | +42,2 | +58,0 |
| 8 dB | +7,5 | +10,4 | +3,9 | +38,7 |
| 12 dB | +1,5 | +3,4 | +1,5 | +2,6 |
| 20 dB | +0,1 | −0,3 | 0,0 | +0,4 |

Este jitter é a razão pela qual o `Sync Short` só pode dar um candidato: a tag
indica o início da janela de 240 amostras onde o `Sync Long` vai procurar o par de
picos. Um erro de 40 amostras a 4 dB é recuperável (a janela é maior do que isso),
mas mostra que o alinhamento fino não pode vir daqui.

### 4.1 O mesmo varrimento numa captura real

**Medido em 2026-12-03**, sobre os primeiros 4 M de amostras (200 ms: o lote `b0`
inteiro e 1,6 M do `b1`) dos 10 lotes do Pluto em 2,437 GHz com ganho 40 dB:

```bash
python3 scripts/plot_autocorr.py \
    --samples 'captures/pluto_2437MHz_20msps_b*.bin' \
    --threshold T --min-plateau MP --max-samples 4000000 --out /tmp/w2_T_MP
```

| `threshold` | patamares (mp=2) | patamares (mp=3) | `c` médio nos patamares | piso | máximo fora |
|---:|---:|---:|---:|---:|---:|
| 0,3 | 29 671 | 25 846 | 0,55 | 0,15 | 0,44 |
| 0,5 | 16 430 | 14 883 | 0,70 | 0,20 | 0,58 |
| 0,8 | 5 500 | 5 025 | 0,89 | 0,26 | 0,97 |
| 0,95 | 1 472 | 1 251 | 1,01 | 0,28 | 1,32 |

O que estes números mostram:

- **O limiar corta a contagem, mas a partir de um piso muito mais alto do que no
  modelo.** Com 0,8 são 5 500 patamares em 200 ms, um a cada 36 µs; a essa taxa a
  maioria não pode ser início de trama (um canal 6 ocupado tem da ordem de uma
  trama por milissegundo). O piso de 0,26 medido na Semana 1 explica-o: o limiar
  fica 2,6 σ acima do ruído, e o ruído entra como patamar.
- **Descer o limiar multiplica a contagem por 5,4** (0,3 contra 0,8), menos do que
  o fator ≈12 da simulação a 20 dB. São sinais diferentes: aqui há ruído de ADC,
  saturação e várias redes em 2,4 GHz.
- **`min_plateau` vale pouco**, como no modelo: de 2 para 3 a contagem cai 9–15 %
  nos quatro limiares.
- **`c[n]` passa de 1 em dados reais**: a 0,95 o máximo fora dos patamares é 1,32
  e o `c` médio nos patamares é 1,01. É a conclusão 4 da Semana 1 a acontecer
  numa captura do Pluto, não só no modelo.
- **A coluna "piso" não é comparável entre limiares.** É a média das amostras
  fora dos patamares, e o conjunto muda com o limiar: quando ele sobe, a cauda
  alta de `c[n]` passa a contar como piso. Entre linhas comparam-se as
  contagens, sempre sobre as mesmas 200 ms.

**Ainda sem contagem de tags.** Este varrimento mediu patamares, não tags do
bloco. Para a contagem comparável com as tabelas acima, o `plot_autocorr.py
--tags` replica os estados SEARCH/COPY (`min_plateau`, `MIN_GAP` = 480,
`MAX_SAMPLES` = 43 200) sobre o mesmo `c[n]`:

```bash
python3 scripts/plot_autocorr.py --samples 'captures/pluto_2437MHz_20msps_b*.bin' \
    --threshold 0.8 --min-plateau 2 --tags --max-samples 4000000
```

Numa captura do ar conta-se só o total de tags: não se sabe onde estão as tramas,
logo não há acertos nem espúrias para separar. Num loopback com as nossas tramas
o período é conhecido (1,16 ms) e o resultado é diretamente comparável com as
tabelas acima — é o passo que falta.

Cuidado com um detalhe: no `--tags` o `--min-plateau` tem o sentido do bloco (2 →
tag na 3ª amostra consecutiva acima do limiar); no varrimento de patamares o
mesmo argumento conta patamares de pelo menos N amostras.

## 5. Limitações do método e demonstração de um caso de falha

- **Deteções falsas.** O bloco procura repetição a uma distância de 16 amostras. Outros sinais periódicos podem apresentar autocorrelação elevada e satisfazer o mesmo critério do preâmbulo Wi-Fi.
- **Inícios de trama próximos.** A secção 2.2 do artigo descreve um recetor que pode perder a segunda trama enquanto copia a primeira. Na implementação estudada (`sync_short.cc`, revisão `ad0598e`), o bloco continua a procurar patamares durante a cópia, mas só aceita outro início após ter copiado mais de 480 amostras desde a última deteção. Um segundo patamar que termine dentro desse intervalo pode passar despercebido.
- **Comprimento máximo de cópia.** Após copiar 43 200 amostras desde a última deteção (2,16 ms a 20 MHz), o bloco regressa a `SEARCH`. Se a trama continuar para além desse ponto, a parte final pode ficar por encaminhar.

### Demonstração em simulação

Script: `scripts/w02_sync_short.py` (mesma execução).
Saídas: `results/w2_false_alarm.csv`, `results/w2_false_alarm.png`.

**Caso 1 — interferente periódico de 16 amostras.** Gera-se um sinal que repete
um bloco aleatório de 16 amostras durante 6 000 amostras. Não tem preâmbulo,
nem LTS, nem tramas: só a periodicidade que o `Sync Short` procura.

| Sinal | `c[n]` máximo | Tags `wifi_start` | Primeira tag |
|---|---:|---:|---:|
| periódico de 16 amostras | 1,00 | 13 | amostra 55 |
| burst de ruído com fim abrupto | **93 593** | 1 | amostra 5 048 |

O interferente periódico dá `c[n] ≈ 1` a partir da amostra 3 e produz 13 tags,
uma a cada ≈ 480 amostras (o `MIN_GAP`). Para o bloco, este sinal é
indistinguível de uma sequência de tramas: cada tag é um candidato, e um
`Sync Long` a jusante simplesmente não encontra o par de picos e descarta-o. O
custo é o tempo: enquanto está em `COPY`, o bloco só aceita outra deteção 480
amostras depois, portanto uma trama verdadeira que chegue nesse intervalo pode
ficar sem tag.

**Caso 2 — fim abrupto de um burst não periódico.** Um burst de ruído (sem
qualquer periodicidade) termina de repente. Como `c[n] = |a[n]|/p[n]` e
`p[n]` cai assim que a janela deixa de conter o burst, enquanto `|a[n]|` ainda
tem amostras do burst dentro da janela, o rácio dispara: `c[n]` chega a 9,4×10⁴
na amostra do fim do burst e o bloco deteta uma trama onde não há nenhuma.

Isto mostra duas coisas. Primeiro, `c[n]` **não é uma probabilidade nem está
limitado a 1** (é a conclusão 4 da Semana 1: `|a[n]| ≤ √(p[n]·p[n−16])`, e a
normalização usa só `p[n]`); qualquer transitório de energia atravessa qualquer
limiar. Segundo, o critério do bloco é puramente relativo — não olha à potência
absoluta, apesar de a entrada `abs` existir. Um limiar sobre `c[n]` sozinho não
distingue um preâmbulo de um interferente periódico ou de um corte de energia.

A confirmação vem sempre de jusante: o `Sync Long` exige um par de correlações do
LTS separadas de 63–65 amostras e o `frame_equalizer` exige que a paridade do
SIGNAL feche. É por isso que, no módulo, cada `wifi_start` é apenas um
*candidato* a início de trama.

## 6. Conclusão

Na Semana 1, observámos que a repetição do preâmbulo curto produz um patamar no coeficiente de autocorrelação `c[n]`. Nesta semana, a leitura do código mostrou como o Sync Short usa esse patamar para decidir quando encaminhar amostras para o Sync Long. Na configuração do projeto, três amostras consecutivas com `c[n] > 0,8` desencadeiam a deteção em `SEARCH`. O bloco marca então o possível início de trama com a tag `wifi_start` e aplica uma correção inicial do desvio de frequência.

A principal limitação deste critério é que outros sinais periódicos também podem produzir um patamar. Por isso, cada tag representa um candidato a início de trama.

Em simulação, o limiar revelou-se um compromisso assimétrico: 0,8 (o valor do
flowgraph) deteta 6 tramas em 6 até 6 dB e mantém as deteções espúrias abaixo de
uma por trama (2,5 em 6 tramas a 20 dB, vindas dos picos de `c[n]` no fim de cada
trama), mas descer para 0,3 multiplica as tags por trama sem ganhar tramas, e
subir para 0,9–0,95 perde tramas a baixa SNR. A demonstração de falha mostrou que um
interferente periódico de 16 amostras produz `c[n] ≈ 1` e 13 tags em 6 000
amostras, e que o fim abrupto de um burst leva `c[n]` a 9,4×10⁴. O critério é,
portanto, um indicador de que pode existir uma trama. O `Sync Long` procura
o treino longo para sincronizar os símbolos. A verificação de integridade da
trama ocorre no `decode_mac`, através do FCS.

Na captura do Pluto (secção 4.1) o limiar mostra o mesmo compromisso
qualitativo — 29 671 patamares a 0,3 contra 5 500 a 0,8 em 200 ms — mas a
contagem é dominada pela fragmentação e por um piso de ruído alto, e `c[n] > 1`
apareceu em dados reais (máximo 1,32 fora dos patamares a 0,95). Sem posições
verdadeiras das tramas numa captura do ar, só o loopback permite separar
acertos de espúrias.

### Pontos em aberto (para a Semana 3)

- **Estimativa do desvio de frequência.** O Sync Short guarda em `wifi_start` a rotação estimada em radianos por amostra. Se introduzirmos um desvio de frequência conhecido na mesma captura, de quanto muda essa estimativa? Comparar a tag da mesma trama antes e depois de introduzir o desvio, convertendo a diferença para hertz com `Fs/(2π)`.
- **Entrada atrasada do Sync Long.** Uma entrada recebe a saída do Sync Short diretamente. A outra recebe as mesmas amostras com um atraso de 240 amostras (12 µs a 20 MHz). Que amostras ficam disponíveis neste segundo ramo quando o Sync Long localiza o preâmbulo longo? Seguir os dois ramos no código e verificar como uma alteração do atraso afeta o alinhamento dos símbolos.

## 7. Problemas e soluções

- **O modelo só tinha o estado `SEARCH`.** A primeira versão do varrimento usava
  `wifi_sim.sync_short` e contava 228 deteções para 6 tramas a 20 dB, porque depois
  de cada tag o modelo recomeça a contar como se fosse outra trama. O bloco real
  não faz isso: em `COPY` só aceita uma trama nova após `MIN_GAP = 480` amostras
  (`sync_short.cc:105`). Replicou-se a regra (e o regresso a `SEARCH` ao fim de
  `MAX_SAMPLES = 43 200`) e o número passou a ser compatível com o mecanismo
  descrito na Semana 1.
- **A métrica de acerto dependia do limiar.** Comparar o índice detetado com
  `início + 57` dava "erro" a qualquer limiar abaixo de 0,8, porque com 0,3 a tag
  cai em `início + 25`. A referência passou a ser medida por limiar (numa trama
  limpa) e o acerto passou a ser atribuído à janela do STF, o que separa jitter de
  falso positivo.
- **Espúrias a 20 dB mesmo com 0,8 (1,5 por 6 tramas).** Vêm dos picos de `c[n]` no
  fim de cada trama, onde o rácio passa de 1 (Semana 1, conclusão 4). Com SNR alto
  o piso de ruído é baixo e o pico de fim de trama passa o limiar.

## 8. Ficheiros

- Script: `scripts/w02_sync_short.py`
- Captura real (secção 4.1): `scripts/plot_autocorr.py --tags`
- Figuras e dados: `results/w2_thresholds.{png,csv}`, `results/w2_false_alarm.{png,csv}`
- Código do módulo citado: `lib/sync_short.cc` (linhas 25-26, 74-90, 99-125, 143-146)

## Checklist

- [x] Explicar `threshold` e `min_plateau` no código.
- [x] Varrer os limiares e medir deteções e falsos positivos.
- [x] Demonstrar um caso de falha (interferente periódico e fim de burst).
- [x] Varrer o limiar sobre a captura do Pluto, 200 ms (secção 4.1) — patamares.
- [ ] Contar os tags sobre a captura real (`plot_autocorr.py --tags`) e no loopback,
      onde se conhecem as tramas: comparar acertos e espúrias com as tabelas (§4).
- [ ] Comparar o número de tags com o `Tag Debug` do bloco (`projeto.grc`).

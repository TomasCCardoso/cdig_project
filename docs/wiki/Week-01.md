# Semana 1 — Deteção de trama: autocorrelação e potência (Secção 2.2)


## 1. Objetivos

- Rever os parâmetros do sistema OFDM 802.11a.
- Identificar no flowgraph os blocos que calculam a autocorrelação e a potência.
- Obter um gráfico equivalente à Fig. 2 do paper (coeficiente de autocorrelação `c[n]` durante a receção de uma trama).
- Explorar o efeito da janela `N_win` em `c[n]`.

## 2. Parâmetros do 802.11a (OFDM, 20 MHz)

| Parâmetro | Valor |
|---|---|
| Largura de banda do canal | 20 MHz |
| Taxa de amostragem | 20 Msps |
| Tamanho da FFT/IFFT | 64 pontos |
| Espaçamento entre subportadoras | 20 MHz / 64 = **312,5 kHz** |
| Subportadoras usadas | 52 = **48 de dados + 4 pilotos** (pilotos nos índices ±7 e ±21) |
| Subportadoras não usadas | 12 = DC (índice 0) + 11 de guarda (−32…−27 e +27…+31) |
| Duração do símbolo OFDM | 4 µs (3,2 µs úteis + 0,8 µs de prefixo cíclico) |
| Comprimento do símbolo | 80 amostras (64 úteis + 16 de prefixo cíclico) |
| Preâmbulo curto (STS) | padrão de 16 amostras repetido 10×: **160 amostras = 8 µs** |
| Preâmbulo longo (LTS) | 32 amostras de GI + 2×64 = **160 amostras = 8 µs** |
| Preâmbulo total | 320 amostras = 16 µs |

**Porque há subportadoras não usadas?** As de guarda, nas extremidades do espetro, dão margem para a transição dos filtros e reduzem a interferência para canais adjacentes. A DC não é usada porque os recetores de conversão direta têm *offset* de DC e fugas do oscilador local nessa frequência.

## 3. Blocos do flowgraph

Mapeamento entre as equações do paper e os blocos do GNU Radio (`flowgraphs/projeto.grc`):

| Equação | Blocos |
|---|---|
| Autocorrelação `a[n]` (eq. 1) | `Delay 16` → `Complex Conjugate` → `Multiply` (com o sinal sem atraso) → `Decimating FIR` com taps `[1]*window_size` (soma móvel) |
| Módulo `\|a[n]\|` | `Complex to Mag` |
| Potência `p[n]` (eq. 2) | `Complex to Mag^2` → `Decimating FIR` com taps `[1]*window_size` |
| Coeficiente `c[n]` (eq. 3) | `Divide` (`\|a[n]\|` / `p[n]`), ligado à entrada `cor` do `WiFi Sync Short` |

O atraso de 16 amostras corresponde ao período do padrão do preâmbulo curto. `window_size` = 48 (valor sugerido no paper).

**Tags (secção 2.1).** As tags são a forma de o módulo transportar metadados de amostra para amostra. Confirmado no código de `master`:

| Tag | Bloco que a cria | Linha | Valor |
|---|---|---|---|
| `wifi_start` | `sync_short` (em `SEARCH` e em `COPY`) | `sync_short.cc:143-146` | `arg(a[n])/16` — CFO grosseiro em rad/amostra |
| `wifi_start` | `sync_long` (em `COPY`, quando `rel == 0`) | `sync_long.cc:131-136` | `d_freq_offset_short − d_freq_offset` — resíduo, em rad/amostra |
| `frame bytes`, `encoding`, `snr`, `beta`, `frequency offset`, `nominal frequency`, `csi` | `frame_equalizer`, só quando o SIGNAL descodifica | `frame_equalizer_impl.cc:220-244` | no símbolo do SIGNAL, em `nitems_written(0)+o` |
| `packet_len`, `psdu_len`, `encoding` | `mapper` (lado TX) | `mapper_impl.cc:133-144` | no início da trama transmitida |

Notas:

- A tag `wifi_start` do `Sync Short` e a do `Sync Long` têm o mesmo nome mas valores diferentes: a primeira é uma estimativa absoluta do CFO, a segunda é o que falta corrigir depois de o `Sync Long` medir o desvio com o LTS. É essa segunda que o `frame_equalizer` usa como `epsilon0`.
- `decode_mac` **lê** `frame bytes` e `encoding` da stream (`decode_mac.cc:78-84`) em vez de os criar: são as tags do `frame_equalizer` que lhe dizem quantos símbolos ler.
- O valor da tag é um `pmt`; no `Tag Debug` aparece o tipo e o valor, e a coluna da amostra é o índice em que o bloco a inseriu — para o `frame_equalizer`, o primeiro símbolo de dados depois do SIGNAL.

## 4. Alterações ao flowgraph e metodologia

1. O bloco `Throttle` estava a 200 kS/s com `samp_rate` = 20 MHz; foi corrigido para `samp_rate`.
2. Foi acrescentado um `File Sink` (float) à saída do `Divide`, a gravar `results/c_gr.bin`.
3. O modelo de `c[n]` foi reproduzido em NumPy (`scripts/plot_autocorr.py`), o que permite varrer `N_win` sem voltar a correr o GNU Radio.
4. O modelo NumPy foi validado contra a saída real do GNU Radio.

Captura usada: `Sample1_20MHz_Channel36.bin` (Moodle), 5,18 GHz. Analisado o primeiro segundo (20 M de amostras).

Para reproduzir:

```bash
python3 scripts/plot_autocorr.py \
    --samples captures/Sample1_20MHz_Channel36.bin \
    --gr-output results/c_gr.bin
```

## 5. Resultados

### 5.1 Validação do modelo NumPy

![Validação](../../results/w1_validation.png)

O erro médio absoluto entre o `c[n]` do NumPy e o do GNU Radio é **2,9×10⁻⁸**, com desfasamento de **0 amostras**. O modelo NumPy reproduz o flowgraph, por isso as figuras e estatísticas seguintes (incluindo o varrimento de `N_win`) são representativas do que o GNU Radio calcula.

### 5.2 Comportamento de c[n] numa trama (equivalente à Fig. 2)

![Zoom na primeira trama](../../results/w1_c_zoom.png)

Com `N_win` = 48, na primeira trama detetada:

- `|a[n]|` e `p[n]` sobem em conjunto (a partir da amostra ≈ 12 050) e `c[n]` sobe de ≈ 0,05 até ≈ 0,98. O patamar de ≈ 0,98 mantém-se entre as amostras ≈ 12 130 e ≈ 12 280.
- A subida demora cerca de 60 amostras (≈ 3 µs). Isto é coerente com o esperado: o primeiro produto `s[n]·s*[n−16]` com sinal só aparece 16 amostras depois do início da trama, e a janela de 48 amostras demora mais 48 amostras a encher.
- Depois do patamar, `c[n]` desce mas mantém-se entre ≈ 0,7 e ≈ 1,0 durante várias centenas de amostras (ver pontos em aberto na secção 6).

### 5.3 Efeito de N_win

![Varrimento de N_win](../../results/w1_window_sweep.png)

Estatísticas sobre 1 s da captura do **Moodle** (5,18 GHz), com threshold 0,8 e patamar = pelo menos 3 amostras consecutivas acima do threshold (`results/w1_window_stats.csv`):

| N_win | nº de patamares | largura média (amostras) | `c` médio nos patamares | `c` médio fora dos patamares | desvio-padrão fora | máximo fora |
|---:|---:|---:|---:|---:|---:|---:|
| 8 | 266 900 | 9,0 | 1,20 | 0,34 | 0,20 | 6,89 |
| 16 | 95 690 | 14,4 | 1,04 | 0,26 | 0,17 | 2,33 |
| 32 | 24 607 | 23,7 | 0,94 | 0,19 | 0,14 | 3,34 |
| 48 | 12 531 | 28,7 | 0,92 | 0,16 | 0,13 | 2,17 |
| 96 | 2 575 | 59,6 | 0,91 | 0,13 | 0,11 | 2,93 |
| 192 | 624 | 168,9 | 0,90 | 0,10 | 0,10 | 2,08 |

Observações (lidas do gráfico, valores aproximados):

- **Latência de subida.** `c[n]` cruza 0,8 mais cedo com janelas pequenas: ≈ 12 095 (N=8), ≈ 12 100 (N=16), ≈ 12 108 (N=32), ≈ 12 115 (N=48) e ≈ 12 130–12 135 (N=96 e 192). A janela maior atrasa a deteção.
- **Ruído antes da trama.** Antes do início da trama, `N_win` = 8 e 16 têm picos de ≈ 0,5–0,65, enquanto 48, 96 e 192 ficam abaixo de ≈ 0,15. Janelas pequenas são mais ruidosas.
- **Fragmentação.** Com janelas pequenas, `c[n]` oscila muito dentro e depois do preâmbulo, com quedas até ≈ 0,6 que atravessam o threshold. Uma mesma trama gera vários patamares curtos (largura média de 9 amostras para N=8).
- **Janelas grandes.** Com `N_win` = 192 (maior que as 160 amostras do STS), `c[n]` sobe muito devagar e nunca tem um patamar nítido.

### 5.4 Vista global

![Vista global do primeiro segundo](../../results/w1_c_overview.png)

Esta figura satura: com 12 531 patamares em 1 s, não é possível distinguir tramas individuais. Nota: a figura usa *max-pooling* (máximo em blocos de 1 000 amostras), o que eleva visualmente o piso; o piso real é o da tabela (`c` médio fora dos patamares ≈ 0,16 para N=48).

### 5.5 Captura própria do ADALM-PLUTO (2,4 GHz, canal 6)

A mesma cadeia, agora sobre amostras gravadas com o Pluto em vez da captura do
Moodle. Material e parâmetros da aquisição. [Guia do Pluto](Pluto.md#6-procedimento-b--um-ap-real-no-canal-36)

| Parâmetro | Valor |
|---|---|
| Frequência | 2,437 GHz (canal 6) |
| Taxa / banda | 20 MSPS / 20 MHz |
| Ganho do RX | 40 dB (manual) |
| Capturas | 10 × 2,4 M amostras = 120 ms cada, por USB (`usb:1.6.5`) |
| Antena | as da caixa (824–894 MHz e 1710–2170 MHz, **não cobrem 2,4 GHz**) |
| Analisado | os primeiros 20 M de amostras (~1 s): 8 lotes completos e 0,8 M do nono; o décimo não entra |

```bash
python3 scripts/pluto_capture.py --repeat 10 --samples 2400000 --gain 40 --uri usb:1.6.5
python3 scripts/plot_autocorr.py --samples 'captures/pluto_2437MHz_20msps_b*.bin' --out results/pluto
```

O `--out` não é opcional: os ficheiros têm o mesmo nome dos da captura do Moodle,
por isso sem ele o script escreve em `results/` e **substitui-os** (foi o que
aconteceu no commit `cd65489`; os do Moodle foram repostos a partir de
`5eeab3a`).

![Vista global da captura do Pluto](../../results/pluto/w1_c_overview.png)
![Zoom na primeira trama da captura do Pluto](../../results/pluto/w1_c_zoom.png)
![Varrimento de N_win na captura do Pluto](../../results/pluto/w1_window_sweep.png)

Estatísticas sobre 1 s, mesmos parâmetros (threshold 0,8, patamar = pelo menos
3 amostras consecutivas; `results/pluto/w1_window_stats.csv`):

| N_win | nº de patamares | largura média (amostras) | `c` médio nos patamares | `c` médio fora dos patamares | desvio-padrão fora | máximo fora |
|---:|---:|---:|---:|---:|---:|---:|
| 8 | 278 151 | 12,9 | 1,01 | 0,42 | 0,21 | 3,09 |
| 16 | 149 112 | 17,2 | 0,94 | 0,35 | 0,20 | 1,91 |
| 32 | 56 018 | 25,5 | 0,90 | 0,30 | 0,20 | 1,41 |
| 48 | 29 563 | 33,1 | 0,90 | 0,27 | 0,20 | 1,66 |
| 96 | 8 217 | 64,0 | 0,89 | 0,24 | 0,19 | 1,42 |
| 192 | 3 008 | 107,3 | 0,87 | 0,21 | 0,18 | 0,99 |

Comparação direta com a captura do Moodle, para `N_win` = 48:

| | Moodle (5,18 GHz) | Pluto (2,437 GHz) |
|---|---:|---:|
| nº de patamares | 12 531 | 29 563 |
| largura média (amostras) | 28,7 | 33,1 |
| `c` médio nos patamares | 0,92 | 0,90 |
| `c` médio fora dos patamares | 0,16 | 0,27 |
| desvio-padrão fora | 0,13 | 0,20 |
| máximo fora | 2,17 | 1,66 |

Leitura dos resultados (as curvas são lidas do gráfico, valores aproximados):

- **Há tráfego OFDM no canal 6.** O `c[n]` sobe de ≈ 0,05 para ≈ 0,8 cerca de 60
  amostras (3 µs) depois do início de uma trama e mantém-se entre ≈ 0,55 e 0,75
  durante ≈ 390 amostras (≈ 20 µs) antes de descer. É a mesma assinatura do
  preâmbulo curto da captura do Moodle (secção 5.2), agora com uma antena que
  nem sequer está sintonizada no canal: o Pluto apanha as redes vizinhas.
- **O piso é mais alto.** `c` fora dos patamares passa de ≈ 0,16 (Moodle) para
  ≈ 0,27, com desvio-padrão de 0,20 em vez de 0,13. O limiar 0,8 fica a 2,6 σ
  desse piso (no Moodle ficava a 4,9 σ), por isso os 29 563 patamares incluem
  muito mais falsos positivos do que a contagem sugere — e a média nos
  patamares (0,90) sai inflada pelos picos de ruído acima de 1, enquanto o
  patamar verdadeiro da trama, no zoom, anda nos 0,6–0,75.
- **Contribui para o piso:** o ganho de 40 dB (4 dos 10 lotes saturaram o ADC,
  0,08–0,17 % das amostras — ver [Pluto §10](Pluto.md#10-limitações)), o ruído
  do próprio ADC e um canal 2,4 GHz cheio.
- **O patamar é mais baixo e irregular do que no loopback** (0,98), como se
  espera de um transmissor independente: CFO, erro de relógio e multipercurso
  da sala estragam a repetição exata de 16 amostras.
- **O efeito de `N_win` mantém-se** (conclusão 2): 8 é ruidoso e fragmenta
  (278 151 patamares de 12,9 amostras), 192 sobe devagar e nunca chega a 0,8
  nesta captura; 48 continua a ser o equilíbrio. A descida do número de
  patamares com `N_win` é mais suave do que no Moodle (93× de 8 para 192, contra
  428×), coerente com um piso mais alto.
- **O patamar longo continua por explicar.** Aqui dura ≈ 390 amostras, muito
  mais do que as 160 do STS; é o mesmo ponto em aberto da secção 6, agora também
  observado fora do Moodle.

O que falta para fechar o ciclo: repetir com **antena de 2,4 GHz** e `--gain 30`
(o piso deve descer e o número de patamares com ele), varrer o limiar
(`--threshold 0.5`, `0.9`) e, por fim, passar uma destas capturas pelo
`projeto.grc` para ver quantas tramas chegam ao `.pcap`.

## 6. Conclusões

1. **A deteção por autocorrelação funciona.** Com lag 16 e `N_win` = 48, `c[n]` passa de ≈ 0,05 (ruído) para ≈ 0,98 (patamar) quando começa a trama, como na Fig. 2 do paper.
2. **A escolha de `N_win` é um compromisso.** Janelas pequenas (8, 16) respondem mais cedo mas são ruidosas e fragmentam o patamar; janelas grandes (96, 192) são mais suaves mas atrasam a deteção e deixam de ter patamar nítido quando se aproximam das 160 amostras do STS. `N_win` = 48 dá um bom equilíbrio: patamar quase em 1, piso baixo (≈ 0,16) e latência ≈ 65 amostras.
3. **O número de patamares não é o número de tramas.** O número de patamares desce quase em proporção inversa a `N_win`: o mesmo sinal produz 266 900 patamares com N=8 e 624 com N=192. Por isso, parte das deteções é fragmentação do mesmo preâmbulo ou falsos positivos.
4. **`c[n]` pode ser maior que 1.** O máximo fora dos patamares chega a 2–7 e a média nos patamares é > 1 para N=8. Isto acontece porque, pela desigualdade de Cauchy–Schwarz, `|a[n]| ≤ √(p[n]·p[n−16])`, e `c[n]` é normalizado apenas por `p[n]`. Quando a energia da janela atual é menor que a da janela 16 amostras antes, o rácio pode passar de 1. **Implicação:** um threshold sobre `c[n]` não é imune a transitórios de energia. Isto liga-se à Semana 2 e à entrada `abs` do `Sync Short`.
5. **Validação.** O modelo NumPy coincide com o flowgraph (erro 2,9×10⁻⁸), o que permite explorar parâmetros fora do GNU Radio.
6. **A captura própria confirma as conclusões 1–4** (secção 5.5), com duas
diferenças que vêm do recetor e não do método: piso de ruído 1,7× mais alto
(0,27 contra 0,16) e patamar mais baixo e irregular (0,6–0,75 no zoom), porque
agora o transmissor é independente (CFO, relógio, multipercurso) e o ganho de
40 dB já satura o ADC em 4 dos 10 lotes. O limiar 0,8 deixa de estar folgado
(2,6 σ acima do piso) e a contagem de patamares passa a sobrestimar ainda mais
o número de tramas.

### Pontos em aberto (para Semanas 2 e 3)

- **Duração do patamar.** Com N=48 esperava-se que `c[n]` ficasse perto de 1 até cerca de `início + 160` (fim do STS) e decaísse nas ≈ 48 amostras seguintes. Nos dados, o patamar de ≈ 0,98 estende-se até ≈ 12 280, e `c[n]` mantém-se acima de ≈ 0,8 até ≈ 12 370–12 390, ou seja, cerca de 320 amostras depois do início da subida (≈ STS + LTS). Hipóteses a testar: (a) a captura tem filtragem que suaviza o sinal e alarga a correlação; (b) o LTS tem correlação com lag 16 maior do que se assumiu; (c) o início real da trama é outro. Para testar: plotar `|s[n]|` na trama e calcular a autocorrelação com lag 64.
- **Número de tramas.** Quantas tramas reais há no primeiro segundo? Ver com o resto da cadeia (SIGNAL e MAC) quantas são descodificadas.
- **Máximos acima de 1** (conclusão 4): confirmar a explicação medindo `p[n]/p[n−16]` nos instantes em que `c[n] > 1`.

## 7. Problemas e soluções

- **"Nenhum patamar encontrado" (o script avisa).** Ou o `--threshold` está alto
  demais para o piso da captura, ou o ficheiro não é `complex64`. Um `.bin` de 16
  bits (`short`, como o `cs16` do Pluto) lido como complexo dá ruído sem
  estrutura: converte-o primeiro.
- **`c[n]` quase sempre a 1, mesmo no silêncio.** A captura não é de 20 MSPS. O
  lag de 16 amostras e a janela assumem a numeração do 802.11a a 20 MHz; a outra
  taxa o coeficiente deixa de ter significado.
- **`c[n]` maior do que 1.** Não é erro: a normalização é só por `p[n]`, e pela
  desigualdade de Cauchy–Schwarz o rácio passa de 1 quando a energia da janela
  atual é menor do que a de 16 amostras antes (conclusão 4).
- **A vista global aparece toda em cima.** É o *max-pooling* da secção 5.4: a
  figura mostra o máximo de cada 1 000 amostras. O piso real lê-se na tabela e no
  `results/w1_window_stats.csv`.
- **O `Throttle` a 200 kS/s.** Foi o primeiro problema encontrado (secção 4): o
  flowgraph corria a 1 % da taxa e a janela temporal do gráfico não era a da
  captura. Tem de estar a `samp_rate`.
- **A validação NumPy vs GNU Radio aparece desfasada.** As somas móveis são
  filtros causais e o `File Sink` grava a sequência tal como sai do `Divide`; por
  isso o script procura o desfasamento em ±64 amostras antes de calcular o erro,
  em vez de assumir zero (nesta captura deu 0).
- **Milhares de patamares numa captura do ar.** Não são milhares de tramas: com
  um piso alto (ganho a mais, canal cheio), o limiar 0,8 fica a poucos desvios-
padrão do ruído e cada pico conta como patamar. Vê a secção 5.5 e baixa o
  ganho antes de comparar contagens.
- **Só aparece 1 s de captura.** O `--max-samples` vale 20 M por omissão (1 s a 20
  MSPS, 160 MB em memória). Aumentar exige RAM; para a estatística de patamares,
  1 s já chega.
- **O patamar dura mais do que o STS + LTS.** Continua em aberto — as hipóteses
  estão na secção 6.

## 8. Checklist da Semana 1 (guia)

- [x] Parâmetros do 802.11a
- [x] Blocos de autocorrelação e potência identificados
- [x] Gráfico equivalente à Fig. 2
- [x] Efeito de `N_win` explorado
- [x] Tags da secção 2.1 (confirmar no código)
- [x] Repetir com uma captura própria (ADALM-PLUTO) e comparar o piso de ruído e o
      número de tramas — feito com 10 lotes em 2,437 GHz (secção 5.5); falta
      repetir com antena de 2,4 GHz e `--gain 30`, ver [Pluto](Pluto.md#semana-1)

## 9. Ficheiros

- Script: `scripts/plot_autocorr.py`
- Flowgraph: `flowgraphs/projeto.grc`, `flowgraphs/projeto.py`
- Figuras e estatísticas: `results/w1_*.png`, `results/w1_window_stats.csv`
- Capturas próprias: `scripts/pluto_capture.py` e [Pluto](Pluto.md#semana-1)
- Captura do Pluto (secção 5.5): `results/pluto/w1_*.png`, `results/pluto/w1_window_stats.csv`

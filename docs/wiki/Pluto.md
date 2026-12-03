# Capturas com o ADALM-PLUTO

Como gravar as tuas próprias amostras IQ com o Pluto e usá-las nos scripts e
flowgraphs do projeto, semana a semana. As capturas do Moodle
(`Sample1_20MHz_Channel36.bin`) deixam de ser a única fonte: passas a poder
gravar o que quiseres, incluindo tramas 802.11a geradas por nós, com FCS
conhecido.

O que já existe no repositório e é usado aqui:

| Peça | Para que serve |
|---|---|
| [`scripts/pluto_capture.py`](../../scripts/pluto_capture.py) | grava a captura em `complex64` a 20 MSPS, diagnostica-a e (opcional) transmite as nossas tramas em loopback |
| [`scripts/plot_autocorr.py`](../../scripts/plot_autocorr.py) | Semana 1 e 2 sobre uma captura real: `c[n]`, patamares, varrimento de `N_win` e do limiar |
| [`flowgraphs/pluto_rx.grc`](../../flowgraphs/pluto_rx.grc) | captura com o bloco `PlutoSDR Source` do GNU Radio, a 20 MHz e 2,4 GHz (ou 5,18) |
| [`flowgraphs/projeto.grc`](../../flowgraphs/projeto.grc) | a cadeia completa do módulo sobre uma captura (Tag Debug + tramas no socket) |

## 1. O que o Pluto permite — e o que não permite

| Parâmetro | Valor | Consequência para este projeto |
|---|---|---|
| Transceiver | AD9363, 1 TX + 1 RX | um só rádio; TX e RX ao mesmo tempo (full duplex) |
| Gama de RF | 325 MHz – 3,8 GHz | 5180 MHz (canal 36) fica **fora** no firmware de origem: o LO recusa-o com `EINVAL`. Só entra com a gama alargada (70 MHz–6 GHz). Confirma com `iio_attr -u <uri> -c ad9361-phy RX_LO frequency_available` |
| Banda instantânea | até 20 MHz | 20 MSPS é o máximo **e** é exatamente o que o 802.11a pede |
| Taxa de amostragem | 61,44 MSPS – 65,1 kSPS | 20 MSPS é possível no ADC |
| Resolução | 12 bits (ADC e DAC) | fundo de escala ±2047; a conversão do script divide por 2048 |
| Interface | USB 2.0 | **é aqui que dói**: a Analog Devices só garante ~4 MSPS sem amostras perdidas |
| Antenas da caixa | 824–894 MHz e 1710–2170 MHz | **não cobrem 2,4 nem 5 GHz**: para o ar precisas de uma antena Wi-Fi de 5 GHz |

Três consequências práticas que valem mais do que qualquer teoria:

1. **A 20 MSPS vais perder amostras.** O USB 2.0 não aguenta 80 MB/s. Capturas
   curtas (2 ms = 40 000 amostras) são fiáveis; capturas de 20 ms já trazem
   descontinuidades. Por isso o script está feito para **repetir capturas
   curtas** (`--repeat`) em vez de gravar um segundo seguido.
2. **O cabo SMA que vem na caixa é o teu melhor amigo.** Com um atenuador de
   30 dB entre TX e RX tens uma captura garantida, sem antenas, sem AP, sem
   licenças e sem interferir com ninguém — e sabes exatamente o que estás a
   receber (as nossas tramas, com FCS conhecido).
3. **A 5,18 GHz o balun do Pluto perde.** Se fores para o ar, conta com menos
   sensibilidade do que a 2,4 GHz: ganho de RX alto e uma antena de 5 GHz.

## 2. Instalar e verificar

A biblioteca do sistema é a que fala com o Pluto; o Python dos scripts vive num
ambiente próprio (nunca `sudo pip`: no Ubuntu 24.04 o Python do sistema recusa
instalações fora de um venv).

```bash
sudo apt install libiio-utils libiio0        # iio_info, iio_attr, libiio

cd ~/cdig_project                            # a raiz do projeto
python3 -m venv .venv                        # o repositório ignora .venv/ (não é .env)
source .venv/bin/activate                    # o prompt passa a mostrar (.venv)
pip install --upgrade pip
pip install pyadi-iio "pylibiio<1" numpy matplotlib pyyaml
```

O `"pylibiio<1"` é de propósito: o `pyadi-iio` pede `pylibiio >= 0.25` e o `pip`
escolheria a 1.x, que **exige libiio 1.x** — e o Ubuntu 24.04 traz a 0.26 (v0).
Sem o pin o erro é:

```text
FileNotFoundError: [Errno 2] libiio version 1.x required, found version 0
```

Se já instalaste sem o pin, basta `pip install "pylibiio<1"`.

O `pyadi-iio` declara `pylibiio` como dependência e o `pip` instala os dois; o
que tem de existir à parte é a libiio do sistema (`libiio0`). Com o ambiente
ativo:

```bash
python3 -c "import adi, iio; print(adi.__version__)"   # confirma o pyadi-iio
iio_info -s                                            # lista os Pluto e o URI
python3 scripts/pluto_capture.py --info                # o mesmo, pela API que usamos
```

Se aparecer `erro: falta o pyadi-iio`, o `python3` que está a correr o script não
é o do `.venv`: confirma que o prompt mostra `(.venv)` (reabre o terminal e
repete o `source .venv/bin/activate`).

O URI por omissão é `ip:192.168.2.1` (a placa de rede virtual do Pluto). Se
preferires USB direto, usa `--uri usb:` (ou `iio_info -s` para ver o URI
concreto). Se o `--info` falhar: cabo, `dmesg | tail`, e confirmar que a
interface `192.168.2.x` existe.

## 3. O formato que os scripts esperam

Tudo o que está no projeto assume **20 MSPS, `complex64` intercalado (I,Q em
float32), um ficheiro por captura**, como o `File Sink` do GNU Radio escreve:

| Quem lê | O que espera |
|---|---|
| `plot_autocorr.py --samples` | `complex64`, 20 MSPS, qualquer duração; aceita um ficheiro, vários, uma pasta ou um padrão (`'captures/…_b*.bin'`) |
| `projeto.grc` → `File Source` | `complex64`, 20 MSPS (muda o caminho do bloco) |
| `wifi_sim.py` | não lê ficheiros: gera as tramas ele próprio |

O `pluto_capture.py` grava `captures/pluto_<tag>.bin` já nesse formato,
normalizado a ±1 (divide as contagens do ADC por 2048). A amplitude absoluta
não importa: `c[n]` é um rácio e o módulo normaliza por si.

Se preferires gravar com o `iio_readdev` ou com um `File Sink` em `short`
(`cs16`, int16 intercalado), converte depois:

```bash
python3 scripts/pluto_capture.py --from-cs16 /tmp/pluto.cs16 -o captures/pluto_2437MHz.bin
```

Tamanhos: 2 ms = 40 000 amostras = 320 kB; 1 s = 20 M amostras = 160 MB. Os
`.bin` de `captures/` estão no `.gitignore` — não vão para o Git.

## 4. As três maneiras de gravar

| | A. Loopback (recomendada para começar) | B. AP real em 5 GHz | C. AP real em 2,4 GHz |
|---|---|---|---|
| Material | cabo SMA + atenuador 30 dB | antena de 5 GHz | antena de 2,4 GHz |
| O que recebes | **as nossas tramas**, 802.11a puro | tráfego de um AP (802.11a/n) | tráfego 802.11g (mesmo PHY OFDM) |
| Sabes os bytes? | sim: PSDU, LENGTH e FCS | não | não |
| CFO | o que tu impuseres (`--tx-freq`) | dezenas de kHz (cristal do AP) | dezenas de kHz |
| Erro de relógio | ~0 (mesmo cristal) | ppm reais do AP | ppm reais do AP |
| Multipersurso | não (cabo) | sim (a sala) | sim |
| Dificuldade | baixa | média | baixa |
| Serve para | Semanas 1, 2, 3, 5, 7 | Semanas 4, 6, 7 | alternativa às B |

Nota sobre a C: o 802.11g usa exatamente o mesmo PHY OFDM do 802.11a (mesma
STF, LTS, SIGNAL e taxas de 6 a 54 Mbit/s). O que muda é a banda. Se o AP
estiver em modo misto n/ac, a trama tem preâmbulo legacy e o módulo descodifica
a parte legacy; para teres tramas limpas, põe o AP em **802.11g only** (ou usa
um router antigo).

## 5. Procedimento A — loopback com as nossas tramas

0. **Sem atenuador à mão?** Não é preciso para o primeiro teste: o AD9363 tem
   loopback interno. Com `--loopback digital` as amostras do TX voltam ao RX
   dentro do chip, sem RF nenhuma e sem risco — é o caminho mais rápido para
   confirmar que a cadeia toda funciona (e o canal fica perfeito: sem ruído,
   sem CFO, sem multipercurso).

   ```bash
   python3 scripts/pluto_capture.py --tx-loopback --loopback digital --repeat 2
   ```

   Grava `captures/pluto_2437MHz_20msps_loopdigital_b0.bin` (o nome inclui o modo:
   um loopback não toca nas capturas do ar).

1. **Liga o hardware**: `TX` → cabo SMA → atenuador de 30 dB → `RX`. Sem
   atenuador, não ligues: o TX pode chegar a +7 dBm e o RX não gosta.
2. **Grava** (o script transmite em cíclico e recebe ao mesmo tempo):

   ```bash
   python3 scripts/pluto_capture.py --tx-loopback --repeat 5 --gain 30
   ```

   Saída esperada (os números variam):

   ```
      RX: 2.4370 GHz, 20 MSps, bw 20 MHz, ganho 30 dB, buffer 40000 amostras
   TX: BPSK_1_2, PSDU 100 B, FCS 9b70d4f8, periodo 23200 amostras (1.16 ms), CFO +0.0 kHz
       (loopback: TX→atenuador→RX; nunca ligues os dois sem atenuador)
   [b0] 40000 amostras (2.00 ms @ 20 Msps)
     pico=0.4xx  rms=0.0xx  saturado=0.00%  DC=...
     |x| médio: primeiro décimo=...  último décimo=...
     -> captures/pluto_2437MHz_20msps_loop_b0.bin  (0.32 MB, complex64)
   ```

   O `_loop` no nome não é decorativo: o modo de loopback faz parte do nome por
   omissão (`_loop` com cabo, `_loopdigital` com o loopback interno), para que um
   loopback nunca grave por cima das capturas do ar (`pluto_2437MHz_20msps_b0.bin`).

3. **Confirma que a trama está lá**:

   ```bash
   python3 scripts/plot_autocorr.py --samples captures/pluto_2437MHz_20msps_loop_b0.bin \
       --out results/pluto
   ```

   Deves ver `n_plateaus` ≥ 1 e um patamar de `c[n]` perto de 0,9.

O que o script transmite: uma trama `make_frame(psdu_len=100, BPSK_1_2,
with_fcs=True)` — 3200 amostras (160 µs), com o padrão de payload
`(i*37+11) mod 256` e FCS `9b70d4f8` — seguida de silêncio (`--gap-ms`, 1 ms).
O período é 1,16 ms, por isso uma captura de 2 ms contém uma ou duas tramas.

Ajustes úteis:

| Opção | Efeito |
|---|---|
| `--gain` | ganho do RX; se aparecer `aviso: ... ADC saturado`, baixa |
| `--tx-gain` | -90…0 dB; com 30 dB de atenuador, -20 dB é confortável |
| `--tx-amplitude` | pico do TX em fração do fundo de escala (0,2 = -14 dBFS) |
| `--psdu-len` | LENGTH da trama (100, 500, 1500) |
| `--encoding` | `BPSK_1_2`, `QPSK_1_2`, `16QAM_1_2`, … (as oito do projeto) |
| `--tx-freq` | LO do TX diferente do RX: cria um CFO controlado (Semana 3 e 5) |
| `--repeat` | nº de capturas seguidas (`_b0`, `_b1`, …) |
| `--loopback digital` | devolve o TX ao RX dentro do chip: sem RF e sem atenuador |

### 5.1 Alternativa: o mesmo com o GRC (`pluto_rx.grc`)

Se preferires gravar pelo GNU Radio em vez do script, abre
[`flowgraphs/pluto_rx.grc`](../../flowgraphs/pluto_rx.grc). Tem três blocos: o
`PlutoSDR Source` (categoria *[Industrial IO] → PlutoSDR*, já incluído no GNU
Radio 3.10 — não precisas de `gr-iio` à parte), um `Head` que limita a captura a
`n_samples` e um `File Sink` em complexo.

| Variável | Valor por omissão | Nota |
|---|---|---|
| `samp_rate` | 20e6 | tem de ser 20 MSPS: é a numeração do 802.11a |
| `bandwidth` | 20e6 | a banda do paper; o máximo do Pluto é 20 MHz |
| `freq` | 2437e6 | canal 6 em 2,4 GHz; canal 1 = `2412e6`; para o paper põe `5180e6` (canal 36, só com a gama alargada). `2400e6` não é um canal Wi-Fi |
| `gain` | 40 | ganho manual (0…73 dB); sem AGC, o `c[n]` não é “bombeado” |
| `n_samples` | 40000 | 2 ms; muito mais e o USB 2.0 perde amostras |
| `out_file` | `captures/pluto_rx.bin` | complex64 intercalado, o formato do projeto |

O `uri` fica vazio de propósito: o bloco descobre o Pluto sozinho
(`iio.get_pluto_uri()`). O `type` está em `fc32`, por isso o que sai é o mesmo
`complex64` que o `plot_autocorr.py` e o `projeto.grc` lêem; se mudares para
`sc16`, o ficheiro fica em int16 e tens de o converter com
`pluto_capture.py --from-cs16`.

Corre com F6. Quando o `Head` chega às `n_samples` deixa de consumir e o
flowgraph fica parado — o ficheiro já está escrito; para com F7. O GRC gera o
`flowgraphs/pluto_rx.py` (Generate), que podes correr à mão.

**Cuidado com os caminhos relativos.** O GRC corre o `.py` com o *working
directory* em `flowgraphs/`, não na raiz do projeto. Um `captures/pluto_rx.bin`
relativo vai parar a `flowgraphs/captures/` e o `File Sink` rebenta com:

```text
file_sink_base :error: [::open] captures/pluto_rx.bin: No such file or directory
RuntimeError: can't open file
```

Por isso a variável `out_file` é um caminho absoluto calculado a partir do
próprio script (`os.path.abspath(__file__)`), que funciona quer corras pelo GRC
quer `python3 flowgraphs/pluto_rx.py` da raiz. Se preferires um caminho à mão,
escreve o absoluto (`/home/…/cdig_project/captures/pluto_rx.bin`) e garante que
a pasta existe: `mkdir -p captures`. O mesmo cuidado vale para o `File Source`
do `projeto.grc`.

## 6. Procedimento B — um AP real no canal 36

1. **Antena**: uma de 5 GHz (as da caixa não servem). Rosca SMA fêmea.
2. **Tráfego**: sem tráfego não há tramas. Liga um portátil ao AP e gera carga
   contínua (`iperf3 -c <ip-do-servidor> -t 60`, ou uma transferência grande).
3. **Grava várias capturas curtas** enquanto isso acontece:

   ```bash
   python3 scripts/pluto_capture.py --repeat 20 --gain 50 --samples 40000 \
       -o captures/pluto_ap36.bin
   ```

   Com carga contínua, quase todas as janelas de 2 ms têm pelo menos uma trama.
4. **Escolhe a melhor** — a que tiver mais patamares:

   ```bash
   for f in captures/pluto_ap36_b*.bin; do
       echo "== $f"
       python3 scripts/plot_autocorr.py --samples "$f" --out /tmp/pluto_teste | grep n_plateaus
   done
   ```

5. **Usa-a na cadeia completa**: abre `flowgraphs/projeto.grc`, muda o caminho do
   bloco `File Source` para o `.bin` escolhido e corre. O `Tag Debug` mostra as
   deteções e o `.pcap` as tramas descodificadas.

Se o AP estiver em `n`/`ac`, as tramas têm preâmbulo legacy (L-STF, L-LTF,
L-SIG) e o módulo descodifica essa parte; o resto é lixo para ele. Para
tramas inteiras, `802.11g only` (2,4 GHz) ou `802.11a only` (5 GHz).

## 7. Verificar a captura antes de a usar

O `pluto_capture.py` imprime o que interessa. Como ler:

| Campo | Bom sinal | O que fazer se não |
|---|---|---|
| `pico` | < 0,95 | baixa `--gain` |
| `saturado` | 0,00 % | baixa `--gain` ou aumenta o atenuador |
| `rms` | > 0,01 | sobe `--gain`; confirma antena/atenuador |
| `DC` | ≪ rms (ex.: -30 dBc) | é a fuga do LO: em 802.11a cai na subportadora DC, que não é usada — não faz mal |
| `primeiro/último décimo` | parecidos, se não houver trama no início | se um for muito maior, ou havia trama, ou há descontinuidade |

Duas assinaturas de amostras perdidas (USB 2.0): um salto abrupto de potência a
meio da captura, e tramas que "não descodificam" apesar de `c[n]` mostrar o
patamar. Nesse caso: capturas mais curtas (`--samples 20000`) e mais repetições.

Antes de gastar tempo com a cadeia completa, faz sempre o teste da Semana 1 —
se `c[n]` não mostrar patamar, o resto não vai funcionar.

### 7.1 Ler um lote de uma vez

Com `--repeat` ficas com `_b0`, `_b1`, … e não com um ficheiro só (o nome base
nunca é escrito). O `--samples` do `plot_autocorr.py` aceita o padrão, e o
script lê os ficheiros por ordem e concatena-os até `--max-samples` (20 M de
amostras = 1 s por omissão):

```bash
python3 scripts/plot_autocorr.py --samples 'captures/pluto_2437MHz_20msps_b*.bin' \
    --out results/pluto
```

As aspas deixam o padrão chegar ao script (que o expande por ordem); sem aspas o
shell trata disso. Com 10 capturas de 2,4 M amostras são 24 M, por isso o
`--max-samples` por omissão lê as oito primeiras — para ver todas, `--max-samples 0`
(ou analisa cada ficheiro à parte, como no passo 4 do procedimento B).

As descontinuidades entre lotes não estragam a estatística: no pior caso uma
janela de `N_win` = 48 amostras atravessa a fronteira entre dois ficheiros.

## 8. Semana a semana

| Semana | O que gravar | Comando | Consome | O que é suposto ver |
|---|---|---|---|---|
| 1 | loopback 100 B, 2 ms, 5 repetições | `--tx-loopback --repeat 5` | `plot_autocorr.py` | patamar ~0,9 por trama, piso baixo |
| 2 | loopback com silêncio maior | `--tx-loopback --gap-ms 5 --repeat 5` | `plot_autocorr.py --tags` | o nº de tags cai com o limiar; 0,5 inventa, 0,95 perde |
| 3 | loopback com CFO imposto | `--tx-loopback --tx-freq 2.43703e9` | `projeto.grc` (`Tag Debug`) | estimativa ≈ +30 kHz |
| 4 | AP real (o loopback não tem erro de relógio) | procedimento B | `projeto.grc` + `c[n]` | a fase deriva ao longo da trama; o `.pcap` só tem as curtas |
| 5 | loopback com CFO residual | `--tx-loopback --tx-freq 2.43704e9` | `projeto.grc` (`const_sink`) | a constelação de entrada roda, a de saída não |
| 6 | AP real (multipercurso da sala) | procedimento B | `projeto.grc` com `chan_est` LS e STA | constelação utilizável; compara os dois algoritmos |
| 7 | loopback 100 B e 1500 B | `--tx-loopback --psdu-len 100` | `projeto.grc` → `.pcap` | LENGTH e FCS iguais aos esperados |

### Semana 1

Grava e corre o `plot_autocorr.py` como no procedimento A. O que muda em
relação à captura do Moodle: aqui sabes quantas tramas há (uma por período de
1,16 ms), o CFO é ~0 e não há multipercurso, por isso o patamar é mais estreito
e mais próximo de 1. Compara com a figura da [Semana 1](Week-01.md#5-resultados):
mesma forma, piso mais baixo (o ganho manual não tem AGC a bombear).

Vale a pena variar `--n-win 16 48 192` e ver o mesmo compromisso da secção 5.3:
janela pequena ruidosa, janela grande com subida lenta.

### Semana 2

O `plot_autocorr.py` aceita `--threshold` e `--min-plateau`: é o mesmo varrimento
da [Semana 2](Week-02.md#4-efeito-da-variação-dos-limiares-de-deteção), agora
sobre amostras do Pluto em vez do modelo. Com `--tags` deixa de contar patamares
e passa a contar os **tags** que o Sync Short produziria, com os estados
SEARCH/COPY de `sync_short.cc` (`min_plateau`, `MIN_GAP` = 480, `MAX_SAMPLES` =
43 200) — é a métrica com que a wiki mede acertos e espúrias.

```bash
for t in 0.5 0.8 0.95; do
    echo "== limiar $t"
    python3 scripts/pluto_capture.py --tx-loopback --gap-ms 5 --repeat 1 \
        -o captures/pluto_loop.bin >/dev/null
    python3 scripts/plot_autocorr.py --samples captures/pluto_loop.bin \
        --threshold $t --min-plateau 2 --tags --out /tmp/pluto_t$t \
        | grep -E "n_plateaus|tags em|intervalo"
done
```

Com silêncio de 5 ms há muito ruído para o limiar baixo inventar tags — é
exatamente o falso positivo que a página mede em simulação. E o `Tag Debug` no
`projeto.grc` mostra as deteções do bloco real (o `--tags` replica-o sobre a
captura, sem GNU Radio).

Numa captura do ar não se sabe onde estão as tramas, por isso o `--tags` dá só a
contagem: é útil para comparar limiares (o mesmo sinal, o mesmo número de
amostras) e para ver se o limiar 0,8 está a fragmentar.

### Semana 3

Aqui o loopback é melhor do que um AP, porque sabes qual é o desvio: põe
`--tx-freq 2.43703e9` e ficas com +30 kHz exatos entre TX e RX.

1. Grava: `python3 scripts/pluto_capture.py --tx-loopback --tx-freq 2.43703e9`.
2. Abre o `projeto.grc`, aponta o `File Source` para o `.bin` e liga um `Tag Debug`
   à saída do `wifi_sync_long`.
3. A tag `wifi_start` do `sync_long` é o resíduo em rad/amostra; converte:

   ```text
   f [Hz] = valor_da_tag / (2 * pi) * 20e6
   ```

   Com +30 kHz deve dar ≈ 30 kHz (sinal conforme a convenção do bloco).

Isto fecha o item em aberto da [Semana 3](Week-03.md#checklist) sem depender de
uma captura de terceiros. Repete com ±100 kHz e ±300 kHz: o segundo já sai
errado, porque a estimativa do `sync_long` só é inequívoca até ±156 kHz.

### Semana 4

Aviso importante: **no loopback não há erro de relógio** — o TX e o RX usam o
mesmo cristal do Pluto, portanto `epsilon` ≈ 1 e a constelação não abre. O erro
de relógio só aparece com um transmissor independente (o AP), e é aí que a
experiência da [Semana 4](Week-04.md#6-experiência-2--erro-de-relógio-de-amostragem)
ganha sentido: numa captura de AP, a fase deriva ao longo da trama.

O que fazer com a captura do AP: correr o `projeto.grc` e comparar, no `.pcap`,
as tramas curtas (que passam) com as longas (que muitas vezes não passam). A
tag `wifi_start` dá-te o início da trama para localizares a STF no gráfico de
`c[n]` e confirmares o alinhamento à amostra.

### Semana 5

Com `--tx-freq 2.43704e9` (40 kHz de CFO residual) e o `.grc` do projeto:

- a constelação **de entrada** do equalizador roda símbolo a símbolo;
- a constelação **de saída** (porta `symbols` → `pdu_to_tagged_stream` →
  `const_sink`) fica parada.

É a demonstração da [Semana 5](Week-05.md#5-experiência--fase-comum-com-cfo-residual)
com hardware. Sobe para 100 kHz e vê a rotação aumentar; acima de ~200 kHz a
correção começa a falhar.

### Semana 6

O canal do loopback é um cabo: não há multipercurso nenhum. Para a
[Semana 6](Week-06.md#5-experiência-2--canal-seletivo-e-constelação) usa a
captura do AP (procedimento B) e compara `chan_est = LS` com `STA` na **mesma**
captura: o LS faz uma estimativa por trama a partir dos dois LTS, o STA usa o
algoritmo do standard e adapta-se melhor a canais seletivos. O `.pcap` diz-te
quantas tramas cada um conseguiu entregar.

### Semana 7

O loopback é o melhor teste do FCS porque os bytes são conhecidos:

- `--psdu-len 100` → LENGTH 100 no SIGNAL, FCS `9b70d4f8`;
- payload = `(i*37+11) mod 256` para os primeiros 96 bytes.

Abre o `.pcap` no Wireshark, vê o campo `Length` do radiotap e os bytes em hex:
têm de ser exatamente esses. Se o FCS não batesse, o módulo não entregava a
trama — o `.pcap` vazio é, por si, um resultado (o CRC a funcionar).

Para as taxas: repete com `--encoding QPSK_1_2`, `16QAM_3_4`, `64QAM_3_4` e vê o
RATE no radiotap (6, 24, 54, 216). A distância TX–RX não muda, por isso a
constelação mais densa continua a descodificar — é o oposto do teste de SNR da
[Semana 7](Week-07.md#5-experiência-2--ber-e-crc-em-função-da-snr).

## 9. Problemas e soluções

| Sintoma | Causa provável | Solução |
|---|---|---|
| `falta o pyadi-iio` | o `python3` não é o do venv (ou o venv não existe) | `python3 -m venv .venv && source .venv/bin/activate && pip install pyadi-iio numpy matplotlib` |
| `libiio version 1.x required, found version 0` | o `pip` instalou `pylibiio` 1.x e o sistema tem libiio 0.26 | `pip install "pylibiio<1"` |
| `[Errno 22] Invalid argument` ao pôr o LO | frequência fora da gama do AD9363 (325 MHz–3,8 GHz); 5,18 GHz pede firmware de gama alargada | `--freq 2437e6`; o erro mostra agora o `frequency_available` do aparelho |
| `não consegui abrir o Pluto` | URI errado, cabo, firmware | `iio_info -s`; `--uri usb:`; ver `dmesg` |
| `ADC saturado` | ganho a mais com o atenuador | `--gain 20` ou atenuador de 40 dB |
| Sinal muito fraco no loopback | atenuador a mais ou cabo mal ligado | `--gain 60`, confirma TX/RX nas portas certas |
| Nada aparece no ar | antena errada (as da caixa não são de 5 GHz) | antena Wi-Fi de 5 GHz, ou muda para 2,4 GHz com antena de 2,4 |
| `c[n]` com patamar mas nada descodifica | amostras perdidas a meio da captura | capturas de 1–2 ms, `--repeat` |
| `nenhum ficheiro corresponde a '…'` | o caminho ou o padrão não existe; com `--repeat` o ficheiro é `_b0`, não o nome base | `ls captures/`; usa `--samples 'captures/pluto_2437MHz_20msps_b*.bin'` |
| `.pcap` vazio | nenhuma trama passou o FCS (CFO, relógio ou taxa não suportada) | começa pelo loopback; confirma `encoding` |
| O Pluto reinicia ao transmitir | consumo/USB fraco | hub alimentado; `--tx-gain -30` |
| TX e RX no mesmo LO: pico em DC | fuga do oscilador local | normal; a subportadora DC não é usada no 802.11a |

Nota legal: transmitir em 5180 MHz com as nossas tramas é o mesmo que um AP
Wi-Fi faria (banda 5150–5350 MHz, uso interior). Com o cabo e o atenuador não
irradias nada; se fores para o ar, mantém o `--tx-gain` baixo e não incomodes
redes vizinhas.

## 10. Limitações

- **O que já correu com hardware:** o `pluto_capture.py` gravou 10 capturas por
  USB (`usb:1.6.5`, 2,437 GHz, 20 MSPS, ganho 40 dB, 2,4 M amostras = 120 ms
  cada). Com ganho 40 dB, 4 das 10 saturaram o ADC (0,08–0,17 % das amostras) e
  as outras ficaram limpas; o `rms` andou entre 0,016 e 0,060 e o `DC` entre
  −77 e −101 dBc. Ou seja: o caminho USB a 20 MSPS escreve ficheiros
  utilizáveis, e para captar do ar convém baixar o ganho para ~30 dB antes de
  olhar para o `c[n]`. O loopback com as nossas tramas (TX→atenuador→RX) ainda
  não foi gravado — é o que dá bytes conhecidos (FCS verificável).
- **O que já correu depois:** o `plot_autocorr.py` sobre essas capturas — os
  resultados estão na [Semana 1 §5.5](Week-01.md#5-resultados): piso de 0,27
  (contra 0,16 na captura do Moodle), 29 563 patamares em 1 s e um patamar de
  0,6–0,75, com tráfego 802.11g visível apesar de a antena não cobrir 2,4 GHz.
  Isso confirma a leitura de que o ganho de 40 dB está alto: para comparar
  contagens com a captura do Moodle, repete com `--gain 30`.
- **O que continua por correr:** todo o `pluto_rx.grc` (só validado
  estruturalmente com `scripts/check_grc.py`, sem GNU Radio nesta bancada) e a
  cadeia do `projeto.grc` com amostras do Pluto. A conversão `cs16`→`complex64`
  e o buffer de loopback foram testados com dados sintéticos (três tramas: o
  `plot_autocorr.py` encontrou os patamares; PSDU de 100 B, FCS `9b70d4f8`,
  período de 1,16 ms).
- **USB 2.0**: 20 MSPS contínuo não é possível sem perdas. As capturas são
  janelas de 1–2 ms; para uma trama longa (1500 B ≈ 2,4 ms) pode ser preciso
  apanhá-la em duas tentativas.
- **Sem timestamps**: o Pluto não tem trigger nem PPS; não dá para alinhar
  capturas com um relógio externo nem medir intervalos entre tramas com rigor.
- **Um só rádio**: no loopback, TX e RX partilham o cristal, por isso não vês
  erro de relógio nem desvanecimento; e a isolação TX→RX é finita (a fuga
  aparece em DC).
- **O módulo descodifica 802.11a/g legacy**, não HT/VHT. Tramas de um AP em
  modo misto só são descodificadas na parte legacy.

## 11. Checklist

- [ ] `iio_info -s` vê o Pluto e `pluto_capture.py --info` responde
- [ ] Loopback com atenuador: captura sem saturação
- [ ] `c[n]` mostra patamar na captura do loopback (Semana 1)
- [ ] Varrimento do limiar sobre a captura (Semana 2)
- [ ] CFO imposto com `--tx-freq` e estimado pela tag do `sync_long` (Semana 3)
- [ ] Captura de um AP real com antena adequada (Semanas 4 e 6)
- [ ] `.pcap` do loopback com LENGTH e FCS esperados (Semana 7)

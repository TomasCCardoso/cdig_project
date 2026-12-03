# Semana 3 — OFDM Sync Long e correção de offset de frequência

## 1. Objetivos

- Identificar no código do `Sync Long` onde e como é estimado o desvio de frequência.
- Relacionar as equações 6 e 7 do paper com as linhas do módulo.
- Perceber o papel da segunda entrada do bloco (`Delay: 240` no flowgraph).
- Medir, em simulação, até que desvio de frequência a cadeia ainda descodifica.

## 2. O que faz o Sync Long

O `Sync Short` já corrigiu o desvio de frequência com base na repetição de 16 amostras da STF, mas essa estimativa é grosseira: com um atraso de 16 amostras, `arg(a)/16` só é unívoco para `|Δf| < π/16 rad/amostra`, ou seja **±625 kHz** a 20 Msps. O `Sync Long` repete a medição com um atraso de 64 amostras (o período do LTS), o que reduz a região sem ambiguidade para ±156,25 kHz mas melhora muito a precisão, e ao mesmo tempo localiza o início exato da trama.

O bloco tem dois estados (`lib/sync_long.cc`):

| Estado | O que faz |
|---|---|
| `SYNC` | Filtra a entrada com um filtro emparelhado de 64 coeficientes (`LONG`) e guarda as `sync_length` (=240) correlações seguintes. No fim da janela procura um par de picos separados de 63, 64 ou 65 amostras (`search_frame_start`, linhas 189–230). |
| `COPY` | Reemite as amostras a partir de `frame_start`, corrigidas por `exp(j·m·df)`, e descarta o prefixo cíclico de cada símbolo (linha 139). |
| `RESET` | Preenche com zeros até um múltiplo de 64 e volta a `SYNC` quando aparece nova tag `wifi_start`. |

## 3. Equações 6 e 7 no código

O filtro emparelhado calcula, para cada amostra,

```
c[n] = Σ_{k=0}^{63} s[n+k] · conj(L[k])
```

que é o `gr::filter::kernel::fir_filter_ccc(LONG)` da linha 44. Se a trama tem um desvio `df` (rad/amostra), a correlação num pico e a correlação 64 amostras depois diferem de `exp(j·64·df)`; daí

```
df = arg(c[pico1] · conj(c[pico2])) / 64        (sync_long.cc:217)
```

e o início da trama é o menor dos dois índices (`d_frame_start = min(...)`, linha 216). As variantes `/63` e `/65` (linhas 223 e 226) tratam os casos em que o par de picos não está exatamente a 64 amostras por causa da amostragem do filtro.

No estado `COPY`, para cada amostra com `rel = d_offset - d_frame_start ≥ 0`:

```
out = in_delayed[i] · exp(j·d_offset·df)      (linha 140)
```

Notas de implementação que vale a pena ter presentes:

- **A tag `wifi_start` do Sync Long não transporta `df`**, transporta `d_freq_offset_short - d_freq_offset` (linha 135). É esse valor que o `frame_equalizer` converte em `epsilon0`.
- O corte do prefixo cíclico é `rel < 128 || ((rel-128) % 80) > 15` (linha 139): as primeiras 128 amostras (os dois LTS) passam inteiras, e em cada símbolo seguinte saltam-se as primeiras 16 amostras.
- Os dois LTS são reemitidos sem alterações, porque é com eles que o equalizador estima o canal.

## 4. Parâmetros que se podem variar

| Parâmetro | Onde | Efeito |
|---|---|---|
| `sync_length` | construtor do bloco (240 no flowgraph) | Comprimento da janela de correlação e número de candidatos a pico. Tem de ser igual ao atraso da segunda entrada. |
| `LONG` | `lib/sync_long.cc`, tabela de 64 coeficientes | Referência do filtro emparelhado. Não deve ser alterada. |
| `threshold`, `min_plateau` | `Sync Short` a montante | Decidem *quando* o Sync Long começa a janela, portanto afetam `frame_start`. |
| `log`, `debug` | parâmetros do bloco | Só imprimem diagnóstico (`LONG: frame start at ...`). |

## 5. Porque existe uma entrada atrasada (`Delay: 240`)?

O `Sync Long` tem duas entradas com a **mesma** sequência de amostras, uma delas atrasada de 240 amostras (12 µs a 20 MHz). A razão é simples: para decidir onde começa a trama, o bloco precisa de consumir uma janela completa de `sync_length` amostras. Quando a decisão está tomada, essas amostras já passaram. O ramo atrasado funciona como memória: é dele que o estado `COPY` lê, podendo assim reemitir amostras que já tinham sido consumidas durante a busca.

Consequência prática: **o atraso tem de ser igual a `sync_length`**. Se for menor, o bloco tenta ler amostras que já não estão no buffer; se for maior, a trama sai deslocada. A experiência 2 mede exatamente isto.

## 6. Experiência 1 — desvio de frequência

Script: `scripts/w03_long_sync.py` (modelo de `scripts/wifi_sim.py`).
Saídas: `results/w3_freq_offset.csv`, `results/w3_freq_offset.png`, `results/w3_long_corr.png`.

Aplica-se `exp(j2π·Δf·n/Fs)` à trama gerada e compara-se a estimativa total (`df_short + df_long`, convertida com `Fs/2π`) com o valor aplicado.

| Δf aplicado (kHz) | Δf estimado (kHz) | SIGNAL descodificado | Comprimento | BER dos dados |
|---:|---:|:---:|---:|---:|
| −1200 | +50,0 | sim (falso) | 1894 | 0,54 |
| −800 | +450,0 | sim (falso) | 1894 | 0,54 |
| −600 | −597,3 | sim | 100 | 0,00 |
| −400 | −397,3 | sim | 100 | 0,00 |
| −150 | −147,3 | sim | 100 | 0,00 |
| −40 | −37,3 | sim | 100 | 0,00 |
| 0 | +2,7 | sim | 100 | 0,00 |
| +150 | +152,7 | sim | 100 | 0,00 |
| +400 | +402,7 | sim | 100 | 0,00 |
| +600 | +602,7 | sim | 100 | 0,00 |
| +800 | −450,9 | não | 945 | 0,51 |
| +1200 | −50,9 | não | 945 | 0,51 |

![Estimativa do desvio de frequência](../../results/w3_freq_offset.png)

Leitura dos resultados:

- Até ±600 kHz a estimativa do `Sync Short` é praticamente exata (erro < 1 Hz) e a cadeia descodifica a trama inteira sem erros. O `Sync Long` acrescenta um **viés constante de +2,72 kHz**, que vem de o par de picos escolhido incluir a correlação fraca na fronteira GI/LTS (ver secção 8).
- A partir de ±625 kHz a estimativa do `Sync Short` "dá a volta" (`−800 kHz` aparece como `+450 kHz`, porque `−800 + 1250 = 450`). A trama deixa de ser a original: o campo `length` descodifica 1894 e os dados saem com 54 % de bits errados.
- Nos casos marcados *sim (falso)* o SIGNAL passa a paridade por acaso; o comprimento errado é o sinal de que a trama já não é a transmitida.

![Correlação do filtro emparelhado com CFO de 100 kHz](../../results/w3_long_corr.png)

A figura mostra os quatro picos usados na busca e o par separado de 64 amostras: a fase de `corr` roda linearmente com a amostra (é o CFO) e a diferença de fase entre os dois picos do par é o que dá `df`.

## 7. Experiência 2 — alterar o atraso da segunda entrada

No modelo, o atraso `D` desloca o início da trama de `sync_length − D` amostras. Varreu-se `D` e mediu-se o EVM do símbolo SIGNAL depois da equalização (0 = constelação perfeita).

| `Delay` | Desvio (amostras) | Início da trama | SIGNAL | EVM do SIGNAL |
|---:|---:|---:|:---:|---:|
| 0 | 240 | 374 | não | 3,05 |
| 80 | 160 | 294 | sim | 2,40 |
| 160 | 80 | 214 | sim | 4,55 |
| 224 | 16 | 150 | sim | 0,81 |
| **240** | **0** | **134** | **sim** | **0,10** |
| 256 | −16 | 118 | sim | 0,68 |
| 320 | −80 | 54 | sim | 4,77 |

Conclusões:

- Só com `Delay = 240 = sync_length` a trama começa no sítio certo (EVM 0,10, duas ordens de grandeza abaixo dos outros casos).
- Desvios múltiplos de 80 amostras (160 e 320) ainda "descodificam" porque o corte do prefixo cíclico é periódico de 80, mas os símbolos ficam deslocados entre si e o EVM denuncia o erro (4,5 e 4,8). O bit de paridade do SIGNAL pode passar por coincidência — **não é sinal de que a cadeia esteja alinhada**.
- Desvios pequenos (16 amostras) degradam mas não anulam a descodificação: é a margem que o prefixo cíclico de 16 amostras oferece.

## 8. Problemas e soluções

- **Viés de +2,72 kHz na estimativa do Sync Long (mesmo sem CFO).** O par de picos encontrado é `(191, 255)` em amostras absolutas. O primeiro pico é a correlação na fronteira entre os últimos 32 da STF e o GI, uma correlação parcial cuja fase não é exatamente a do LTS; a segunda é a de um LTS completo. A diferença de fase entre as duas tem um resíduo constante de ≈ 0,055 rad, que dividido por 64 dá 8,5·10⁻⁴ rad/amostra ≈ 2,7 kHz. O equalizador absorve-o (é para isso que existe a malha `er` da Semana 5), mas explica o pequeno erro sistemático da tabela.
- **A referência `LONG` está desviada de uma amostra.** Verificou-se numericamente que `LONG = roll(8,875 · ifft(ifftshift(base::LONG)), −1)`. Ou seja, a tabela temporal de `sync_long.cc` não é exatamente a IFFT da sequência frequencial ±1: está desviada de uma amostra, o que faz o pico do filtro cair **uma amostra antes** do início do corpo do LTS e compensa o atraso do próprio FIR. O transmissor envia `ifft(ifftshift(LONG_F))`; usar a tabela `LONG` como sinal transmitido (como na primeira versão do modelo) parte a correlação.
- **`epsilon0` no modelo.** O módulo passa ao equalizador `d_freq_offset_short - d_freq_offset`. Como o `Sync Short` já corrigiu o fluxo, o desvio que sobra para compensar é o que o `Sync Long` mede; no modelo usa-se esse resíduo. Sem esta correção, um CFO de 600 kHz produzia 36 % de bits errados nos dados apesar de o SIGNAL descodificar.

## 9. Conclusão

O `Sync Long` faz duas coisas ao mesmo tempo: localiza o início da trama com resolução de amostra e melhora a estimativa do desvio de frequência, explorando a periodicidade de 64 amostras do LTS. Em simulação, a cadeia tolera desvios até ±600 kHz — o limite imposto pelo atraso de 16 amostras do `Sync Short`, e não pelo `Sync Long`. A segunda entrada não é um detalhe: é a memória que permite reemitir a janela já consumida, e o seu atraso tem de coincidir com `sync_length`.

### Pontos em aberto (para a Semana 4)

- A precisão do `frame_start` aguenta ruído até que ponto? A 6 dB o par de picos escolhido deixou de ser o correto.
- Como se comporta o alinhamento com erro de relógio de amostragem (ppm), que desloca a trama ao longo dos 35 símbolos?

## Checklist

- [x] Localizar a estimativa de `df` no código (`sync_long.cc:217`).
- [x] Explicar a entrada atrasada e o valor 240.
- [x] Medir a estimativa vs. desvio real e encontrar o limite de ambiguidade.
- [x] Medir o efeito de alterar o atraso.
- [ ] Confirmar com uma captura real (`captures/Sample1_20MHz_Channel36.bin`) que o viés de 2,7 kHz também aparece com o bloco do GNU Radio.

## Flowgraph da semana

[`flowgraphs/w03_sync_longo_cfo.grc`](../../flowgraphs/w03_sync_longo_cfo.grc) — abre no
GNU Radio Companion e corre com **F6**; não precisa de captura nem de USRP.

- **A variar:** o slider `freq_offset` do `channel_model` (±300 kHz), a quente,
  com o flowgraph a correr.
- **O que é suposto ver:** até ~±50 kHz a constelação no `const_sink` fica parada,
  porque o Sync Long mede e corrige o desvio; a ±300 kHz roda de símbolo para
  símbolo ou deixa de haver deteção. A consola imprime a estimativa do bloco
  (`log=True`): compara-a com o valor do slider.
- A estimativa do Sync Long só é inequívoca dentro de ±1/(2·64) da taxa de
  amostra, ou seja **±156 kHz** — acima disso o desvio medido aparece reduzido
  (aliasing de fase), que é o que a secção 6 mede em simulação.

Lista completa em [Flowgraphs](Flowgraphs.md). Para impor um CFO conhecido com o
ADALM-PLUTO e lê-lo na tag do `sync_long`, ver
[Capturas com o ADALM-PLUTO](Pluto.md#semana-3).

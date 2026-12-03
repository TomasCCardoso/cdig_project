# Semana 4 — Alinhamento de símbolos (Secção 2.4)

## 1. Objetivos

- Reproduzir a Fig. 3 do paper: `|c[n]|` da STF e `|corr|` do filtro emparelhado do LTS.
- Localizar no código as equações 6, 7 e 8 e o momento em que o início da trama é fixado.
- Medir a precisão do alinhamento com ruído e com erro de relógio de amostragem.
- Perceber quanto desalinhamento o prefixo cíclico ainda tolera.

## 2. Do patamar da STF à amostra exata

O `Sync Short` só diz "há uma trama por aqui" com uma resolução de algumas amostras: a tag `wifi_start` é inserida quando `c[n]` ultrapassa o limiar durante `min_plateau` amostras consecutivas. Quem dá a resolução de **uma amostra** é o `Sync Long`, através do filtro emparelhado de 64 coeficientes.

O encadeamento completo é:

1. `Sync Short` deteta o patamar e emite `wifi_start` com a estimativa grosseira do desvio de frequência (`arg(a)/16`).
2. O `Sync Long` correlaciona as amostras seguintes com o LTS e guarda `sync_length = 240` correlações.
3. Escolhe o par de picos separado de 63, 64 ou 65 amostras e fixa `frame_start` no menor dos dois índices, aplicando a correção `exp(j·m·df)`.
4. O estado `COPY` reemite as amostras a partir de `frame_start` e remove o prefixo cíclico, deixando ao `frame_equalizer` símbolos de 64 amostras já alinhados.

## 3. Equações 6 a 8 no código

| Equação do paper | Implementação |
|---|---|
| (6) `c[n] = Σ s[n+k]·conj(L[k])` | `d_fir.filterN(...)` em `sync_long.cc:107`, com os 64 taps `LONG` |
| (7) `df = arg(c₁·c₂*)/D` | `sync_long.cc:216-226` (três casos: D = 63, 64 e 65) |
| (8) `ŝ[n] = s[n]·e^{j·n·df}` | `sync_long.cc:140`, no estado `COPY` |

Detalhes que não são óbvios a ler o paper:

- **Porque 63, 64 e 65?** O filtro emparelhado é avaliado amostra a amostra; com ruído, o máximo pode cair uma amostra antes ou depois do verdadeiro. O bloco aceita os três casos e divide a diferença de fase pelo espaçamento efetivamente medido, para não introduzir erro em `df`.
- **Porque só os 4 maiores?** `search_frame_start` ordena as 240 correlações por módulo decrescente e olha apenas para as 4 primeiras (`d_cor.sort(compare_abs)`). É uma decisão de compromisso: procura barata, mas se o par verdadeiro não estiver no top-4 a trama perde-se.
- **O que acontece se não houver par?** `d_frame_start = SYNC_LENGTH` (linha 201). O `COPY` começa então no fim da janela e a trama é perdida — é o caso de falha "silenciosa" que se observa a 4 dB.
- **O corte do prefixo cíclico** é `rel < 128 || ((rel-128) % 80) > 15` (linha 139): os dois símbolos de treino passam inteiros e, a partir daí, cada símbolo perde as primeiras 16 amostras.

## 4. Porque é que uma amostra de erro não estraga nada

O prefixo cíclico de 16 amostras existe precisamente para absorver desalinhamentos residuais: um deslocamento circular de menos de 16 amostras dentro do símbolo não destrói a ortogonalidade das subportadoras, apenas introduz uma rampa de fase linear em frequência. Como a estimativa do canal `H[k]` é feita com os LTS que sofreram o **mesmo** deslocamento, a rampa cancela-se na divisão.

Além disso, a referência `LONG` de `sync_long.cc` está desviada de uma amostra em relação à IFFT da sequência frequencial ±1:

```
LONG = roll(8,875 · ifft(ifftshift(base::LONG)), −1)
```

(confirmado numericamente com erro relativo < 10⁻⁴). É por isso que o pico do filtro cai uma amostra **antes** do início do corpo do LTS: o desvio da referência compensa o atraso do próprio FIR, de modo que `frame_start` aponta para a amostra certa e não para a última amostra da correlação.

## 5. Experiência 1 — Fig. 3 e precisão do alinhamento

Script: `scripts/w04_symbol_alignment.py`.
Saídas: `results/w4_alignment.png`, `results/w4_snr.csv`, `results/w4_clock.csv`.

![c[n] da STF e correlação do LTS](../../results/w4_alignment.png)

O painel de cima reproduz a Fig. 2 (patamar da STF, deteção em `t0 = 57`); o de baixo é a Fig. 3 (picos do filtro emparelhado, `frame_start = 134` relativo à janela, ou seja 191 em amostras absolutas, uma antes do corpo do LTS em 192).

Com ruído (8 realizações por ponto, trama de 100 bytes, BPSK 1/2):

| SNR (dB) | Deteções | Erro médio de `frame_start` (amostras) | SIGNAL correto | BER dos dados |
|---:|---:|---:|---:|---:|
| 30 | 8/8 | 0 | 8/8 | 0,000 |
| 20 | 8/8 | 0 | 8/8 | 0,000 |
| 14 | 8/8 | 0 | 7/8 | 0,006 |
| 12 | 8/8 | 0 | 8/8 | 0,017 |
| 10 | 8/8 | 0 | 7/8 | 0,061 |
| 8 | 8/8 | 0 | 8/8 | 0,169 |
| 6 | 8/8 | **+24** | 4/8 | 0,356 |
| 4 | 1/8 | +64 | 0/8 | 0,496 |

Até 8 dB o alinhamento é exato em todas as realizações. A 6 dB a deteção continua a acontecer, mas o par de picos escolhido já não é o verdadeiro: `frame_start` salta 24 ou 64 amostras e metade das tramas perde-se. A 4 dB o `Sync Short` quase não deteta e, quando deteta, o erro é de uma janela completa.

Este é o ponto importante da semana: **o critério de aceitação do alinhamento é o par de picos, não a deteção**. Uma trama pode ser detetada e chegar ao equalizador desalinhada.

## 6. Experiência 2 — erro de relógio de amostragem

O erro de relógio (ppm) não desloca o início da trama, mas faz o desalinhamento crescer ao longo dos símbolos: cada símbolo chega um pouco mais cedo (ou mais tarde) que o anterior.

| ppm | `frame_start` | SIGNAL | BER | Deriva de `beta` na trama |
|---:|---:|:---:|---:|---:|
| 0 | 191 | sim | 0,000 | 0,00° |
| 10 | 191 | sim | 0,000 | 0,06° |
| 20 | 191 | sim | 0,000 | 0,11° |
| 40 | 191 | sim | 0,000 | 0,20° |
| 80 | 191 | sim | 0,000 | 0,36° |
| 160 | 191 | sim | 0,000 | 0,63° |

O alinhamento não se altera (o `Sync Long` mede-o no LTS, no início da trama), mas a fase comum deriva ao longo dos 35 símbolos. É essa deriva que a Semana 5 corrige com os pilotos; aqui fica registado que um erro de relógio de 160 ppm só é visível como rotação de fase (0,63° no fim da trama), não como desalinhamento.

## 7. Problemas e soluções

- **O par de picos pode ser o errado.** A busca só olha para as 4 correlações maiores. Com ruído, a correlação na fronteira GI/LTS pode entrar no top-4 e o par escolhido fica deslocado 24 ou 64 amostras. Foi o que se observou a 6 dB. Não há, no bloco, verificação da plausibilidade do par escolhido.
- **Desalinhamentos múltiplos de 80 são "invisíveis" para o corte do CP.** Como o corte é `(rel-128) % 80 > 15`, um deslocamento de exatamente 80 amostras continua a remover 16 amostras por símbolo — mas do símbolo errado. Só o EVM o denuncia (ver Semana 3, tabela do atraso).
- **O modelo não replica o preenchimento do estado `RESET`.** No módulo, ao aparecer uma nova tag durante o `COPY`, o bloco repõe o fluxo num múltiplo de 64 com zeros. No modelo assume-se uma trama isolada.

## 8. Conclusão

O alinhamento de símbolos no `gr-ieee802-11` é feito por um filtro emparelhado com o LTS e por uma busca de um par de picos separados de 64 amostras. Em condições limpas o resultado é exato e cai uma amostra antes do corpo do LTS — o que, graças ao prefixo cíclico e à referência desviada de uma amostra, é precisamente o que faz a cadeia funcionar. A robustez acaba por volta dos 6–8 dB de SNR, não por falha da deteção, mas por o par de picos deixar de ser o verdadeiro.

### Pontos em aberto (para a Semana 5)

- A 6 dB, quando o par de picos é o errado, o que acontece à fase estimada nos pilotos? A malha de fase ainda recupera a trama?
- A deriva de fase com ppm é linear? Serve para estimar o erro de relógio a partir dos pilotos?

## Checklist

- [x] Reproduzir a Fig. 3 (patamar + correlação).
- [x] Relacionar as equações 6–8 com `sync_long.cc`.
- [x] Medir a precisão do `frame_start` com ruído.
- [x] Medir o efeito de ppm no alinhamento e na fase.
- [ ] Repetir com a captura real e comparar `frame_start` com o do bloco do GNU Radio (tag `wifi_start`).

## Flowgraph da semana

[`flowgraphs/w04_alinhamento.grc`](../../flowgraphs/w04_alinhamento.grc) — abre no GNU
Radio Companion e corre com **F6**; não precisa de captura nem de USRP.

- **A variar:** `epsilon` do `channel_model` (1,0 → 1,0 + 50e-6) e `pdu_length`
  (100 → 1500) no painel *Variables*. São lidos no construtor: muda e corre com F6.
- **O que é suposto ver:** com `epsilon` = 1,0 a constelação fica limpa do
  princípio ao fim da trama. Com 50 ppm, a trama de 100 bytes (18 símbolos) sai
  quase intacta; a de 1500 bytes (300 símbolos) abre-se ao longo da trama e o FCS
  falha — o erro de amostragem é cumulativo, como na secção 6.
- Com `sync_length` = 240 em vez de 320 o `wifi_sync_long` nunca encontra o
  símbolo: é o atraso que alinha as duas metades do LTS.

Lista completa em [Flowgraphs](Flowgraphs.md). O erro de relógio só aparece com um
transmissor independente: para o ver numa captura de um AP real, ver
[Capturas com o ADALM-PLUTO](Pluto.md#semana-4).

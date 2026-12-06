# Semana 5 — Correção de fase (Secção 2.5)

## 1. Objetivos

- Identificar onde o `frame_equalizer` estima e aplica a correção de fase.
- Perceber o papel dos quatro pilotos e da sequência de polaridade.
- Comparar a correção do módulo (`arg` da soma dos pilotos) com a "regressão linear" sugerida no guião.
- Medir o EVM com e sem correção de fase.

## 2. Onde está implementado

Depois de o `Sync Long` ter alinhado e corrigido o CFO, sobra ainda uma fase comum que muda de símbolo para símbolo (CFO residual, erro de relógio, ruído de fase do oscilador). O `frame_equalizer` trata disso em `lib/frame_equalizer_impl.cc`:

| Passo | Linhas | O que faz |
|---|---:|---|
| Compensação de amostragem | 153–158 | `current_symbol[i] *= exp(j·2π·n·80·(ε₀+ε_r)·(i−32)/64)` |
| Fase comum `beta` | 170–179 | `arg(s₁₁·p + s₃₉·p + s₂₅·p − s₅₃·p)` |
| Erro residual `er` | 181–185 | `arg(conj(p₀)·s₁₁·p + … )`, convertido para "amostras" |
| Rotação | 199–203 | `current_symbol[i] *= exp(−j·beta)` |
| Atualização de `ε_r` | 205–210 | `ε_r ← 0,9·ε_r + 0,1·er` |
| Equalização | 213–214 | `ls::equalize(...)` |

Os pilotos estão nas subportadoras **−21, −7, +7 e +21**, nos índices 11, 25,
39 e 53 da FFT centrada. No treino longo, os valores nessas posições são
`[+1, −1, +1, +1]`. No SIGNAL e nos símbolos de dados, o módulo usa
`p = POLARITY[(n−2) % 127]` com o padrão `[p, p, p, −p]`.

## 3. As equações

O módulo estima a fase comum como o argumento da soma dos quatro pilotos já corrigidos da polaridade:

```
beta = arg( p·s₁₁ + p·s₂₅ + p·s₃₉ − p·s₅₃ )
```

Depois de corrigir a polaridade, o módulo soma os pilotos no plano complexo.
O ângulo dessa soma dá uma estimativa da fase comum. Pilotos de maior
amplitude têm mais influência na soma. O artigo descreve um ajuste linear
da fase em função da frequência. No módulo, a correção da fase comum e a
compensação do desvio de amostragem são calculadas em passos distintos.

O erro residual `er` compara os pilotos com os do símbolo anterior:

```
er = arg( conj(p₀_anterior)·s₁₁·p + … + conj(p₃_anterior)·s₅₃·(−p) )
er *= bw / (2π·f·80)
```

O fator `bw/(2π·f·80)` converte a fase por símbolo numa fração de amostra, que entra na compensação de amostragem do símbolo seguinte. A média exponencial com `alpha = 0,1` faz a malha convergir em cerca de 10 símbolos.

## 4. Parâmetros

| Parâmetro | Valor no flowgraph | Efeito |
|---|---|---|
| `algorithm` | `LS` | Escolhe o equalizador. `COMB`, `LMS` e `STA` têm tratamento de fase próprio. |
| `frequency` | 5,18 GHz | Converte a fase residual em erro de amostragem. |
| `bw` | 20 MHz | Idem. |
| `alpha` | 0,1 (fixo no código) | Constante da média exponencial de `ε_r`. |
| `debug` | falso | Imprime `epsilon: ...` e a codificação detetada. |

## 5. Experiência — fase comum com CFO residual

Script: `scripts/w05_phase_correction.py`.
Saídas: `results/w5_phase.png`, `results/w5_phase.csv`.

Parte-se dos símbolos já alinhados e aplica-se um CFO residual conhecido (o que sobra quando a estimativa do `Sync Long` não é exata). Comparam-se duas execuções do equalizador: com `track_phase=True` e com `track_phase=False`.

| CFO residual | SIGNAL com correção | SIGNAL sem correção | EVM médio com | EVM médio sem | `beta` no fim da trama |
|---:|:---:|:---:|---:|---:|---:|
| 0 kHz | sim | sim | 0,099 | 0,099 | 0,0° |
| 3 kHz | sim | sim | 0,101 | 0,806 | 161,6° |
| 8 kHz | sim | sim | 0,114 | 0,715 | 430,9° |
| 15 kHz | sim | sim | 0,145 | 0,745 | 808,0° |
| 30 kHz | sim | sim | 0,243 | 0,821 | 1 616,1° |

![Fase comum e EVM por símbolo](../../results/w5_phase.png)

Leitura:

- `beta` cresce **linearmente** com o índice do símbolo e a inclinação corresponde a `2π·Δf·n·80/Fs` (linha tracejada). Aos 3 kHz são ≈4,3° por símbolo (`2π·3000·80/20e6`); os 161,6° acumulados no fim da trama correspondem a ~37 símbolos. Aos 30 kHz, ≈43° por símbolo.
- Sem correção, a constelação roda e o EVM sobe para ~0,8 (mais de metade da amplitude). Com correção fica em 0,10–0,24, ou seja, a correção de fase é o que mantém a trama descodificável.
- O SIGNAL continua a descodificar sem correção porque é o primeiro símbolo e a   rotação ainda é pequena (≈4,3° aos 3 kHz). É nos 35 símbolos de dados que o efeito se acumula — é por isso que o módulo corrige símbolo a símbolo e não uma vez por trama.
- O EVM com correção piora com o CFO residual (0,10 → 0,24): a estimativa de `beta` tem ruído e a compensação de amostragem não elimina a rotação *dentro* do símbolo, só entre símbolos.

## 6. Problemas e soluções

- **Influência do canal nos pilotos.** Num canal seletivo, diferenças de
  amplitude e fase entre pilotos alteram a contribuição de cada um para a
  estimativa comum. O ensaio desta semana mede o efeito de CFO residual em
  simulação.
- **`p` depende do índice do símbolo.** Se a contagem de símbolos se atrasar uma unidade (por exemplo por uma trama perdida), `POLARITY` fica desfasada e a fase estimada roda ±90° ou 180°. Como a sequência tem 127 entradas, o desfasamento só se deteta pela falha da paridade do SIGNAL.
- **`beta` está limitado a (−π, π].** Para desvios grandes a fase "dá a volta" e é preciso desdobrá-la (`np.unwrap`) para ver a tendência — foi o que se fez na figura.

## 7. Conclusão

O `gr-ieee802-11` obtém a fase comum a partir dos quatro pilotos e usa o
erro residual para atualizar a compensação de amostragem. No ensaio a
3 kHz de CFO residual, o EVM publicado passou de cerca de 0,81 sem correção
para 0,10 com correção.

### Pontos em aberto (para a Semana 6)

- A fase residual estimada nos pilotos entra na equalização? Como se relaciona com a estimativa de canal `H[k]`?
- O que diz o SIGNAL sobre a modulação usada nos símbolos seguintes?

## Checklist

- [x] Localizar `beta` e `er` no código.
- [x] Explicar a sequência de polaridade e o sinal invertido do piloto +21.
- [x] Medir o EVM com e sem correção de fase.
- [x] Verificar a linearidade de `beta` com o CFO residual.
- [ ] Comparar com a tag `beta` do bloco numa captura real (Tag Debug no `frame_equalizer`).

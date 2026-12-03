# Flowgraphs

Um flowgraph por semana, para abrir no GNU Radio Companion (3.10) e variar o
parâmetro que a semana estuda. Geram as suas próprias tramas 802.11a: não é
preciso USRP nem captura.

| Ficheiro | Semana | Parâmetro a variar |
|---|---|---|
| `w01_correlacao.grc` | 1 — autocorrelação e potência | `window_size` |
| `w02_sync_curto.grc` | 2 — Sync Short | `sensitivity`, `min_plateau` |
| `w03_sync_longo_cfo.grc` | 3 — Sync Long e CFO | `freq_offset` |
| `w04_alinhamento.grc` | 4 — alinhamento e relógio | `epsilon`, `pdu_length` |
| `w05_fase.grc` | 5 — correção de fase | `freq_offset` residual |
| `w06_equalizador.grc` | 6 — equalizador e SIGNAL | `taps`, `chan_est` |
| `w07_payload.grc` | 7 — payload e FCS | `snr`, `encoding` |

Corre com F6. Cada ficheiro tem um bloco **Note** com o passo a passo e o que é
suposto ver; a explicação completa está em
[`docs/wiki/Flowgraphs.md`](../docs/wiki/Flowgraphs.md), e cada um está ligado na
respectiva página da semana (`docs/wiki/Week-0N.md`).

Requer `gr-ieee802-11` e `gr-foo` (o `packet_pad` e o `wireshark_connector`).
`projeto.grc` é outra coisa: é o flowgraph offline do projeto, que lê
`captures/Sample1_20MHz_Channel36.bin` (caminho relativo à raiz do projeto; a
captura não vai para o git) e escreve em `results/`. Os `w0*.grc` das semanas não
precisam dela.

## Verificar sem GNU Radio

Os `.grc` podem ser verificados sem abrir o GRC (só precisa de `pyyaml`):

```bash
python3 scripts/check_grc.py        # todos os flowgraphs/*.grc
python3 scripts/check_grc.py -v    # mostra também os avisos
```

Verifica o YAML, nomes e identificadores dos blocos, ligações a blocos que
existem, portas numeradas de 0 a N-1 sem buracos nem entradas ligadas duas
vezes, blocos pendurados e variáveis usadas mas não definidas. Foi assim que
apareceram, e foram corrigidos, três erros que impediam o GRC de gerar o
flowgraph: um `out_buf_size` que não existia, o `delay 16` do correlacionador
ligado ao mesmo tempo à saída do `packet_pad` e à do canal, e um `tag:` sem
aspas. Não substitui uma execução no GNU Radio — não conhece as portas nem os
parâmetros de cada tipo de bloco.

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
[`docs/wiki/Flowgraphs.md`](../docs/wiki/Flowgraphs.md).

Requer `gr-ieee802-11` e `gr-foo` (o `packet_pad` e o `wireshark_connector`).
`projeto.grc` é outra coisa: é o flowgraph offline do projeto, que lê a captura
de `captures/` e escreve em `results/`.

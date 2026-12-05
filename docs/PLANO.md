# Plano e mapeamento para a avaliação


## Calendário (recuperação)



| Semana | Tema | Experiência principal | Estado |
|---|---|---|---|
| 1 | Parâmetros 802.11a, tags, autocorrelação (sec. 2.1-2.2) | Gráfico tipo Fig. 2, varrer NWin — na captura do Moodle e na captura própria do Pluto (2,437 GHz) | [x] |
| 2 | OFDM Sync Short, thresholds | Varrer thresholds, caso em que falha | [x] |
| 3 | Sync Long, offset de frequência (sec. 2.3) | Efeito do atraso/parâmetros | [x] |
| 4 | Alinhamento de símbolo (sec. 2.4) | Fig. 3, eq. 6-8 no código | [x] |
| 5 | Correção de fase (sec. 2.5) | Pilotos e regressão linear | [x] |
| 6 | Equalização e Signal Field (sec. 2.6-2.7) | Descodificar o SIGNAL | [x] |
| 7 | Payload: demod, deinterleaving, descrambling (sec. 2.8) | PSDU byte a byte, FCS, BER e aceitação do CRC; *puncturing* e as 8 taxas | [x] |
| 8 | Descodificação e AP real (sec. 2.8, 3) | Cabeçalho MAC e IEs, `.pcap` para o Wireshark, caminho over the air na captura | [x] |

## Hardware e capturas

Até 2026-12-03 tudo o que estava marcado vinha de simulação; a Semana 1 passou a
ter uma captura feita no próprio ADALM-PLUTO e o resto continua por confirmar com
o módulo a correr sobre ela.

| Item | Estado |
|---|---|
| Captura do Moodle (`Sample1_20MHz_Channel36.bin`, 5,18 GHz) | [x] usada na Semana 1 |
| 10 lotes de 120 ms do Pluto em 2,437 GHz, 20 MSPS, ganho 40 dB, por USB (2026-12-03) | [x] |
| `c[n]` e varrimento de `N_win` sobre a captura do Pluto | [x] — [Semana 1 §5.5](wiki/Week-01.md#5-resultados) |
| Repetir com antena de 2,4 GHz e `--gain 30` (baixar o piso de 0,27) | [ ] |
| Varrer o limiar (0,5 / 0,9) sobre a captura do Pluto | [ ] |
| Loopback TX→RX com as nossas tramas (FCS conhecido) | [ ] |
| `pluto_rx.grc` a correr no GNU Radio (só validado com `check_grc.py`) | [ ] |
| `projeto.grc` sobre uma captura do Pluto (tags e `.pcap`) | [ ] |
| `.pcap` da cadeia, lido por um descodificador independente | [x] — [Semana 8](wiki/Week-08.md) |
| Bloco novo de GRC para o `.pcap` (`wifi_pcap_sink`) | [x] construído e validado fora do GRC — [Novo-bloco](wiki/Novo-bloco.md) |
| Captura do Pluto com um AP e o `.pcap` aberto no Wireshark | [ ] — `w08_mac.py --capture` |

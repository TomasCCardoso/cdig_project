# Plano e mapeamento para a avaliação

## Calendário

| Semana | Tema | Experiência principal | Estado |
|---|---|---|---|
| 1 | Parâmetros 802.11a, tags, autocorrelação (sec. 2.1-2.2) | Gráfico tipo Fig. 2, varrer NWin — na captura do Moodle e na captura própria do Pluto (2,437 GHz) | [x] |
| 2 | OFDM Sync Short e limiar de deteção | Varrimento do limiar e casos de falsas deteções | [x] |
| 3 | Sync Long e desvio de frequência (sec. 2.3) | Estimativa do desvio e efeito do atraso na segunda entrada | [x] |
| 4 | Alinhamento de símbolo (sec. 2.4) | Fig. 3, eq. 6-8 no código | [x] |
| 5 | Correção de fase (sec. 2.5) | Pilotos e regressão linear | [x] |
| 6 | Equalização e Signal Field (sec. 2.6-2.7) | Descodificar o SIGNAL | [x] |
| 7 | Payload: demod, deinterleaving, descrambling (sec. 2.8) | PSDU byte a byte, FCS, BER e aceitação do CRC; *puncturing* e as 8 taxas | [x] |
| 8 | Descodificação MAC e Wireshark (sec. 2.8 e 3) | Exportação PCAP e visualização durante a reprodução de uma gravação do Pluto | [x] |

## Hardware e capturas

A cadeia GNU Radio foi validada com a gravação do Moodle e com nove gravações
feitas pelo ADALM-PLUTO. O [guião da demonstração](wiki/Demonstracao.md) descreve
os resultados e os ensaios que ainda exigem acesso ao rádio.

| Item | Estado |
|---|---|
| Captura do Moodle (`Sample1_20MHz_Channel36.bin`, 5,18 GHz) | [x] usada na Semana 1 e descodificada de ponta a ponta no GNU Radio — [Demonstração](wiki/Demonstracao.md#1-captura-iq-conhecida) |
| 10 lotes de 120 ms do Pluto em 2,437 GHz, 20 MSPS, ganho 40 dB, por USB (2026-12-03) | [x] |
| Nove gravações da Biblioteca, Laboratório de Redes e Parque | [x] analisadas a 2,437 GHz e 20 MS/s, com ganho RX manual de 40 dB confirmado nos nove ficheiros — [Demonstração](wiki/Demonstracao.md#ensaio-com-as-gravações-do-pluto) |
| `c[n]` e varrimento de `N_win` sobre a captura do Pluto | [x] — [Semana 1 §5.5](wiki/Week-01.md#5-resultados) |
| Repetir com antena de 2,4 GHz e `--gain 30` (baixar o piso de 0,27) | [ ] |
| Varrer o limiar sobre a captura do Pluto | [x] contagem de patamares na [Semana 2](wiki/Week-02.md). Falta comparar as tags do GNU Radio e as tramas aceites |
| Loopback TX→RX com as nossas tramas (FCS conhecido) | [ ] |
| `pluto_rx.grc` a correr com rádio | [ ] gerou Python com o GRC 3.10.12; falta ligar o Pluto |
| Comparar as tags de sincronização e equalização do GNU Radio com as do modelo sobre o mesmo excerto | [ ] |
| `.pcap` da cadeia, lido por um descodificador independente | [x] — [Semana 8](wiki/Week-08.md) |
| Bloco novo de GRC para o `.pcap` (`wifi_pcap_sink`) | [x] instalado e executado no GNU Radio 3.10.12 com IQ sintético — [Novo-bloco](wiki/Novo-bloco.md) |
| Receção com o Pluto ligado ao recetor durante a demonstração | [ ] executar em bancada |

O [guião da demonstração](wiki/Demonstracao.md) reúne os ensaios com amostras
gravadas, a visualização no Wireshark e as medições de limiar e janela.

# Recetor 802.11a em GNU Radio

Wiki do projeto de Digital Communications (SDR).

## Índice
- [Semana 1: parâmetros 802.11a, tags e autocorrelação](Week-01.md)
- [Semana 2: OFDM Sync Short e thresholds](Week-02.md)
- [Semana 3: OFDM Sync Long e offset de frequência](Week-03.md)
- [Semana 4: alinhamento de símbolos](Week-04.md)
- [Semana 5: correção de fase](Week-05.md)
- [Semana 6: equalização e Signal Field](Week-06.md)
- [Semana 7: payload completo, descrambling e CRC](Week-07.md)
- [Puncturing: as taxas 3/4 e 2/3 e as oito taxas](Puncturing.md)
- [O flowgraph do projeto (GNU Radio)](Flowgraphs.md) — `flowgraphs/projeto.grc`, das amostras às tramas MAC
- [Capturas com o ADALM-PLUTO](Pluto.md) — gravar as próprias amostras e usá-las semana a semana
- [Semana 8: cabeçalho MAC, `.pcap` e Wireshark](Week-08.md)
- [Novo bloco de GRC: `wifi_pcap_sink`](Novo-bloco.md) — PDU → `.pcap` no flowgraph
- [Demonstração e ensaios com um AP](Demonstracao.md)
- [Guia de iteração — respostas](../GUIA-PERGUNTAS.md) — o que é preciso saber, semana a semana
- [Relatório consolidado das semanas 1–8 e guia GNU Radio](../RELATORIO.md)

## Setup
Descrever aqui: versão do GNU Radio, SO, como executar os flowgraphs, origem dos ficheiros disponibilizados.

## Estado do receptor

Até à Semana 6, a cadeia estudada cobre: deteção de trama (`Sync Short`), estimativa do desvio de frequência e alinhamento de amostra (`Sync Long`), alinhamento de símbolo, correção de fase pelos pilotos e equalização LS com descodificação do campo SIGNAL. Na Semana 7 a cadeia fecha-se no payload e no FCS (CRC-32), com o PSDU descodificado byte a byte, e com o *puncturing* das taxas 3/4 e 2/3 o modelo passa a descodificar as oito taxas. Na Semana 8 o PSDU é interpretado como trama MAC (cabeçalho, endereços, IEs de um *beacon*) e sai num `.pcap` que o Wireshark abre; o caminho `--capture` da o mesmo sobre uma captura real. As Semanas 2 a 8 foram validadas em simulação com o modelo NumPy de `scripts/wifi_sim.py` (não há capturas nem hardware neste ambiente); falta confirmar os resultados com uma captura real.

Há também um bloco novo de GNU Radio, `wifi_pcap_sink`, em `gr-wifi-extra/`, que escreve esse `.pcap` dentro do flowgraph — ver [Novo-bloco](Novo-bloco.md).

O estado de conjunto, o que ficou medido e um guia para repetir tudo no GNU Radio estão em [docs/RELATORIO.md](../RELATORIO.md).

# Recetor 802.11a em GNU Radio

Wiki do projeto de Digital Communications (SDR).

## Índice
- [Semana 1: parâmetros 802.11a, tags e autocorrelação](Week-01.md)
- [Semana 2: OFDM Sync Short e limiar de deteção](Week-02.md)
- [Semana 3: OFDM Sync Long e desvio de frequência](Week-03.md)
- [Semana 4: alinhamento de símbolos](Week-04.md)
- [Semana 5: correção de fase](Week-05.md)
- [Semana 6: equalização e Signal Field](Week-06.md)
- [Semana 7: payload completo, descrambling e CRC](Week-07.md)
- [Puncturing: as taxas 3/4 e 2/3 e as oito taxas](Puncturing.md)
- [O flowgraph do projeto (GNU Radio)](Flowgraphs.md) — `flowgraphs/projeto.grc`, das amostras às tramas MAC
- [Capturas com o ADALM-PLUTO](Pluto.md) — gravar as próprias amostras e usá-las semana a semana
- [Semana 8: cabeçalho MAC, `.pcap` e Wireshark](Week-08.md)
- [Novo bloco de GRC: `wifi_pcap_sink`](Novo-bloco.md) — PDU → `.pcap` no flowgraph
- [Demonstração e ensaios com gravações IQ](Demonstracao.md)
- [Relatório consolidado das semanas 1–8 e guia GNU Radio](../RELATORIO.md)

## Preparação

Os ensaios de demonstração usaram GNU Radio 3.10.12 e Wireshark 4.6.4 no
Ubuntu em WSL. Os comandos de instalação, os caminhos das gravações IQ e a
reprodução por pipe estão no [guião da demonstração](Demonstracao.md).

## Estado do recetor

As primeiras seis semanas estudam a deteção, a sincronização, a correção de
fase, a equalização LS e a leitura do campo SIGNAL. As semanas 7 e 8 acompanham
o payload até à verificação do FCS e à exportação das tramas MAC para PCAP.
O modelo NumPy cobre as oito taxas em simulação, incluindo o *puncturing*.

Nos ensaios com amostras gravadas, o GNU Radio recuperou 80 tramas do Moodle
na configuração de referência e 1 600 tramas no conjunto das nove gravações
do Pluto. O Wireshark apresentou 523 tramas durante a reprodução da primeira
gravação da biblioteca. Falta comparar ganhos físicos e testar a receção
com o rádio ligado durante a demonstração.

Há também um bloco novo de GNU Radio, `wifi_pcap_sink`, em `gr-wifi-extra/`, que escreve esse `.pcap` dentro do flowgraph — ver [Novo-bloco](Novo-bloco.md).

O estado de conjunto, o que ficou medido e um guia para repetir tudo no GNU Radio estão em [docs/RELATORIO.md](../RELATORIO.md).

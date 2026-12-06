# Recetor IEEE 802.11a em GNU Radio

Projeto de Digital Communications (SDR) sobre o recetor OFDM IEEE 802.11a/g/p de Bloessl et al. (SRIF'13). O projeto combina um modelo em NumPy, experiências em GNU Radio e descodificação de gravações feitas com um ADALM-PLUTO.

## Objetivos
- Descodificar as gravações IQ de referência e as capturas do ADALM-PLUTO.
- Apresentar as tramas no Wireshark à medida que são descodificadas.
- Medir o efeito do limiar de deteção, do comprimento da janela e do ganho de receção.
- Integrar um bloco de exportação PCAP e documentar os ensaios.

## Estrutura do repositório
```
docs/PLANO.md          plano semanal e mapeamento para a grelha de avaliação
docs/wiki/             documentação semanal e guião da demonstração
flowgraphs/            diagramas do GNU Radio Companion
gr-wifi-extra/         módulo Python com o bloco wifi_pcap_sink
captures/              pasta local para amostras IQ, excluídas do Git
results/               tabelas, figuras e PCAPs sintéticos versionados
scripts/               modelo NumPy, experiências e recetor GNU Radio
tests/                 testes de regressão do modelo
```

## Convenções de trabalho
- Um commit por passo lógico, mensagens no formato `weekNN: o que mudou` (ex.: `week01: gráfico da autocorrelação com NWin=48`)
- Uma branch por experiência maior (`exp/threshold-sweep`, `feat/novo-bloco`), merge para `main` quando estiver validada
- Os scripts das experiências e das figuras estão em `scripts/`.
- Registar problemas e como foram resolvidos em "Problemas e soluções" na página da semana (conta para *problem solving*)

## Estado
Ver [docs/PLANO.md](docs/PLANO.md) e o [relatório consolidado das semanas 1–8](docs/RELATORIO.md), que inclui o guia de GNU Radio (instalação, flowgraph, tags, captura e Wireshark). O bloco novo para o `.pcap` está em `gr-wifi-extra/` e descrito em [docs/wiki/Novo-bloco.md](docs/wiki/Novo-bloco.md).

A cadeia GNU Radio foi validada com amostras sintéticas, a gravação do Moodle
e nove gravações do Pluto. O Wireshark recebeu tramas durante a reprodução
de uma dessas gravações. A receção durante a apresentação e a comparação
entre ganhos físicos ficam por testar. [Guião da demonstração](docs/wiki/Demonstracao.md)

## Referência
B. Bloessl, M. Segata, C. Sommer, F. Dressler, *An IEEE 802.11a/g/p OFDM Receiver for GNU Radio*, SRIF'13.

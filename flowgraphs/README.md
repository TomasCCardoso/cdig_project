# Flowgraphs

Flowgraphs disponíveis:

| Ficheiro | O que é |
|---|---|
| `projeto.grc` | recebe uma captura IQ de `captures/` e corre a cadeia do módulo até ao MAC |
| `projeto.py` | o Python gerado pelo GRC a partir do `projeto.grc` (não editar à mão) |
| `projeto_pcap.grc` | acrescenta o bloco `wifi_pcap_sink` à saída do `decode_mac` e escreve `results/wifi_frames.pcap`. Requer o módulo `gr-wifi-extra` ([Novo-bloco](../docs/wiki/Novo-bloco.md)) |
| `pluto_rx.grc` | captura com o ADALM-PLUTO (bloco `PlutoSDR Source`) a 20 MHz, 2,4 GHz ou 5,18 GHz |

O [guião da demonstração](../docs/wiki/Demonstracao.md) também descreve como
usar `scripts/rx_gnuradio.py` para ler um ficheiro IQ ou ligar diretamente o
Pluto ao descodificador e à saída PCAP. Para `projeto_pcap.grc` e
`pluto_rx.grc`, os caminhos por omissão são relativos a `flowgraphs/`.

Para gravar com o Pluto: abre o `pluto_rx.grc`, ajusta `freq` (2437e6 = canal 6,
5180e6 = canal 36), `gain` e `n_samples`, e corre com F6 — escreve
`captures/pluto_rx.bin`, já no formato que o `plot_autocorr.py` e o `projeto.grc`
lem. Detalhes em [`docs/wiki/Pluto.md`](../docs/wiki/Pluto.md#51-alternativa-o-mesmo-com-o-grc-pluto_rxgrc).

Abre o `projeto.grc` no GNU Radio Companion 3.10 e corre com F6. O `File Source`
lê `captures/Sample1_20MHz_Channel36.bin` por omissão (caminho relativo à raiz do
projeto; a captura não vai para o git); para usares outra captura — por exemplo
uma tua do ADALM-PLUTO — muda só o campo `File` desse bloco. As saídas são
`results/c_gr.bin` (o `c[n]` em float) e um `Socket PDU` TCP na porta 12345.

Os blocos, os parâmetros que se mexem e o que verificar estão em
[`docs/wiki/Flowgraphs.md`](../docs/wiki/Flowgraphs.md).

## Verificar sem GNU Radio

```bash
python3 scripts/check_grc.py        # o .grc do projeto
python3 scripts/check_grc.py -v     # mostra também os avisos
```

Verifica o YAML, nomes e identificadores dos blocos, ligações a blocos que
existem, portas numeradas de 0 a N-1 sem buracos nem entradas ligadas duas
vezes, blocos pendurados e variáveis usadas mas não definidas. Só precisa de
`pyyaml`. Não substitui o GNU Radio — não conhece as portas nem os parâmetros de
cada tipo de bloco.

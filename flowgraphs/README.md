# Flowgraphs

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

Para gravar com o Pluto, abrir `pluto_rx.grc`, ajustar `freq`, `gain` e
`n_samples` e executar com F6. O ficheiro sai em `captures/pluto_rx.bin`,
no formato esperado pelo `plot_autocorr.py` e pelo `projeto.grc`.
[Guia do Pluto](../docs/wiki/Pluto.md#51-alternativa-o-mesmo-com-o-grc-pluto_rxgrc)

Abre o `projeto.grc` no GNU Radio Companion 3.10 e corre com F6. O `File Source`
lê `captures/Sample1_20MHz_Channel36.bin` por omissão (caminho relativo à raiz do
projeto). Para usar uma gravação do Pluto a 2,437 GHz, mudar o campo `File`
e a frequência do equalizador. Em `projeto_pcap.grc`, usar a variável
`center_freq` para atualizar também o canal indicado no PCAP.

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

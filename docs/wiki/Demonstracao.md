# Demonstração e ensaio em bancada

## Preparação

Executar os comandos na raiz do repositório, num Linux com GNU Radio 3.10,
`gr-ieee802-11`, TShark/Wireshark e o bloco `wifi_pcap_sink`. Para o Pluto é
necessário o módulo IIO do GNU Radio. A frequência passada ao programa configura
o equalizador e o campo de canal no radiotap.

```bash
cmake -S gr-wifi-extra -B /tmp/cdig-extra -DCMAKE_INSTALL_PREFIX="$(gnuradio-config-info --prefix)"
sudo cmake --install /tmp/cdig-extra
python3 -c 'from gnuradio import wifi_extra; print(wifi_extra.__file__)'
```

O diretório `captures/` guarda as amostras locais. O repositório contém as
figuras e tabelas da análise IQ, mas os ficheiros `.bin` ficaram fora do Git.
`results/w8_frames.pcap` contém uma trama beacon e três tramas de dados geradas
em simulação. Pode abrir-se esse ficheiro para verificar a dissecação MAC.
O PCAP guarda bytes já descodificados e não contém as amostras necessárias para
repetir a cadeia física.

### Ensaio já reproduzido

Com GNU Radio 3.10.12 e `gr-ieee802-11` (commit `ad0598e`), foram ensaiadas
quatro tramas sintéticas sem ruído, com frequência nominal de 5180 MHz.
O flowgraph gerado pelo GRC exportou três tramas na configuração por omissão.
Com o recetor de linha de comandos e limiar 0,9, o TShark identificou o beacon
`cdig-lab` e as três tramas de dados, com números de sequência 0 a 3.
O PCAP resultante está em [demo_gnuradio_sintetica.pcap](../../results/demo_gnuradio_sintetica.pcap).

| Limiar | Janela (amostras) | Tramas aceites |
|---:|---:|---:|
| 0,7 | 48 | 2/4 |
| 0,8 | 16 | 3/4 |
| 0,8 | 48 | 3/4 |
| 0,8 | 96 | 3/4 |
| 0,9 | 48 | 4/4 |
| 0,95 | 48 | 4/4 |

```bash
PYTHONPATH=scripts python3 -c 'import numpy as np; import w08_mac as m; iq = m.synthesize_capture(m.lab_frames(), df_hz=0, gap=12000); np.pad(iq, (0, 100000)).astype(np.complex64).tofile("captures/demo_sintetica.bin")'
python3 scripts/rx_gnuradio.py --iq captures/demo_sintetica.bin \
  --freq 5.18e9 --threshold 0.9 --pcap results/demo_repeticao.pcap
```

Num teste separado, o TShark recebeu um beacon através do pipe enquanto o
escritor ainda tinha o PCAP aberto. A demonstração com o Pluto fica por realizar.

## 1. Captura IQ conhecida

Usar o caminho da gravação do Moodle. Neste ensaio, a pasta das gravações
fica ao lado do repositório:

```bash
python3 scripts/rx_gnuradio.py \
  --iq ../Wifi_Project_Baseband_recordings/Sample1_20MHz_Channel36.bin \
  --freq 5.18e9 --threshold 0.8 --window 48 \
  --pcap ../ensaio_moodle/moodle_t0.8_w48.pcap
tshark -r ../ensaio_moodle/moodle_t0.8_w48.pcap -T fields \
  -e frame.number -e radiotap.channel.freq -e wlan.fc.type_subtype -e wlan.bssid -e wlan.ssid
```

Com `--tags`, o `Sync Short` marca candidatos e o `Sync Long` indica o início alinhado.
No equalizador, procurar `frame bytes` e `encoding`. O PCAP reúne as tramas
aceites pelo FCS no `Decode MAC`. O módulo retira os quatro bytes do FCS
antes de emitir cada trama.

Com GNU Radio 3.10.12, foram processados os 10 segundos completos da gravação
(200 milhões de amostras `complex64` a 20 MS/s). Com limiar 0,8 e janela de 48
amostras, passaram 80 tramas pelo FCS. O TShark identificou 49 beacons, 5
respostas a sondagem, 9 Block Ack, 9 RTS, 2 ACK e 6 tramas Null. O radiotap
indicava 5180 MHz e o TShark não marcou registos como malformados.

![Wireshark com 49 beacons filtrados e canal 36 a 5180 MHz](imagens/wireshark-moodle-beacon.jpg)

O flowgraph original exportou 69 tramas porque ligava o PCAP ao `parse_mac`,
que descartou 9 RTS e 2 ACK curtos. Depois de ligar o bloco PCAP diretamente
ao `decode_mac`, o GRC e o recetor de linha de comandos exportaram as mesmas
80 tramas, com os mesmos bytes e na mesma ordem. Os PCAPs do ensaio ficam
na pasta local `ensaio_moodle/`, ao lado do repositório.

### Limiar e janela na gravação do Moodle

Cada execução leu os mesmos 10 segundos a 20 MS/s, com a mesma frequência
central e o mesmo `min_plateau` de 2. A condição de referência usa 0,8 e
48 amostras. As restantes condições variam um parâmetro de cada vez.

| Limiar | Janela (amostras) | Tramas aceites pelo FCS |
|---:|---:|---:|
| 0,5 | 48 | 34 |
| 0,7 | 48 | 69 |
| 0,8 | 48 | 80 |
| 0,9 | 48 | 98 |
| 0,95 | 48 | 101 |
| 0,8 | 16 | 16 |
| 0,8 | 96 | 125 |

Com janela de 48 amostras, o aumento do limiar de 0,5 para 0,95
fez subir a contagem de 34 para 101 tramas válidas. A janela de 96
produziu a maior contagem entre as condições ensaiadas. A contagem mede
tramas aceites na gravação. Para calcular PDR seria preciso conhecer quantas
tramas foram transmitidas. A tabela completa, incluindo os subtipos, está
em `ensaio_moodle/parametros.csv`.

## 2. Reprodução de IQ com atualização ao vivo

O ficheiro IQ pode alimentar o recetor pelo parâmetro `--iq`. Com
`--realtime`, o GNU Radio limita a saída do ficheiro a 20 MS/s, a taxa
usada nestas gravações. O desempenho do computador determina se o
processamento consegue acompanhar esse ritmo. As tramas aparecem no Wireshark
à medida que o recetor as descodifica.

No Ubuntu, criar um pipe e abrir o Wireshark na primeira consola:

```bash
demo_pipe="$(mktemp -d)/wifi.pcap"
mkfifo "$demo_pipe"
printf '%s\n' "$demo_pipe"
wireshark -k -S -i "$demo_pipe"
```

Na segunda consola, usar o caminho mostrado e a frequência de 2,437 GHz da
gravação:

```bash
python3 scripts/rx_gnuradio.py --realtime \
  --iq ../wifi_FEUPParkingLot_3_dez_2026_3/wifi_FEUPLibrary_3_dez_2026_1.bin \
  --freq 2437e6 --pcap /tmp/PASTA_MOSTRADA/wifi.pcap
```

Pode fazer-se o mesmo ensaio com `tshark -n -l -i "$demo_pipe"`. Para
apresentar, indicar que o Pluto fez a aquisição anteriormente e que a demo
mostra o processamento e a visualização durante a reprodução. O requisito
de receção pelo ar durante a apresentação corresponde ao ensaio seguinte.

### Ensaio com as gravações do Pluto

Foram analisadas as nove gravações entregues na pasta
`wifi_FEUPParkingLot_3_dez_2026_3`. Cada ficheiro contém 65 536 000 posições
`complex64`, equivalentes a 3,2768 s de amostras a 20 MS/s. O colega confirmou
que alterou apenas o número de amostras em `pluto_rx.grc`. Nas nove gravações
usou 2,437 GHz (canal 6), 20 MS/s e ganho RX manual de 40 dB. A variável
`bandwidth` estava definida em 20 MHz e a fonte Pluto usava o filtro em modo
`Auto`.

| Local | Tramas aceites pelo FCS nas gravações 1, 2 e 3 |
|---|---:|
| Biblioteca | 523, 556, 452 |
| Laboratório de redes | 0, 0, 0 |
| Parque | 22, 35, 12 |

O limiar foi 0,8 e a janela 48 amostras. O TShark não marcou registos como
malformados. Os PCAPs e as contagens estão na pasta local `ensaio_pluto/`.
Como o ganho ficou fixo em 40 dB, a diferença de contagens entre locais não
mede o efeito de variar o ganho.

No ensaio pelo pipe com a primeira gravação da biblioteca, o TShark recebeu
523 tramas e apresentou a primeira antes de o GNU Radio terminar.
Numa medição separada, a reprodução limitada a 20 MS/s demorou cerca de 7,4 s
a partir do disco Windows, para 3,28 s nominais de amostras. Este resultado
demonstra atualização ao vivo durante a reprodução. Neste computador, a
execução medida ficou abaixo do ritmo original de aquisição.

O Wireshark gráfico 4.6.4 recebeu as mesmas 523 tramas durante a sessão do pipe.
O print mostra a lista de tramas enquanto a sessão de reprodução estava aberta.
O PCAPNG guardado pelo Wireshark está na pasta local
`ensaio_pluto/biblioteca_wireshark.pcapng`.

![Wireshark a receber as tramas da gravação da biblioteca por pipe](imagens/wireshark-reproducao-pluto.jpg)

## 3. AP de laboratório em direto

Usar um AP conhecido com tramas legacy OFDM. Para ensaiar 802.11a, usar
um rádio que suporte o canal escolhido a 5 GHz. O exemplo abaixo usa 2,437 GHz
e serve para o ensaio de 802.11g em OFDM. Confirmar o BSSID com o responsável
pelo AP e filtrar `wlan.bssid == <BSSID>` no Wireshark.

Numa consola, abrir o fluxo de PCAP no Wireshark antes de arrancar o recetor.
Começar numa sessão sem um ficheiro `results/ap-live.pcap` anterior, ou escolher
um novo nome em ambos os comandos.

```bash
tail -c +1 -F results/ap-live.pcap | wireshark -k -i -
```

Noutra consola, arrancar a receção. O recetor escreve cada registo do PCAP
assim que recebe a trama. Terminar com Ctrl+C depois de observar tramas no Wireshark.

```bash
python3 scripts/rx_gnuradio.py --pluto ip:192.168.2.1 \
  --freq 2437e6 --gain 30 --pcap results/ap-live.pcap
```

Guardar o PCAP, a saída da consola e uma imagem do Wireshark com o BSSID e o
canal visíveis. Uma execução sem tramas no PCAP não fecha o ensaio.

## 4. Variação de parâmetros

Para limiar e janela, repetir a descodificação sobre o mesmo ficheiro IQ.
Variar um parâmetro de cada vez em torno de `--threshold 0.8 --window 48`.
Usar, por exemplo, limiares 0,5 e 0,9 e janelas de 16 e 96 amostras.
Dar um nome diferente a cada PCAP. Para ganho, manter canal, antena, posição,
largura de banda e duração constantes. Repetir a aquisição com ganhos de
20, 30 e 40 dB, idealmente em várias repetições por ponto.

```bash
for gain in 20 30 40; do
  python3 scripts/rx_gnuradio.py --pluto ip:192.168.2.1 \
    --freq 2437e6 --gain "$gain" --seconds 2 --pcap "results/ganho-$gain.pcap"
done
```

Para medir saturação, guardar também IQ com o script referido no [guia do Pluto](Pluto.md)
e registar a percentagem reportada. Comparar por ensaio o número de candidatos
e o número de tramas do BSSID esperado. Só calcular PDR quando se conhece o
número de tramas enviadas durante a medição.

| Ensaio | Duração | Frequência | Limiar | Janela | Ganho | Candidatos | Tramas do AP | Saturação |
|---|---|---|---|---|---|---|---|---|
| Registar em bancada | | | | | | | | |

[Captura do Wireshark por pipe](https://wiki.wireshark.org/CaptureSetup/Pipes)

#!/usr/bin/env python3
"""Descodifica Wi-Fi OFDM legacy a partir de um ficheiro I/Q ou de um Pluto."""

import argparse
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--iq", type=Path, help="amostras complex64 a 20 MS/s")
    source.add_argument("--pluto", metavar="URI", help="por exemplo ip:192.168.2.1")
    parser.add_argument("--freq", required=True, type=float, help="frequência em Hz")
    parser.add_argument("--gain", type=float, default=30, help="ganho manual em dB")
    parser.add_argument("--seconds", type=float, help="duração nominal da captura Pluto")
    parser.add_argument("--window", type=int, default=48, help="janela em amostras")
    parser.add_argument("--threshold", type=float, default=0.8, help="limiar de deteção")
    parser.add_argument("--min-plateau", type=int, default=2)
    parser.add_argument("--pcap", type=Path, required=True, help="ficheiro PCAP de saída")
    parser.add_argument("--realtime", action="store_true",
                        help="limita a reprodução de um ficheiro I/Q a 20 MS/s")
    parser.add_argument("--tags", action="store_true", help="mostrar tags da cadeia")
    args = parser.parse_args()
    if args.iq and not args.iq.is_file():
        parser.error(f"ficheiro I/Q inexistente: {args.iq}")
    if args.iq and args.iq.resolve() == args.pcap.resolve():
        parser.error("os ficheiros I/Q e PCAP devem ser diferentes")
    if args.realtime and not args.iq:
        parser.error("--realtime exige --iq; o Pluto já entrega amostras ao ritmo do rádio")
    if args.seconds is not None and (not args.pluto or not args.seconds > 0):
        parser.error("--seconds exige --pluto e uma duração positiva")
    if not (args.freq > 0 and args.window > 0 and args.threshold > 0
            and args.min_plateau >= 0):
        parser.error("verifica a frequência, janela, limiar e duração do patamar")

    import ieee802_11
    import pmt
    from gnuradio import blocks, fft, filter, gr, wifi_extra

    fs = 20_000_000
    sync_length = 240
    graph = gr.top_block("Recetor OFDM legacy")
    if args.iq:
        samples = blocks.file_source(gr.sizeof_gr_complex, str(args.iq), False)
        samples.set_begin_tag(pmt.PMT_NIL)
        if args.realtime:
            playback = blocks.throttle(gr.sizeof_gr_complex, fs, True)
            graph.connect(samples, playback)
            samples = playback
    else:
        from gnuradio import iio

        pluto = iio.fmcomms2_source_fc32(args.pluto, [True, True], 32768)
        pluto.set_frequency(int(args.freq))
        pluto.set_samplerate(fs)
        pluto.set_gain_mode(0, "manual")
        pluto.set_gain(0, args.gain)
        pluto.set_quadrature(True)
        pluto.set_rfdc(True)
        pluto.set_bbdc(True)
        pluto.set_filter_params("Auto", "", 0, 0)
        samples = pluto
        if args.seconds is not None:
            samples = blocks.head(gr.sizeof_gr_complex, round(fs * args.seconds))
            graph.connect(pluto, samples)

    delay_16 = blocks.delay(gr.sizeof_gr_complex, 16)
    conj = blocks.conjugate_cc()
    product = blocks.multiply_vcc(1)
    correlation = filter.fir_filter_ccc(1, [1] * args.window)
    amplitude = blocks.complex_to_mag(1)
    power = blocks.complex_to_mag_squared(1)
    power_sum = filter.fir_filter_fff(1, [1] * args.window)
    normalized = blocks.divide_ff(1)
    short = ieee802_11.sync_short(args.threshold, args.min_plateau, False, False)
    delayed = blocks.delay(gr.sizeof_gr_complex, sync_length)
    long = ieee802_11.sync_long(sync_length, False, False)
    vector = blocks.stream_to_vector(gr.sizeof_gr_complex, 64)
    transform = fft.fft_vcc(64, True, [1.0] * 64, True, 1)
    equalizer = ieee802_11.frame_equalizer(ieee802_11.LS, args.freq, fs, False, False)
    decoder = ieee802_11.decode_mac(False, False)

    args.pcap.parent.mkdir(parents=True, exist_ok=True)
    sink = wifi_extra.wifi_pcap_sink(str(args.pcap), args.freq)
    graph.connect(samples, delay_16, conj, (product, 0))
    graph.connect(samples, (product, 1))
    graph.connect(product, correlation, amplitude, (normalized, 0))
    graph.connect(samples, power, power_sum, (normalized, 1))
    graph.connect(samples, (short, 0))
    graph.connect(correlation, (short, 1))
    graph.connect(normalized, (short, 2))
    graph.connect(short, (long, 0))
    graph.connect(short, delayed, (long, 1))
    graph.connect(long, vector, transform, equalizer, decoder)
    graph.msg_connect((decoder, "out"), (sink, "in"))
    if args.tags:
        for block, item_size, label in [
            (short, gr.sizeof_gr_complex, "Sync Short"),
            (long, gr.sizeof_gr_complex, "Sync Long"),
            (equalizer, 48, "Frame Equalizer"),
        ]:
            graph.connect(block, blocks.tag_debug(item_size, label))

    graph.start()
    try:
        graph.wait()
    except KeyboardInterrupt:
        graph.stop()
        graph.wait()


if __name__ == "__main__":
    main()

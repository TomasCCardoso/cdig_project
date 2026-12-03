#!/usr/bin/env python3
# -*- coding: utf-8 -*-

#
# SPDX-License-Identifier: GPL-3.0
#
# GNU Radio Python Flow Graph
# Title: Pluto RX - captura a 20 MSPS
# GNU Radio version: 3.10.12.0

from gnuradio import blocks
from gnuradio import iio
import threading
from gnuradio import gr
from gnuradio.filter import firdes
from gnuradio.fft import window
import sys
import signal
from argparse import ArgumentParser
from gnuradio.eng_arg import eng_float, intx
from gnuradio import eng_notation




class pluto_rx(gr.top_block):

    def __init__(self):
        gr.top_block.__init__(self, "Pluto RX - captura a 20 MSPS", catch_exceptions=True)

        ##################################################
        # Variables
        ##################################################
        self.samp_rate = samp_rate = 20e6
        self.out_file = out_file = __import__('os').path.join(__import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__))), 'captures', 'pluto_rx.bin')
        self.n_samples = n_samples = 40000
        self.gain = gain = 40
        self.freq = freq = 2437e6
        self.bandwidth = bandwidth = 20e6

        ##################################################
        # Blocks
        ##################################################

        self.sink = blocks.file_sink(gr.sizeof_gr_complex*1, out_file, False)
        self.sink.set_unbuffered(False)
        self.pluto = iio.fmcomms2_source_fc32('' if '' else iio.get_pluto_uri(), [True, True], 32768)
        self.pluto.set_len_tag_key("packet_len")
        self.pluto.set_frequency(int(freq))
        self.pluto.set_samplerate(int(samp_rate))
        self.pluto.set_gain_mode(0, 'manual')
        self.pluto.set_gain(0, gain)
        self.pluto.set_quadrature(True)
        self.pluto.set_rfdc(True)
        self.pluto.set_bbdc(True)
        self.pluto.set_filter_params('Auto', '', 0, 0)
        self.head = blocks.head(gr.sizeof_gr_complex*1, n_samples)


        ##################################################
        # Connections
        ##################################################
        self.connect((self.head, 0), (self.sink, 0))
        self.connect((self.pluto, 0), (self.head, 0))


    def get_samp_rate(self):
        return self.samp_rate

    def set_samp_rate(self, samp_rate):
        self.samp_rate = samp_rate
        self.pluto.set_samplerate(int(self.samp_rate))

    def get_out_file(self):
        return self.out_file

    def set_out_file(self, out_file):
        self.out_file = out_file
        self.sink.open(self.out_file)

    def get_n_samples(self):
        return self.n_samples

    def set_n_samples(self, n_samples):
        self.n_samples = n_samples
        self.head.set_length(self.n_samples)

    def get_gain(self):
        return self.gain

    def set_gain(self, gain):
        self.gain = gain
        self.pluto.set_gain(0, self.gain)

    def get_freq(self):
        return self.freq

    def set_freq(self, freq):
        self.freq = freq
        self.pluto.set_frequency(int(self.freq))

    def get_bandwidth(self):
        return self.bandwidth

    def set_bandwidth(self, bandwidth):
        self.bandwidth = bandwidth




def main(top_block_cls=pluto_rx, options=None):
    tb = top_block_cls()

    def sig_handler(sig=None, frame=None):
        tb.stop()
        tb.wait()

        sys.exit(0)

    signal.signal(signal.SIGINT, sig_handler)
    signal.signal(signal.SIGTERM, sig_handler)

    tb.start()

    tb.wait()


if __name__ == '__main__':
    main()

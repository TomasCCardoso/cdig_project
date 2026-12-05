import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import wifi_sim as wifi


class WifiSimTest(unittest.TestCase):
    def test_reference_signal(self):
        length = 100
        header = [1, 1, 0, 1, 0] + [(length >> bit) & 1 for bit in range(12)]
        header += [sum(header) % 2] + [0] * 6
        # gr-ieee802-11 maint-3.10: shift left, masks 0155/0117,
        # inverse interleaver for transmission and constellation [-1, +1].
        state = 0
        coded = []
        for bit in header:
            state = ((state << 1) & 0x7e) | bit
            coded.extend((state & mask).bit_count() % 2 for mask in (0o155, 0o117))
        transmitted = np.array([coded[(16 * i) % 47 if i < 47 else 47]
                                for i in range(48)])
        points = 2 * transmitted - 1
        np.testing.assert_array_equal(wifi.encode_signal_field(0xD, length, "BPSK_1_2"), points)
        detected = wifi.decode_signal(wifi.demap(points, 1))
        self.assertEqual(detected["length"], length)
        self.assertEqual(detected["encoding"], "BPSK_1_2")
        self.assertTrue(detected["parity_ok"])

    def test_payload_all_rates(self):
        for encoding in wifi.ENCODINGS:
            with self.subTest(encoding=encoding):
                tx = wifi.make_frame(100, encoding, with_fcs=True)
                rx = wifi.receive(tx["samples"])
                signal = rx["signal"]
                self.assertEqual(signal["encoding"], encoding)
                self.assertTrue(signal["parity_ok"])
                packet = wifi.decode_psdu(rx["symbols"][1:], signal["encoding"], signal["length"])
                self.assertTrue(packet["fcs_ok"])
                np.testing.assert_array_equal(packet["psdu"], tx["psdu"])


if __name__ == "__main__":
    unittest.main()

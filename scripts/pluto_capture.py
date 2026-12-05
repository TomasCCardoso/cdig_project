#!/usr/bin/env python3
"""Captura de amostras IQ do ADALM-PLUTO para o formato do projeto.

Grava `complex64` intercalado (o mesmo formato que o `File Source` do GNU Radio
e que o `scripts/plot_autocorr.py` esperam), a 20 MSPS, para um `.bin` em
`captures/`. O `c[n]` e o resto da cadeia não dependem da amplitude absoluta,
por isso as amostras saem normalizadas a ±1 (divisão pelo fundo de escala do
ADC de 12 bits, 2048).

Três modos:

  1. receber o que está no ar (um AP em 5,18 GHz com tráfego, por exemplo);
  2. receber as nossas próprias tramas 802.11a geradas por `scripts/wifi_sim.py`,
     com o Pluto em full duplex e um cabo TX→RX com atenuador (é a única forma
     de garantir uma trama conhecida, com FCS verificável);
  3. converter para `complex64` um ficheiro `cs16` (int16 intercalado) gravado
     com `iio_readdev` ou com um `File Sink` do GNU Radio em `short`.

Requer `pyadi-iio` (e a libiio do sistema):

    sudo apt install libiio-utils libiio0      # iio_info, libiio
    pip install pyadi-iio numpy

Exemplos:

    python3 scripts/pluto_capture.py --info
    python3 scripts/pluto_capture.py --freq 2437e6 --samples 40000
    python3 scripts/pluto_capture.py --freq 2437e6 --seconds 3      # ~500 MB, o limite
    python3 scripts/pluto_capture.py --tx-loopback --encoding BPSK_1_2 --repeat 5
    python3 scripts/pluto_capture.py --from-cs16 /tmp/pluto.cs16 -o captures/pluto_2437MHz.bin

O que se grava no total está limitado por `--max-size-mb` (default 500; 0 = sem
limite). A 20 MSPS um `complex64` ocupa 8 bytes, logo 160 MB/s e 500 MB = 3,1 s
(~62,5 M amostras): se a captura em curso não couber no que falta, é truncada e o
script pára. Durante a gravação sai uma barra de progresso no stderr — o stdout
fica limpo para os `grep` de `amostras lidas`/`n_plateaus` usados nos relatórios.
Com `--repeat` e `--samples` pequenos o total é muito menor do que o limite; ele
é um travão, não um objetivo.

Uma captura maior do que o bloco (`--buffer`, default 2,4 M amostras) é lida em
vários `sdr.rx()` e escrita à medida que chega: o kernel limita o buffer IIO ao
`max_block_size` do módulo `industrialio_buffer_dma` (16 MiB de omissão, ou seja
4,19 M amostras I/Q int16). Pedir um bloco maior dá `OSError: [Errno 27] File too
large` (EFBIG); o script reduz o bloco a metade e avisa. Entre blocos o fluxo não
é contínuo — a cadência do USB 2.0 não garante amostras sem falhas na junção.

Cuidados: o Pluto só garante ~4 MSPS sem perdas pelo USB 2.0. A 20 MSPS
(necessários para a numeração 802.11a) a captura é fiável apenas nos primeiros
milhares de amostras — usa capturas curtas (`--samples 40000` = 2 ms) e repete.
Nunca ligues o TX ao RX sem um atenuador de pelo menos 20 dB (30 dB é o seguro).
"""

from __future__ import annotations

import argparse
import errno
import sys
import time
from pathlib import Path

import numpy as np

FS_80211A = 20e6          # única taxa compatível com a numeração do 802.11a
ADC_FULL_SCALE = 2048.0   # ADC de 12 bits: -2048..2047
BYTES_PER_SAMPLE = 8      # complex64 gravado (2 × float32)
CHUNK_SAMPLES = 1 << 18   # 262 144 amostras = 2 MiB por bloco de escrita
MB = 1_000_000            # o mesmo /1e6 das mensagens de tamanho
# o kernel limita o buffer IIO a max_block_size (16 MiB de omissão); 4 bytes por
# amostra I/Q int16 dá 4,19 M amostras, e 2,4 M é o que já se usou com sucesso
BUFFER_MAX = 2_400_000
BUFFER_MIN = 4096         # abaixo disto nem vale a pena tentar outro bloco

DEFAULT_URI = "ip:192.168.2.1"


def die(msg: str) -> None:
    sys.exit(f"erro: {msg}")


def load_adi():
    try:
        import adi  # noqa: F401
    except OSError as exc:
        # o pyadi-iio importa, mas o iio (pylibiio) não: versão da libiio
        die(f"o pyadi-iio está instalado mas o iio não arranca: {exc}\n"
            "       Se diz 'libiio version 1.x required, found version 0', o pylibiio\n"
            "       do pip é 1.x e a libiio do sistema é 0.x (Ubuntu 24.04 = 0.26):\n"
            "       pip install 'pylibiio<1'")
    except ImportError:
        die("falta o pyadi-iio no python3 que estás a usar.\n"
            "       Num venv:  python3 -m venv .venv && source .venv/bin/activate\n"
            "                  pip install pyadi-iio numpy matplotlib\n"
            "       O pylibiio vem com o pyadi-iio; à parte só a libiio do sistema:\n"
            "       sudo apt install libiio0 libiio-utils")
    return adi


# --------------------------------------------------------------------------- #
# Conversão e diagnóstico
# --------------------------------------------------------------------------- #
def to_complex64(x: np.ndarray, scale: float = ADC_FULL_SCALE) -> np.ndarray:
    """Amostras do Pluto (complexas em contagens int16) -> complex64 em ±1."""
    x = np.asarray(x)
    if not np.iscomplexobj(x):
        if x.size % 2:
            die(f"número ímpar de amostras ({x.size}): não é I/Q intercalado?")
        x = x.reshape(-1, 2)
        x = x[:, 0] + 1j * x[:, 1]
    return (x.astype(np.complex64) / np.float32(scale)).astype(np.complex64)


def sample_bytes(x: np.ndarray) -> memoryview:
    """Vista em bytes (sem cópia) de um bloco contíguo de complex64."""
    return memoryview(np.ascontiguousarray(x, dtype=np.complex64)).cast("B")


class CaptureStats:
    """Estatísticas de uma captura, acumuladas à medida que chegam os blocos.

    Uma captura maior do que o `--buffer` chega em pedaços, por isso o
    `describe` já não vê a captura toda de uma vez. Os campos, o texto impresso e
    os avisos são os mesmos de antes; "primeiro/último décimo" referem-se aos
    primeiros e últimos 10 % das amostras da captura.
    """

    def __init__(self, total: int, label: str = ""):
        self.label = label
        self.n = 0
        self.peak = 0.0
        self.sumsq = 0.0
        self.dc_re = 0.0
        self.dc_im = 0.0
        self.clipped = 0
        self.win = max(total // 10, 1)      # largura do décimo
        self.head_sum = 0.0
        self.head_n = 0
        self.tail = np.empty(0, dtype=np.complex64)

    def add(self, x: np.ndarray) -> None:
        if not len(x):
            return
        mag = np.abs(x)
        self.peak = max(self.peak, float(mag.max()))
        self.sumsq += float(np.sum(mag.astype(np.float64) ** 2))
        self.dc_re += float(np.sum(x.real, dtype=np.float64))
        self.dc_im += float(np.sum(x.imag, dtype=np.float64))
        self.clipped += int(np.count_nonzero(mag >= 0.999))
        if self.head_n < self.win:
            k = min(self.win - self.head_n, len(mag))
            self.head_sum += float(np.sum(mag[:k], dtype=np.float64))
            self.head_n += k
        if len(x) >= self.win:
            self.tail = np.array(x[-self.win:], dtype=np.complex64)
        else:
            self.tail = np.concatenate([self.tail, x])[-self.win:]
        self.n += len(x)

    def report(self) -> dict:
        n = self.n
        peak = self.peak
        rms = float(np.sqrt(self.sumsq / n)) if n else 0.0
        head = self.head_sum / self.head_n if self.head_n else 0.0
        tail = float(np.mean(np.abs(self.tail))) if len(self.tail) else 0.0
        dc = float(np.hypot(self.dc_re, self.dc_im)) / n if n else 0.0
        clipped = self.clipped / n * 100 if n else 0.0
        stats = {"n": n, "peak": peak, "rms": rms, "clipped_pct": clipped,
                 "dc": dc, "head": head, "tail": tail}
        tag = f"[{self.label}] " if self.label else ""
        print(f"{tag}{n} amostras ({n / FS_80211A * 1e3:.2f} ms @ 20 Msps)")
        print(f"  pico={peak:.3f}  rms={rms:.3f}  "
              f"saturado={clipped:.2f}%  DC={dc:.4f} "
              f"({20 * np.log10(max(dc, 1e-12) / max(rms, 1e-12)):.1f} dBc)")
        if peak >= 0.999:
            print("  aviso: há amostras no fundo de escala (ADC saturado) — baixa o ganho do RX")
        if clipped > 0.1:
            print("  aviso: saturação em mais de 0,1% das amostras")
        if rms < 0.002:
            print("  aviso: sinal muito fraco — sobe o ganho do RX ou confirma a antena/porta")
        print(f"  |x| médio: primeiro décimo={head:.3f}  último décimo={tail:.3f}")
        return stats


def describe(x: np.ndarray, label: str = "") -> dict:
    """Estatísticas de uma captura já em memória (atalho para `CaptureStats`)."""
    st = CaptureStats(len(x), label)
    st.add(x)
    return st.report()


class Progress:
    """Barra de progresso da gravação, no stderr (o stdout fica para os greps).

    O orçamento é o `--max-size-mb` e conta os bytes escritos nesta execução.
    Com o stderr a não ser um terminal (log redirecionado) sai só uma linha por
    ficheiro, em vez de milhares de redesenho com `\r`.
    """

    def __init__(self, budget: int, width: int = 28):
        self.budget = budget
        self.written = 0
        self.width = width
        self.start = time.monotonic()
        self.tty = sys.stderr.isatty()

    def add(self, n: int) -> None:
        self.written += n
        if self.tty:
            sys.stderr.write("\r" + self._line())
            sys.stderr.flush()

    def end_file(self) -> None:
        sys.stderr.write(("\r" if self.tty else "") + self._line() + "\n")
        sys.stderr.flush()

    def _line(self) -> str:
        el = max(time.monotonic() - self.start, 1e-9)
        rate = self.written / el
        if self.budget:
            frac = min(self.written / self.budget, 1.0)
            n = int(frac * self.width)
            bar = "#" * n + "." * (self.width - n)
            pct = f"{frac * 100:5.1f}%"
            total = f" / {self.budget / MB:.1f} MB"
            eta = ""
            if rate > 0 and self.written < self.budget:
                eta = f"  ETA {int((self.budget - self.written) / rate):3d} s"
        else:
            bar, pct, total, eta = "." * self.width, "  --  ", "", ""
        return (f"  [{bar}] {pct}  {self.written / MB:6.1f} MB{total}"
                f"  {el:5.1f} s  {rate / MB:5.1f} MB/s{eta}")


def save(x: np.ndarray, path: Path, progress: Progress | None = None) -> int:
    """Grava em blocos (a barra acompanha), devolve os bytes escritos."""
    path.parent.mkdir(parents=True, exist_ok=True)
    x = np.ascontiguousarray(x, dtype=np.complex64)
    with open(path, "wb") as fh:
        for i in range(0, len(x), CHUNK_SAMPLES):
            block = sample_bytes(x[i:i + CHUNK_SAMPLES])
            fh.write(block)
            if progress:
                progress.add(len(block))
    if progress:
        progress.end_file()
    print(f"  -> {path}  ({path.stat().st_size / 1e6:.2f} MB, complex64)")
    return x.nbytes


# --------------------------------------------------------------------------- #
# Trama de loopback
# --------------------------------------------------------------------------- #
def lo_range(sdr, channel: str) -> str:
    """Gama do LO (`frequency_available`) do controlador AD936x, para as mensagens."""
    try:
        dev = sdr.ctx.find_device("ad9361-phy")
        return dev.find_channel(channel, True).attrs["frequency_available"].value
    except Exception:  # noqa: BLE001 - é só diagnóstico
        return "?"


def lo_error(sdr, freq: float, exc: Exception, what: str = "RX") -> str:
    """Mensagem para o EINVAL de um LO fora da gama do Pluto."""
    chan = "altvoltage0" if what == "RX" else "altvoltage1"
    return (f"o Pluto recusou {freq / 1e6:g} MHz no LO de {what} ({exc})\n"
            f"       Gama deste Pluto: {lo_range(sdr, chan)}\n"
            "       O AD9363 de origem sintoniza 325 MHz–3,8 GHz, por isso 5,18 GHz\n"
            "       (canal 36) só entra com o firmware de gama alargada (70 MHz–6 GHz).\n"
            "       Em 2,4 GHz: --freq 2437e6 (canal 6) ou --freq 2412e6 (canal 1)")


def loopback_buffer(args, fs: int):
    """Uma trama 802.11a + silêncio, para o TX cíclico. Devolve (buffer, meta)."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import wifi_sim  # noqa: E402

    fr = wifi_sim.make_frame(psdu_len=args.psdu_len, encoding_name=args.encoding,
                             with_fcs=True)
    wave = np.asarray(fr["samples"], dtype=np.complex128)
    wave = wave / np.max(np.abs(wave)) * (args.tx_amplitude * 32768)
    gap = np.zeros(int(round(args.gap_ms * 1e-3 * fs)), dtype=np.complex128)
    buf = np.concatenate([wave, gap]).astype(np.complex64)
    meta = {
        "n_frame": len(wave),
        "n_period": len(buf),
        "psdu_len": args.psdu_len,
        "encoding": args.encoding,
        "fcs": fr["fcs"].tobytes().hex() if fr["fcs"] is not None else None,
    }
    return buf, meta


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #
def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--uri", default=DEFAULT_URI,
                    help=f"URI do Pluto (default {DEFAULT_URI}); o iio_info -s mostra "
                         "as vias, p.ex. usb:1.6.5 ou ip:pluto.local")
    ap.add_argument("--info", action="store_true", help="só listar o contexto e os dispositivos")
    ap.add_argument("--freq", type=float, default=2437e6,
                    help="frequência central do RX em Hz (default 2437e6 = canal 6). "
                         "5.18e9 (canal 36, a do paper) só com firmware de gama alargada")
    ap.add_argument("--tx-freq", type=float, default=None,
                    help="frequência do TX no loopback (default = --freq; um desvio de "
                         "30 kHz cria um CFO residual controlado, útil na Semana 5)")
    ap.add_argument("--rate", type=float, default=FS_80211A,
                    help="taxa de amostragem (default 20e6, a do 802.11a)")
    ap.add_argument("--bw", type=float, default=None,
                    help="largura de banda do filtro do RX (default = --rate, máx. 20e6)")
    ap.add_argument("--gain", type=float, default=40.0, help="ganho do RX em dB (0..73)")
    ap.add_argument("--samples", type=int, default=40_000,
                    help="amostras por captura (default 40000 = 2 ms)")
    ap.add_argument("--seconds", type=float, default=None,
                    help="alternativa a --samples, em segundos")
    ap.add_argument("--repeat", type=int, default=1,
                    help="nº de capturas seguidas (ficheiros _b0, _b1, ...)")
    ap.add_argument("--buffer", type=int, default=None,
                    help=f"amostras por leitura do Pluto (default {BUFFER_MAX}, ou a captura "
                         "inteira se for menor). O kernel limita o buffer IIO a 16 MiB = "
                         "4,19 M amostras I/Q int16; acima disso dá EFBIG. Capturas maiores "
                         "são lidas em blocos (fluxo não contínuo entre eles)")
    ap.add_argument("--max-size-mb", type=float, default=500.0,
                    help="limite total de dados gravados nesta execução, em MB "
                         "(default 500; 0 = sem limite). A 20 MSPS 500 MB = 3,1 s; "
                         "ao chegar ao limite a captura em curso é truncada e o script pára")
    ap.add_argument("-o", "--output", default=None,
                    help="ficheiro de saída (default captures/pluto_<freq>MHz_<rate>msps"
                         "[_loop|_loopdigital|_looprf].bin: o modo de loopback faz parte "
                         "do nome, para não gravar por cima das capturas do ar)")
    ap.add_argument("--tx-loopback", action="store_true",
                    help="transmite as nossas tramas 802.11a em cíclico e recebe-as")
    ap.add_argument("--loopback", choices=("none", "digital", "rf"), default="none",
                    help="loopback interno do AD9363 (exige --tx-loopback): 'digital' "
                         "não irradia nada e dispensa o atenuador")
    ap.add_argument("--encoding", default="BPSK_1_2", help="modulação do loopback")
    ap.add_argument("--psdu-len", type=int, default=100, help="LENGTH/PSDU do loopback (bytes)")
    ap.add_argument("--gap-ms", type=float, default=1.0, help="silêncio entre tramas (ms)")
    ap.add_argument("--tx-amplitude", type=float, default=0.2,
                    help="pico do TX em fração do fundo de escala (default 0.2)")
    ap.add_argument("--tx-gain", type=float, default=-20.0,
                    help="ganho do TX em dB, -90..0 (default -20)")
    ap.add_argument("--from-cs16", metavar="FILE",
                    help="converter um ficheiro int16 intercalado (cs16) para complex64")
    args = ap.parse_args(argv)

    if args.rate != FS_80211A:
        print(f"aviso: --rate {args.rate / 1e6:g} MSps; a numeração do 802.11a "
              f"assume 20 MSps e os nossos scripts também")

    # --- conversão de um ficheiro já gravado --------------------------------
    if args.from_cs16:
        raw = np.fromfile(args.from_cs16, dtype=np.int16)
        if raw.size % 2:
            die(f"{args.from_cs16} tem {raw.size} int16: não é I/Q intercalado")
        x = to_complex64(raw)
        describe(x, "cs16")
        out = Path(args.output or
                   Path("captures") / (Path(args.from_cs16).stem + ".bin"))
        save(x, out)
        return 0

    if args.samples <= 0:
        die("--samples tem de ser positivo")
    if args.max_size_mb < 0:
        die("--max-size-mb não pode ser negativo (0 = sem limite)")
    if args.loopback != "none" and not args.tx_loopback:
        die("--loopback precisa de --tx-loopback: é o TX que volta ao RX")

    adi = load_adi()

    # --- ligação ------------------------------------------------------------
    print(f"a ligar a {args.uri} ...")
    try:
        sdr = adi.Pluto(uri=args.uri)
    except Exception as exc:  # noqa: BLE001 - a mensagem do libiio ajuda
        die(f"não consegui abrir o Pluto ({exc}); vê `iio_info -s` e o --uri")

    if args.info:
        print(f"  contexto: {sdr.uri if hasattr(sdr, 'uri') else args.uri}")
        print(f"  sample_rate={sdr.sample_rate:.0f}  rx_lo={sdr.rx_lo:.0f}  tx_lo={sdr.tx_lo:.0f}")
        print("  canais RX:", sdr.rx_channel_names)
        print("  canais TX:", sdr.tx_channel_names)
        return 0

    # --- configuração do RX -------------------------------------------------
    samples = args.samples
    if args.seconds:
        samples = int(round(args.seconds * args.rate))
    sdr.sample_rate = int(args.rate)
    try:
        sdr.rx_lo = int(args.freq)
    except Exception as exc:  # noqa: BLE001 - EINVAL quando a frequência está fora da gama
        die(lo_error(sdr, args.freq, exc))
    sdr.rx_rf_bandwidth = int(args.bw or min(args.rate, 20e6))
    sdr.gain_control_mode_chan0 = "manual"
    sdr.rx_hardwaregain_chan0 = float(args.gain)
    sdr.rx_enabled_channels = [0]
    # um `sdr.rx()` só pode pedir até ao `max_block_size` do kernel (16 MiB), por
    # isso a captura é dividida em blocos; pedir `--samples 60000000` num só
    # buffer dá `OSError: [Errno 27] File too large`
    block = min(args.buffer or BUFFER_MAX, samples)
    sdr.rx_buffer_size = block
    print(f"RX: {args.freq / 1e9:.4f} GHz, {args.rate / 1e6:g} MSps, "
          f"bw {sdr.rx_rf_bandwidth / 1e6:g} MHz, ganho {sdr.rx_hardwaregain_chan0:g} dB, "
          f"bloco {block} amostras"
          + (f" x {-(-samples // block)} (captura {samples} = "
             f"{samples / args.rate * 1e3:.1f} ms)" if block < samples else ""))

    # --- TX opcional (full duplex) -----------------------------------------
    meta = None
    if args.loopback != "none":
        try:
            sdr.loopback = {"digital": 1, "rf": 2}[args.loopback]
            print(f"loopback {args.loopback} ligado no AD9363 (sem RF no caso 'digital')")
        except Exception as exc:  # noqa: BLE001 - depende do firmware
            die(f"este firmware não expõe o loopback ({exc}); usa o cabo com atenuador")
    if args.tx_loopback:
        buf, meta = loopback_buffer(args, int(args.rate))
        try:
            sdr.tx_lo = int(args.tx_freq or args.freq)
        except Exception as exc:  # noqa: BLE001 - idem para o TX
            die(lo_error(sdr, args.tx_freq or args.freq, exc, "TX"))
        sdr.tx_rf_bandwidth = int(min(args.rate, 20e6))
        sdr.tx_hardwaregain_chan0 = float(args.tx_gain)
        sdr.tx_cyclic_buffer = True
        sdr.tx(buf)
        print(f"TX: {meta['encoding']}, PSDU {meta['psdu_len']} B, FCS {meta['fcs']}, "
              f"periodo {meta['n_period']} amostras ({meta['n_period'] / args.rate * 1e3:.2f} ms), "
              f"CFO {((args.tx_freq or args.freq) - args.freq) / 1e3:+.1f} kHz")
        print("    (loopback: TX→atenuador→RX; nunca ligues os dois sem atenuador)")

    # O modo de loopback faz parte do nome: sem isto, um loopback na mesma
    # frequência/taxa gravava `pluto_2437MHz_20msps_b0.bin`, ... e apagava as
    # capturas do ar (mesmo nome, mesmos índices).
    tag = ""
    if args.tx_loopback:
        tag = "_loop" + ("" if args.loopback == "none" else args.loopback)
    out = Path(args.output or
               f"captures/pluto_{args.freq / 1e6:.0f}MHz_{args.rate / 1e6:g}msps{tag}.bin")

    # --- captura ------------------------------------------------------------
    budget = int(args.max_size_mb * MB)
    per_capture = samples * BYTES_PER_SAMPLE
    if budget:
        print(f"limite total desta execução: {args.max_size_mb:g} MB "
              f"({budget // BYTES_PER_SAMPLE / args.rate:.2f} s @ {args.rate / 1e6:g} Msps); "
              f"cada captura ocupa {per_capture / MB:.2f} MB")
    else:
        print("sem limite de tamanho (--max-size-mb 0)")
    progress = Progress(budget)
    n_files = 0
    stopped = ""
    if block < samples:
        print(f"a captura é lida em blocos de {block} amostras "
              f"({block * 4 / 2 ** 20:.1f} MiB I/Q) e escrita à medida que chega; "
              "entre blocos o fluxo pode ter falhas (não é contínuo)")
    try:
        for k in range(args.repeat):
            if budget and progress.written >= budget:
                stopped = f"limite de {args.max_size_mb:g} MB atingido"
                print(f"{stopped}: paro após {k} de {args.repeat} capturas", file=sys.stderr)
                break
            want = samples
            if budget and progress.written + per_capture > budget:
                want = (budget - progress.written) // BYTES_PER_SAMPLE
                if want <= 0:
                    stopped = f"limite de {args.max_size_mb:g} MB atingido"
                    break
                print(f"aviso: a captura {k} não cabe no limite de {args.max_size_mb:g} MB: "
                      f"grava {want} de {samples} amostras "
                      f"({want / args.rate * 1e3:.1f} ms) e termina", file=sys.stderr)
                stopped = f"limite de {args.max_size_mb:g} MB atingido (última captura truncada)"
            label = f"b{k}" if args.repeat > 1 else ""
            if args.repeat > 1:
                f = out.with_name(f"{out.stem}_b{k}{out.suffix}")
            else:
                f = out
            f.parent.mkdir(parents=True, exist_ok=True)
            acc = CaptureStats(want, label)
            with open(f, "wb") as fh:
                left = want
                while left > 0:
                    take = min(block, left)
                    while True:
                        try:
                            sdr.rx_buffer_size = take
                            x = to_complex64(sdr.rx())
                            break
                        except OSError as exc:
                            # EFBIG = buffer maior do que o `max_block_size` do kernel
                            if exc.errno == errno.EFBIG and take > BUFFER_MIN:
                                bad, block = take, max(take // 2, BUFFER_MIN)
                                take = min(block, left)
                                print(f"aviso: o kernel recusou um buffer de {bad} amostras "
                                      f"(EFBIG); passo a blocos de {block} "
                                      f"({block * 4 / 2 ** 20:.1f} MiB I/Q)", file=sys.stderr)
                                continue
                            extra = (f"\n       Foi o EFBIG do `max_block_size` do kernel "
                                     f"(16 MiB = 4,19 M amostras); tenta --buffer "
                                     f"{max(take // 4, BUFFER_MIN)}"
                                     if exc.errno == errno.EFBIG else "")
                            die(f"o Pluto abortou a leitura de {take} amostras ({exc})\n"
                                f"       Gama/ganho ok? vê `dmesg | tail` no Pluto se estiveres "
                                f"por ssh (192.168.2.1){extra}")
                    acc.add(x)
                    fh.write(sample_bytes(x))
                    progress.add(x.nbytes)
                    left -= take
            progress.end_file()
            acc.report()
            print(f"  -> {f}  ({f.stat().st_size / 1e6:.2f} MB, complex64)")
            n_files += 1
            if stopped:
                break
    finally:
        if args.tx_loopback:
            try:
                sdr.tx_destroy_buffer()
            except Exception:  # noqa: BLE001
                pass

    print(f"\n{progress.written / MB:.1f} MB gravados em {n_files} ficheiro(s) "
          f"({progress.written / BYTES_PER_SAMPLE / args.rate * 1e3:.1f} ms @ "
          f"{args.rate / 1e6:g} Msps){' — ' + stopped if stopped else ''}")

    if meta:
        print(f"\nO que procurar: uma trama de {meta['n_frame']} amostras "
              f"({meta['n_frame'] / args.rate * 1e3:.3f} ms) por período, "
              f"precedida da STF (patamar de c[n] ~0,9).")
        print(f"PSDU esperado: LENGTH={meta['psdu_len']} B, FCS={meta['fcs']}.")
    # o nome tem de ser o dos ficheiros que existem: com --repeat o ficheiro é
    # `_b0`, `_b1`, ... e o padrão é o que o shell (ou o script) expande
    pattern = out.with_name(f"{out.stem}_b*{out.suffix}") if args.repeat > 1 else out
    print(f"\nA seguir: python3 scripts/plot_autocorr.py --samples '{pattern}' "
          "--out results/pluto")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

#!/usr/bin/env python3
"""
Modelo de referência do PHY 802.11a (20 MHz) — TX + cadeia de receção do módulo
gr-ieee802-11 (Bloessl et al., SRIF'13).

Serve para as Semanas 3 a 6: como não é preciso hardware nem ficheiros de captura,
gera-se a trama em NumPy e replica-se, bloco a bloco, o que o módulo faz:

    sync_short   -> lib/sync_short.cc        (c[n], patamar, arg(a)/16, correção)
    sync_long    -> lib/sync_long.cc         (filtro emparelhado LONG, eq. 6 e 7)
    frame_equalizer -> lib/frame_equalizer_impl.cc
                      + lib/equalizer/ls.cc (canal, pilotos, beta, er, epsilon)
    decode_signal_field -> frame_equalizer_impl.cc::parse_signal()
                      + utils.cc (convolutional code, interleaving, rate field)

Convenções (iguais às do GNU Radio):
  * FFT de 64 pontos com `shift=True` -> DC no índice 32; subportadoras -32..31
    mapeadas em (k + 32) % 64.
  * Pilotos nos índices 11, 25, 39, 53 (= -21, -7, +7, +21) com os sinais
    usados pelo módulo (o de +21 é invertido), e a sequência de polaridade
    base::POLARITY com 127 entradas.
  * O preâmbulo longo é a tabela LONG de sync_long.cc (64 amostras): é a mesma
    referência usada pelo equalizador (equalizer::base::LONG).
"""

import zlib

import numpy as np

FS = 20e6          # taxa de amostragem (Hz)
N_FFT = 64         # FFT/IFFT
N_CP = 16          # prefixo cíclico (amostras)
N_SYM = 80         # símbolo OFDM completo (64 + 16)
LAG = 16           # periodicidade do preâmbulo curto

DC = 32
PILOT_IDX = [11, 25, 39, 53]
# sinais dos pilotos tal como o módulo os usa: beta = arg(s11*p + s25*p + s39*p + s53*-p)
PILOT_SIGN = np.array([1, 1, 1, -1], dtype=complex)
GUARD_IDX = list(range(0, 6)) + list(range(59, 64))
DATA_IDX = [i for i in range(6, 59) if i not in (11, 25, 32, 39, 53)]
assert len(DATA_IDX) == 48

# --------------------------------------------------------------------------- #
# Sequências do preâmbulo
# --------------------------------------------------------------------------- #
LONG = np.array([
    -0.0455 - 1.0679j, 0.3528 - 0.9865j, 0.8594 + 0.7348j, 0.1874 + 0.2475j,
    0.5309 - 0.7784j, -1.0218 - 0.4897j, -0.3401 - 0.9423j, 0.8657 - 0.2298j,
    0.4734 + 0.0362j, 0.0088 - 1.0207j, -1.2142 - 0.4205j, 0.2172 - 0.5195j,
    0.5207 - 0.1326j, -0.1995 + 1.4259j, 1.0583 - 0.0363j, 0.5547 - 0.5547j,
    0.3277 + 0.8728j, -0.5077 + 0.3488j, -1.1650 + 0.5789j, 0.7297 + 0.8197j,
    0.6173 + 0.1253j, -0.5353 + 0.7214j, -0.5011 - 0.1935j, -0.3110 - 1.3392j,
    -1.0818 - 0.1470j, -1.1300 - 0.1820j, 0.6663 - 0.6571j, -0.0249 + 0.4773j,
    -0.8155 + 1.0218j, 0.8140 + 0.9396j, 0.1090 + 0.8662j, -1.3868 - 0.0000j,
    0.1090 - 0.8662j, 0.8140 - 0.9396j, -0.8155 - 1.0218j, -0.0249 - 0.4773j,
    0.6663 + 0.6571j, -1.1300 + 0.1820j, -1.0818 + 0.1470j, -0.3110 + 1.3392j,
    -0.5011 + 0.1935j, -0.5353 - 0.7214j, 0.6173 - 0.1253j, 0.7297 - 0.8197j,
    -1.1650 - 0.5789j, -0.5077 - 0.3488j, 0.3277 - 0.8728j, 0.5547 + 0.5547j,
    1.0583 + 0.0363j, -0.1995 - 1.4259j, 0.5207 + 0.1326j, 0.2172 + 0.5195j,
    -1.2142 + 0.4205j, 0.0088 + 1.0207j, 0.4734 - 0.0362j, 0.8657 + 0.2298j,
    -0.3401 + 0.9423j, -1.0218 + 0.4897j, 0.5309 + 0.7784j, 0.1874 - 0.2475j,
    0.8594 - 0.7348j, 0.3528 + 0.9865j, -0.0455 + 1.0679j, 1.3868 - 0.0000j,
])

# equalizer::base::LONG — referência *frequencial* do LTS (índice 32 = DC).
# É esta tabela que frame_equalizer/ls usam para estimar o canal (H = (Y1+Y2)/(2*LONG_F)).
# Nota: LONG (acima) é a tabela *temporal* de sync_long.cc, usada no filtro emparelhado.
LONG_F = np.array([
    0, 0, 0, 0, 0, 0, 1, 1, -1, -1, 1, 1, -1, 1, -1, 1, 1, 1, 1, 1, 1, -1, -1, 1,
    1, -1, 1, -1, 1, 1, 1, 1, 0, 1, -1, -1, 1, 1, -1, 1, -1, 1, -1, -1, -1, -1, -1,
    1, 1, -1, -1, 1, -1, 1, -1, 1, 1, 1, 1, 0, 0, 0, 0, 0], dtype=complex)
assert len(LONG_F) == 64

# equalizer::base::POLARITY (127 valores, sequência p_n dos pilotos)
POLARITY = np.array([
    1, 1, 1, 1, -1, -1, -1, 1, -1, -1, -1, -1, 1, 1, -1, 1, -1, -1, 1, 1, -1, 1,
    1, -1, 1, 1, 1, 1, 1, 1, -1, 1, 1, 1, -1, 1, 1, -1, -1, 1, 1, 1, -1, 1,
    -1, -1, -1, 1, -1, 1, -1, -1, 1, -1, -1, 1, 1, 1, 1, 1, -1, -1, 1, 1, -1, -1,
    1, -1, 1, -1, 1, 1, -1, -1, -1, 1, 1, -1, -1, -1, -1, 1, -1, -1, 1, -1, 1, 1,
    1, 1, -1, 1, -1, 1, -1, 1, -1, -1, -1, -1, -1, 1, -1, 1, 1, -1, 1, -1, 1, 1,
    1, -1, -1, 1, -1, -1, -1, 1, 1, 1, -1, -1, -1, -1, -1, -1, -1,
], dtype=complex)
assert len(POLARITY) == 127

# frame_equalizer_impl.cc::interleaver_pattern (desinterleaving do SIGNAL, N=48)
INTERLEAVER_PATTERN = np.array(
    [0, 3, 6, 9, 12, 15, 18, 21, 24, 27, 30, 33, 36, 39, 42, 45,
     1, 4, 7, 10, 13, 16, 19, 22, 25, 28, 31, 34, 37, 40, 43, 46,
     2, 5, 8, 11, 14, 17, 20, 23, 26, 29, 32, 35, 38, 41, 44, 47])


def stf():
    """Preâmbulo curto: 16 amostras repetidas 10x (160 amostras, 8 us)."""
    S = np.zeros(N_FFT, dtype=complex)
    values = {-24: 1, -20: -1, -16: 1, -12: -1, -8: -1, -4: 1,
              4: 1, 8: -1, 12: 1, 16: -1, 20: -1, 24: 1}
    for k, v in values.items():
        S[(k + 32) % 64] = v * (1 + 1j) * np.sqrt(13.0 / 6.0)
    # convenção do módulo: DC na amostra 32 -> ifft com ifftshift
    t = np.fft.ifft(np.fft.ifftshift(S))[:16]
    return np.tile(t, 10)


def lts():
    """
    Preâmbulo longo: GI de 32 + 2 copias de 64 amostras (160 amostras, 8 us).
    O transmissor do módulo constrói o LTS no domínio da frequência (base::LONG,
    os ±1), portanto as amostras são ifft(LONG_F). A tabela LONG de sync_long.cc
    é a referência do filtro emparelhado, desviada de uma amostra.
    """
    t = np.fft.ifft(np.fft.ifftshift(LONG_F))
    t *= np.sqrt(N_FFT / np.sum(np.abs(LONG_F) ** 2))
    return np.concatenate([t[-32:], t, t])


def ofdm_symbol(X):
    x = np.fft.ifft(np.fft.ifftshift(X))
    return np.concatenate([x[-N_CP:], x])


# --------------------------------------------------------------------------- #
# Parâmetros de transmissão (utils.cc, ofdm_param)
# --------------------------------------------------------------------------- #
ENCODINGS = {
    #          campo de taxa  n_bpsc n_cbps n_dbps  débito
    "BPSK_1_2": (0x0D, 1, 48, 24),
    "BPSK_3_4": (0x0F, 1, 48, 36),
    "QPSK_1_2": (0x05, 2, 96, 48),
    "QPSK_3_4": (0x07, 2, 96, 72),
    "QAM16_1_2": (0x09, 4, 192, 96),
    "QAM16_3_4": (0x0B, 4, 192, 144),
    "QAM64_2_3": (0x01, 6, 288, 192),
    "QAM64_3_4": (0x03, 6, 288, 216),
}
# O transmissor escreve os 4 bits do RATE com o MSB primeiro (signal_field_impl.cc),
# mas parse_signal() reconstrói o valor com o bit 0 como LSB. Um rate_field de
# transmissor 0x0D (13) chega portanto ao recetor como 11. Esta tabela é a dos
# valores que parse_signal() vê (os case do switch em frame_equalizer_impl.cc).
RX_RATE_TO_ENCODING = {
    11: "BPSK_1_2", 15: "BPSK_3_4", 10: "QPSK_1_2", 14: "QPSK_3_4",
    9: "QAM16_1_2", 13: "QAM16_3_4", 8: "QAM64_2_3", 12: "QAM64_3_4",
}
RATE_TO_ENCODING = RX_RATE_TO_ENCODING


# --------------------------------------------------------------------------- #
# Codificação convolucional (K=7, g0=133, g1=171) e decodificação de Viterbi
# --------------------------------------------------------------------------- #
G0, G1 = 0o133, 0o171


def _parity(x):
    return bin(x).count("1") & 1


_TRELLIS = []
for state in range(64):
    for bit in (0, 1):
        reg = (bit << 6) | state
        _TRELLIS.append((state, bit, _parity(reg & G0), _parity(reg & G1), reg >> 1))


def conv_encode(bits):
    bits = np.asarray(bits, dtype=int)
    out = np.empty(2 * len(bits), dtype=int)
    state = 0
    for i, b in enumerate(bits):
        reg = (b << 6) | state
        out[2 * i] = _parity(reg & G0)
        out[2 * i + 1] = _parity(reg & G1)
        state = reg >> 1
    return out


def viterbi_decode(bits, final_state=None):
    """
    Decodificação dura (hard decision) do código convolucional K=7.

    `final_state=None` faz o traceback a partir do melhor estado final, como o
    `viterbi_decoder` do módulo (`viterbi_decoder_generic.cc:303-310`: procura o
    maior caminho entre os 64 estados). É o que é preciso quando há padding
    depois dos bits de cauda, porque nesse caso o codificador *não* termina no
    estado 0. O SIGNAL, que não tem padding, pode forçar `final_state=0`.
    """
    bits = np.asarray(bits, dtype=int)
    n = len(bits) // 2
    INF = 10 ** 9
    metric = np.full(64, INF)
    metric[0] = 0
    history = np.zeros((n, 64), dtype=np.int8)
    for t in range(n):
        r0, r1 = bits[2 * t], bits[2 * t + 1]
        # uma rasura (2) não contribui para a métrica: equivale a um "don't care"
        new = np.full(64, INF)
        for (state, bit, o0, o1, nxt) in _TRELLIS:
            m = metric[state] + (0 if r0 == ERASURE else (o0 ^ r0)) + \
                (0 if r1 == ERASURE else (o1 ^ r1))
            if m < new[nxt]:
                new[nxt] = m
                history[t, nxt] = state      # estado *anterior*, não o bit
        metric = new
    state = int(np.argmin(metric)) if final_state is None else final_state
    out = np.zeros(n, dtype=int)
    for t in range(n - 1, -1, -1):
        out[t] = state >> 5        # nxt = (bit << 5) | (prev >> 1)
        state = history[t, state]
    return out


# --------------------------------------------------------------------------- #
# Entrelaçamento / desentrelaçamento (utils.cc::interleave)
# --------------------------------------------------------------------------- #
def interleave(bits, n_bpsc, n_cbps, reverse=False):
    """
    Entrelaçador 802.11a (utils.cc::interleave), duas permutações:
        i = (n_cbps/16)*(k mod 16) + floor(k/16)
        j = s*floor(i/s) + (i + n_cbps - floor(16*i/n_cbps)) mod s,  s = max(n_bpsc/2, 1)
        out[k] = in[j(i(k))]
    Com reverse=True aplica a permutação inversa (desentrelaçamento).
    """
    bits = np.asarray(bits, dtype=int)
    s = max(n_bpsc // 2, 1)
    first = [(n_cbps // 16) * (k % 16) + k // 16 for k in range(n_cbps)]
    second = [s * (i // s) + (i + n_cbps - (16 * i) // n_cbps) % s for i in range(n_cbps)]
    out = np.zeros_like(bits)
    n_sym = len(bits) // n_cbps
    for i in range(n_sym):
        for k in range(n_cbps):
            j = second[first[k]]
            if reverse:
                out[i * n_cbps + j] = bits[i * n_cbps + k]
            else:
                out[i * n_cbps + k] = bits[i * n_cbps + j]
    return out


# --------------------------------------------------------------------------- #
# Puncturing (utils.cc::puncturing e viterbi_decoder/base.cc PUNCTURE_*)
# --------------------------------------------------------------------------- #
# O código mãe é de taxa 1/2. Para 3/4 descartam-se 2 de cada 6 bits codificados
# e para 2/3 descarta-se 1 de cada 4:
#
#   PUNCTURE_1_2 = { 1, 1 }              (d_k = 1)
#   PUNCTURE_2_3 = { 1, 1, 1, 0 }        (d_k = 2)
#   PUNCTURE_3_4 = { 1, 1, 1, 0, 0, 1 }  (d_k = 3)
PUNCTURE_PATTERNS = {1: (1, 1), 2: (1, 1, 1, 0), 3: (1, 1, 1, 0, 0, 1)}
PUNCTURE_PERIOD = {"1_2": 1, "2_3": 2, "3_4": 3}
ERASURE = 2          # valor que o depuncture insere (base.cc:45)


def puncture_period(encoding_name):
    return PUNCTURE_PERIOD["_".join(encoding_name.split("_")[-2:])]


def puncture(bits, encoding_name):
    """Descarta os bits marcados com 0 no padrão da taxa (utils.cc::puncturing)."""
    pattern = PUNCTURE_PATTERNS[puncture_period(encoding_name)]
    bits = np.asarray(bits, dtype=int)
    keep = np.array([pattern[i % len(pattern)] == 1 for i in range(len(bits))], dtype=bool)
    return bits[keep]


def depuncture(bits, encoding_name):
    """Reinsere os bits descartados como rasuras (valor 2), antes do Viterbi."""
    pattern = PUNCTURE_PATTERNS[puncture_period(encoding_name)]
    bits = np.asarray(bits, dtype=int)
    n_out = len(bits) * len(pattern) // sum(pattern)
    out = np.full(n_out, ERASURE, dtype=int)
    j = 0
    for i in range(n_out):
        if pattern[i % len(pattern)] == 1:
            out[i] = bits[j]
            j += 1
    return out


# --------------------------------------------------------------------------- #
# Scrambler (utils.cc::scramble)
# --------------------------------------------------------------------------- #
def scramble(bits, seed):
    state = seed
    out = np.zeros(len(bits), dtype=int)
    for i, b in enumerate(bits):
        feedback = ((state >> 6) & 1) ^ ((state >> 3) & 1)
        out[i] = feedback ^ b
        state = ((state << 1) & 0x7E) | feedback
    return out


# --------------------------------------------------------------------------- #
# Mapeamento em constelação (802.11a, Gray)
# --------------------------------------------------------------------------- #
def map_bits(bits, n_bpsc):
    bits = np.asarray(bits, dtype=int)
    if n_bpsc == 1:
        return 1.0 - 2.0 * bits
    if n_bpsc == 2:
        b = bits.reshape(-1, 2)
        return ((1 - 2 * b[:, 0]) + 1j * (1 - 2 * b[:, 1])) / np.sqrt(2)
    if n_bpsc == 4:
        b = bits.reshape(-1, 4)
        lvl = np.array([3, 1, -1, -3], dtype=float)
        i = lvl[(b[:, 0] << 1) | b[:, 1]]
        q = lvl[(b[:, 2] << 1) | b[:, 3]]
        return (i + 1j * q) / np.sqrt(10)
    if n_bpsc == 6:
        b = bits.reshape(-1, 6)
        lvl = np.array([7, 5, 3, 1, -1, -3, -5, -7], dtype=float)
        idx_i = (b[:, 0] << 2) | (b[:, 1] << 1) | b[:, 2]
        idx_q = (b[:, 3] << 2) | (b[:, 4] << 1) | b[:, 5]
        return (lvl[idx_i] + 1j * lvl[idx_q]) / np.sqrt(42)
    raise ValueError(n_bpsc)


def demap(symbols, n_bpsc):
    """Decisão dura nos 48 símbolos de um símbolo OFDM."""
    sym = np.asarray(symbols)
    if n_bpsc == 1:
        return (sym.real < 0).astype(int)
    if n_bpsc == 2:
        return np.column_stack([sym.real < 0, sym.imag < 0]).ravel().astype(int)
    if n_bpsc == 4:
        lvl = np.array([3, 1, -1, -3], dtype=float)
        i = np.argmin(np.abs(sym.real[:, None] * np.sqrt(10) - lvl[None, :]), axis=1)
        q = np.argmin(np.abs(sym.imag[:, None] * np.sqrt(10) - lvl[None, :]), axis=1)
        bits = np.zeros((len(sym), 4), dtype=int)
        bits[:, 0], bits[:, 1] = i >> 1, i & 1
        bits[:, 2], bits[:, 3] = q >> 1, q & 1
        return bits.ravel()
    if n_bpsc == 6:
        lvl = np.array([7, 5, 3, 1, -1, -3, -5, -7], dtype=float)
        i = np.argmin(np.abs(sym.real[:, None] * np.sqrt(42) - lvl[None, :]), axis=1)
        q = np.argmin(np.abs(sym.imag[:, None] * np.sqrt(42) - lvl[None, :]), axis=1)
        bits = np.zeros((len(sym), 6), dtype=int)
        bits[:, 0], bits[:, 1], bits[:, 2] = i >> 2, (i >> 1) & 1, i & 1
        bits[:, 3], bits[:, 4], bits[:, 5] = q >> 2, (q >> 1) & 1, q & 1
        return bits.ravel()
    raise ValueError(n_bpsc)


# --------------------------------------------------------------------------- #
# TX
# --------------------------------------------------------------------------- #
def signal_field_bits(rate_field, length, encoding_name):
    """24 bits do SIGNAL: 4 de taxa, 1 reservado, 12 de comprimento, paridade, 6 de cauda."""
    bits = np.zeros(24, dtype=int)
    for i in range(4):
        bits[3 - i] = (rate_field >> i) & 1          # MSB primeiro
    bits[4] = 0
    for i in range(12):
        bits[5 + i] = (length >> i) & 1
    bits[17] = bits[:17].sum() % 2
    bits[18:] = 0
    return bits


def encode_signal_field(rate_field, length, encoding_name):
    """Codifica o SIGNAL como o módulo: BPSK 1/2 + entrelaçamento. Devolve 48 símbolos."""
    bits = signal_field_bits(rate_field, length, encoding_name)
    coded = conv_encode(bits)[:48]                   # 24 bits -> 48 coded
    inter = interleave(coded, 1, 48)
    return map_bits(inter, 1)


def encode_psdu(psdu, encoding_name="BPSK_1_2", seed=0x5D):
    """SERVICE + PSDU + cauda + padding -> bits -> scramble -> conv -> entrelaça -> símbolos."""
    rf, n_bpsc, n_cbps, n_dbps = ENCODINGS[encoding_name]
    n_sym = int(np.ceil((16 + 8 * len(psdu) + 6) / n_dbps))
    n_data_bits = n_sym * n_dbps

    bits = np.zeros(n_data_bits, dtype=int)
    for i, byte in enumerate(psdu):
        for k in range(8):
            bits[16 + 8 * i + k] = (byte >> k) & 1       # LSB primeiro
    scrambled = scramble(bits, seed)
    # reset_tail_bits (utils.cc:151): os 6 bits de cauda ficam a zero *depois*
    # do scrambling, na posição 16 + 8*len(psdu), não no fim (o padding vem
    # depois da cauda).
    tail = 16 + 8 * len(psdu)
    scrambled[tail:tail + 6] = 0

    coded = conv_encode(scrambled)[:n_data_bits * 2]
    punctured = puncture(coded, encoding_name)          # n_sym * n_cbps bits
    inter = interleave(punctured, n_bpsc, n_cbps)
    symbols = map_bits(inter, n_bpsc).reshape(n_sym, 48)
    return symbols, scrambled


def ofdm_put(symbols_48, n_bpsc, start_index=0):
    """48 símbolos de dados -> 64 bins, com pilotos e polaridade do símbolo."""
    X = np.zeros(N_FFT, dtype=complex)
    X[DATA_IDX] = symbols_48
    p = POLARITY[(start_index) % 127]
    X[PILOT_IDX] = p * PILOT_SIGN
    return X


def make_frame(psdu_len=100, encoding_name="BPSK_1_2", seed=0x5D, rate_field=None,
               with_fcs=False, psdu=None):
    """
    Trama 802.11a completa: STF + LTS + SIGNAL + dados. Devolve samples e metadados.

    `psdu_len` é o LENGTH do SIGNAL, ou seja o PSDU **incluindo** o FCS. Com
    `with_fcs=True` os últimos 4 bytes são o CRC-32 do resto (como o `mac.cc`
    e o `append_crc32` do módulo); com `False` (o que as semanas 3 a 6 usaram)
    os bytes são todos payload.

    `psdu=` transmite bytes já construídos (Semana 8: tramas MAC a sério) e o
    LENGTH passa a ser o tamanho deles; o FCS tem de vir incluído, porque o
    transmissor de verdade também não o calcula aqui.
    """
    rf, n_bpsc, n_cbps, n_dbps = ENCODINGS[encoding_name]
    if rate_field is not None:
        rf = rate_field
    if psdu is not None:
        psdu = np.frombuffer(bytes(psdu), dtype=np.uint8)
        psdu_len = len(psdu)
        payload = psdu[:-4] if with_fcs else psdu
    elif with_fcs:
        payload = ((np.arange(psdu_len - 4) * 37 + 11) % 256).astype(np.uint8)
        psdu = np.frombuffer(append_fcs(payload.tobytes()), dtype=np.uint8)
    else:
        payload = ((np.arange(psdu_len) * 37 + 11) % 256).astype(np.uint8)
        psdu = payload
    data_syms, scrambled = encode_psdu(psdu, encoding_name, seed)

    sig = encode_signal_field(rf, psdu_len, encoding_name)   # comprimento do PSDU em bytes
    syms = [ofdm_symbol(ofdm_put(sig, 1, 0))]
    for i, s in enumerate(data_syms):
        syms.append(ofdm_symbol(ofdm_put(s, n_bpsc, i + 1)))

    wf = np.concatenate([stf(), lts()] + syms)
    # potência média ~1
    wf = wf / np.sqrt(np.mean(np.abs(wf) ** 2))
    return {
        "samples": wf,
        "psdu": psdu,
        "payload": payload,
        "fcs": psdu[-4:].copy() if with_fcs else None,
        "scrambled_bits": scrambled,
        "n_data_syms": len(data_syms),
        "encoding": encoding_name,
        "rate_field": rf,
        "length": psdu_len,
        "stf_start": 0,
        "lts_start": 160,
        "signal_start": 320,
        "data_start": 400,
    }


def make_signal_frame(rate_field, length):
    """STF + LTS + SIGNAL (sem dados): serve para testar o SIGNAL de todas as taxas."""
    sig = encode_signal_field(rate_field, length, None)
    wf = np.concatenate([stf(), lts(), ofdm_symbol(ofdm_put(sig, 1, 0))])
    return wf / np.sqrt(np.mean(np.abs(wf) ** 2))


# --------------------------------------------------------------------------- #
# Canal
# --------------------------------------------------------------------------- #
def apply_cfo(x, df_hz):
    n = np.arange(len(x))
    return x * np.exp(2j * np.pi * df_hz * n / FS)


def apply_clock_offset(x, ppm):
    """Erro de relógio de amostragem (re-amostragem linear)."""
    if ppm == 0:
        return x
    pos = np.arange(0, len(x) - 1, 1 + ppm * 1e-6)
    return np.interp(pos, np.arange(len(x)), x.real) + 1j * np.interp(pos, np.arange(len(x)), x.imag)


def apply_channel(x, taps):
    """Convolução com um canal de banda base (complexo)."""
    return np.convolve(x, taps)


def add_noise(x, snr_db):
    p = np.mean(np.abs(x) ** 2)
    n0 = p / 10 ** (snr_db / 10.0)
    return x + np.sqrt(n0 / 2) * (np.random.randn(len(x)) + 1j * np.random.randn(len(x)))


# --------------------------------------------------------------------------- #
# RX — Semana 1/2: c[n] e Sync Short
# --------------------------------------------------------------------------- #
def moving_sum(x, n):
    cs = np.cumsum(x, dtype=np.complex128)
    out = cs.copy()
    out[n:] = cs[n:] - cs[:-n]
    return out


def autocorr_coeff(s, n_win, lag=LAG):
    s = s.astype(np.complex128)
    prod = np.zeros_like(s)
    prod[lag:] = s[lag:] * np.conj(s[:-lag])
    a = moving_sum(prod, n_win)
    p = moving_sum(np.abs(s) ** 2, n_win).real
    return a, p, np.abs(a) / np.maximum(p, 1e-20)


def sync_short(s, threshold=0.8, min_plateau=2, n_win=48, max_frames=1):
    """Replica do estado SEARCH de sync_short.cc. Devolve [(índice, df rad/amostra)]."""
    a, p, c = autocorr_coeff(s, n_win)
    frames = []
    plateau = 0
    for i in range(len(c)):
        if c[i] > threshold:
            if plateau < min_plateau:
                plateau += 1
            else:
                frames.append((i, np.angle(a[i]) / 16.0))
                plateau = 0
                if len(frames) >= max_frames:
                    break
        else:
            plateau = 0
    return frames, (a, p, c)


# --------------------------------------------------------------------------- #
# RX — Semanas 3/4: Sync Long
# --------------------------------------------------------------------------- #
def sync_long(x, sync_length=240, delay=240, n_peaks=4):
    """
    Replica de sync_long.cc:
      SYNC: FIR com taps LONG no ramo não atrasado, guarda as correlações de
            `sync_length` amostras; no fim procura o par de picos separados 64.
      COPY: y[m] = x_delayed[m] * exp(j * m * df), com m relativo ao início da trama.
    Devolve dict com frame_start, df e a janela de correlação.
    """
    corr = np.convolve(x[:sync_length + 64], LONG)[:sync_length]
    idx = np.arange(sync_length)
    # os 4 maiores |corr|, por ordem decrescente
    top = sorted(zip(np.abs(corr), idx), reverse=True)[:n_peaks]
    frame_start = sync_length
    df = 0.0
    peaks = []
    for a in range(min(3, len(top))):
        for b in range(a + 1, min(4, len(top))):
            d = abs(int(top[a][1]) - int(top[b][1]))
            if d in (63, 64, 65):
                peaks = (int(top[a][1]), int(top[b][1]))
                frame_start = min(peaks)
                ref = corr[peaks[0]]
                second = corr[peaks[1]]
                df = np.angle(ref * np.conj(second)) / d
                if d == 64:
                    return dict(frame_start=frame_start, df=df, corr=corr,
                                peaks=peaks, top=[int(t[1]) for t in top])
    return dict(frame_start=frame_start, df=df, corr=corr, peaks=peaks,
                top=[int(t[1]) for t in top])


def sync_long_copy(x, frame_start, df):
    """Ramo COPY: devolve as amostras alinhadas com a trama e corrigidas."""
    m = np.arange(len(x) - frame_start)
    return x[frame_start:] * np.exp(1j * m * df)


def strip_cp(y, n_lts=128):
    """Mantém o LTS (2 x 64 amostras) e remove o CP de cada símbolo (condição do COPY)."""
    out = [y[0:64], y[64:n_lts]]
    rel = n_lts
    while rel + N_SYM <= len(y):
        out.append(y[rel + 16: rel + 80])
        rel += N_SYM
    return out


# --------------------------------------------------------------------------- #
# RX — Semanas 5/6: frame_equalizer
# --------------------------------------------------------------------------- #
def frame_equalizer(symbols, bw=20e6, freq=5.18e9, eps0=0.0, algo="LS",
                    track_phase=True, correct_sampling=True):
    """
    Replica de frame_equalizer_impl.cc + equalizer::ls:
      * símbolo 0 e 1 = LTS -> H = (Y1 + Y2) / (2 * LONG)
      * símbolos >= 2 -> correção de offset de amostragem (eps0 + er), beta dos
        pilotos, compensação da fase comum, atualização de er, equalização
        (Y/H) e decisão dura nos 48 subportadores de dados.
    Devolve os 48 símbolos equalizados por símbolo e as métricas por símbolo.
    """
    out = []
    metrics = []
    d_H = None
    prev_pilots = np.zeros(4, dtype=complex)
    er = 0.0
    snr = np.nan
    for n, S in enumerate(symbols):
        # símbolo no domínio da frequência, com o DC no índice 32 (como o módulo)
        cur = np.fft.fftshift(np.fft.fft(np.asarray(S[:64], dtype=complex)))
        if correct_sampling and n >= 2:
            i = np.arange(64)
            cur *= np.exp(1j * 2 * np.pi * n * 80 * (eps0 + er) * (i - 32) / 64.0)

        p = POLARITY[(n - 2) % 127] if n >= 2 else 1.0

        # fase comum estimada nos pilotos
        if n < 2:
            beta = 0.0 if not track_phase else np.angle(
                cur[11] - cur[25] + cur[39] + cur[53])
        else:
            beta = np.angle(cur[11] * p + cur[39] * p + cur[25] * p + cur[53] * -p)

        # erro de offset de frequência residual (pilotos vs. símbolo anterior)
        er_raw = np.angle((np.conj(prev_pilots[0]) * cur[11] * p) +
                          (np.conj(prev_pilots[1]) * cur[25] * p) +
                          (np.conj(prev_pilots[2]) * cur[39] * p) +
                          (np.conj(prev_pilots[3]) * cur[53] * -p))
        er_raw *= bw / (2 * np.pi * freq * 80)

        if n < 2:
            prev_pilots = np.array([cur[11], -cur[25], cur[39], cur[53]])
        else:
            prev_pilots = np.array([cur[11] * p, cur[25] * p, cur[39] * p, cur[53] * -p])

        if track_phase:
            cur *= np.exp(-1j * beta)
        if n >= 2:
            er = (1 - 0.1) * er + 0.1 * er_raw

        if n == 0:
            d_H = cur.copy()
        elif n == 1:
            # LONG_F tem zeros nas guardas e no DC -> não dividir por zero
            den = np.where(np.abs(LONG_F) > 0, LONG_F * 2, 1.0)
            d_H = (d_H + cur) / den
            d_H[np.abs(LONG_F) == 0] = 1.0
        elif n >= 2:
            eq = cur[DATA_IDX] / d_H[DATA_IDX]
            out.append(eq)
            metrics.append(dict(n=n, beta=beta, er=er, pilots=cur[PILOT_IDX].copy()))

    return out, metrics, d_H


def decode_data(symbols48, encoding_name):
    """Demodula + desentrelaça + depuncture + Viterbi os símbolos de dados."""
    rf, n_bpsc, n_cbps, n_dbps = ENCODINGS[encoding_name]
    bits = np.concatenate([demap(s, n_bpsc) for s in symbols48])[: n_cbps * len(symbols48)]
    deint = interleave(bits, n_bpsc, n_cbps, reverse=True)
    dep = depuncture(deint, encoding_name) if puncture_period(encoding_name) > 1 else deint
    return viterbi_decode(dep[: (len(dep) // 2) * 2])


# --------------------------------------------------------------------------- #
# Semana 7 — FCS (CRC-32), descrambling e PSDU completo
# --------------------------------------------------------------------------- #
# decode_mac.cc:142-145: boost::crc_32_type sobre o PSDU *com* o FCS incluído e
# comparação com a constante 0x2144DF1C (558161692) — o resíduo do CRC-32/ISO-HDLC.
FCS_RESIDUE = 0x2144DF1C


def crc32(data):
    """CRC-32/ISO-HDLC, igual ao boost::crc_32_type do módulo (e ao zlib)."""
    return zlib.crc32(bytes(data)) & 0xFFFFFFFF


def append_fcs(payload):
    """PSDU = payload + FCS little-endian (append_crc32_impl.cc / mac.cc:169)."""
    payload = bytes(payload)
    return payload + crc32(payload).to_bytes(4, "little")


def descramble(bits, seed=None):
    """
    Replica `decode_mac.cc::descramble`:

      * os primeiros 7 bits descodificados são o estado do LFSR (o SERVICE foi
        transmitido a zeros, portanto os 7 primeiros bits scramblerizados *são*
        o feedback do scrambler) e ficam como estão — é o `out_bytes[0]` do
        módulo;
      * a partir do bit 7, `bit ^ (s6 ^ s3)` e deslocamento do LFSR, o que
        devolve zeros nos 9 bits restantes do SERVICE.

    Devolve os bits descramblerizados: 7 bits de estado, 9 bits de SERVICE a
    zero e o PSDU.
    """
    bits = np.asarray(bits, dtype=int)
    state = 0
    if seed is None:
        for i in range(7):
            state |= int(bits[i]) << (6 - i)
    else:
        state = int(seed)
        for _ in range(7):
            f = ((state >> 6) & 1) ^ ((state >> 3) & 1)
            state = ((state << 1) & 0x7E) | f
    out = bits.copy()
    for i in range(7, len(bits)):
        f = ((state >> 6) & 1) ^ ((state >> 3) & 1)
        out[i] = bits[i] ^ f
        state = ((state << 1) & 0x7E) | f
    return out


def decode_psdu(symbols48, encoding_name, psdu_len):
    """
    Payload completo: demap -> desentrelaça -> Viterbi -> descramble -> bytes -> FCS.

    `psdu_len` é o LENGTH do SIGNAL (bytes do PSDU, incluindo o FCS).
    Devolve o PSDU, o payload sem FCS, o estado do scrambler e o resultado do CRC.
    """
    rf, n_bpsc, n_cbps, n_dbps = ENCODINGS[encoding_name]
    bits = np.concatenate([demap(s, n_bpsc) for s in symbols48])
    bits = bits[: n_cbps * len(symbols48)]
    deint = interleave(bits, n_bpsc, n_cbps, reverse=True)
    dep = depuncture(deint, encoding_name) if puncture_period(encoding_name) > 1 else deint
    decoded = viterbi_decode(dep[: (len(dep) // 2) * 2])

    lfsr_state = 0
    for i in range(7):
        lfsr_state |= int(decoded[i]) << (6 - i)

    des = descramble(decoded)
    n_bits = 8 * psdu_len
    psdu_bits = des[16:16 + n_bits]
    if len(psdu_bits) < n_bits:
        return dict(psdu=None, payload=None, lfsr_state=lfsr_state, fcs_ok=False,
                    fcs=None, service_ok=False, n_bits=len(psdu_bits))
    psdu = np.packbits(psdu_bits.reshape(-1, 8)[:, ::-1], axis=1).ravel().astype(np.uint8)
    fcs = int.from_bytes(bytes(psdu[-4:]), "little")
    return dict(psdu=psdu, payload=psdu[:-4], lfsr_state=lfsr_state,
                fcs=fcs, fcs_ok=(crc32(psdu) == FCS_RESIDUE),
                service_ok=bool(np.all(des[7:16] == 0)),
                n_bits=n_bits)


def decode_signal(rx_bits48):
    """frame_equalizer_impl.cc::decode_signal_field + parse_signal."""
    # desentrelaçar = inverter o padrão (interleave faz out[k] = in[first[k]])
    deint = np.empty(48, dtype=int)
    deint[INTERLEAVER_PATTERN] = np.asarray(rx_bits48)[:48]
    decoded = viterbi_decode(deint, final_state=0)[:24]   # sem padding no SIGNAL
    rate = 0
    for i in range(4):
        if decoded[i]:
            rate |= 1 << i
    length = 0
    for i in range(12):
        if decoded[5 + i]:
            length |= 1 << i
    parity_ok = (decoded[:17].sum() % 2) == decoded[17]
    return dict(bits=decoded, rate_field=rate, length=length, parity_ok=parity_ok,
                encoding=RATE_TO_ENCODING.get(rate), tail_ok=bool(decoded[18:].sum() == 0))


# --------------------------------------------------------------------------- #
# Cadeia completa (para os scripts das semanas 3 a 6)
# --------------------------------------------------------------------------- #
def receive(s, threshold=0.8, min_plateau=2, n_win=48, sync_length=240, delay=240,
            bw=20e6, freq=5.18e9):
    frames, (a, p, c) = sync_short(s, threshold, min_plateau, n_win)
    if not frames:
        return dict(ok=False, reason="sync_short não detetou trama", c=c)
    t0, df_short = frames[0]
    x = s[t0:] * np.exp(-1j * df_short * np.arange(len(s) - t0))
    sl = sync_long(x, sync_length=sync_length, delay=delay)
    y = sync_long_copy(x, sl["frame_start"], sl["df"])
    syms = strip_cp(y)
    # O Sync Short já corrigiu o fluxo, portanto o desvio que sobra para o
    # equalizador compensar é o que o Sync Long mede (df_long). O módulo passa
    # d_freq_offset_short - d_freq_offset; com o fluxo já corrigido as duas
    # estimativas coincidem em módulo e é o resíduo que interessa.
    eq, metrics, H = frame_equalizer(syms, bw=bw, freq=freq,
                                     eps0=sl["df"] * bw / (2 * np.pi * freq))
    sig_bits = demap(eq[0], 1) if eq else None
    sig = decode_signal(sig_bits) if sig_bits is not None else None
    return dict(ok=True, t0=t0, df_short=df_short, frame_start=sl["frame_start"],
                df_long=sl["df"], corr=sl["corr"], peaks=sl["peaks"], c=c,
                symbols=eq, metrics=metrics, H=H, signal=sig, y=y)


def evm(reference, measured):
    return float(np.sqrt(np.mean(np.abs(measured - reference) ** 2) /
                         np.mean(np.abs(reference) ** 2)))


if __name__ == "__main__":
    np.random.seed(1)
    fr = make_frame(100)
    print(f"trama: {len(fr['samples'])} amostras "
          f"({len(fr['samples']) / FS * 1e6:.1f} us), {fr['n_data_syms']} símbolos de dados")

    # 1) o STF gerado é periódico de 16 amostras?
    s = fr["samples"]
    a, p, c = autocorr_coeff(s, 48)
    print(f"c[n] na STF (amostras 20..150): min={c[20:150].min():.3f} "
          f"max={c[20:150].max():.3f}")
    print(f"c[n] antes da trama (amostras 0..0): {c[0]:.3f}")

    # 2) cadeia completa sem ruído
    rx = receive(s)
    print("sync_short t0 =", rx["t0"], " frame_start =", rx["frame_start"],
          f" df_short = {rx['df_short']:.2e} rad/am  df_long = {rx['df_long']:.2e}")
    print("SIGNAL:", rx["signal"])
    print("lts_start esperado =", fr["lts_start"], " data_start =", fr["data_start"])

    # 3) dados: bits recuperados == bits scrambler?
    bits = []
    for k, e in enumerate(rx["symbols"][1:], start=1):
        bits.append(demap(e, 1))
    coded = interleave(np.concatenate(bits), 1, 48, reverse=True)
    dec = viterbi_decode(coded[:len(fr["scrambled_bits"]) * 2])
    print("payload (bits scrambled) iguais:",
          bool(np.array_equal(dec, fr["scrambled_bits"])))

import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:math';
import 'dart:typed_data';

/// Lightweight pure-Dart Microsoft Edge Read-Aloud TTS client.
/// Uses the `te-IN-MohanNeural` voice by default to match Story Weave Web.
class EdgeTtsService {
  static const String defaultVoice = 'te-IN-MohanNeural';
  static const String fallbackVoice = 'en-IN-PrabhatNeural';

  static const String _trustedClientToken = '6A5AA1D4EAFF4E9FB37E23D68491D6F4';
  static const String _chromiumFullVersion = '143.0.3650.75';
  static const String _secMsGecVersion = '2-$_chromiumFullVersion';
  static const String _wssBase =
      'wss://speech.platform.bing.com/consumer/speech/synthesize/readaloud/edge/v1'
      '?TrustedClientToken=$_trustedClientToken';

  static const int _winEpoch = 11644473600;
  static const int _u32Mask = 0xFFFFFFFF;

  static const List<int> _sha256Initial = [
    0x6A09E667, 0xBB67AE85, 0x3C6EF372, 0xA54FF53A,
    0x510E527F, 0x9B05688C, 0x1F83D9AB, 0x5BE0CD19,
  ];
  static const List<int> _sha256State = [
    0xFD9FBEA2, 0x91243CE7, 0xBE499094, 0xCD2E1E0A,
    0x6C006F49, 0x04BD35AB, 0xFEB0A7E4, 0x03EFFBD2,
  ];
  static const List<int> _sha256Schedule = [
    0xEB24BF9E, 0x1558691F, 0xA0C09EE2, 0x0CFA32BA,
    0xA622EE8C, 0xD1DD9491, 0xC0DD25A0, 0xF9E70AB6,
    0xF0C31573, 0x7058CE4E, 0x7188E606, 0x00E5AB33,
    0xD258B060, 0x72766564,
  ];
  static const List<int> _sha256RoundConstants = [
    0x428A2F98, 0x71374491, 0xB5C0FBCF, 0xE9B5DBA5,
    0x3956C25B, 0x59F111F1, 0x923F82A4, 0xAB1C5ED5,
    0xD807AA98, 0x12835B01, 0x243185BE, 0x550C7DC3,
    0x72BE5D74, 0x80DEB1FE, 0x9BDC06A7, 0xC19BF174,
    0xE49B69C1, 0xEFBE4786, 0x0FC19DC6, 0x240CA1CC,
    0x2DE92C6F, 0x4A7484AA, 0x5CB0A9DC, 0x76F988DA,
    0x983E5152, 0xA831C66D, 0xB00327C8, 0xBF597FC7,
    0xC6E00BF3, 0xD5A79147, 0x06CA6351, 0x14292967,
    0x27B70A85, 0x2E1B2138, 0x4D2C6DFC, 0x53380D13,
    0x650A7354, 0x766A0ABB, 0x81C2C92E, 0x92722C85,
    0xA2BFE8A1, 0xA81A664B, 0xC24B8B70, 0xC76C51A3,
    0xD192E819, 0xD6990624, 0xF40E3585, 0x106AA070,
    0x19A4C116, 0x1E376C08, 0x2748774C, 0x34B0BCB5,
    0x391C0CB3, 0x4ED8AA4A, 0x5B9CCA4F, 0x682E6FF3,
    0x748F82EE, 0x78A5636F, 0x84C87814, 0x8CC70208,
    0x90BEFFFA, 0xA4506CEB, 0xBEF9A3F7, 0xC67178F2,
  ];
  static const int _sha256Adjustment = 0xC9DC06A7;
  static const List<List<int>> _cs64Coefficients = [
    [0xE82E91B1, 0xB32700D0],
    [0x44DE24C6, 0x88DFF51D],
    [0x3BEB65BC, 0x29514038],
    [0xC89C5933, 0xB328CBDF],
    [0x8D1EC211, 0xD405B4D5],
    [0x314EF5D5, 0x26E55F3C],
    [0xE92491B1, 0x607801C6],
    [0xF0A5B9D5, 0x82B2C1FB],
    [0x06064CF3, 0xFA51A3DA],
    [0xDA79FA60, 0x207CC464],
    [0xBED20560, 0x3C3C74F3],
    [0x89F9C9F8, 0xD2D14B61],
    [0x35FA38C6, 0xBB04A2C1],
    [0xCB49E3C6, 0xC5626167],
  ];
  static const int _cs64Factor = 0x82893933;
  static const int _cs64Adjustment0 = 0xF2F90B1A;
  static const int _cs64Adjustment1 = 0x0B1A0000;

  static int _rotr32(int value, int shift) {
    final u = value & _u32Mask;
    return ((u >> shift) | (u << (32 - shift))) & _u32Mask;
  }

  static int _rol16(int value) {
    final u = value & _u32Mask;
    return ((u << 16) | (u >> 16)) & _u32Mask;
  }

  static int _sigma0(int value) =>
      (_rotr32(value, 7) ^ _rotr32(value, 18) ^ ((value & _u32Mask) >> 3)) &
      _u32Mask;

  static int _sigma1(int value) =>
      (_rotr32(value, 17) ^ _rotr32(value, 19) ^ ((value & _u32Mask) >> 10)) &
      _u32Mask;

  static int _bigUint24(Uint8List b, int offset) =>
      (b[offset] << 16) | (b[offset + 1] << 8) | b[offset + 2];

  static int _bigUint32(Uint8List b, int offset) =>
      (b[offset] << 24) |
      (b[offset + 1] << 16) |
      (b[offset + 2] << 8) |
      b[offset + 3];

  static List<int> _sha256Rounds(
    List<int> state,
    List<int> words, {
    int firstRound = 0,
  }) {
    int a = state[0],
        b = state[1],
        c = state[2],
        d = state[3],
        e = state[4],
        f = state[5],
        g = state[6],
        h = state[7];

    for (int i = firstRound; i < 64; i++) {
      final k = (firstRound == 14 && i == 14)
          ? _sha256Adjustment
          : _sha256RoundConstants[i];
      final s1 = _rotr32(e, 6) ^ _rotr32(e, 11) ^ _rotr32(e, 25);
      final ch = g ^ (e & (f ^ g));
      final t1 = (h + s1 + ch + k + words[i]) & _u32Mask;
      final s0 = _rotr32(a, 2) ^ _rotr32(a, 13) ^ _rotr32(a, 22);
      final maj = (a & b) | (c & (a | b));
      final t2 = (s0 + maj) & _u32Mask;

      h = g;
      g = f;
      f = e;
      e = (d + t1) & _u32Mask;
      d = c;
      c = b;
      b = a;
      a = (t1 + t2) & _u32Mask;
    }
    return [a, b, c, d, e, f, g, h];
  }

  static void _expandSha256Schedule(List<int> words, {int firstWord = 16}) {
    for (int i = firstWord; i < 64; i++) {
      final s1 = _sigma1(words[i - 2]);
      final s0 = _sigma0(words[i - 15]);
      words[i] = (s1 + words[i - 7] + s0 + words[i - 16]) & _u32Mask;
    }
  }

  static List<int> _sha256Init(Uint8List salt7) {
    final words = List<int>.filled(64, 0);
    words[14] = _bigUint24(salt7, 0);
    words[15] = _bigUint32(salt7, 3);
    for (int i = 16; i < 30; i++) {
      int value = _sha256Schedule[i - 16];
      if (i - 2 >= 14) {
        final s1 = _sigma1(words[i - 2]);
        value += (i == 16) ? (s1 ^ 0x000B92C0) : s1;
      }
      if (i - 7 >= 14) value += words[i - 7];
      if (i - 15 >= 14) {
        final s0 = _sigma0(words[i - 15]);
        value += (i == 29) ? (s0 ^ 0x059C0B80) : s0;
      }
      words[i] = value & _u32Mask;
    }
    words[30] = (_sigma1(words[28]) +
            words[23] +
            _sigma0(words[15]) +
            words[14] +
            _sha256Adjustment -
            _sha256RoundConstants[14]) &
        _u32Mask;
    _expandSha256Schedule(words, firstWord: 31);
    final working = _sha256Rounds(_sha256State, words, firstRound: 14);
    return List<int>.generate(8, (i) => (_sha256Initial[i] + working[i]) & _u32Mask);
  }

  static Uint8List _sha256Digest(Uint8List data) {
    final length = 57 + data.length;
    final rem = data.length - 7;
    final padZeros = (55 - length) % 64;
    final padded = Uint8List(rem + 1 + padZeros + 8);
    padded.setRange(0, rem, data, 7);
    padded[rem] = 0x80;
    final bitLen = length * 8;
    padded[padded.length - 4] = (bitLen >> 24) & 0xFF;
    padded[padded.length - 3] = (bitLen >> 16) & 0xFF;
    padded[padded.length - 2] = (bitLen >> 8) & 0xFF;
    padded[padded.length - 1] = bitLen & 0xFF;

    var state = _sha256Init(Uint8List.sublistView(data, 0, 7));
    final blockWords = List<int>.filled(64, 0);
    for (int offset = 0; offset < padded.length; offset += 64) {
      for (int i = 0; i < 16; i++) {
        blockWords[i] = _bigUint32(padded, offset + i * 4);
      }
      _expandSha256Schedule(blockWords, firstWord: 16);
      final working = _sha256Rounds(state, blockWords);
      for (int i = 0; i < 8; i++) {
        state[i] = (state[i] + working[i]) & _u32Mask;
      }
    }

    final out = Uint8List(32);
    for (int i = 0; i < 8; i++) {
      out[i * 4] = (state[i] >> 24) & 0xFF;
      out[i * 4 + 1] = (state[i] >> 16) & 0xFF;
      out[i * 4 + 2] = (state[i] >> 8) & 0xFF;
      out[i * 4 + 3] = state[i] & 0xFF;
    }
    return out;
  }

  static List<int> _wordsLe4Even(Uint8List data) {
    final rem = data.length % 4;
    final padLen = rem == 0 ? data.length : data.length + (4 - rem);
    final padded = Uint8List(padLen)..setRange(0, data.length, data);
    final words = <int>[];
    for (int i = 0; i < padded.length; i += 4) {
      words.add(padded[i] |
          (padded[i + 1] << 8) |
          (padded[i + 2] << 16) |
          (padded[i + 3] << 24));
    }
    if (words.length.isOdd) words.add(0);
    return words;
  }

  static List<int> _cs64Digest(Uint8List data, Uint8List digest) {
    final keyA =
        ((digest[0] | (digest[1] << 8) | (digest[2] << 16) | (digest[3] << 24)) | 1) &
            _u32Mask;
    final keyB =
        ((digest[4] | (digest[5] << 8) | (digest[6] << 16) | (digest[7] << 24)) | 1) &
            _u32Mask;

    final factors = [
      (keyA * _cs64Factor) & _u32Mask,
      (keyB * _cs64Factor) & _u32Mask,
    ];
    final terms = <int>[];
    final offsets = <int>[];
    for (int i = 0; i < _cs64Coefficients.length; i++) {
      terms.add((_cs64Coefficients[i][0] * factors[i % 2]) & _u32Mask);
      offsets.add(_cs64Coefficients[i][1]);
    }

    final prefixed = Uint8List(data.length + 1)..setRange(1, data.length + 1, data);
    final extraWords = _wordsLe4Even(prefixed);
    for (int i = 0; i < extraWords.length; i++) {
      final w = extraWords[i];
      int term = w * (i.isEven ? keyA : keyB);
      int off = _rol16(w) * (i.isEven ? 0xEF0569FB : 0xC31713DB);
      if (i == 0) {
        term += _cs64Adjustment0 * factors[0];
        off += _cs64Adjustment1;
      }
      terms.add(term & _u32Mask);
      offsets.add(off & _u32Mask);
    }

    int swapAcc = 0, swapLast = 0, state = 0, acc = 0;
    for (int i = 0; i < terms.length; i += 2) {
      final x = terms[i];
      final y = terms[i + 1];
      var t = _rol16((offsets[i] + x) & _u32Mask);
      var q = (t * 0x76F50F34) & _u32Mask;
      swapAcc = (swapAcc + ((_rol16(q) * 0xC3EFEA97 + q) & _u32Mask)) & _u32Mask;

      t = _rol16((offsets[i + 1] + y) & _u32Mask);
      q = (t * 0x1881CE3C) & _u32Mask;
      swapLast = (_rol16(q) * 0x35BD1EC9 + q) & _u32Mask;
      swapAcc = (swapAcc + swapLast) & _u32Mask;

      state = (state * keyA + x) & _u32Mask;
      state = (_rol16(state) * 0xCF98B111) & _u32Mask;
      state = (_rol16(state) * 0x87085B9F) & _u32Mask;
      state = (_rol16(state) * 0x12CEB96D) & _u32Mask;
      state = (_rol16(state) * 0x257E1D83) & _u32Mask;
      acc = (acc + state) & _u32Mask;

      t = (state * keyB + y) & _u32Mask;
      t = (_rol16(t) * 0xA27416F5) & _u32Mask;
      t = (_rol16(t) * 0xD38396FF) & _u32Mask;
      state = (_rol16((_rol16(t) * 0x7C932B89) & _u32Mask) * 0xBFA49F69) & _u32Mask;
      acc = (acc + state) & _u32Mask;
    }

    return [swapLast ^ state, swapAcc ^ acc];
  }

  /// Generates the Edge TTS v2 `Sec-MS-GEC` token for the given Unix timestamp (seconds).
  static String generateSecMsGecV2([double? unixTimestampSeconds]) {
    double ticks =
        unixTimestampSeconds ?? (DateTime.now().toUtc().millisecondsSinceEpoch / 1000.0);
    ticks += _winEpoch;
    ticks -= ticks % 300;
    final ticksInt = (ticks * 10000000.0).round();
    final raw = Uint8List.fromList(ascii.encode('$ticksInt$_trustedClientToken'));

    final digest = _sha256Digest(raw);
    final csWords = _cs64Digest(raw, digest);
    final csBytes = Uint8List(8);
    for (int w = 0; w < 2; w++) {
      final val = csWords[w];
      csBytes[w * 4] = val & 0xFF;
      csBytes[w * 4 + 1] = (val >> 8) & 0xFF;
      csBytes[w * 4 + 2] = (val >> 16) & 0xFF;
      csBytes[w * 4 + 3] = (val >> 24) & 0xFF;
    }

    String toUpperHex(Uint8List bytes) => bytes
        .map((b) => b.toRadixString(16).padLeft(2, '0'))
        .join()
        .toUpperCase();

    return '${toUpperHex(csBytes)}-${toUpperHex(digest)}';
  }

  static String escapeXml(String text) {
    return text
        .replaceAll('&', '&amp;')
        .replaceAll('<', '&lt;')
        .replaceAll('>', '&gt;')
        .replaceAll('"', '&quot;')
        .replaceAll("'", '&apos;');
  }

  static String _randomHex(int byteCount) {
    final rng = Random.secure();
    return List.generate(
      byteCount,
      (_) => rng.nextInt(256).toRadixString(16).padLeft(2, '0'),
    ).join();
  }

  static String _jsUtcDateString() {
    final now = DateTime.now().toUtc();
    const days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
    const months = [
      'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun',
      'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec',
    ];
    String two(int n) => n.toString().padLeft(2, '0');
    return '${days[now.weekday - 1]} ${months[now.month - 1]} ${two(now.day)} '
        '${now.year} ${two(now.hour)}:${two(now.minute)}:${two(now.second)} '
        'GMT+0000 (Coordinated Universal Time)';
  }

  /// Extracts MP3 audio payload bytes from an Edge TTS WebSocket binary frame, or returns empty.
  static Uint8List extractAudioFromBinaryFrame(Uint8List frame) {
    if (frame.length < 2) return Uint8List(0);
    final headerLen = (frame[0] << 8) | frame[1];
    if (headerLen <= 0 || 2 + headerLen > frame.length) return Uint8List(0);
    final header = utf8.decode(Uint8List.sublistView(frame, 2, 2 + headerLen), allowMalformed: true);
    if (!header.contains('Path:audio')) return Uint8List(0);
    return Uint8List.sublistView(frame, 2 + headerLen);
  }

  /// Synthesizes [text] via Edge TTS (`te-IN-MohanNeural` by default) to raw MP3 bytes.
  /// Returns null if the WebSocket handshake or stream fails so callers can gracefully fallback.
  static Future<Uint8List?> synthesize(
    String text, {
    String voice = defaultVoice,
    Duration timeout = const Duration(seconds: 22),
  }) async {
    final clean = text.trim();
    if (clean.isEmpty) return null;

    final connId = _randomHex(16);
    final muid = _randomHex(16).toUpperCase();
    final secMsGec = generateSecMsGecV2();
    final wsUrl =
        '$_wssBase&ConnectionId=$connId&Sec-MS-GEC=$secMsGec&Sec-MS-GEC-Version=$_secMsGecVersion';

    WebSocket? socket;
    try {
      socket = await WebSocket.connect(
        wsUrl,
        headers: {
          'Pragma': 'no-cache',
          'Cache-Control': 'no-cache',
          'Origin': 'chrome-extension://jdiccldimpdaibmpdkjnbmckianbfold',
          'User-Agent':
              'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36 Edg/143.0.0.0',
          'Accept-Language': 'en-US,en;q=0.9',
          'Cookie': 'muid=$muid;',
        },
      ).timeout(const Duration(seconds: 10));

      final ts = _jsUtcDateString();
      socket.add(
        'X-Timestamp:$ts\r\n'
        'Content-Type:application/json; charset=utf-8\r\n'
        'Path:speech.config\r\n\r\n'
        '{"context":{"synthesis":{"audio":{"metadataoptions":{'
        '"sentenceBoundaryEnabled":"false","wordBoundaryEnabled":"false"'
        '},"outputFormat":"audio-24khz-48kbitrate-mono-mp3"}}}}\r\n',
      );

      final ssml =
          "<speak version='1.0' xmlns='http://www.w3.org/2001/10/synthesis' xml:lang='en-US'>"
          "<voice name='$voice'>"
          "<prosody pitch='+0Hz' rate='+0%' volume='+0%'>"
          '${escapeXml(clean)}'
          '</prosody>'
          '</voice>'
          '</speak>';

      final reqId = _randomHex(16);
      socket.add(
        'X-RequestId:$reqId\r\n'
        'Content-Type:application/ssml+xml\r\n'
        'X-Timestamp:${ts}Z\r\n'
        'Path:ssml\r\n\r\n'
        '$ssml',
      );

      final audioBuilder = BytesBuilder(copy: false);
      final completer = Completer<Uint8List?>();

      late StreamSubscription<dynamic> sub;
      sub = socket.listen(
        (message) {
          if (message is String) {
            if (message.contains('Path:turn.end')) {
              if (!completer.isCompleted) {
                completer.complete(audioBuilder.toBytes());
              }
            }
          } else if (message is List<int>) {
            final frame = message is Uint8List ? message : Uint8List.fromList(message);
            final payload = extractAudioFromBinaryFrame(frame);
            if (payload.isNotEmpty) {
              audioBuilder.add(payload);
            }
          }
        },
        onError: (_) {
          if (!completer.isCompleted) completer.complete(null);
        },
        onDone: () {
          if (!completer.isCompleted) {
            final bytes = audioBuilder.toBytes();
            completer.complete(bytes.isNotEmpty ? bytes : null);
          }
        },
        cancelOnError: true,
      );

      final result = await completer.future.timeout(timeout, onTimeout: () => null);
      await sub.cancel();
      if (result != null && result.length > 512) {
        return result;
      }
    } catch (_) {
      return null;
    } finally {
      try {
        await socket?.close();
      } catch (_) {}
    }
    return null;
  }
}

import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';
import 'package:http/http.dart' as http;
import 'package:path_provider/path_provider.dart';
import '../config/app_version.dart';
import '../models/story_model.dart';
import 'edge_tts_service.dart';
import 'storage_service.dart';

enum ServerStatus { online, wakingUp, offline, checking }

class ApiService {
  static final ApiService _instance = ApiService._internal();
  factory ApiService() => _instance;
  ApiService._internal();

  static const String _defaultBackendUrl = String.fromEnvironment(
    'STORY_WEAVE_API_URL',
    defaultValue: '',
  );
  static const String _supabaseUrl = String.fromEnvironment(
    'SUPABASE_URL',
    defaultValue: '',
  );
  static const String _supabaseKey = String.fromEnvironment(
    'SUPABASE_KEY',
    defaultValue: '',
  );

  String _baseUrl = _defaultBackendUrl.isNotEmpty
      ? _defaultBackendUrl
      : 'http://10.0.2.2:8000';
  ServerStatus currentStatus = ServerStatus.checking;
  final Map<String, String> _sessionCookies = {};
  String? _csrfToken;

  bool lastGenerationUsedFallback = false;
  String? lastFallbackReason;

  String get baseUrl => _baseUrl;
  static bool get hasSupabaseCloudSync =>
      _supabaseUrl.trim().isNotEmpty && _supabaseKey.trim().isNotEmpty;

  Future<void> init() async {
    final saved = await StorageService.getBaseUrl();
    if (_defaultBackendUrl.isNotEmpty) {
      _baseUrl = _defaultBackendUrl;
    } else if (saved.isNotEmpty) {
      _baseUrl = saved;
    }
  }

  void updateBaseUrl(String newUrl) {
    _baseUrl = newUrl.trim();
    if (_baseUrl.endsWith('/')) {
      _baseUrl = _baseUrl.substring(0, _baseUrl.length - 1);
    }
  }

  String? _resolveMediaUrl(String? url) {
    if (url == null || url.trim().isEmpty) return null;
    final trimmed = url.trim();
    if (trimmed.startsWith('http://') || trimmed.startsWith('https://')) {
      return trimmed;
    }
    if (_isLoopbackOrEmulatorHost(_baseUrl) && currentStatus != ServerStatus.online) {
      return trimmed;
    }
    if (trimmed.startsWith('/')) {
      return '$_baseUrl$trimmed';
    }
    return '$_baseUrl/$trimmed';
  }

  static bool _isLoopbackOrEmulatorHost(String url) {
    final lower = url.toLowerCase();
    return lower.contains('10.0.2.2') ||
        lower.contains('127.0.0.1') ||
        lower.contains('localhost');
  }

  Map<String, String> _buildHeaders() {
    final headers = <String, String>{
      'Content-Type': 'application/json',
      'Accept': 'application/json',
    };
    if (_sessionCookies.isNotEmpty) {
      headers['Cookie'] = _sessionCookies.entries
          .map((e) => '${e.key}=${e.value}')
          .join('; ');
    }
    if (_csrfToken != null) {
      headers['X-CSRFToken'] = _csrfToken!;
    }
    return headers;
  }

  void _extractCookies(http.Response response) {
    final rawCookie = response.headers['set-cookie'];
    if (rawCookie == null || rawCookie.isEmpty) return;
    // Split multiple Set-Cookie values without splitting Expires=Wed, 21 Oct... dates.
    final cookies = rawCookie.split(RegExp(r',(?=\s*[^;,\s]+=)'));
    for (final c in cookies) {
      final firstPair = c.split(';')[0];
      final eqIdx = firstPair.indexOf('=');
      if (eqIdx > 0) {
        final name = firstPair.substring(0, eqIdx).trim();
        final val = firstPair.substring(eqIdx + 1).trim();
        _sessionCookies[name] = val;
        if (name.toLowerCase().contains('csrf')) {
          _csrfToken = val;
        }
      }
    }
  }

  Future<ServerStatus> checkHealth({
    Function(String msg)? onWakeProgress,
  }) async {
    currentStatus = ServerStatus.checking;
    try {
      final uri = Uri.parse('$_baseUrl/health');
      final res = await http.get(uri).timeout(const Duration(seconds: 4));
      _extractCookies(res);
      if (res.statusCode == 200) {
        currentStatus = ServerStatus.online;
        return ServerStatus.online;
      }
    } catch (_) {
      if (_baseUrl.contains('onrender.com') ||
          _baseUrl.contains('render') ||
          _baseUrl.contains('pythonanywhere')) {
        currentStatus = ServerStatus.wakingUp;
        onWakeProgress?.call('Waking up cloud server instance...');
        for (int i = 0; i < 3; i++) {
          await Future.delayed(const Duration(seconds: 2));
          try {
            final res = await http
                .get(Uri.parse('$_baseUrl/health'))
                .timeout(const Duration(seconds: 5));
            if (res.statusCode == 200) {
              currentStatus = ServerStatus.online;
              return ServerStatus.online;
            }
          } catch (_) {}
        }
      }
    }
    currentStatus = ServerStatus.offline;
    return ServerStatus.offline;
  }

  Future<StoryModel> generateStory({
    required String title,
    required String genre,
    required String description,
    String? geminiApiKey,
    Function(String status)? onProgress,
  }) async {
    final customKey = geminiApiKey ?? await StorageService.getApiKey();
    lastGenerationUsedFallback = false;
    lastFallbackReason = null;

    onProgress?.call('Connecting to Story Weave server...');
    final uri = Uri.parse('$_baseUrl/api/generate');

    try {
      final body = json.encode({
        'title': title,
        'genre': genre,
        'description': description,
        'gemini_api_key': customKey,
        'source': 'mobile',
        'save': true,
      });

      onProgress?.call('Weaving story with AI engine...');
      final response = await http
          .post(uri, headers: _buildHeaders(), body: body)
          .timeout(const Duration(seconds: 35));

      _extractCookies(response);

      if (response.statusCode == 200) {
        final data = json.decode(utf8.decode(response.bodyBytes));
        currentStatus = ServerStatus.online;
        lastGenerationUsedFallback = data['used_fallback'] == true;
        lastFallbackReason = data['fallback_reason']?.toString();

        final parsed = StoryModel.fromMap(data);
        return parsed.copyWith(
          audioUrl: _resolveMediaUrl(parsed.audioUrl),
        );
      }
      lastFallbackReason = 'Server returned HTTP ${response.statusCode}';
    } catch (e) {
      currentStatus = ServerStatus.offline;
      lastFallbackReason = 'Server unreachable ($e)';
    }

    onProgress?.call('Generating using offline story engine...');
    lastGenerationUsedFallback = true;
    return generateClientFallback(title, genre, description);
  }

  static const Map<String, List<List<String>>> _genreCharacterPools = {
    'Science': [
      ['Dr. Nadia', 'a curious biochemist mapping cellular pathways', 'Pip', 'a nimble micro-drone built to trace energy pulses', 'a sunlit research dome humming with glass instruments'],
      ['Aarav', 'a young marine biologist listening to reef acoustics', 'Coralie', 'an observant oceanographer who sketches currents', 'a glowing tidal laboratory overlooking a coral bay'],
      ['Dr. Kenji', 'a patient physicist studying magnetic aurora waves', 'Sana', 'an inventive engineer calibrating solar sails', 'a high-altitude observatory beneath shimmering skies'],
      ['Mira', 'a botanist decoding how ancient roots share nutrients', 'Theo', 'a soil ecologist who follows underground trails', 'a misty glasshouse filled with bioluminescent ferns'],
      ['Caleb', 'a curious young astronomer tracking comet dust', 'Priya', 'a sharp robotics designer with a spectroscope', 'a rooftop star-deck buzzing with quiet telemetry'],
      ['Hana', 'a dedicated immunologist watching microscopic defenses', 'Rohan', 'a steady lab navigator guiding nutrient streams', 'the luminous micro-world of living channels'],
    ],
    'Fantasy': [
      ['Rowan', 'a lantern-maker apprentice catching stray sparks', 'Sylvi', 'a silver-winged fox who remembers forgotten paths', 'a mossy valley where lanterns float like fireflies'],
      ['Tamsin', 'a mapmaker whose ink shimmers in moonlight', 'Corvus', 'a gentle clockwork raven with a brass compass', 'an ancient library built inside a hollow redwood'],
      ['Kaelen', 'a glassblower shaping bells that hold echoes', 'Nimue', 'a river sprite tending crystal stepping-stones', 'a misty canyon where waterfalls sing in harmony'],
      ['Bryn', 'a young herbalist brewing warm starlight tea', 'Pippin', 'a stone gargoyle who prefers gardening to guarding', 'a hidden courtyard atop cloud-wrapped cliffs'],
      ['Elodie', 'a sky-weaver mending torn aurora ribbons', 'Garrick', 'a soft-spoken cloud-bear carrying spools of light', 'the floating islands above the velvet horizon'],
      ['Soren', 'a young baker whose loaves glow with warmth', 'Faye', 'a mischievous breeze spirit carrying pine scents', 'a cobblestone village beside singing pines'],
    ],
    'Education': [
      ['Ananya', 'a thoughtful student turning big questions into sketches', 'Kabir', 'a hands-on builder testing ideas with paper and string', 'a bright workshop classroom full of gears and books'],
      ['Mateo', 'a young historian collecting neighborhood stories', 'Zoe', 'a curious reporter carrying a worn notebook', 'a sunlit community museum with brass magnifying glasses'],
      ['Noor', 'a math puzzle enthusiast spotting patterns everywhere', 'Samir', 'a patient coder turning patterns into music', 'a quiet study corner overlooking a botanical garden'],
      ['Clara', 'a young geologist collecting river pebbles', 'Devon', 'an amateur cartographer drawing contour maps', 'a winding canyon trail etched with ancient stone layers'],
    ],
    'Mythology': [
      ['Arjun', 'a fearless flute-player whose melody calms tempests', 'Tara', 'a steadfast guardian carrying a bronze sun-mirror', 'a marble sanctuary perched above mist-veiled peaks'],
      ['Kassandra', 'a weaver of golden tapestries foretelling seasons', 'Nikos', 'a swift messenger wearing winged copper sandals', 'an olive-lined ridge overlooking the sapphire sea'],
      ['Eir', 'a quiet healer gathering dew from sacred ash leaves', 'Fenrir', 'a noble silver wolf bound by an oath of peace', 'a frost-kissed fjord lit by emerald northern lights'],
      ['Kiran', 'a young charioteer racing the monsoon winds', 'Nila', 'a lotus-keeper guiding lost travelers across waters', 'a tranquil temple lake glowing with floating lamps'],
    ],
    'Sci-Fi': [
      ['Zara', 'a starship navigator reading pulse-beacons across nebulae', 'Kip', 'a cheerful repair bot fluent in whistling signals', 'an orbital conservatory drifting beside Saturn rings'],
      ['Tariq', 'a terraforming botanist coaxing blooms on red dust', 'Juno', 'a rover pilot mapping subterranean ice caves', 'a sunlit glass biodome on the rim of a Martian crater'],
      ['Vesper', 'a signal linguist decoding deep-space songs', 'Milo', 'a zero-gravity gardener tending floating citrus trees', 'a quiet deep-space relay station bathed in starlight'],
      ['Rafi', 'a cryo-ship engineer awakening a peaceful colony', 'Iris', 'a holographic cartographer projecting new worlds', 'the bridge of a silent silver vessel entering orbit'],
    ],
    'Drama': [
      ['Meenakshi', 'a determined violin restorer rebuilding an heirloom', 'Vikram', 'a retired stage carpenter who knows theater secrets', 'a rain-washed coastal town with a shuttered concert hall'],
      ['Julian', 'a quiet lighthouse keeper writing letters to the horizon', 'Hannah', 'a returning painter unpacking old canvases', 'a cliffside cottage smelling of cedar and salt'],
      ['Neha', 'a young baker trying to save her family storefront', 'Aravind', 'a lifelong neighbor who remembers the first recipe', 'a warm corner street glowing with morning lantern light'],
      ['Lucas', 'a city clockmaker racing to fix the town chimes', 'Sofia', 'a music teacher rallying children for the festival', 'a snow-dusted square beneath copper clock towers'],
    ],
  };

  static int _stableHash(String input) {
    int hash = 2166136261;
    for (final code in input.codeUnits) {
      hash ^= code;
      hash = (hash * 16777619) & 0x7FFFFFFF;
    }
    return hash;
  }

  static String cleanTextForTts(String text) {
    return text
        .replaceAll(
          RegExp(
            r'^(Title|Genre|Characters|Concept|Original Concept|Introduction|Story|Conclusion):\s*',
            caseSensitive: false,
            multiLine: true,
          ),
          '',
        )
        .replaceAll(RegExp(r'[#*_~`\r\n\t]', unicode: true), ' ')
        .replaceAll(RegExp(r'\s+'), ' ')
        .trim();
  }

  /// Splits story text into sentence/word-safe segments (<= [maxChunkChars]) for TTS endpoints.
  static List<String> splitTextForTtsChunks(
    String rawText, {
    int maxChunkChars = 175,
    int maxChunks = 16,
  }) {
    final clean = cleanTextForTts(rawText);
    if (clean.isEmpty) return [];

    final chunks = <String>[];
    String remaining = clean;
    while (remaining.isNotEmpty && chunks.length < maxChunks) {
      if (remaining.length <= maxChunkChars) {
        chunks.add(remaining);
        break;
      }
      final window = remaining.substring(0, maxChunkChars);
      int splitAt = -1;
      for (final punct in ['. ', '! ', '? ', '; ', ', ']) {
        final idx = window.lastIndexOf(punct);
        if (idx > maxChunkChars ~/ 2 && idx + punct.length > splitAt) {
          splitAt = idx + 1;
        }
      }
      if (splitAt <= 0) {
        final spaceIdx = window.lastIndexOf(' ');
        splitAt = spaceIdx > maxChunkChars ~/ 3 ? spaceIdx : maxChunkChars;
      }
      final part = remaining.substring(0, splitAt).trim();
      if (part.isNotEmpty) chunks.add(part);
      remaining = remaining.substring(splitAt).trim();
    }
    return chunks;
  }

  /// Strips leading ID3v2 metadata headers so sequential MP3 clips concatenate cleanly.
  static Uint8List stripId3v2Tag(Uint8List bytes) {
    if (bytes.length < 10 ||
        bytes[0] != 0x49 ||
        bytes[1] != 0x44 ||
        bytes[2] != 0x33) {
      return bytes;
    }
    final tagSize = ((bytes[6] & 0x7F) << 21) |
        ((bytes[7] & 0x7F) << 14) |
        ((bytes[8] & 0x7F) << 7) |
        (bytes[9] & 0x7F);
    int offset = 10 + tagSize;
    if ((bytes[5] & 0x10) != 0) offset += 10;
    if (offset >= bytes.length) return Uint8List(0);
    return Uint8List.sublistView(bytes, offset);
  }

  static Uint8List concatenateMp3Chunks(List<Uint8List> chunks) {
    final builder = BytesBuilder(copy: false);
    for (int i = 0; i < chunks.length; i++) {
      final chunk = i == 0 ? chunks[i] : stripId3v2Tag(chunks[i]);
      if (chunk.isNotEmpty) {
        builder.add(chunk);
      }
    }
    return builder.toBytes();
  }

  static String buildFallbackTtsUrl(String text) {
    final chunks = splitTextForTtsChunks(text, maxChunkChars: 180, maxChunks: 1);
    final sample = chunks.isNotEmpty ? chunks.first : cleanTextForTts(text);
    final encoded = Uri.encodeComponent(sample);
    return 'https://translate.google.com/translate_tts?ie=UTF-8&q=$encoded&tl=en-IN&client=tw-ob';
  }

  StoryModel generateClientFallback(
      String title, String genre, String description) {
    final cleanTitle = title.trim().isEmpty ? 'An Unwritten Journey' : title.trim();
    final cleanGenre = _genreCharacterPools.containsKey(genre) ? genre : 'Fantasy';
    final cleanDesc = description.trim().isEmpty
        ? 'A memorable journey inspired by $cleanTitle.'
        : description.trim();

    final pool = _genreCharacterPools[cleanGenre]!;
    final hash = _stableHash('${cleanTitle.toLowerCase()}|${cleanGenre.toLowerCase()}');
    final entry = pool[hash % pool.length];
    final name1 = entry[0];
    final role1 = entry[1];
    final name2 = entry[2];
    final role2 = entry[3];
    final setting = entry[4];

    final storyText = """Title:
$cleanTitle

Genre:
$cleanGenre

Concept:
$cleanDesc

Characters:
1. $name1: ${role1[0].toUpperCase()}${role1.substring(1)}.
2. $name2: ${role2[0].toUpperCase()}${role2.substring(1)}.

Introduction:
Inside $setting, the story of $cleanTitle began on a quiet morning filled with promise. $name1 paused to take in the horizon, knowing the day ahead would test both heart and curiosity. Beside them stood $name2, ready to face whatever mystery waited beyond the first step.

Story:
Their shared purpose was clear: $cleanDesc As they moved deeper into $setting, unexpected obstacles tested their patience and forced them to notice subtle clues around them. Whenever doubt crept in, $name1 offered steady encouragement while $name2 discovered a clever new path forward. Together they unraveled the quiet mystery at the heart of $cleanTitle, learning that patience and empathy unlock doors that haste can never open.

Conclusion:
As evening settled peacefully over $setting, $name1 and $name2 looked back with gratitude, knowing the spirit of $cleanTitle would inspire everyone who heard their tale.""";

    final seed = hash % 100000;
    final visualPrompt = 'Cinematic digital illustration of $cleanTitle in $setting with $name1 and $name2, $cleanGenre atmosphere, volumetric lighting, 8k render.';
    final encodedPrompt = Uri.encodeComponent(
        'High quality detailed illustration. Sharp focus. Scene: $visualPrompt --no blurry, low resolution, distorted, extra limbs, text, watermark');
    final imageUrl =
        'https://image.pollinations.ai/prompt/$encodedPrompt?width=512&height=512&seed=$seed';

    return StoryModel(
      id: 'story_${DateTime.now().millisecondsSinceEpoch}',
      title: cleanTitle,
      genre: cleanGenre,
      concept: cleanDesc,
      storyText: storyText,
      visualPrompt: visualPrompt,
      imageUrl: imageUrl,
      audioUrl: buildFallbackTtsUrl(storyText),
      source: 'mobile',
    );
  }

  Future<String?> synthesizeAudio(String text) async {
    if (!_isLoopbackOrEmulatorHost(_baseUrl) || currentStatus == ServerStatus.online) {
      try {
        final uri = Uri.parse('$_baseUrl/api/generate_audio');
        final res = await http
            .post(
              uri,
              headers: _buildHeaders(),
              body: json.encode({'text': text}),
            )
            .timeout(const Duration(seconds: 15));
        if (res.statusCode == 200) {
          final data = json.decode(utf8.decode(res.bodyBytes));
          final resolved = _resolveMediaUrl(data['audio_url']?.toString());
          if (resolved != null) return resolved;
        }
      } catch (_) {}
    }

    try {
      return buildFallbackTtsUrl(text);
    } catch (_) {
      return null;
    }
  }

  /// Resolves or synthesizes a complete playable & shareable local MP3 file for [storyText].
  /// Checks cached files first, tries valid non-loopback remote MP3 URLs, and otherwise
  /// stitches multi-chunk TTS MPEG frames cleanly so full-story playback & sharing work offline from Render.
  Future<String?> synthesizeFullStoryAudioFile(
    String storyText, {
    String? preferredAudioUrl,
  }) async {
    try {
      final clean = cleanTextForTts(storyText);
      final cacheSeed = (clean.isNotEmpty ? clean : (preferredAudioUrl ?? '')).trim();
      if (cacheSeed.isEmpty) return null;

      final tempDir = await getTemporaryDirectory();
      final outFile = File(
        '${tempDir.path}${Platform.pathSeparator}sw_mohan_${_stableHash(cacheSeed).toRadixString(16)}.mp3',
      );
      if (outFile.existsSync() && outFile.lengthSync() > 1024) {
        return outFile.path;
      }

      if (preferredAudioUrl != null && preferredAudioUrl.trim().isNotEmpty) {
        final trimmed = preferredAudioUrl.trim();
        if (!trimmed.startsWith('http://') && !trimmed.startsWith('https://')) {
          if (!trimmed.startsWith('/') && File(trimmed).existsSync()) {
            return trimmed;
          }
        } else {
          final isGoogleTts = trimmed.contains('translate.google.com');
          final isDeadLocal = _isLoopbackOrEmulatorHost(trimmed) && currentStatus != ServerStatus.online;
          if (!isGoogleTts && !isDeadLocal) {
            try {
              final res = await http.get(
                Uri.parse(trimmed),
                headers: {
                  'User-Agent': 'Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 Chrome/120.0.0.0 Mobile Safari/537.36',
                  'Accept': 'audio/*,*/*;q=0.8',
                },
              ).timeout(Duration(seconds: _isLoopbackOrEmulatorHost(trimmed) ? 3 : 12));
              if (res.statusCode == 200 && res.bodyBytes.length > 1024) {
                await outFile.writeAsBytes(res.bodyBytes, flush: true);
                return outFile.path;
              }
            } catch (_) {}
          }
        }
      }

      // 1. Try live FastAPI audio endpoint if available (already uses Edge TTS Mohan voice).
      if (!_isLoopbackOrEmulatorHost(_baseUrl) || currentStatus == ServerStatus.online) {
        try {
          final apiRes = await http
              .post(
                Uri.parse('$_baseUrl/api/generate_audio'),
                headers: _buildHeaders(),
                body: json.encode({'text': storyText}),
              )
              .timeout(const Duration(seconds: 12));
          if (apiRes.statusCode == 200) {
            final data = json.decode(utf8.decode(apiRes.bodyBytes));
            final resolved = _resolveMediaUrl(data['audio_url']?.toString());
            if (resolved != null && resolved.startsWith('http')) {
              final dl = await http.get(Uri.parse(resolved)).timeout(const Duration(seconds: 12));
              if (dl.statusCode == 200 && dl.bodyBytes.length > 1024) {
                await outFile.writeAsBytes(dl.bodyBytes, flush: true);
                return outFile.path;
              }
            }
          }
        } catch (_) {}
      }

      // 2. Direct Edge TTS (te-IN-MohanNeural, then related en-IN-PrabhatNeural) right from mobile.
      if (clean.isNotEmpty) {
        for (final voice in const [
          EdgeTtsService.defaultVoice,
          EdgeTtsService.fallbackVoice,
        ]) {
          final edgeChunks = splitTextForTtsChunks(clean, maxChunkChars: 1400, maxChunks: 4);
          final parts = <Uint8List>[];
          bool failed = false;
          for (final seg in edgeChunks) {
            final bytes = await EdgeTtsService.synthesize(seg, voice: voice);
            if (bytes == null || bytes.length <= 512) {
              failed = true;
              break;
            }
            parts.add(bytes);
          }
          if (!failed && parts.isNotEmpty) {
            final combinedEdge = concatenateMp3Chunks(parts);
            if (combinedEdge.length > 1024) {
              await outFile.writeAsBytes(combinedEdge, flush: true);
              return outFile.path;
            }
          }
        }
      }

      // 3. Fallback: multi-chunk Indian-English (en-IN) TTS so full narration & sharing always succeed.
      final chunks = splitTextForTtsChunks(storyText, maxChunkChars: 175, maxChunks: 16);
      if (chunks.isEmpty) return null;

      final fetched = <Uint8List>[];
      const int batchSize = 3;
      for (int i = 0; i < chunks.length; i += batchSize) {
        final batch = chunks.sublist(i, i + batchSize > chunks.length ? chunks.length : i + batchSize);
        final results = await Future.wait(batch.map((seg) async {
          try {
            final ttsUrl = 'https://translate.google.com/translate_tts?ie=UTF-8&q=${Uri.encodeComponent(seg)}&tl=en-IN&client=tw-ob';
            final res = await http.get(
              Uri.parse(ttsUrl),
              headers: {
                'User-Agent': 'Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 Chrome/120.0.0.0 Mobile Safari/537.36',
                'Accept': 'audio/*,*/*;q=0.8',
              },
            ).timeout(const Duration(seconds: 10));
            if (res.statusCode == 200 && res.bodyBytes.length > 256) {
              return res.bodyBytes;
            }
          } catch (_) {}
          return null;
        }));
        for (final item in results) {
          if (item != null) fetched.add(item);
        }
      }

      if (fetched.isNotEmpty) {
        final combined = concatenateMp3Chunks(fetched);
        if (combined.length > 512) {
          await outFile.writeAsBytes(combined, flush: true);
          return outFile.path;
        }
      }
    } catch (_) {}
    return null;
  }

  Future<List<StoryModel>?> fetchStories() async {
    try {
      final res = await http
          .get(Uri.parse('$_baseUrl/api/stories'), headers: _buildHeaders())
          .timeout(const Duration(seconds: 6));
      if (res.statusCode == 200) {
        currentStatus = ServerStatus.online;
        final data = json.decode(utf8.decode(res.bodyBytes));
        final List list = data['stories'] ?? [];
        return list.map((e) {
          final m = StoryModel.fromMap(Map<String, dynamic>.from(e));
          return m.copyWith(audioUrl: _resolveMediaUrl(m.audioUrl));
        }).toList();
      }
    } catch (_) {}
    return null;
  }

  Map<String, String> _supabaseHeaders(String key, {bool includeJson = false}) {
    final headers = <String, String>{'apikey': key};
    if (!key.startsWith('sb_publishable_')) {
      headers['Authorization'] = 'Bearer $key';
    }
    if (includeJson) {
      headers['Content-Type'] = 'application/json';
      headers['Prefer'] = 'resolution=merge-duplicates';
    }
    return headers;
  }

  Future<List<StoryModel>?> _syncStoriesWithSupabase(List<StoryModel> localStories) async {
    if (!hasSupabaseCloudSync) return null;
    final cleanBase = _supabaseUrl.trim().replaceAll(RegExp(r'/+$'), '');
    final key = _supabaseKey.trim();
    final headers = _supabaseHeaders(key, includeJson: true);
    try {
      if (localStories.isNotEmpty) {
        await http
            .post(
              Uri.parse('$cleanBase/rest/v1/stories?on_conflict=id'),
              headers: headers,
              body: json.encode(localStories.map((s) => s.toServerMap()).toList()),
            )
            .timeout(const Duration(seconds: 10));
      }
      final res = await http
          .get(
            Uri.parse('$cleanBase/rest/v1/stories?select=*&order=created_at.desc'),
            headers: headers,
          )
          .timeout(const Duration(seconds: 10));
      if (res.statusCode == 200) {
        final List raw = json.decode(utf8.decode(res.bodyBytes));
        return raw.map((e) {
          final m = StoryModel.fromMap(Map<String, dynamic>.from(e));
          return m.copyWith(audioUrl: _resolveMediaUrl(m.audioUrl));
        }).toList();
      }
    } catch (_) {}
    return null;
  }

  Future<List<StoryModel>?> syncStories(List<StoryModel> localStories) async {
    if (hasSupabaseCloudSync) {
      final cloudMerged = await _syncStoriesWithSupabase(localStories);
      if (cloudMerged != null) {
        currentStatus = ServerStatus.online;
        return cloudMerged;
      }
    }
    if (currentStatus != ServerStatus.online &&
        (_baseUrl.contains('onrender.com') || _baseUrl.contains('render'))) {
      await checkHealth();
    }
    try {
      final res = await http
          .post(
            Uri.parse('$_baseUrl/api/stories/sync'),
            headers: _buildHeaders(),
            body: json.encode({
              'stories': localStories.map((s) => s.toServerMap()).toList(),
            }),
          )
          .timeout(const Duration(seconds: 15));
      if (res.statusCode == 200) {
        currentStatus = ServerStatus.online;
        final data = json.decode(utf8.decode(res.bodyBytes));
        final List list = data['stories'] ?? [];
        return list.map((e) {
          final m = StoryModel.fromMap(Map<String, dynamic>.from(e));
          return m.copyWith(audioUrl: _resolveMediaUrl(m.audioUrl));
        }).toList();
      }
    } catch (_) {}
    return null;
  }

  Future<bool> deleteRemoteStories(List<String> ids) async {
    if (ids.isEmpty) return true;
    if (hasSupabaseCloudSync) {
      try {
        final cleanBase = _supabaseUrl.trim().replaceAll(RegExp(r'/+$'), '');
        final key = _supabaseKey.trim();
        final csv = ids.map((id) => Uri.encodeComponent(id)).join(',');
        final res = await http
            .delete(
              Uri.parse('$cleanBase/rest/v1/stories?id=in.($csv)'),
              headers: _supabaseHeaders(key),
            )
            .timeout(const Duration(seconds: 6));
        if (res.statusCode == 200 || res.statusCode == 204) return true;
      } catch (_) {}
    }
    try {
      final res = await http
          .post(
            Uri.parse('$_baseUrl/api/stories/delete'),
            headers: _buildHeaders(),
            body: json.encode({'ids': ids}),
          )
          .timeout(const Duration(seconds: 6));
      return res.statusCode == 200;
    } catch (_) {
      return false;
    }
  }

  Future<List<StoryModel>> getSamples() async {
    try {
      final res = await http
          .get(Uri.parse('$_baseUrl/api/samples'), headers: _buildHeaders())
          .timeout(const Duration(seconds: 4));
      if (res.statusCode == 200) {
        final data = json.decode(utf8.decode(res.bodyBytes));
        final List list = data['samples'] ?? [];
        return list.map((e) {
          final m = StoryModel.fromMap(Map<String, dynamic>.from(e));
          return m.copyWith(audioUrl: _resolveMediaUrl(m.audioUrl));
        }).toList();
      }
    } catch (_) {}
    return [];
  }

  static const String _githubManifestUrl =
      'https://raw.githubusercontent.com/Kokalasaiteja/Story-Weave-Fusing-Emotion-Vision-and-Voice-for-Intelligent-Storytelling/main/Story_Weave_Web/media/app_version.json';
  static const String _githubMediaBaseUrl =
      'https://github.com/Kokalasaiteja/Story-Weave-Fusing-Emotion-Vision-and-Voice-for-Intelligent-Storytelling/raw/main/Story_Weave_Web/media';

  static Map<String, dynamic>? _parseAppVersionPayload(
    String body, {
    required bool isGithubManifest,
    required String baseUrl,
  }) {
    try {
      final decoded = json.decode(body);
      if (decoded is! Map) return null;
      if (!isGithubManifest && decoded['success'] == false) return null;

      final remoteVersion = decoded['latest_version']?.toString().trim() ?? '';
      final remoteBuild =
          int.tryParse(decoded['latest_build_number']?.toString() ?? '0') ?? 0;
      if (remoteVersion.isEmpty && remoteBuild <= 0) return null;

      final effectiveVersion =
          remoteVersion.isNotEmpty ? remoteVersion : AppVersionConfig.versionName;
      return {
        'version': effectiveVersion,
        'build': remoteBuild,
        'version_display':
            decoded['version_display']?.toString() ?? 'v$effectiveVersion',
        'arm64_apk_url': isGithubManifest
            ? '$_githubMediaBaseUrl/app-arm64-v8a-release.apk'
            : (decoded['arm64_apk_url']?.toString() ??
                '$baseUrl/download-apk/app-arm64-v8a-release.apk'),
        'universal_apk_url': isGithubManifest
            ? '$_githubMediaBaseUrl/app-release.apk'
            : (decoded['universal_apk_url']?.toString() ??
                '$baseUrl/download-apk/app-release.apk'),
        'arm64_size': decoded['arm64_size']?.toString() ?? '',
        'universal_size': decoded['universal_size']?.toString() ?? '',
        'release_notes': decoded['release_notes']?.toString() ?? '',
      };
    } catch (_) {
      return null;
    }
  }

  static int _compareRemoteCandidates(
    Map<String, dynamic> a,
    Map<String, dynamic> b,
  ) {
    final aParts = AppVersionConfig.parseVersionParts(a['version']?.toString() ?? '0.0.0');
    final bParts = AppVersionConfig.parseVersionParts(b['version']?.toString() ?? '0.0.0');
    final len = aParts.length > bParts.length ? aParts.length : bParts.length;
    for (int i = 0; i < len; i++) {
      final av = i < aParts.length ? aParts[i] : 0;
      final bv = i < bParts.length ? bParts[i] : 0;
      if (av != bv) return av.compareTo(bv);
    }
    final ab = (a['build'] as int?) ?? 0;
    final bb = (b['build'] as int?) ?? 0;
    return ab.compareTo(bb);
  }

  /// Checks both the configured backend (/app-version) and GitHub raw app_version.json
  /// concurrently so newly pushed APK releases trigger alerts promptly even when offline
  /// from local dev servers or before cloud servers finish redeploying.
  Future<Map<String, dynamic>> checkAppUpdate() async {
    final ts = DateTime.now().millisecondsSinceEpoch;
    final noCacheHeaders = {
      'Accept': 'application/json',
      'Cache-Control': 'no-cache, no-store, must-revalidate',
      'Pragma': 'no-cache',
    };

    Future<Map<String, dynamic>?> fetchManifest(
      String url, {
      required bool isGithub,
    }) async {
      try {
        final res = await http
            .get(Uri.parse(url), headers: noCacheHeaders)
            .timeout(const Duration(seconds: 7));
        if (res.statusCode == 200) {
          return _parseAppVersionPayload(
            utf8.decode(res.bodyBytes),
            isGithubManifest: isGithub,
            baseUrl: _baseUrl,
          );
        }
      } catch (_) {}
      return null;
    }

    final results = await Future.wait([
      fetchManifest('$_baseUrl/app-version?t=$ts', isGithub: false),
      fetchManifest('$_githubManifestUrl?t=$ts', isGithub: true),
    ]);

    final backendManifest = results[0];
    final githubManifest = results[1];
    Map<String, dynamic>? chosen;
    if (backendManifest != null && githubManifest != null) {
      chosen = _compareRemoteCandidates(githubManifest, backendManifest) > 0
          ? githubManifest
          : backendManifest;
    } else {
      chosen = backendManifest ?? githubManifest;
    }

    if (chosen == null) {
      return {'success': false, 'has_update': false};
    }

    final remoteVersion = chosen['version']?.toString() ?? AppVersionConfig.versionName;
    final remoteBuild = (chosen['build'] as int?) ?? 0;
    final hasUpdate = AppVersionConfig.isRemoteNewer(
      remoteVersion: remoteVersion,
      remoteBuildNumber: remoteBuild,
    );

    return {
      'success': true,
      'has_update': hasUpdate,
      'latest_version': remoteVersion,
      'latest_build_number': remoteBuild,
      'version_display': chosen['version_display']?.toString() ?? 'v$remoteVersion',
      'arm64_apk_url': chosen['arm64_apk_url']?.toString() ??
          '$_baseUrl/download-apk/app-arm64-v8a-release.apk',
      'universal_apk_url': chosen['universal_apk_url']?.toString() ??
          '$_baseUrl/download-apk/app-release.apk',
      'arm64_size': chosen['arm64_size']?.toString() ?? '',
      'universal_size': chosen['universal_size']?.toString() ?? '',
      'release_notes': chosen['release_notes']?.toString() ?? '',
    };
  }

  Future<Map<String, dynamic>?> getApkInfo() async {
    try {
      final res = await http
          .get(Uri.parse('$_baseUrl/api/apk-info'), headers: _buildHeaders())
          .timeout(const Duration(seconds: 4));
      if (res.statusCode == 200) {
        return json.decode(utf8.decode(res.bodyBytes));
      }
    } catch (_) {}
    return null;
  }
}

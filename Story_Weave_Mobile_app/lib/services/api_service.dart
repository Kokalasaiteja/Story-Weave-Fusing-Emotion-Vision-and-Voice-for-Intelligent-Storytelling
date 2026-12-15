import 'dart:convert';
import 'package:http/http.dart' as http;
import '../config/app_version.dart';
import '../models/story_model.dart';
import 'storage_service.dart';

enum ServerStatus { online, wakingUp, offline, checking }

class ApiService {
  static final ApiService _instance = ApiService._internal();
  factory ApiService() => _instance;
  ApiService._internal();

  String _baseUrl = 'http://10.0.2.2:8000';
  ServerStatus currentStatus = ServerStatus.checking;
  final Map<String, String> _sessionCookies = {};
  String? _csrfToken;

  bool lastGenerationUsedFallback = false;
  String? lastFallbackReason;

  String get baseUrl => _baseUrl;

  Future<void> init() async {
    _baseUrl = await StorageService.getBaseUrl();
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
    if (trimmed.startsWith('/')) {
      return '$_baseUrl$trimmed';
    }
    return '$_baseUrl/$trimmed';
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

  static String buildFallbackTtsUrl(String text) {
    final cleanText = text
        .replaceAll(RegExp(r'^(Title|Genre|Characters|Concept|Original Concept|Introduction|Story|Conclusion):\s*', caseSensitive: false, multiLine: true), '')
        .replaceAll(RegExp(r'[#*_~`\r\n\t]', unicode: true), ' ')
        .replaceAll(RegExp(r'\s+'), ' ')
        .trim();
    // Keep <= 180 chars on a word boundary so Google Translate TTS does not return HTTP 400/414.
    String sample = cleanText;
    if (sample.length > 180) {
      sample = sample.substring(0, 180);
      final lastSpace = sample.lastIndexOf(' ');
      if (lastSpace > 80) {
        sample = sample.substring(0, lastSpace);
      }
    }
    final encoded = Uri.encodeComponent(sample);
    return 'https://translate.google.com/translate_tts?ie=UTF-8&q=$encoded&tl=en&client=tw-ob';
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

    try {
      return buildFallbackTtsUrl(text);
    } catch (_) {
      return null;
    }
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

  Future<List<StoryModel>?> syncStories(List<StoryModel> localStories) async {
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

  /// Checks backend (/app-version) first, then GitHub raw app_version.json,
  /// to detect newer APK releases for in-app update alerts.
  Future<Map<String, dynamic>> checkAppUpdate() async {
    final endpoints = <String>[
      '$_baseUrl/app-version',
      _githubManifestUrl,
    ];

    for (final endpoint in endpoints) {
      try {
        final res = await http
            .get(Uri.parse(endpoint), headers: {'Accept': 'application/json'})
            .timeout(const Duration(seconds: 6));

        if (res.statusCode == 200) {
          final parsed = json.decode(utf8.decode(res.bodyBytes));
          if (parsed is Map) {
            final remoteVersion =
                parsed['latest_version']?.toString().trim() ??
                    AppVersionConfig.versionName;
            final remoteBuild =
                int.tryParse(parsed['latest_build_number']?.toString() ?? '0') ??
                    0;
            final hasUpdate = AppVersionConfig.isRemoteNewer(
              remoteVersion: remoteVersion,
              remoteBuildNumber: remoteBuild,
            );
            return {
              'success': true,
              'has_update': hasUpdate,
              'latest_version': remoteVersion,
              'latest_build_number': remoteBuild,
              'version_display':
                  parsed['version_display']?.toString() ?? 'v$remoteVersion',
              'arm64_apk_url': parsed['arm64_apk_url']?.toString() ??
                  '$_baseUrl/download-apk/app-arm64-v8a-release.apk',
              'universal_apk_url': parsed['universal_apk_url']?.toString() ??
                  '$_baseUrl/download-apk/app-release.apk',
              'arm64_size': parsed['arm64_size']?.toString() ?? '',
              'universal_size': parsed['universal_size']?.toString() ?? '',
              'release_notes': parsed['release_notes']?.toString() ?? '',
            };
          }
        }
      } catch (_) {}
    }
    return {'success': false, 'has_update': false};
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

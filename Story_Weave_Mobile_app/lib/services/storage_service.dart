import 'dart:convert';
import 'package:shared_preferences/shared_preferences.dart';
import '../models/story_model.dart';
import 'api_service.dart';

class StorageService {
  static const String _keyBaseUrl = 'story_weave_base_url';
  static const String _keyApiKey = 'story_weave_api_key';
  static const String _keySavedStories = 'story_weave_saved_stories';
  static const String _keyIsDarkMode = 'story_weave_is_dark_mode';
  static const String _keyPendingDeletes = 'story_weave_pending_deletes';

  static String _memBaseUrl = 'http://10.0.2.2:8000';
  static String? _memApiKey;
  static bool _memIsDarkMode = true;
  static final List<StoryModel> _memStories = [];
  static final Set<String> _memPendingDeletes = {};

  static Future<bool> isDarkMode() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      return prefs.getBool(_keyIsDarkMode) ?? _memIsDarkMode;
    } catch (_) {
      return _memIsDarkMode;
    }
  }

  static Future<void> setDarkMode(bool isDark) async {
    _memIsDarkMode = isDark;
    try {
      final prefs = await SharedPreferences.getInstance();
      await prefs.setBool(_keyIsDarkMode, isDark);
    } catch (_) {}
  }

  static Future<String> getBaseUrl() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      return prefs.getString(_keyBaseUrl) ?? _memBaseUrl;
    } catch (_) {
      return _memBaseUrl;
    }
  }

  static Future<void> setBaseUrl(String url) async {
    var cleaned = url.trim();
    if (cleaned.endsWith('/')) {
      cleaned = cleaned.substring(0, cleaned.length - 1);
    }
    _memBaseUrl = cleaned;
    try {
      final prefs = await SharedPreferences.getInstance();
      await prefs.setString(_keyBaseUrl, cleaned);
    } catch (_) {}
  }

  static Future<String?> getApiKey() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      return prefs.getString(_keyApiKey) ?? _memApiKey;
    } catch (_) {
      return _memApiKey;
    }
  }

  static Future<void> setApiKey(String key) async {
    _memApiKey = key.trim();
    try {
      final prefs = await SharedPreferences.getInstance();
      await prefs.setString(_keyApiKey, key.trim());
    } catch (_) {}
  }

  static List<StoryModel> _buildDefaultStories() {
    final now = DateTime.now();
    return [
      StoryModel(
        id: 'story_rbc_wbc',
        title: 'RBC and WBC: Defenders of the Pulse',
        genre: 'Science',
        concept:
            'Explain how red and white blood cells protect the human body in an engaging story.',
        storyText: '''Title:
RBC and WBC: Defenders of the Pulse

Genre:
Science

Concept:
How red and white blood cells protect the human body with courage and harmony.

Characters:
1. Ruby: A swift crimson voyager transporting life-giving oxygen.
2. Warren: A brave immune sentinel shielding the bloodstream.

Introduction:
Deep within the warm rivers of the human bloodstream, billions of tiny sentinels journeyed without pause. Among them, Ruby spun gracefully through the glowing arteries.

Story:
With each heartbeat, Ruby carried her golden cargo of oxygen to thirsty tissue cells. Suddenly, an alarm echoed across the vascular banks—dust microbes had slipped through a surface scratch! Ruby paused in alarm, but Warren stepped forward with calm resolve, expanding his luminous white pseudopods. With steady courage, Warren engulfed the invaders, neutralizing the threat into harmless mist. Ruby smiled warmly, delivering healing oxygen to repair the boundary. Together, hand in hand, the red voyager and white defender kept the rhythm of life beating strong.

Conclusion:
United by duty and harmony, the microscopic heroes returned to their ceaseless patrol, proud protectors of the human pulse.''',
        visualPrompt:
            'Cinematic digital painting of a glowing red blood cell and white blood cell defender floating in bioluminescent fluid, 8k resolution, volumetric lighting.',
        imageUrl:
            'https://image.pollinations.ai/prompt/Cinematic%20digital%20painting%20of%20a%20glowing%20red%20blood%20cell%20and%20white%20blood%20cell%20defender%20bioluminescent%208k?width=512&height=512&seed=42',
        audioUrl: ApiService.buildFallbackTtsUrl(
            'Deep within the warm rivers of the human bloodstream, billions of tiny sentinels journeyed without pause. Among them, Ruby spun gracefully through the glowing arteries.'),
        createdAt: now.subtract(const Duration(minutes: 30)),
        source: 'preset',
      ),
      StoryModel(
        id: 'story_clockwork',
        title: 'The Clockwork Forest',
        genre: 'Fantasy',
        concept:
            'A young tinkerer discovers trees made of brass and amber that chime in the morning breeze.',
        storyText: '''Title:
The Clockwork Forest

Genre:
Fantasy

Concept:
A harmony between mechanical artistry and living ancient nature.

Characters:
1. Tessa: An inventive apprentice with a golden pocket wrench.
2. Bramble: A gentle amber-eyed brass owl who reads the winds.

Introduction:
At the edge of the Whispering Ridge, the leaves did not rustle; they chimed. Tessa held her breath as she stepped beneath the brass boughs of the Clockwork Forest.

Story:
Every branch was spun from polished bronze and warm copper, linked by smooth emerald gears that turned in rhythm with the subterranean waterfalls. High on a silver willow, Bramble the owl clicked his beak and fluttered down. 'The sunspring is overwound,' Bramble hooted with melodic resonance. Tessa stepped forward, spotting a trapped crystal pebble between the master gear teeth. Gently aligning her golden wrench, she eased the gear into free rotation. A luminous beam of sunlight struck the grove, setting thousands of brass leaves chiming in joyous symphony.

Conclusion:
With gears spinning in peaceful balance, Tessa knew that magic and machinery could live as one heart.''',
        visualPrompt:
            'Enchanted forest with brass and copper mechanical trees, glowing amber leaves, clockwork owl, cinematic 8k render, soft ethereal lighting.',
        imageUrl:
            'https://image.pollinations.ai/prompt/Enchanted%20forest%20with%20brass%20mechanical%20trees%20glowing%20amber%20leaves%20clockwork%20owl%20cinematic%208k?width=512&height=512&seed=88',
        audioUrl: ApiService.buildFallbackTtsUrl(
            'At the edge of the Whispering Ridge, the leaves did not rustle; they chimed. Tessa held her breath as she stepped beneath the brass boughs of the Clockwork Forest.'),
        createdAt: now.subtract(const Duration(minutes: 60)),
        source: 'preset',
      ),
    ];
  }

  static Future<List<String>> _getPendingDeletes() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      final list = prefs.getStringList(_keyPendingDeletes);
      if (list != null) {
        _memPendingDeletes
          ..clear()
          ..addAll(list);
      }
    } catch (_) {}
    return _memPendingDeletes.toList();
  }

  static Future<void> _setPendingDeletes(List<String> ids) async {
    _memPendingDeletes
      ..clear()
      ..addAll(ids);
    try {
      final prefs = await SharedPreferences.getInstance();
      await prefs.setStringList(_keyPendingDeletes, ids);
    } catch (_) {}
  }

  static Future<List<StoryModel>> getSavedStories() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      final raw = prefs.getString(_keySavedStories);
      if (raw == null) {
        final defaults = _buildDefaultStories();
        await saveStories(defaults);
        return defaults;
      }
      if (raw.isEmpty) return [];
      final List decoded = json.decode(raw);
      final list = decoded
          .map((e) => StoryModel.fromMap(Map<String, dynamic>.from(e)))
          .toList();
      bool changed = false;
      for (int i = 0; i < list.length; i++) {
        if (list[i].audioUrl == null || list[i].audioUrl!.isEmpty) {
          list[i] = list[i].copyWith(
            audioUrl: ApiService.buildFallbackTtsUrl(list[i].storyText),
          );
          changed = true;
        }
      }
      if (changed) {
        await saveStories(list);
      }
      _memStories
        ..clear()
        ..addAll(list);
      return list;
    } catch (_) {
      return _memStories.isNotEmpty
          ? List.from(_memStories)
          : _buildDefaultStories();
    }
  }

  static Future<void> saveStories(List<StoryModel> stories) async {
    _memStories
      ..clear()
      ..addAll(stories);
    try {
      final prefs = await SharedPreferences.getInstance();
      final encoded = json.encode(stories.map((e) => e.toMap()).toList());
      await prefs.setString(_keySavedStories, encoded);
    } catch (_) {}
  }

  static Future<void> saveStory(StoryModel story) async {
    final pending = await _getPendingDeletes();
    if (pending.contains(story.id)) {
      pending.remove(story.id);
      await _setPendingDeletes(pending);
    }

    final list = await getSavedStories();
    list.removeWhere((item) => item.id == story.id);
    list.insert(0, story);
    await saveStories(list);
  }

  static Future<void> updateStory(StoryModel story) async {
    await saveStory(story.copyWith(updatedAt: DateTime.now()));
  }

  static Future<void> deleteStory(String id) async {
    await deleteStories([id]);
  }

  static Future<void> deleteStories(List<String> ids) async {
    if (ids.isEmpty) return;
    final idSet = ids.toSet();
    final list = await getSavedStories();
    list.removeWhere((item) => idSet.contains(item.id));
    await saveStories(list);

    final deletedRemotely = await ApiService().deleteRemoteStories(ids);
    if (!deletedRemotely) {
      final pending = (await _getPendingDeletes()).toSet()..addAll(ids);
      await _setPendingDeletes(pending.toList());
    }
  }

  /// Syncs local stories & pending deletions with the Story Weave server.
  static Future<bool> syncWithServer() async {
    final pendingDeletes = await _getPendingDeletes();
    if (pendingDeletes.isNotEmpty) {
      final flushed = await ApiService().deleteRemoteStories(pendingDeletes);
      if (flushed) {
        await _setPendingDeletes([]);
      }
    }

    final localStories = await getSavedStories();
    final merged = await ApiService().syncStories(localStories);
    if (merged != null) {
      await saveStories(merged);
      return true;
    }
    return false;
  }
}

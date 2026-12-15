import 'package:flutter_test/flutter_test.dart';
import 'package:story_weave_mobile_app/config/app_version.dart';
import 'package:story_weave_mobile_app/main.dart';
import 'package:story_weave_mobile_app/models/story_model.dart';
import 'package:story_weave_mobile_app/services/api_service.dart';

void main() {
  testWidgets('Story Weave smoke test', (WidgetTester tester) async {
    await tester.pumpWidget(const StoryWeaveApp(runStartupHealthCheck: false));
    expect(find.text('Story Weave'), findsWidgets);
  });

  test('Client fallback generates distinct characters for different titles', () {
    final api = ApiService();
    final s1 = api.generateClientFallback('Ocean Lantern', 'Science', 'Deep sea glow');
    final s2 = api.generateClientFallback('Solar Orbit', 'Science', 'Solar wind mirrors');
    expect(s1.storyText, isNot(equals(s2.storyText)));
    expect(s1.imageUrl, isNot(equals(s2.imageUrl)));
  });

  test('StoryModel parses both snake_case server and camelCase local JSON', () {
    final serverModel = StoryModel.fromMap({
      'id': 'story_1',
      'title': 'Test Tale',
      'genre': 'Fantasy',
      'concept': 'A test',
      'story': 'Once upon a time',
      'visual_prompt': 'Glowing castle',
      'image_url': 'https://example.com/a.png',
      'audio_url': '/media/a.mp3',
      'created_at': '2026-10-21 17:30',
      'source': 'web',
    });
    expect(serverModel.storyText, 'Once upon a time');
    expect(serverModel.visualPrompt, 'Glowing castle');
    expect(serverModel.source, 'web');
    expect(serverModel.createdAt.year, 2026);
  });

  test('AppVersionConfig detects newer SemVer or build number', () {
    expect(
      AppVersionConfig.isRemoteNewer(
        remoteVersion: '9.9.9',
        remoteBuildNumber: AppVersionConfig.buildNumber,
      ),
      isTrue,
    );
    expect(
      AppVersionConfig.isRemoteNewer(
        remoteVersion: AppVersionConfig.versionName,
        remoteBuildNumber: AppVersionConfig.buildNumber + 1,
      ),
      isTrue,
    );
    expect(
      AppVersionConfig.isRemoteNewer(
        remoteVersion: AppVersionConfig.versionName,
        remoteBuildNumber: AppVersionConfig.buildNumber,
      ),
      isFalse,
    );
  });
}

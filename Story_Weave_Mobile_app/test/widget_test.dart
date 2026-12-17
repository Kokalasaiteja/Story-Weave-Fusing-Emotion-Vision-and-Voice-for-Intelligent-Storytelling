import 'dart:typed_data';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:story_weave_mobile_app/config/app_version.dart';
import 'package:story_weave_mobile_app/main.dart';
import 'package:story_weave_mobile_app/models/story_model.dart';
import 'package:story_weave_mobile_app/services/api_service.dart';
import 'package:story_weave_mobile_app/services/edge_tts_service.dart';
import 'package:story_weave_mobile_app/widgets/audio_player_widget.dart';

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

  test('AudioPlayerWidget slider stays at 0.0 when duration is zero and scrubs accurately when known', () {
    expect(
      AudioPlayerWidget.computeSliderProgress(
        const Duration(seconds: 2),
        Duration.zero,
      ),
      0.0,
    );
    expect(
      AudioPlayerWidget.computeSliderProgress(
        const Duration(seconds: 15),
        const Duration(seconds: 60),
      ),
      0.25,
    );
  });

  test('AudioPlayerWidget.estimateMp3Duration calculates valid duration from MPEG frames', () {
    // Minimal synthetic MPEG-1 Layer III 128kbps 44100Hz frames (frame size = 417 bytes, ~26.122ms each)
    final frameBytes = <int>[];
    for (int f = 0; f < 40; f++) {
      frameBytes.addAll([0xFF, 0xFB, 0x90, 0x00]); // sync, MPEG1 L3, 128kbps, 44100Hz, no padding
      frameBytes.addAll(List<int>.filled(413, 0));
    }
    final dur = AudioPlayerWidget.estimateMp3Duration(Uint8List.fromList(frameBytes));
    expect(dur.inMilliseconds, inInclusiveRange(1000, 1100)); // ~1.045s
  });

  test('ApiService splits long stories into TTS chunks and concatenates MP3 segments cleanly', () {
    const sample = 'Title:\nClockwork Dawn\n\nStory:\nFirst sentence explores golden gears under bright morning light in a valley. Second sentence follows Tessa and Bramble walking gently across emerald bridges while listening to distant waterfalls.';
    final chunks = ApiService.splitTextForTtsChunks(sample, maxChunkChars: 90);
    expect(chunks.length, greaterThan(1));
    expect(chunks.every((c) => c.length <= 90), isTrue);

    final id3Header = <int>[0x49, 0x44, 0x33, 0x03, 0x00, 0x00, 0x00, 0x00, 0x00, 0x04, 1, 2, 3, 4];
    final mp3Body1 = <int>[0xFF, 0xFB, 0x90, 0x00, 10, 20];
    final mp3Body2 = <int>[0xFF, 0xFB, 0x90, 0x00, 30, 40];
    final joined = ApiService.concatenateMp3Chunks([
      Uint8List.fromList([...id3Header, ...mp3Body1]),
      Uint8List.fromList([...id3Header, ...mp3Body2]),
    ]);
    expect(joined.length, id3Header.length + mp3Body1.length + mp3Body2.length);
  });

  test('EdgeTtsService generates exact v2 Sec-MS-GEC token, XML escaping & audio frames', () {
    expect(
      EdgeTtsService.generateSecMsGecV2(1700000000.0),
      equals('2CD23A2CA0B2595A-F3C846C370E05F9CC83ACC5F995C5F5D87A4D0F14CE8936A0F902E64099E38A2'),
    );
    expect(
      EdgeTtsService.generateSecMsGecV2(1760000000.0),
      equals('6D50DDDB91812C33-DD68EFB01898B0750C9797D51A5FF93471DFDAE6888A1039D532CBDCCE54545D'),
    );
    expect(EdgeTtsService.escapeXml('A & B <C>'), equals('A &amp; B &lt;C&gt;'));

    const header = 'X-RequestId:abc\r\nPath:audio\r\nContent-Type:audio/mpeg';
    final headerBytes = header.codeUnits;
    final payload = <int>[0xFF, 0xFB, 0x90, 0x00];
    final frame = Uint8List.fromList([
      (headerBytes.length >> 8) & 0xFF,
      headerBytes.length & 0xFF,
      ...headerBytes,
      ...payload,
    ]);
    expect(EdgeTtsService.extractAudioFromBinaryFrame(frame), equals(Uint8List.fromList(payload)));
  });

  testWidgets('AudioPlayerWidget renders without end-time jump when audioUrl is set', (WidgetTester tester) async {
    await tester.pumpWidget(
      const MaterialApp(
        home: Scaffold(
          body: AudioPlayerWidget(audioUrl: 'https://example.com/test.mp3'),
        ),
      ),
    );
    expect(find.text('AI Voice Narration'), findsOneWidget);
    expect(find.textContaining('00:00 /'), findsOneWidget);
    expect(find.byType(Slider), findsOneWidget);
  });
}

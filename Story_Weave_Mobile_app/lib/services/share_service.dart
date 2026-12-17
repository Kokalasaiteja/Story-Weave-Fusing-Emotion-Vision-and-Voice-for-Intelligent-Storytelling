import 'dart:io';
import 'package:flutter/material.dart';
import 'package:http/http.dart' as http;
import 'package:path_provider/path_provider.dart';
import 'package:share_plus/share_plus.dart';
import '../models/story_model.dart';
import 'api_service.dart';

class ShareService {
  static String _sanitizeFileName(String raw) {
    final cleaned = raw.replaceAll(RegExp(r'[^\w\s-]'), '_').trim();
    return cleaned.isEmpty ? 'story' : cleaned.replaceAll(RegExp(r'\s+'), '_');
  }

  static Future<void> shareStory(BuildContext context, StoryModel story) async {
    final scaffold = ScaffoldMessenger.of(context);
    scaffold.showSnackBar(
      const SnackBar(
        content: Text('📦 Preparing narrative text, illustration & audio to share...'),
        duration: Duration(seconds: 2),
      ),
    );

    final List<XFile> files = [];
    final tempDir = await getTemporaryDirectory();
    final safeTitle = _sanitizeFileName(story.title);

    // 1. Download & attach illustration image if available
    if (story.imageUrl != null && story.imageUrl!.isNotEmpty) {
      try {
        final imgUrl = story.imageUrl!;
        if (imgUrl.startsWith('http://') || imgUrl.startsWith('https://')) {
          final res = await http.get(
            Uri.parse(imgUrl),
            headers: {'User-Agent': 'Mozilla/5.0 (Linux; Android 10; Mobile)'},
          ).timeout(const Duration(seconds: 10));
          if (res.statusCode == 200 && res.bodyBytes.isNotEmpty) {
            final imgFile = File('${tempDir.path}/story_${story.id}_illustration.png');
            await imgFile.writeAsBytes(res.bodyBytes);
            files.add(XFile(imgFile.path, mimeType: 'image/png', name: '${safeTitle}_illustration.png'));
          }
        } else if (File(imgUrl).existsSync()) {
          files.add(XFile(imgUrl, mimeType: 'image/png', name: '${safeTitle}_illustration.png'));
        }
      } catch (e) {
        debugPrint('Image share fetch error: $e');
      }
    }

    // 2. Download or synthesize full narration MP3 & attach
    try {
      final localAudioPath = await ApiService().synthesizeFullStoryAudioFile(
        story.storyText,
        preferredAudioUrl: story.audioUrl,
      );
      if (localAudioPath != null && File(localAudioPath).existsSync()) {
        files.add(
          XFile(
            localAudioPath,
            mimeType: 'audio/mpeg',
            name: '${safeTitle}_narration.mp3',
          ),
        );
      }
    } catch (e) {
      debugPrint('Audio share synthesis error: $e');
    }

    final shareText = '''📖 ${story.title}
Genre: ${story.genre}

${story.storyText}

✨ Fusing Emotion, Vision & Voice — Woven with Story Weave AI
Developed by Kokala Sai Teja''';

    try {
      if (files.isNotEmpty) {
        await Share.shareXFiles(
          files,
          text: shareText,
          subject: 'Story Weave: ${story.title}',
        );
      } else {
        await Share.share(
          shareText,
          subject: 'Story Weave: ${story.title}',
        );
      }
    } catch (e) {
      debugPrint('Share sheet invocation error: $e');
      await Share.share(shareText);
    }
  }
}

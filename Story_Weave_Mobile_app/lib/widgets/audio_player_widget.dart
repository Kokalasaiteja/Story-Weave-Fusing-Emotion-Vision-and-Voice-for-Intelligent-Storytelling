import 'dart:async';
import 'dart:io';
import 'dart:typed_data';
import 'package:flutter/material.dart';
import 'package:audioplayers/audioplayers.dart';
import '../services/api_service.dart';
import '../theme/app_theme.dart';

class AudioPlayerWidget extends StatefulWidget {
  final String? audioUrl;
  final String? storyText;
  final VoidCallback? onSynthesizeRequested;
  final bool isSynthesizing;

  const AudioPlayerWidget({
    super.key,
    this.audioUrl,
    this.storyText,
    this.onSynthesizeRequested,
    this.isSynthesizing = false,
  });

  /// Returns normalized slider progress in [0.0, 1.0].
  /// Returns 0.0 when duration is unknown/zero so the thumb never snaps to the end.
  static double computeSliderProgress(Duration position, Duration duration) {
    final totalMs = duration.inMilliseconds;
    if (totalMs <= 0) return 0.0;
    return (position.inMilliseconds / totalMs).clamp(0.0, 1.0);
  }

  /// Parses MPEG audio frames from MP3 bytes to compute total playback duration
  /// cleanly even when Android MediaPlayer reports Duration.zero on streamed/VBR MP3s.
  static Duration estimateMp3Duration(Uint8List bytes) {
    if (bytes.length < 4) return Duration.zero;
    int offset = 0;

    // Skip ID3v2 tag if present
    if (bytes.length >= 10 &&
        bytes[0] == 0x49 &&
        bytes[1] == 0x44 &&
        bytes[2] == 0x33) {
      final tagSize = ((bytes[6] & 0x7F) << 21) |
          ((bytes[7] & 0x7F) << 14) |
          ((bytes[8] & 0x7F) << 7) |
          (bytes[9] & 0x7F);
      offset = 10 + tagSize;
      if ((bytes[5] & 0x10) != 0) offset += 10;
    }

    const bitratesMpeg1L3 = [
      0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 0
    ];
    const bitratesMpeg2L3 = [
      0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160, 0
    ];
    const sampleRatesV1 = [44100, 48000, 32000];
    const sampleRatesV2 = [22050, 24000, 16000];
    const sampleRatesV25 = [11025, 12000, 8000];

    double totalSeconds = 0.0;
    int frames = 0;

    while (offset + 4 <= bytes.length) {
      if (bytes[offset] != 0xFF || (bytes[offset + 1] & 0xE0) != 0xE0) {
        offset++;
        continue;
      }

      final b1 = bytes[offset + 1];
      final b2 = bytes[offset + 2];
      final versionId = (b1 >> 3) & 0x03; // 3=MPEG1, 2=MPEG2, 0=MPEG2.5
      final layer = (b1 >> 1) & 0x03;     // 1=Layer III
      final bitrateIdx = (b2 >> 4) & 0x0F;
      final sampleIdx = (b2 >> 2) & 0x03;
      final padding = (b2 >> 1) & 0x01;

      if (versionId == 1 || layer != 1 || bitrateIdx == 0 || bitrateIdx == 15 || sampleIdx == 3) {
        offset++;
        continue;
      }

      final bitrateKbps = versionId == 3
          ? bitratesMpeg1L3[bitrateIdx]
          : bitratesMpeg2L3[bitrateIdx];
      final sampleRate = versionId == 3
          ? sampleRatesV1[sampleIdx]
          : (versionId == 2 ? sampleRatesV2[sampleIdx] : sampleRatesV25[sampleIdx]);

      if (bitrateKbps <= 0 || sampleRate <= 0) {
        offset++;
        continue;
      }

      final samplesPerFrame = versionId == 3 ? 1152 : 576;
      final frameSize = ((samplesPerFrame ~/ 8) * (bitrateKbps * 1000)) ~/ sampleRate + padding;
      if (frameSize < 4 || offset + frameSize > bytes.length) break;

      totalSeconds += samplesPerFrame / sampleRate;
      frames++;
      offset += frameSize;
    }

    if (frames > 0 && totalSeconds > 0) {
      return Duration(milliseconds: (totalSeconds * 1000).round());
    }
    return Duration.zero;
  }

  @override
  State<AudioPlayerWidget> createState() => _AudioPlayerWidgetState();
}

class _AudioPlayerWidgetState extends State<AudioPlayerWidget> {
  late final AudioPlayer _player;
  final List<StreamSubscription<dynamic>> _subs = [];
  PlayerState _state = PlayerState.stopped;
  Duration _duration = Duration.zero;
  Duration _position = Duration.zero;
  double? _dragProgress;
  bool _isPreparingAudio = false;
  String? _cachedUrl;
  String? _cachedFilePath;

  @override
  void initState() {
    super.initState();
    _player = AudioPlayer();

    _subs.add(_player.onPlayerStateChanged.listen((state) {
      if (mounted) setState(() => _state = state);
    }));

    _subs.add(_player.onDurationChanged.listen((d) {
      if (mounted && d > Duration.zero) {
        setState(() => _duration = d);
      }
    }));

    _subs.add(_player.onPositionChanged.listen((p) {
      if (mounted && _dragProgress == null) {
        setState(() {
          _position = p;
          if (_duration > Duration.zero && p > _duration) {
            _duration = p;
          }
        });
      }
    }));

    _subs.add(_player.onPlayerComplete.listen((_) {
      if (mounted) {
        setState(() {
          _state = PlayerState.stopped;
          _position = Duration.zero;
          _dragProgress = null;
        });
      }
    }));

    if (widget.audioUrl != null && widget.audioUrl!.isNotEmpty) {
      _preloadDurationIfLocalOrRemote(widget.audioUrl!);
    }
  }

  @override
  void didUpdateWidget(covariant AudioPlayerWidget oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.audioUrl != oldWidget.audioUrl) {
      _player.stop();
      setState(() {
        _state = PlayerState.stopped;
        _position = Duration.zero;
        _duration = Duration.zero;
        _dragProgress = null;
        _isPreparingAudio = false;
      });
      _cachedUrl = null;
      _cachedFilePath = null;
      if (widget.audioUrl != null && widget.audioUrl!.isNotEmpty) {
        _preloadDurationIfLocalOrRemote(widget.audioUrl!);
      }
    }
  }

  @override
  void dispose() {
    for (final sub in _subs) {
      sub.cancel();
    }
    _player.dispose();
    super.dispose();
  }

  Future<String?> _ensureCachedLocalAudio(String url) async {
    if (_cachedUrl == url && _cachedFilePath != null && File(_cachedFilePath!).existsSync()) {
      return _cachedFilePath;
    }
    final resolvedPath = await ApiService().synthesizeFullStoryAudioFile(
      widget.storyText ?? '',
      preferredAudioUrl: url,
    );
    if (resolvedPath != null && File(resolvedPath).existsSync()) {
      _cachedUrl = url;
      _cachedFilePath = resolvedPath;
      return resolvedPath;
    }
    return null;
  }

  Future<void> _applyParsedDurationFromFile(String localPath) async {
    try {
      final f = File(localPath);
      if (!f.existsSync()) return;
      final bytes = await f.readAsBytes();
      final parsed = AudioPlayerWidget.estimateMp3Duration(bytes);
      if (mounted && parsed > Duration.zero && _duration <= Duration.zero) {
        setState(() => _duration = parsed);
      }
    } catch (_) {}
  }

  Future<void> _preloadDurationIfLocalOrRemote(String url) async {
    final localPath = await _ensureCachedLocalAudio(url);
    if (!mounted || widget.audioUrl != url || localPath == null) return;
    await _applyParsedDurationFromFile(localPath);
    try {
      await _player.setSource(DeviceFileSource(localPath));
      final d = await _player.getDuration();
      if (mounted && d != null && d > Duration.zero) {
        setState(() => _duration = d);
      }
    } catch (_) {}
  }

  Future<void> _pollDurationAfterStart() async {
    for (int i = 0; i < 6; i++) {
      await Future.delayed(const Duration(milliseconds: 250));
      if (!mounted) return;
      if (_duration > Duration.zero) return;
      try {
        final d = await _player.getDuration();
        if (mounted && d != null && d > Duration.zero) {
          setState(() => _duration = d);
          return;
        }
      } catch (_) {}
    }
  }

  Future<void> _togglePlay() async {
    final rawUrl = widget.audioUrl;
    if (rawUrl == null || rawUrl.isEmpty) return;
    try {
      if (_state == PlayerState.playing) {
        await _player.pause();
      } else if (_state == PlayerState.paused) {
        await _player.resume();
        unawaited(_pollDurationAfterStart());
      } else {
        setState(() => _isPreparingAudio = true);
        final localPath = await _ensureCachedLocalAudio(rawUrl);
        if (!mounted) return;
        setState(() => _isPreparingAudio = false);

        if (localPath != null) {
          await _applyParsedDurationFromFile(localPath);
          await _player.play(DeviceFileSource(localPath));
        } else {
          await _player.play(UrlSource(rawUrl));
        }
        final d = await _player.getDuration();
        if (mounted && d != null && d > Duration.zero) {
          setState(() => _duration = d);
        } else {
          unawaited(_pollDurationAfterStart());
        }
      }
    } catch (e) {
      debugPrint('Audio playback error: $e');
      if (mounted) {
        setState(() => _isPreparingAudio = false);
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text('Could not play audio stream right now.'),
            backgroundColor: Color(0xFFE53935),
          ),
        );
      }
    }
  }

  String _formatDuration(Duration d) {
    final m = d.inMinutes.remainder(60).toString().padLeft(2, '0');
    final s = d.inSeconds.remainder(60).toString().padLeft(2, '0');
    return '$m:$s';
  }

  @override
  Widget build(BuildContext context) {
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final primaryColor = Theme.of(context).primaryColor;
    final containerBg = isDark ? const Color(0xFF0F1526) : const Color(0xFFF1F5F9);
    final borderColor = isDark ? AppTheme.borderGlow : AppTheme.lightPrimary.withValues(alpha: 0.25);
    final titleColor = isDark ? AppTheme.darkTextPrimary : AppTheme.lightTextPrimary;
    final subColor = isDark ? AppTheme.darkTextSecondary : AppTheme.lightTextSecondary;
    final onPrimaryText = isDark ? Colors.black : Colors.white;

    final hasAudio = widget.audioUrl != null && widget.audioUrl!.isNotEmpty;

    if (!hasAudio) {
      return Container(
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
        decoration: BoxDecoration(
          color: containerBg,
          borderRadius: BorderRadius.circular(14),
          border: Border.all(color: borderColor),
        ),
        child: Row(
          children: [
            Icon(Icons.volume_up_outlined, color: primaryColor, size: 22),
            const SizedBox(width: 12),
            Expanded(
              child: Text(
                'Narration audio ready for synthesis',
                style: TextStyle(color: subColor, fontSize: 13),
              ),
            ),
            ElevatedButton.icon(
              onPressed: widget.isSynthesizing ? null : widget.onSynthesizeRequested,
              icon: widget.isSynthesizing
                  ? SizedBox(
                      width: 14,
                      height: 14,
                      child: CircularProgressIndicator(strokeWidth: 2, color: onPrimaryText),
                    )
                  : Icon(Icons.graphic_eq, size: 16, color: onPrimaryText),
              label: Text(
                widget.isSynthesizing ? 'Voicing...' : 'Read Aloud',
                style: TextStyle(fontWeight: FontWeight.bold, fontSize: 12, color: onPrimaryText),
              ),
              style: ElevatedButton.styleFrom(
                backgroundColor: primaryColor,
                padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
                shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
              ),
            ),
          ],
        ),
      );
    }

    final isPlaying = _state == PlayerState.playing;
    final bool hasKnownDuration = _duration.inMilliseconds > 0;
    final double sliderValue = _dragProgress ??
        AudioPlayerWidget.computeSliderProgress(_position, _duration);
    final Duration displayPosition = (_dragProgress != null && hasKnownDuration)
        ? Duration(milliseconds: (_duration.inMilliseconds * _dragProgress!).round())
        : _position;
    final String durationLabel = hasKnownDuration
        ? _formatDuration(_duration)
        : (isPlaying || _isPreparingAudio ? 'Loading...' : '--:--');

    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: containerBg,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: borderColor),
      ),
      child: Column(
        children: [
          Row(
            children: [
              _isPreparingAudio
                  ? Padding(
                      padding: const EdgeInsets.all(10),
                      child: SizedBox(
                        width: 24,
                        height: 24,
                        child: CircularProgressIndicator(strokeWidth: 2.5, color: primaryColor),
                      ),
                    )
                  : IconButton(
                      onPressed: _togglePlay,
                      icon: Icon(
                        isPlaying ? Icons.pause_circle_filled : Icons.play_circle_filled,
                        color: primaryColor,
                        size: 40,
                      ),
                    ),
              const SizedBox(width: 8),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      'AI Voice Narration',
                      style: TextStyle(
                        color: titleColor,
                        fontWeight: FontWeight.w600,
                        fontSize: 14,
                      ),
                    ),
                    const SizedBox(height: 2),
                    Text(
                      '${_formatDuration(displayPosition)} / $durationLabel',
                      style: TextStyle(
                        color: subColor,
                        fontSize: 12,
                      ),
                    ),
                  ],
                ),
              ),
              IconButton(
                onPressed: () {
                  _player.stop();
                  setState(() {
                    _state = PlayerState.stopped;
                    _position = Duration.zero;
                    _dragProgress = null;
                  });
                },
                icon: Icon(Icons.stop_rounded, color: subColor, size: 24),
              ),
            ],
          ),
          SliderTheme(
            data: SliderTheme.of(context).copyWith(
              thumbShape: const RoundSliderThumbShape(enabledThumbRadius: 7),
              trackHeight: 4,
              activeTrackColor: primaryColor,
              inactiveTrackColor: isDark ? Colors.white12 : Colors.black12,
              thumbColor: primaryColor,
            ),
            child: Slider(
              value: sliderValue,
              onChangeStart: hasKnownDuration
                  ? (val) => setState(() => _dragProgress = val)
                  : null,
              onChanged: hasKnownDuration
                  ? (val) => setState(() => _dragProgress = val)
                  : null,
              onChangeEnd: hasKnownDuration
                  ? (val) async {
                      final target = Duration(
                        milliseconds: (_duration.inMilliseconds * val).round(),
                      );
                      await _player.seek(target);
                      if (mounted) {
                        setState(() {
                          _position = target;
                          _dragProgress = null;
                        });
                      }
                    }
                  : null,
            ),
          ),
        ],
      ),
    );
  }
}

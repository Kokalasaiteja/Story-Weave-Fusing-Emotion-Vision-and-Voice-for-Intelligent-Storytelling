import 'dart:async';
import 'package:flutter/material.dart';
import 'package:audioplayers/audioplayers.dart';
import '../theme/app_theme.dart';

class AudioPlayerWidget extends StatefulWidget {
  final String? audioUrl;
  final VoidCallback? onSynthesizeRequested;
  final bool isSynthesizing;

  const AudioPlayerWidget({
    super.key,
    this.audioUrl,
    this.onSynthesizeRequested,
    this.isSynthesizing = false,
  });

  @override
  State<AudioPlayerWidget> createState() => _AudioPlayerWidgetState();
}

class _AudioPlayerWidgetState extends State<AudioPlayerWidget> {
  late final AudioPlayer _player;
  final List<StreamSubscription<dynamic>> _subs = [];
  PlayerState _state = PlayerState.stopped;
  Duration _duration = Duration.zero;
  Duration _position = Duration.zero;

  @override
  void initState() {
    super.initState();
    _player = AudioPlayer();

    _subs.add(_player.onPlayerStateChanged.listen((state) {
      if (mounted) setState(() => _state = state);
    }));

    _subs.add(_player.onDurationChanged.listen((d) {
      if (mounted) setState(() => _duration = d);
    }));

    _subs.add(_player.onPositionChanged.listen((p) {
      if (mounted) setState(() => _position = p);
    }));

    _subs.add(_player.onPlayerComplete.listen((_) {
      if (mounted) {
        setState(() {
          _state = PlayerState.stopped;
          _position = Duration.zero;
        });
      }
    }));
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
      });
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

  Future<void> _togglePlay() async {
    if (widget.audioUrl == null || widget.audioUrl!.isEmpty) return;
    try {
      if (_state == PlayerState.playing) {
        await _player.pause();
      } else if (_state == PlayerState.paused) {
        await _player.resume();
      } else {
        await _player.play(UrlSource(widget.audioUrl!));
      }
    } catch (e) {
      debugPrint('Audio playback error: $e');
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text('Could not play audio stream. Check server connection in Settings.'),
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
              IconButton(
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
                      '${_formatDuration(_position)} / ${_formatDuration(_duration)}',
                      style: TextStyle(
                        color: subColor,
                        fontSize: 12,
                      ),
                    ),
                  ],
                ),
              ),
              IconButton(
                onPressed: () => _player.stop(),
                icon: Icon(Icons.stop_rounded, color: subColor, size: 24),
              ),
            ],
          ),
          SliderTheme(
            data: SliderTheme.of(context).copyWith(
              thumbShape: const RoundSliderThumbShape(enabledThumbRadius: 6),
              trackHeight: 3,
              activeTrackColor: primaryColor,
              inactiveTrackColor: isDark ? Colors.white12 : Colors.black12,
              thumbColor: primaryColor,
            ),
            child: Slider(
              value: (_position.inMilliseconds /
                      (_duration.inMilliseconds > 0 ? _duration.inMilliseconds : 1))
                  .clamp(0.0, 1.0),
              onChanged: _duration.inMilliseconds > 0
                  ? (val) {
                      final targetMs = (_duration.inMilliseconds * val).round();
                      _player.seek(Duration(milliseconds: targetMs));
                    }
                  : null,
            ),
          ),
        ],
      ),
    );
  }
}

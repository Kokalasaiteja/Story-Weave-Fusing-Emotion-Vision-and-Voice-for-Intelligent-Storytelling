import 'dart:convert';

class StoryModel {
  final String id;
  final String title;
  final String genre;
  final String concept;
  final String storyText;
  final String? visualPrompt;
  final String? imageUrl;
  final String? audioUrl;
  final DateTime createdAt;
  final DateTime updatedAt;
  final String source;

  StoryModel({
    required this.id,
    required this.title,
    required this.genre,
    required this.concept,
    required this.storyText,
    this.visualPrompt,
    this.imageUrl,
    this.audioUrl,
    DateTime? createdAt,
    DateTime? updatedAt,
    this.source = 'mobile',
  })  : createdAt = createdAt ?? DateTime.now(),
        updatedAt = updatedAt ?? createdAt ?? DateTime.now();

  Map<String, dynamic> toMap() {
    return {
      'id': id,
      'title': title,
      'genre': genre,
      'concept': concept,
      'storyText': storyText,
      'visualPrompt': visualPrompt,
      'imageUrl': imageUrl,
      'audioUrl': audioUrl,
      'createdAt': createdAt.toIso8601String(),
      'updatedAt': updatedAt.toIso8601String(),
      'source': source,
    };
  }

  /// Snake-case payload compatible with Story_Weave_Web FastAPI & saved_stories.json.
  Map<String, dynamic> toServerMap() {
    return {
      'id': id,
      'title': title,
      'genre': genre,
      'concept': concept,
      'story': storyText,
      'visual_prompt': visualPrompt ?? '',
      'image_url': imageUrl,
      'audio_url': audioUrl,
      'created_at': createdAt.toIso8601String(),
      'updated_at': updatedAt.toIso8601String(),
      'source': source,
    };
  }

  factory StoryModel.fromMap(Map<String, dynamic> map) {
    final rawCreated = map['created_at'] ?? map['createdAt'];
    final parsedCreated = rawCreated != null
        ? DateTime.tryParse(rawCreated.toString().replaceFirst(' ', 'T')) ??
            DateTime.now()
        : DateTime.now();
    final rawUpdated = map['updated_at'] ?? map['updatedAt'];
    final parsedUpdated = rawUpdated != null
        ? DateTime.tryParse(rawUpdated.toString().replaceFirst(' ', 'T')) ??
            parsedCreated
        : parsedCreated;

    return StoryModel(
      id: (map['id'] ?? DateTime.now().millisecondsSinceEpoch).toString(),
      title: (map['title'] ?? 'Untitled Story').toString(),
      genre: (map['genre'] ?? 'Science').toString(),
      concept: (map['concept'] ?? '').toString(),
      storyText: (map['story'] ?? map['storyText'] ?? '').toString(),
      visualPrompt: (map['visual_prompt'] ?? map['visualPrompt'])?.toString(),
      imageUrl: (map['image_url'] ?? map['imageUrl'])?.toString(),
      audioUrl: (map['audio_url'] ?? map['audioUrl'])?.toString(),
      createdAt: parsedCreated,
      updatedAt: parsedUpdated,
      source: (map['source'] ?? 'mobile').toString(),
    );
  }

  String toJson() => json.encode(toMap());

  factory StoryModel.fromJson(String source) =>
      StoryModel.fromMap(json.decode(source));

  StoryModel copyWith({
    String? id,
    String? title,
    String? genre,
    String? concept,
    String? storyText,
    String? visualPrompt,
    String? imageUrl,
    String? audioUrl,
    DateTime? createdAt,
    DateTime? updatedAt,
    String? source,
  }) {
    return StoryModel(
      id: id ?? this.id,
      title: title ?? this.title,
      genre: genre ?? this.genre,
      concept: concept ?? this.concept,
      storyText: storyText ?? this.storyText,
      visualPrompt: visualPrompt ?? this.visualPrompt,
      imageUrl: imageUrl ?? this.imageUrl,
      audioUrl: audioUrl ?? this.audioUrl,
      createdAt: createdAt ?? this.createdAt,
      updatedAt: updatedAt ?? this.updatedAt,
      source: source ?? this.source,
    );
  }
}

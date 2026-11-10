import 'dart:convert';

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:just_audio/just_audio.dart';
import 'package:path_provider/path_provider.dart';
import 'package:record/record.dart';

// Where the backend lives. With "adb reverse", the phone's own
// 127.0.0.1:8000 is forwarded to your PC's backend.
const String backendUrl = 'http://127.0.0.1:8000';

void main() => runApp(const ExamBotsApp());

class ExamBotsApp extends StatelessWidget {
  const ExamBotsApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'ExamBots Zambia',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        colorScheme: ColorScheme.fromSeed(seedColor: Colors.green),
        useMaterial3: true,
      ),
      home: const TutorScreen(),
    );
  }
}

enum Stage { idle, recording, processing }

// One message in the conversation.
class ChatMessage {
  const ChatMessage({required this.fromUser, required this.text});

  final bool fromUser;
  final String text;
}

class TutorScreen extends StatefulWidget {
  const TutorScreen({super.key});

  @override
  State<TutorScreen> createState() => _TutorScreenState();
}

class _TutorScreenState extends State<TutorScreen> {
  final AudioRecorder _recorder = AudioRecorder();
  final AudioPlayer _player = AudioPlayer();
  final TextEditingController _typed = TextEditingController();
  final ScrollController _scroll = ScrollController();
  final Dio _dio = Dio(
    BaseOptions(
      baseUrl: backendUrl,
      connectTimeout: const Duration(seconds: 15),
      sendTimeout: const Duration(seconds: 60),
      receiveTimeout: const Duration(seconds: 120),
    ),
  );

  Stage _stage = Stage.idle;
  // The language sent to the backend. Change 'english' to 'bemba' here
  // if you want the app to open in Bemba.
  String _language = 'english';
  final List<ChatMessage> _messages = []; // the whole conversation so far
  String? _audioUrl; // voice for the latest tutor answer, if there is one
  String? _error;
  bool _slow = false;
  bool _speaking = false; // true while the "Read aloud" voice is being made

  // Text shown under the language switch for each language.
  static const Map<String, String> _languageNotes = {
    'english': 'English: speech recognition is officially supported.',
    'bemba':
        'Bemba: in testing. Speech recognition and wording are '
        'not yet fully accurate.',
    'nyanja':
        'Nyanja: in testing. Speech recognition and wording are '
        'not yet fully accurate.',
  };

  @override
  void dispose() {
    _recorder.dispose();
    _player.dispose();
    _typed.dispose();
    _scroll.dispose();
    super.dispose();
  }

  // The conversation in the format the backend expects. Call this BEFORE
  // adding the new question, so the question is not sent twice.
  List<Map<String, String>> _historyForBackend() {
    return _messages
        .map((m) => {'role': m.fromUser ? 'user' : 'model', 'text': m.text})
        .toList();
  }

  // Scrolls the chat to the newest message.
  void _scrollToEnd() {
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (_scroll.hasClients) {
        _scroll.animateTo(
          _scroll.position.maxScrollExtent,
          duration: const Duration(milliseconds: 250),
          curve: Curves.easeOut,
        );
      }
    });
  }

  // Changing language starts a fresh conversation in that language.
  void _changeLanguage(String language) {
    _player.stop();
    setState(() {
      _language = language;
      _messages.clear();
      _audioUrl = null;
      _error = null;
    });
  }

  Future<void> _toggleRecording() async {
    if (_stage == Stage.processing) return;
    if (_stage == Stage.recording) {
      await _stopAndSend();
    } else {
      await _startRecording();
    }
  }

  Future<void> _startRecording() async {
    setState(() => _error = null);
    try {
      if (!await _recorder.hasPermission()) {
        setState(
          () => _error =
              'Microphone permission was denied. Allow it in Settings and try again.',
        );
        return;
      }
      await _player.stop();
      final dir = await getTemporaryDirectory();
      final path =
          '${dir.path}/question_${DateTime.now().millisecondsSinceEpoch}.wav';
      await _recorder.start(
        const RecordConfig(
          encoder: AudioEncoder.wav,
          sampleRate: 16000,
          numChannels: 1,
        ),
        path: path,
      );
      setState(() => _stage = Stage.recording);
    } catch (e) {
      setState(() {
        _stage = Stage.idle;
        _error = 'Could not start recording: $e';
      });
    }
  }

  Future<void> _stopAndSend() async {
    setState(() => _stage = Stage.processing);
    try {
      final path = await _recorder.stop();
      if (path == null) throw Exception('No recording was saved.');

      final form = FormData.fromMap({
        'audio': await MultipartFile.fromFile(path, filename: 'question.wav'),
        'grade': '9',
        'subject': 'Mathematics',
        'language': _language,
        // A form can only carry text, so the history is sent as a JSON string.
        'history': jsonEncode(_historyForBackend()),
      });
      final response = await _dio.post('/tutor/ask-audio', data: form);
      final data = response.data as Map<String, dynamic>;

      setState(() {
        _messages.add(
          ChatMessage(
            fromUser: true,
            text: (data['transcript'] as String?) ?? '',
          ),
        );
        _messages.add(
          ChatMessage(fromUser: false, text: (data['answer'] as String?) ?? ''),
        );
        _audioUrl = data['audio_url'] as String?;
        _stage = Stage.idle;
      });
      _scrollToEnd();
      if (_audioUrl != null) await _play();
    } on DioException catch (e) {
      setState(() {
        _stage = Stage.idle;
        _error = _describe(e);
      });
    } catch (e) {
      setState(() {
        _stage = Stage.idle;
        _error = 'Something went wrong: $e';
      });
    }
  }

  // Typed question: sends text instead of audio. Used as a backup when
  // the microphone or speech recognition is not working.
  Future<void> _sendTyped() async {
    final question = _typed.text.trim();
    if (question.isEmpty || _stage != Stage.idle) return;

    FocusScope.of(context).unfocus(); // hide the keyboard
    await _player.stop();

    final history = _historyForBackend(); // taken before adding the question
    setState(() {
      _messages.add(ChatMessage(fromUser: true, text: question));
      _audioUrl = null; // typed questions return text only
      _stage = Stage.processing;
      _error = null;
    });
    _typed.clear();
    _scrollToEnd();

    try {
      final response = await _dio.post(
        '/tutor/ask',
        data: {
          'question': question,
          'grade': 9,
          'subject': 'Mathematics',
          'language': _language,
          'history': history,
        },
      );
      final data = response.data as Map<String, dynamic>;
      setState(() {
        _messages.add(
          ChatMessage(fromUser: false, text: (data['answer'] as String?) ?? ''),
        );
        _stage = Stage.idle;
      });
      _scrollToEnd();
    } on DioException catch (e) {
      setState(() {
        _stage = Stage.idle;
        _error = _describe(e);
      });
    } catch (e) {
      setState(() {
        _stage = Stage.idle;
        _error = 'Something went wrong: $e';
      });
    }
  }

  // "Read aloud": asks the backend to turn the latest answer into speech,
  // then plays it. Needed for typed questions, which return text only.
  Future<void> _readAloud() async {
    if (_messages.isEmpty || _messages.last.fromUser) return;
    if (_speaking || _stage != Stage.idle) return;

    setState(() {
      _speaking = true;
      _error = null;
    });
    try {
      final response = await _dio.post(
        '/tutor/speak',
        data: {'text': _messages.last.text},
      );
      final data = response.data as Map<String, dynamic>;
      setState(() {
        _audioUrl = data['audio_url'] as String?;
        _speaking = false;
      });
      await _play();
    } on DioException catch (e) {
      setState(() {
        _speaking = false;
        _error = _describe(e);
      });
    } catch (e) {
      setState(() {
        _speaking = false;
        _error = 'Something went wrong: $e';
      });
    }
  }

  String _describe(DioException e) {
    final data = e.response?.data;
    if (data is Map && data['detail'] != null) {
      return data['detail'].toString();
    }
    if (e.type == DioExceptionType.connectionError ||
        e.type == DioExceptionType.connectionTimeout) {
      return 'Cannot reach the backend at $backendUrl. Check that the server '
          'is running and that you ran the adb reverse command.';
    }
    return 'Request failed: ${e.message}';
  }

  Future<void> _play() async {
    final url = _audioUrl;
    if (url == null) return;
    try {
      await _player.setUrl(url);
      await _player.setSpeed(_slow ? 0.75 : 1.0);
      await _player.play();
    } catch (e) {
      setState(() => _error = 'Could not play the audio: $e');
    }
  }

  @override
  Widget build(BuildContext context) {
    final recording = _stage == Stage.recording;
    final processing = _stage == Stage.processing;
    final busy = recording || processing;
    final colors = Theme.of(context).colorScheme;

    final String status;
    if (recording) {
      status = 'Listening... tap to stop';
    } else if (processing) {
      status = 'Thinking... this can take up to a minute';
    } else {
      status = 'Tap the microphone and ask your question';
    }

    return Scaffold(
      appBar: AppBar(title: const Text('ExamBots Zambia')),
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Column(
            children: [
              // Language switch. Disabled while recording or processing.
              SegmentedButton<String>(
                segments: const [
                  ButtonSegment(value: 'english', label: Text('English')),
                  ButtonSegment(value: 'bemba', label: Text('Bemba')),
                  ButtonSegment(value: 'nyanja', label: Text('Nyanja')),
                ],
                selected: {_language},
                onSelectionChanged: busy
                    ? null
                    : (selection) => _changeLanguage(selection.first),
              ),
              const SizedBox(height: 6),
              Text(
                _languageNotes[_language]!,
                style: Theme.of(context).textTheme.bodySmall,
                textAlign: TextAlign.center,
              ),
              const SizedBox(height: 8),
              Expanded(
                child: ListView.builder(
                  controller: _scroll,
                  itemCount: _messages.length + (_error != null ? 1 : 0),
                  itemBuilder: (context, index) {
                    // The error card goes after the last message.
                    if (index == _messages.length) {
                      return _ChatCard(
                        title: 'Problem',
                        text: _error!,
                        color: colors.errorContainer,
                        fromUser: false,
                      );
                    }
                    final message = _messages[index];
                    final isLast = index == _messages.length - 1;
                    // The "Read aloud" button appears only on the latest
                    // tutor answer, when no voice exists for it yet.
                    final showRead =
                        isLast && !message.fromUser && _audioUrl == null;
                    return _ChatCard(
                      title: message.fromUser ? 'You' : 'Tutor',
                      text: message.text,
                      color: message.fromUser
                          ? colors.primaryContainer
                          : colors.surfaceContainerHighest,
                      fromUser: message.fromUser,
                      footer: showRead
                          ? TextButton.icon(
                              onPressed: (_speaking || busy)
                                  ? null
                                  : _readAloud,
                              icon: _speaking
                                  ? const SizedBox(
                                      width: 16,
                                      height: 16,
                                      child: CircularProgressIndicator(
                                        strokeWidth: 2,
                                      ),
                                    )
                                  : const Icon(Icons.volume_up),
                              label: Text(
                                _speaking ? 'Preparing voice...' : 'Read aloud',
                              ),
                            )
                          : null,
                    );
                  },
                ),
              ),
              if (_audioUrl != null && !busy)
                Row(
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    OutlinedButton.icon(
                      onPressed: _play,
                      icon: const Icon(Icons.replay),
                      label: const Text('Play again'),
                    ),
                    const SizedBox(width: 16),
                    const Text('Slow'),
                    Switch(
                      value: _slow,
                      onChanged: (value) {
                        setState(() => _slow = value);
                        _player.setSpeed(value ? 0.75 : 1.0);
                      },
                    ),
                  ],
                ),
              const SizedBox(height: 8),
              // Typed question box with a send button.
              Row(
                children: [
                  Expanded(
                    child: TextField(
                      controller: _typed,
                      enabled: !busy,
                      textInputAction: TextInputAction.send,
                      onSubmitted: (_) => _sendTyped(),
                      decoration: const InputDecoration(
                        hintText: 'Or type your question or answer here',
                        border: OutlineInputBorder(),
                        isDense: true,
                      ),
                    ),
                  ),
                  const SizedBox(width: 8),
                  IconButton.filled(
                    onPressed: busy ? null : _sendTyped,
                    icon: const Icon(Icons.send),
                  ),
                ],
              ),
              const SizedBox(height: 8),
              Text(status),
              const SizedBox(height: 8),
              SizedBox(
                width: 80,
                height: 80,
                child: FilledButton(
                  onPressed: processing ? null : _toggleRecording,
                  style: FilledButton.styleFrom(
                    shape: const CircleBorder(),
                    padding: EdgeInsets.zero,
                    backgroundColor: recording ? Colors.red : null,
                  ),
                  child: processing
                      ? const CircularProgressIndicator(color: Colors.white)
                      : Icon(recording ? Icons.stop : Icons.mic, size: 40),
                ),
              ),
              const SizedBox(height: 4),
            ],
          ),
        ),
      ),
    );
  }
}

// One chat bubble. Cards from the learner sit on the right and cards
// from the tutor sit on the left, each with its own colour.
class _ChatCard extends StatelessWidget {
  const _ChatCard({
    required this.title,
    required this.text,
    required this.color,
    required this.fromUser,
    this.footer,
  });

  final String title;
  final String text;
  final Color color;
  final bool fromUser;
  final Widget? footer; // optional widget shown at the bottom of the card

  @override
  Widget build(BuildContext context) {
    return Align(
      alignment: fromUser ? Alignment.centerRight : Alignment.centerLeft,
      child: ConstrainedBox(
        // Keeps the bubble from stretching across the whole screen.
        constraints: BoxConstraints(
          maxWidth: MediaQuery.of(context).size.width * 0.85,
        ),
        child: Card(
          color: color,
          margin: const EdgeInsets.only(bottom: 12),
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(title, style: Theme.of(context).textTheme.labelLarge),
                const SizedBox(height: 6),
                SelectableText(
                  text,
                  style: Theme.of(context).textTheme.bodyLarge,
                ),
                if (footer != null) footer!,
              ],
            ),
          ),
        ),
      ),
    );
  }
}

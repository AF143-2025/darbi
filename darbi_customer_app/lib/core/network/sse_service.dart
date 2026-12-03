import 'dart:async';
import 'dart:convert';
import 'package:http/http.dart' as http;
import '../constants/api_endpoints.dart';

class SseEvent {
  final String? id;
  final String event;
  final Map<String, dynamic> data;

  const SseEvent({
    this.id,
    required this.event,
    required this.data,
  });
}

/// Real-time Server-Sent Events (SSE) client with Last-Event-ID replay and backoff.
class SseService {
  static final SseService _instance = SseService._internal();
  factory SseService() => _instance;
  SseService._internal();

  final StreamController<SseEvent> _controller = StreamController<SseEvent>.broadcast();
  Stream<SseEvent> get events => _controller.stream;

  http.Client? _client;
  StreamSubscription<String>? _lineSub;
  Timer? _reconnectTimer;
  String? _token;
  String? _lastEventId;
  bool _shouldRun = false;
  int _reconnectAttempt = 0;

  bool get isConnected => _shouldRun && _client != null;

  void connect(String token) {
    if (token.isEmpty) return;
    if (_shouldRun && _token == token && _client != null) return;
    _token = token;
    _shouldRun = true;
    _reconnectAttempt = 0;
    _openConnection();
  }

  void disconnect() {
    _shouldRun = false;
    _token = null;
    _reconnectTimer?.cancel();
    _reconnectTimer = null;
    _lineSub?.cancel();
    _lineSub = null;
    _client?.close();
    _client = null;
  }

  Future<void> _openConnection() async {
    if (!_shouldRun || _token == null) return;

    _lineSub?.cancel();
    _client?.close();

    final client = http.Client();
    _client = client;

    try {
      final request = http.Request('GET', Uri.parse(ApiEndpoints.eventsStream(_token!)));
      request.headers['Accept'] = 'text/event-stream';
      request.headers['Cache-Control'] = 'no-cache';
      request.headers['Authorization'] = 'Bearer $_token';
      if (_lastEventId != null && _lastEventId!.isNotEmpty) {
        request.headers['Last-Event-ID'] = _lastEventId!;
      }

      final response = await client.send(request).timeout(const Duration(seconds: 15));
      if (response.statusCode != 200) {
        throw Exception('SSE HTTP ${response.statusCode}');
      }

      _reconnectAttempt = 0;
      String? currentId;
      String currentEvent = 'message';
      final dataLines = <String>[];

      _lineSub = response.stream
          .transform(utf8.decoder)
          .transform(const LineSplitter())
          .listen(
        (line) {
          if (line.isEmpty) {
            if (dataLines.isNotEmpty) {
              final raw = dataLines.join('\n');
              dataLines.clear();
              Map<String, dynamic> parsed = {};
              try {
                final decoded = jsonDecode(raw);
                if (decoded is Map<String, dynamic>) {
                  parsed = decoded;
                } else {
                  parsed = {'payload': decoded};
                }
              } catch (_) {
                parsed = {'raw': raw};
              }
              if (currentId != null && currentId!.isNotEmpty) {
                _lastEventId = currentId;
              }
              if (!_controller.isClosed) {
                _controller.add(SseEvent(
                  id: currentId,
                  event: currentEvent,
                  data: parsed,
                ));
              }
            }
            currentId = null;
            currentEvent = 'message';
            return;
          }

          if (line.startsWith(':')) return; // heartbeat comment
          if (line.startsWith('id:')) {
            currentId = line.substring(3).trim();
          } else if (line.startsWith('event:')) {
            currentEvent = line.substring(6).trim();
          } else if (line.startsWith('data:')) {
            dataLines.add(line.substring(5).trimLeft());
          }
        },
        onError: (_) => _scheduleReconnect(),
        onDone: () => _scheduleReconnect(),
        cancelOnError: true,
      );
    } catch (_) {
      _scheduleReconnect();
    }
  }

  void _scheduleReconnect() {
    _client?.close();
    _client = null;
    if (!_shouldRun) return;
    _reconnectTimer?.cancel();
    _reconnectAttempt += 1;
    final delaySecs = (_reconnectAttempt <= 1)
        ? 2
        : (_reconnectAttempt == 2 ? 4 : (_reconnectAttempt == 3 ? 8 : 12));
    _reconnectTimer = Timer(Duration(seconds: delaySecs), _openConnection);
  }
}

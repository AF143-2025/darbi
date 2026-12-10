import 'dart:async';
import 'package:material_ui/material_ui.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:url_launcher/url_launcher.dart';
import '../../../core/constants/app_colors.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/models/account_models.dart';
import '../../../core/models/trip_model.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/network/sse_service.dart';
import '../../../core/router/app_router.dart';
import '../../../core/widgets/darbi_badge.dart';
import '../../../core/widgets/darbi_button.dart';
import '../../../core/widgets/interactive_map_view.dart';
import '../providers/taxi_provider.dart';
import 'taxi_rating_screen.dart';

class TaxiActiveTripScreen extends ConsumerStatefulWidget {
  final TripModel? initialTrip;

  const TaxiActiveTripScreen({super.key, this.initialTrip});

  @override
  ConsumerState<TaxiActiveTripScreen> createState() => _TaxiActiveTripScreenState();
}

class _TaxiActiveTripScreenState extends ConsumerState<TaxiActiveTripScreen> {
  final ApiClient _apiClient = ApiClient();
  bool _navigatedOut = false;

  static const List<String> _lifecycleOrder = [
    'accepted',
    'arriving',
    'arrived',
    'waiting',
    'in_progress',
    'completed',
    'payment_confirmed',
  ];

  @override
  void initState() {
    super.initState();
    unawaited(ref.read(taxiProvider.notifier).refreshActiveTrip());
  }

  Future<void> _callPhone(String phone) async {
    final uri = Uri(scheme: 'tel', path: phone);
    try {
      final launched = await launchUrl(uri);
      if (!launched && mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(phone)),
        );
      }
    } catch (_) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(phone)),
        );
      }
    }
  }

  void _openChatModal(TripModel trip) {
    showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: AppColors.charcoalBlack,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
      ),
      builder: (ctx) => _TripChatSheet(tripId: trip.id, apiClient: _apiClient),
    );
  }

  void _openSosModal(TripModel trip) {
    showModalBottomSheet(
      context: context,
      backgroundColor: AppColors.charcoalBlack,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
      ),
      builder: (ctx) => Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              context.tr('sos_title'),
              style: const TextStyle(
                color: AppColors.error,
                fontSize: 18,
                fontWeight: FontWeight.bold,
              ),
            ),
            const SizedBox(height: 16),
            ListTile(
              leading: const Icon(Icons.local_police, color: AppColors.error),
              title: Text(context.tr('sos_police'),
                  style: const TextStyle(color: AppColors.pureWhite)),
              onTap: () {
                Navigator.pop(ctx);
                _callPhone('104');
              },
            ),
            ListTile(
              leading: const Icon(Icons.medical_services, color: AppColors.warning),
              title: Text(context.tr('sos_ambulance'),
                  style: const TextStyle(color: AppColors.pureWhite)),
              onTap: () {
                Navigator.pop(ctx);
                _callPhone('115');
              },
            ),
            ListTile(
              leading: const Icon(Icons.share_location, color: AppColors.primaryGold),
              title: Text(context.tr('sos_share'),
                  style: const TextStyle(color: AppColors.pureWhite)),
              onTap: () {
                final summary =
                    'DARBI Trip ${trip.tripNumber} | ${trip.pickupAddress} -> ${trip.dropoffAddress} | Captain: ${trip.captain?.name ?? ''} (${trip.captain?.vehiclePlate ?? ''})';
                Clipboard.setData(ClipboardData(text: summary));
                Navigator.pop(ctx);
                ScaffoldMessenger.of(context).showSnackBar(
                  SnackBar(content: Text(context.tr('sos_share'))),
                );
              },
            ),
          ],
        ),
      ),
    );
  }

  void _openCancelDialog(TripModel trip) {
    final reasonCtrl = TextEditingController();
    final presets = context.isAr
        ? ['تأخر الكابتن', 'تغيير الوجهة', 'تم الحجز بالخطأ', 'أخرى']
        : ['Captain delayed', 'Changed destination', 'Booked by mistake', 'Other'];
    String selectedPreset = presets.first;

    showDialog(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (context, setModalState) => AlertDialog(
          backgroundColor: AppColors.charcoalCard,
          title: Text(context.tr('cancel_ride'),
              style: const TextStyle(color: Colors.white, fontWeight: FontWeight.bold)),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                context.tr('cancel_warning'),
                style: const TextStyle(color: AppColors.greyLight, fontSize: 13),
              ),
              const SizedBox(height: 12),
              RadioGroup<String>(
                groupValue: selectedPreset,
                onChanged: (v) {
                  if (v != null) setModalState(() => selectedPreset = v);
                },
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: presets
                      .map(
                        (p) => RadioListTile<String>(
                          dense: true,
                          contentPadding: EdgeInsets.zero,
                          activeColor: AppColors.primaryGold,
                          value: p,
                          title: Text(p,
                              style: const TextStyle(
                                  color: Colors.white, fontSize: 13)),
                        ),
                      )
                      .toList(),
                ),
              ),
              if (selectedPreset == presets.last)
                TextField(
                  controller: reasonCtrl,
                  style: const TextStyle(color: Colors.white),
                  decoration: InputDecoration(
                    hintText: context.tr('cancel_reason_title'),
                    hintStyle: const TextStyle(color: AppColors.greyMedium),
                  ),
                ),
            ],
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(ctx),
              child: Text(context.tr('close'),
                  style: const TextStyle(color: AppColors.greyMedium)),
            ),
            ElevatedButton(
              style: ElevatedButton.styleFrom(backgroundColor: AppColors.error),
              onPressed: () async {
                final reason = selectedPreset == presets.last && reasonCtrl.text.trim().isNotEmpty
                    ? reasonCtrl.text.trim()
                    : selectedPreset;
                // Capture before popping the dialog: its context is
                // deactivated afterwards and must not be used post-await.
                final navigator = Navigator.of(context);
                final messenger = ScaffoldMessenger.of(context);
                Navigator.pop(ctx);
                try {
                  await _apiClient.cancelTrip(trip.id, reason: reason);
                  ref.read(taxiProvider.notifier).clearActiveTrip();
                  if (mounted) {
                    navigator.pushNamedAndRemoveUntil(
                      AppRouter.main,
                      (r) => false,
                    );
                  }
                } on ApiException catch (e) {
                  if (mounted) {
                    messenger.showSnackBar(
                      SnackBar(content: Text(e.message), backgroundColor: AppColors.error),
                    );
                  }
                }
              },
              child: Text(context.tr('confirm_cancel'),
                  style: const TextStyle(color: Colors.white)),
            ),
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final trip = ref.watch(taxiProvider).activeTrip ?? widget.initialTrip;

    if (trip == null) {
      return Scaffold(
        backgroundColor: AppColors.charcoalBlack,
        body: Center(
          child: DarbiButton(
            width: 220,
            text: context.tr('back_home'),
            onPressed: () => Navigator.pushNamedAndRemoveUntil(context, AppRouter.main, (_) => false),
          ),
        ),
      );
    }

    if ((trip.status == 'cancelled' || trip.status == 'no_driver_found') && !_navigatedOut) {
      _navigatedOut = true;
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (!mounted) return;
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Text(trip.cancellationReason ?? context.tr('status_cancelled')),
            backgroundColor: AppColors.error,
          ),
        );
        ref.read(taxiProvider.notifier).clearActiveTrip();
        Navigator.pushNamedAndRemoveUntil(context, AppRouter.main, (_) => false);
      });
    }

    final captain = trip.captain;
    final currentStageIndex = _lifecycleOrder.indexOf(trip.status);
    final canCancel = trip.status == 'pending' ||
        trip.status == 'accepted' ||
        trip.status == 'arriving' ||
        trip.status == 'arrived' ||
        trip.status == 'waiting';
    final isFinished = trip.status == 'completed' || trip.status == 'payment_confirmed';

    return Scaffold(
      backgroundColor: AppColors.charcoalBlack,
      body: Stack(
        children: [
          InteractiveMapView(
            pickupLat: trip.pickupLat,
            pickupLng: trip.pickupLng,
            pickupLabel: trip.pickupAddress,
            dropoffLat: trip.dropoffLat,
            dropoffLng: trip.dropoffLng,
            dropoffLabel: trip.dropoffAddress,
            captainLat: captain?.currentLat,
            captainLng: captain?.currentLng,
            captainHeading: captain?.heading ?? 0.0,
            captainVehicleText: captain != null ? '${captain.name} (${captain.vehiclePlate})' : null,
            status: trip.status,
            showCaptain: captain != null,
            showRoute: true,
          ),

          // Top Bar: Back + Live Status Badge + SOS
          SafeArea(
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
              child: Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  GestureDetector(
                    onTap: () => Navigator.pop(context),
                    child: Container(
                      padding: const EdgeInsets.all(10),
                      decoration: BoxDecoration(
                        color: AppColors.charcoalBlack.withValues(alpha: 0.88),
                        shape: BoxShape.circle,
                        border: Border.all(color: AppColors.charcoalBorder),
                      ),
                      child: const Icon(Icons.arrow_back, color: AppColors.pureWhite, size: 18),
                    ),
                  ),
                  DarbiBadge.status(trip.status),
                  GestureDetector(
                    onTap: () => _openSosModal(trip),
                    child: Container(
                      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                      decoration: BoxDecoration(
                        color: AppColors.error.withValues(alpha: 0.9),
                        borderRadius: BorderRadius.circular(16),
                      ),
                      child: Row(
                        children: [
                          const Icon(Icons.shield_outlined, color: Colors.white, size: 15),
                          const SizedBox(width: 4),
                          Text(
                            context.tr('sos_btn'),
                            style: const TextStyle(
                              color: Colors.white,
                              fontSize: 12,
                              fontWeight: FontWeight.bold,
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ),

          // Bottom Read-Only Driver & 8-Stage Lifecycle Sheet
          Align(
            alignment: Alignment.bottomCenter,
            child: Container(
              padding: const EdgeInsets.all(20),
              decoration: const BoxDecoration(
                color: AppColors.charcoalBlack,
                borderRadius: BorderRadius.vertical(top: Radius.circular(28)),
                border: Border(top: BorderSide(color: AppColors.charcoalBorder, width: 1.5)),
              ),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  // 8-state progress bar (read-only from backend/captain)
                  Row(
                    children: List.generate(_lifecycleOrder.length, (i) {
                      final done = currentStageIndex >= i;
                      return Expanded(
                        child: Container(
                          height: 4,
                          margin: const EdgeInsets.symmetric(horizontal: 2),
                          decoration: BoxDecoration(
                            color: done ? AppColors.primaryGold : AppColors.charcoalBorder,
                            borderRadius: BorderRadius.circular(2),
                          ),
                        ),
                      );
                    }),
                  ),
                  const SizedBox(height: 16),

                  if (captain != null) ...[
                    Row(
                      children: [
                        CircleAvatar(
                          radius: 26,
                          backgroundColor: AppColors.primaryGold,
                          child: CircleAvatar(
                            radius: 24,
                            backgroundColor: AppColors.charcoalCard,
                            backgroundImage: (captain.avatar != null && captain.avatar!.isNotEmpty)
                                ? NetworkImage(captain.avatar!)
                                : null,
                            child: (captain.avatar == null || captain.avatar!.isEmpty)
                                ? const Icon(Icons.person, color: AppColors.primaryGold)
                                : null,
                          ),
                        ),
                        const SizedBox(width: 12),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                captain.name,
                                style: const TextStyle(
                                  color: AppColors.pureWhite,
                                  fontSize: 15,
                                  fontWeight: FontWeight.bold,
                                ),
                              ),
                              const SizedBox(height: 3),
                              Row(
                                children: [
                                  const Icon(Icons.star, color: AppColors.primaryGold, size: 15),
                                  const SizedBox(width: 4),
                                  Text(
                                    '${captain.rating} (${captain.totalTrips})',
                                    style: const TextStyle(color: AppColors.greyLight, fontSize: 12),
                                  ),
                                ],
                              ),
                            ],
                          ),
                        ),
                        IconButton(
                          onPressed: captain.phone.isNotEmpty ? () => _callPhone(captain.phone) : null,
                          icon: const Icon(Icons.call, color: AppColors.charcoalBlack, size: 20),
                          style: IconButton.styleFrom(backgroundColor: AppColors.primaryGold),
                        ),
                        const SizedBox(width: 8),
                        IconButton(
                          onPressed: () => _openChatModal(trip),
                          icon: const Icon(Icons.chat_bubble_outline,
                              color: AppColors.pureWhite, size: 20),
                          style: IconButton.styleFrom(
                            backgroundColor: AppColors.charcoalCard,
                            side: const BorderSide(color: AppColors.charcoalBorder),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 14),
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
                      decoration: BoxDecoration(
                        color: AppColors.charcoalCard,
                        borderRadius: BorderRadius.circular(14),
                        border: Border.all(color: AppColors.charcoalBorder),
                      ),
                      child: Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          Expanded(
                            child: Row(
                              children: [
                                const Icon(Icons.directions_car,
                                    color: AppColors.primaryGold, size: 20),
                                const SizedBox(width: 10),
                                Expanded(
                                  child: Text(
                                    '${captain.vehicleModel}${captain.vehicleColor.isNotEmpty ? " • ${captain.vehicleColor}" : ""}',
                                    style: const TextStyle(
                                      color: AppColors.pureWhite,
                                      fontSize: 13,
                                      fontWeight: FontWeight.bold,
                                    ),
                                    overflow: TextOverflow.ellipsis,
                                  ),
                                ),
                              ],
                            ),
                          ),
                          if (captain.vehiclePlate.isNotEmpty)
                            Container(
                              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                              decoration: BoxDecoration(
                                color: AppColors.charcoalDark,
                                borderRadius: BorderRadius.circular(8),
                                border: Border.all(color: AppColors.charcoalBorder),
                              ),
                              child: Text(
                                captain.vehiclePlate,
                                style: const TextStyle(
                                  color: AppColors.primaryGold,
                                  fontSize: 12,
                                  fontWeight: FontWeight.bold,
                                ),
                              ),
                            ),
                        ],
                      ),
                    ),
                    const SizedBox(height: 12),
                  ],

                  // Destination & Fare Row
                  Row(
                    children: [
                      const Icon(Icons.pin_drop, color: AppColors.primaryGold, size: 18),
                      const SizedBox(width: 8),
                      Expanded(
                        child: Text(
                          trip.dropoffAddress,
                          style: const TextStyle(color: AppColors.greyLight, fontSize: 13),
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                      Text(
                        '${(trip.finalFare ?? trip.fare).toInt()} ${context.tr('iqd')}',
                        style: const TextStyle(
                          color: AppColors.primaryGold,
                          fontSize: 15,
                          fontWeight: FontWeight.bold,
                        ),
                      ),
                    ],
                  ),
                  if (trip.waitingFee > 0 || trip.discountAmount > 0) ...[
                    const SizedBox(height: 6),
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        if (trip.waitingFee > 0)
                          Text(
                            '${context.tr('waiting_fee')}: ${trip.waitingFee.toInt()} ${context.tr('iqd')}',
                            style: const TextStyle(color: AppColors.warning, fontSize: 11),
                          ),
                        if (trip.discountAmount > 0)
                          Text(
                            '${context.tr('discount')}: -${trip.discountAmount.toInt()} ${context.tr('iqd')}',
                            style: const TextStyle(color: AppColors.success, fontSize: 11),
                          ),
                      ],
                    ),
                  ],
                  const SizedBox(height: 16),

                  // Action Bar (Strictly read-only on trip state: Rate on completion, Cancel when allowed)
                  if (isFinished)
                    DarbiButton(
                      text: context.tr('rate_trip_title'),
                      onPressed: () {
                        Navigator.of(context).pushReplacement(
                          MaterialPageRoute(builder: (_) => TaxiRatingScreen(trip: trip)),
                        );
                      },
                    )
                  else if (canCancel)
                    DarbiButton(
                      text: context.tr('cancel_ride'),
                      isOutlined: true,
                      backgroundColor: AppColors.error,
                      textColor: AppColors.error,
                      onPressed: () => _openCancelDialog(trip),
                    ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _TripChatSheet extends StatefulWidget {
  final int tripId;
  final ApiClient apiClient;

  const _TripChatSheet({required this.tripId, required this.apiClient});

  @override
  State<_TripChatSheet> createState() => _TripChatSheetState();
}

class _TripChatSheetState extends State<_TripChatSheet> {
  final _msgCtrl = TextEditingController();
  final List<TripMessageModel> _messages = [];
  StreamSubscription<SseEvent>? _sub;
  bool _loading = true;
  bool _sending = false;

  @override
  void initState() {
    super.initState();
    unawaited(_loadMessages());
    _sub = SseService().events.listen((ev) {
      if (ev.event == 'chat.message') {
        final msg = TripMessageModel.fromJson(ev.data);
        if (msg.tripId == widget.tripId && mounted) {
          setState(() {
            if (!_messages.any((m) => m.id == msg.id && msg.id != 0)) {
              _messages.add(msg);
            }
          });
        }
      }
    });
  }

  @override
  void dispose() {
    _sub?.cancel();
    _msgCtrl.dispose();
    super.dispose();
  }

  Future<void> _loadMessages() async {
    try {
      final list = await widget.apiClient.getTripMessages(widget.tripId);
      if (mounted) {
        setState(() {
          _messages
            ..clear()
            ..addAll(list);
          _loading = false;
        });
      }
    } catch (_) {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _send() async {
    final text = _msgCtrl.text.trim();
    if (text.isEmpty || _sending) return;
    setState(() => _sending = true);
    try {
      final created = await widget.apiClient.sendTripMessage(widget.tripId, text);
      _msgCtrl.clear();
      if (mounted) {
        setState(() {
          if (!_messages.any((m) => m.id == created.id && created.id != 0)) {
            _messages.add(created);
          }
          _sending = false;
        });
      }
    } on ApiException catch (e) {
      if (mounted) {
        setState(() => _sending = false);
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(e.message), backgroundColor: AppColors.error),
        );
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: EdgeInsets.fromLTRB(
        16,
        16,
        16,
        MediaQuery.of(context).viewInsets.bottom + 16,
      ),
      child: SizedBox(
        height: MediaQuery.of(context).size.height * 0.55,
        child: Column(
          children: [
            Text(
              context.tr('trip_chat_title'),
              style: const TextStyle(
                color: AppColors.pureWhite,
                fontSize: 16,
                fontWeight: FontWeight.bold,
              ),
            ),
            const Divider(color: AppColors.charcoalBorder),
            Expanded(
              child: _loading
                  ? const Center(child: CircularProgressIndicator(color: AppColors.primaryGold))
                  : _messages.isEmpty
                      ? Center(
                          child: Text(
                            context.tr('no_data'),
                            style: const TextStyle(color: AppColors.greyMedium),
                          ),
                        )
                      : ListView.builder(
                          itemCount: _messages.length,
                          itemBuilder: (context, idx) {
                            final m = _messages[idx];
                            final isMe = m.senderRole == 'customer';
                            return Align(
                              alignment: isMe ? Alignment.centerRight : Alignment.centerLeft,
                              child: Container(
                                margin: const EdgeInsets.symmetric(vertical: 4),
                                padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                                decoration: BoxDecoration(
                                  color: isMe ? AppColors.primaryGold : AppColors.charcoalCard,
                                  borderRadius: BorderRadius.circular(12),
                                ),
                                child: Text(
                                  m.message,
                                  style: TextStyle(
                                    color: isMe ? AppColors.charcoalBlack : AppColors.pureWhite,
                                    fontSize: 13,
                                  ),
                                ),
                              ),
                            );
                          },
                        ),
            ),
            const SizedBox(height: 8),
            Row(
              children: [
                Expanded(
                  child: TextField(
                    controller: _msgCtrl,
                    style: const TextStyle(color: AppColors.pureWhite),
                    decoration: InputDecoration(
                      hintText: context.tr('type_message'),
                      hintStyle: const TextStyle(color: AppColors.greyMedium),
                      filled: true,
                      fillColor: AppColors.charcoalCard,
                      border: OutlineInputBorder(
                        borderRadius: BorderRadius.circular(14),
                        borderSide: BorderSide.none,
                      ),
                    ),
                    onSubmitted: (_) => _send(),
                  ),
                ),
                const SizedBox(width: 8),
                IconButton(
                  onPressed: _sending ? null : _send,
                  icon: const Icon(Icons.send, color: AppColors.charcoalBlack),
                  style: IconButton.styleFrom(backgroundColor: AppColors.primaryGold),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

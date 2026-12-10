import 'dart:async';
import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/constants/app_colors.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/models/trip_model.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/widgets/darbi_button.dart';
import '../providers/taxi_provider.dart';
import 'taxi_active_trip_screen.dart';

class TaxiSearchingScreen extends ConsumerStatefulWidget {
  final TripModel initialTrip;

  const TaxiSearchingScreen({
    super.key,
    required this.initialTrip,
  });

  @override
  ConsumerState<TaxiSearchingScreen> createState() => _TaxiSearchingScreenState();
}

class _TaxiSearchingScreenState extends ConsumerState<TaxiSearchingScreen>
    with SingleTickerProviderStateMixin {
  late AnimationController _pulseController;
  final ApiClient _apiClient = ApiClient();
  Timer? _elapsedTimer;
  int _elapsedSeconds = 0;
  bool _isCancelling = false;
  bool _navigatedToActive = false;

  @override
  void initState() {
    super.initState();
    _pulseController = AnimationController(
      vsync: this,
      duration: const Duration(seconds: 2),
    )..repeat();

    _elapsedTimer = Timer.periodic(const Duration(seconds: 1), (_) {
      if (mounted) setState(() => _elapsedSeconds += 1);
    });
  }

  @override
  void dispose() {
    _pulseController.dispose();
    _elapsedTimer?.cancel();
    super.dispose();
  }

  Future<void> _cancelSearch(TripModel trip) async {
    if (_isCancelling) return;
    setState(() => _isCancelling = true);
    try {
      await _apiClient.cancelTrip(trip.id, reason: 'cancelled_while_searching');
      ref.read(taxiProvider.notifier).clearActiveTrip();
      if (mounted) Navigator.pop(context);
    } on ApiException catch (e) {
      if (!mounted) return;
      setState(() => _isCancelling = false);
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(e.message), backgroundColor: AppColors.error),
      );
    } catch (e) {
      if (mounted) setState(() => _isCancelling = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final trip = ref.watch(taxiProvider).activeTrip ?? widget.initialTrip;

    // Auto-transition strictly when real backend/SSE assigns a captain
    if (!trip.isSearching && !trip.isCancelledOrFailed && !_navigatedToActive) {
      _navigatedToActive = true;
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (!mounted) return;
        Navigator.of(context).pushReplacement(
          MaterialPageRoute(builder: (_) => TaxiActiveTripScreen(initialTrip: trip)),
        );
      });
    }

    final noDriver = trip.status == 'no_driver_found' || trip.status == 'cancelled';

    return Scaffold(
      backgroundColor: AppColors.charcoalBlack,
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 20),
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              const Spacer(),
              Center(
                child: AnimatedBuilder(
                  animation: _pulseController,
                  builder: (context, child) {
                    return Stack(
                      alignment: Alignment.center,
                      children: [
                        if (!noDriver) ...[
                          Container(
                            width: 200 * _pulseController.value,
                            height: 200 * _pulseController.value,
                            decoration: BoxDecoration(
                              shape: BoxShape.circle,
                              border: Border.all(
                                color: AppColors.primaryGold.withValues(alpha: 1 - _pulseController.value),
                                width: 2,
                              ),
                            ),
                          ),
                          Container(
                            width: 140 * _pulseController.value,
                            height: 140 * _pulseController.value,
                            decoration: BoxDecoration(
                              shape: BoxShape.circle,
                              color: AppColors.primaryGold
                                  .withValues(alpha: 0.15 * (1 - _pulseController.value)),
                            ),
                          ),
                        ],
                        Container(
                          width: 84,
                          height: 84,
                          decoration: BoxDecoration(
                            gradient: noDriver ? null : AppColors.goldGradient,
                            color: noDriver ? AppColors.error.withValues(alpha: 0.2) : null,
                            shape: BoxShape.circle,
                            border: noDriver
                                ? Border.all(color: AppColors.error, width: 2)
                                : null,
                          ),
                          child: Icon(
                            noDriver ? Icons.car_crash_outlined : Icons.directions_car_rounded,
                            size: 40,
                            color: noDriver ? AppColors.error : AppColors.charcoalBlack,
                          ),
                        ),
                      ],
                    );
                  },
                ),
              ),
              const SizedBox(height: 40),
              Text(
                noDriver ? context.tr('no_driver_title') : context.tr('searching_captain'),
                textAlign: TextAlign.center,
                style: const TextStyle(
                  color: AppColors.pureWhite,
                  fontSize: 18,
                  fontWeight: FontWeight.bold,
                ),
              ),
              const SizedBox(height: 12),
              Text(
                noDriver
                    ? (trip.cancellationReason ?? context.tr('no_driver_msg'))
                    : '${trip.tripNumber} • ${trip.estimatedFare.toInt()} ${context.tr('iqd')} • ${_elapsedSeconds}s',
                textAlign: TextAlign.center,
                style: const TextStyle(color: AppColors.greyLight, fontSize: 13),
              ),
              const Spacer(),
              if (noDriver)
                DarbiButton(
                  text: context.tr('retry'),
                  onPressed: () {
                    ref.read(taxiProvider.notifier).clearActiveTrip();
                    Navigator.pop(context);
                  },
                )
              else
                DarbiButton(
                  text: context.tr('cancel_search'),
                  isOutlined: true,
                  isLoading: _isCancelling,
                  onPressed: () => _cancelSearch(trip),
                ),
            ],
          ),
        ),
      ),
    );
  }
}

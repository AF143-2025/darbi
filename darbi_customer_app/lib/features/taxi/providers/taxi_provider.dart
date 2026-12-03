import 'dart:async';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/models/trip_model.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/sse_service.dart';

final taxiProvider = StateNotifierProvider<TaxiNotifier, TaxiState>((ref) {
  return TaxiNotifier();
});

class TaxiState {
  final TripModel? activeTrip;
  final bool isLoading;
  final String? errorMessage;

  const TaxiState({
    this.activeTrip,
    this.isLoading = false,
    this.errorMessage,
  });

  TaxiState copyWith({
    TripModel? activeTrip,
    bool clearTrip = false,
    bool? isLoading,
    String? errorMessage,
    bool clearError = false,
  }) {
    return TaxiState(
      activeTrip: clearTrip ? null : (activeTrip ?? this.activeTrip),
      isLoading: isLoading ?? this.isLoading,
      errorMessage: clearError ? null : (errorMessage ?? this.errorMessage),
    );
  }
}

class TaxiNotifier extends StateNotifier<TaxiState> {
  final ApiClient _apiClient = ApiClient();
  StreamSubscription<SseEvent>? _sseSub;
  Timer? _pollTimer;

  TaxiNotifier() : super(const TaxiState()) {
    _listenSse();
  }

  void _listenSse() {
    _sseSub?.cancel();
    _sseSub = SseService().events.listen((event) {
      final name = event.event;
      final data = event.data;
      if (name == 'trip.created' ||
          name == 'trip.updated' ||
          name == 'trip.cancelled' ||
          name == 'trip.no_driver') {
        final tripPayload = data['trip'] is Map<String, dynamic>
            ? data['trip'] as Map<String, dynamic>
            : (data['id'] != null ? data : null);
        if (tripPayload != null) {
          final updated = TripModel.fromJson(tripPayload);
          if (state.activeTrip == null || state.activeTrip!.id == updated.id) {
            state = state.copyWith(activeTrip: updated, clearError: true);
            _syncPolling();
          }
        } else {
          unawaited(refreshActiveTrip());
        }
      } else if (name == 'captain.location') {
        final current = state.activeTrip;
        if (current == null || current.captain == null) return;
        final tripId = data['trip_id'];
        final captainId = data['captain_id'];
        if ((tripId != null && tripId != current.id) &&
            (captainId != null && captainId != current.captain!.id)) {
          return;
        }
        final lat = (data['lat'] is num) ? (data['lat'] as num).toDouble() : null;
        final lng = (data['lng'] is num) ? (data['lng'] as num).toDouble() : null;
        final heading = (data['heading'] is num)
            ? (data['heading'] as num).toDouble()
            : current.captain!.heading;
        if (lat != null && lng != null) {
          final updatedCaptain = CaptainModel(
            id: current.captain!.id,
            name: current.captain!.name,
            phone: current.captain!.phone,
            avatar: current.captain!.avatar,
            rating: current.captain!.rating,
            totalTrips: current.captain!.totalTrips,
            currentLat: lat,
            currentLng: lng,
            heading: heading,
            vehicleModel: current.captain!.vehicleModel,
            vehiclePlate: current.captain!.vehiclePlate,
            vehicleColor: current.captain!.vehicleColor,
          );
          state = state.copyWith(
            activeTrip: TripModel(
              id: current.id,
              tripNumber: current.tripNumber,
              status: current.status,
              pickupAddress: current.pickupAddress,
              pickupLat: current.pickupLat,
              pickupLng: current.pickupLng,
              dropoffAddress: current.dropoffAddress,
              dropoffLat: current.dropoffLat,
              dropoffLng: current.dropoffLng,
              distanceKm: current.distanceKm,
              durationMins: current.durationMins,
              estimatedFare: current.estimatedFare,
              finalFare: current.finalFare,
              fare: current.fare,
              waitingFee: current.waitingFee,
              discountAmount: current.discountAmount,
              surgeMultiplier: current.surgeMultiplier,
              tipAmount: current.tipAmount,
              cancellationFee: current.cancellationFee,
              cancellationReason: current.cancellationReason,
              couponCode: current.couponCode,
              vehicleCategoryName: current.vehicleCategoryName,
              currency: current.currency,
              paymentMethod: current.paymentMethod,
              paymentStatus: current.paymentStatus,
              captain: updatedCaptain,
              createdAt: current.createdAt,
              isRated: current.isRated,
            ),
          );
        }
      }
    });
  }

  Future<TripModel?> refreshActiveTrip() async {
    if (!_apiClient.hasToken) {
      state = state.copyWith(clearTrip: true, isLoading: false);
      _syncPolling();
      return null;
    }
    try {
      final trip = await _apiClient.getActiveTrip();
      state = state.copyWith(
        activeTrip: trip,
        clearTrip: trip == null,
        isLoading: false,
        clearError: true,
      );
      _syncPolling();
      return trip;
    } catch (e) {
      state = state.copyWith(isLoading: false, errorMessage: e.toString());
      return state.activeTrip;
    }
  }

  void setActiveTrip(TripModel trip) {
    state = state.copyWith(activeTrip: trip, clearError: true);
    _syncPolling();
  }

  void clearActiveTrip() {
    _pollTimer?.cancel();
    _pollTimer = null;
    state = state.copyWith(clearTrip: true, clearError: true);
  }

  void _syncPolling() {
    final trip = state.activeTrip;
    if (trip != null && !trip.isCancelledOrFailed && trip.status != 'payment_confirmed') {
      _pollTimer ??= Timer.periodic(const Duration(seconds: 5), (_) {
        unawaited(refreshActiveTrip());
      });
    } else {
      _pollTimer?.cancel();
      _pollTimer = null;
    }
  }

  @override
  void dispose() {
    _pollTimer?.cancel();
    _sseSub?.cancel();
    super.dispose();
  }
}

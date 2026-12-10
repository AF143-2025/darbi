import 'dart:async';
import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:latlong2/latlong.dart';
import 'package:uuid/uuid.dart';
import '../../../core/constants/app_colors.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/models/account_models.dart';
import '../../../core/models/map_models.dart';
import '../../../core/models/trip_model.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/services/location_service.dart';
import '../../../core/widgets/darbi_button.dart';
import '../../../core/widgets/darbi_text_field.dart';
import '../../../core/widgets/interactive_map_view.dart';
import '../providers/taxi_provider.dart';
import 'taxi_active_trip_screen.dart';
import 'taxi_searching_screen.dart';

class TaxiBookingScreen extends ConsumerStatefulWidget {
  final String? prefilledDestination;
  final double? prefilledDropoffLat;
  final double? prefilledDropoffLng;
  final bool showBackButton;

  const TaxiBookingScreen({
    super.key,
    this.prefilledDestination,
    this.prefilledDropoffLat,
    this.prefilledDropoffLng,
    this.showBackButton = true,
  });

  @override
  ConsumerState<TaxiBookingScreen> createState() => _TaxiBookingScreenState();
}

class _TaxiBookingScreenState extends ConsumerState<TaxiBookingScreen> {
  final ApiClient _apiClient = ApiClient();
  final _couponController = TextEditingController();
  final Uuid _uuid = const Uuid();

  double _pickupLat = LocationService.baghdadCenterLat;
  double _pickupLng = LocationService.baghdadCenterLng;
  String _pickupAddress = '';

  double? _dropoffLat;
  double? _dropoffLng;
  String _dropoffAddress = '';

  bool _hasGpsPermission = false;
  LocationAccessStatus? _gpsStatus;

  // Map pin picker state
  bool _isPickingPin = false;
  bool _pickingForPickup = false;
  double _pinnedLat = LocationService.baghdadCenterLat;
  double _pinnedLng = LocationService.baghdadCenterLng;

  // Route & Pricing state
  List<LatLng> _routePoints = const [];
  double? _routeDistanceKm;
  int? _routeDurationMin;
  String? _routeSource;
  List<VehicleCategoryModel> _categories = [];
  int _selectedCategoryIndex = 0;
  String _selectedPaymentMethod = 'cash';
  String? _appliedCouponCode;
  String? _couponStatusText;

  bool _isLoadingEstimates = false;
  bool _isSubmitting = false;
  String? _errorMessage;
  String? _pendingIdempotencyKey;

  @override
  void initState() {
    super.initState();
    if (widget.prefilledDestination != null &&
        widget.prefilledDropoffLat != null &&
        widget.prefilledDropoffLng != null) {
      _dropoffAddress = widget.prefilledDestination!;
      _dropoffLat = widget.prefilledDropoffLat;
      _dropoffLng = widget.prefilledDropoffLng;
    }
    unawaited(_initBookingState());
  }

  @override
  void dispose() {
    _couponController.dispose();
    super.dispose();
  }

  Future<void> _initBookingState() async {
    final existing = await ref.read(taxiProvider.notifier).refreshActiveTrip();
    if (existing != null && existing.isActive && mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(context.tr('active_trip_exists_msg'))),
      );
      _openTripScreen(existing);
      return;
    }

    await _fetchCurrentLocation();
    if (_dropoffLat != null && _dropoffLng != null) {
      await _refreshRouteAndEstimates();
    }
  }

  void _openTripScreen(TripModel trip) {
    if (!mounted) return;
    Navigator.push(
      context,
      MaterialPageRoute(
        builder: (_) => trip.isSearching
            ? TaxiSearchingScreen(initialTrip: trip)
            : TaxiActiveTripScreen(initialTrip: trip),
      ),
    );
  }

  Future<void> _fetchCurrentLocation() async {
    final loc = await LocationService.getCurrentLocation();
    if (!mounted) return;
    setState(() {
      _gpsStatus = loc.status;
      _hasGpsPermission = loc.hasCoordinates;
      if (loc.hasCoordinates) {
        _pickupLat = loc.lat!;
        _pickupLng = loc.lng!;
      }
    });

    try {
      final place = await _apiClient.reverseGeocode(_pickupLat, _pickupLng);
      if (mounted) {
        setState(() {
          _pickupAddress = place.displayName.isNotEmpty ? place.displayName : place.shortName;
        });
      }
    } catch (_) {
      if (mounted && _pickupAddress.isEmpty) {
        setState(() {
          _pickupAddress = '${_pickupLat.toStringAsFixed(4)}, ${_pickupLng.toStringAsFixed(4)}';
        });
      }
    }

    if (_dropoffLat != null && _dropoffLng != null) {
      await _refreshRouteAndEstimates();
    }
  }

  Future<void> _refreshRouteAndEstimates() async {
    if (_dropoffLat == null || _dropoffLng == null) return;
    setState(() {
      _isLoadingEstimates = true;
      _errorMessage = null;
      _pendingIdempotencyKey = null;
    });

    try {
      final results = await Future.wait([
        _apiClient.getRoute(_pickupLat, _pickupLng, _dropoffLat!, _dropoffLng!),
        _apiClient.getTaxiEstimates(
          _pickupLat,
          _pickupLng,
          _dropoffLat!,
          _dropoffLng!,
          couponCode: _appliedCouponCode,
        ),
      ]);
      if (!mounted) return;
      final route = results[0] as RouteInfoModel;
      final cats = results[1] as List<VehicleCategoryModel>;

      setState(() {
        _routePoints = route.points;
        _routeDistanceKm = route.distanceKm;
        _routeDurationMin = route.durationMin;
        _routeSource = route.routeSource;
        _categories = cats;
        if (_selectedCategoryIndex >= cats.length) {
          _selectedCategoryIndex = 0;
        }
        _isLoadingEstimates = false;
      });
    } on ApiException catch (e) {
      if (mounted) {
        setState(() {
          _isLoadingEstimates = false;
          _errorMessage = e.message;
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _isLoadingEstimates = false;
          _errorMessage = e.toString();
        });
      }
    }
  }

  Future<void> _applyCoupon() async {
    final code = _couponController.text.trim().toUpperCase();
    if (code.isEmpty) {
      setState(() {
        _appliedCouponCode = null;
        _couponStatusText = null;
      });
      await _refreshRouteAndEstimates();
      return;
    }

    final currentFare = _categories.isNotEmpty
        ? _categories[_selectedCategoryIndex].estimatedFare
        : 5000.0;

    try {
      final preview = await _apiClient.applyCoupon(code, currentFare);
      if (!mounted) return;
      setState(() {
        _appliedCouponCode = preview.code;
        _couponStatusText =
            '${preview.code}: -${preview.discountAmount.toInt()} ${context.tr('iqd')}';
      });
      await _refreshRouteAndEstimates();
    } on ApiException catch (e) {
      if (!mounted) return;
      setState(() {
        _appliedCouponCode = null;
        _couponStatusText = null;
      });
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(e.message), backgroundColor: AppColors.error),
      );
    }
  }

  Future<void> _confirmBooking() async {
    if (_isSubmitting) return;
    if (_dropoffLat == null || _dropoffLng == null || _categories.isEmpty) return;

    final existing = ref.read(taxiProvider).activeTrip;
    if (existing != null && existing.isActive) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(context.tr('active_trip_exists_msg'))),
      );
      _openTripScreen(existing);
      return;
    }

    final selectedCat = _categories[_selectedCategoryIndex];
    _pendingIdempotencyKey ??= _uuid.v4();

    setState(() {
      _isSubmitting = true;
      _errorMessage = null;
    });

    try {
      final trip = await _apiClient.requestTrip(
        categoryId: selectedCat.id,
        pLat: _pickupLat,
        pLng: _pickupLng,
        pAddress: _pickupAddress.isNotEmpty ? _pickupAddress : context.tr('pickup_location'),
        dLat: _dropoffLat!,
        dLng: _dropoffLng!,
        dAddress: _dropoffAddress.isNotEmpty ? _dropoffAddress : context.tr('dropoff_location'),
        paymentMethod: _selectedPaymentMethod,
        couponCode: _appliedCouponCode,
        idempotencyKey: _pendingIdempotencyKey,
      );
      if (!mounted) return;
      _pendingIdempotencyKey = null;
      ref.read(taxiProvider.notifier).setActiveTrip(trip);
      setState(() => _isSubmitting = false);
      _openTripScreen(trip);
    } on ApiException catch (e) {
      if (!mounted) return;
      setState(() {
        _isSubmitting = false;
        _errorMessage = e.message;
      });
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(e.message), backgroundColor: AppColors.error),
      );
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _isSubmitting = false;
        _errorMessage = e.toString();
      });
    }
  }

  Future<void> _confirmPinnedLocation() async {
    final lat = _pinnedLat;
    final lng = _pinnedLng;
    String resolved = '${lat.toStringAsFixed(4)}, ${lng.toStringAsFixed(4)}';
    try {
      final place = await _apiClient.reverseGeocode(lat, lng);
      if (place.displayName.isNotEmpty) resolved = place.displayName;
    } catch (_) {}

    if (!mounted) return;
    setState(() {
      if (_pickingForPickup) {
        _pickupLat = lat;
        _pickupLng = lng;
        _pickupAddress = resolved;
      } else {
        _dropoffLat = lat;
        _dropoffLng = lng;
        _dropoffAddress = resolved;
      }
      _isPickingPin = false;
    });
    await _refreshRouteAndEstimates();
  }

  void _openLocationPickerSheet({required bool isPickup}) {
    showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: AppColors.charcoalBlack,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
      ),
      builder: (ctx) => _PlaceSearchSheet(
        apiClient: _apiClient,
        isPickup: isPickup,
        biasLat: _pickupLat,
        biasLng: _pickupLng,
        onUseCurrentGps: isPickup
            ? () async {
                Navigator.pop(ctx);
                await _fetchCurrentLocation();
              }
            : null,
        onPickOnMap: () {
          Navigator.pop(ctx);
          setState(() {
            _isPickingPin = true;
            _pickingForPickup = isPickup;
            _pinnedLat = isPickup ? _pickupLat : (_dropoffLat ?? _pickupLat);
            _pinnedLng = isPickup ? _pickupLng : (_dropoffLng ?? _pickupLng);
          });
        },
        onSelectPlace: (label, lat, lng) async {
          Navigator.pop(ctx);
          setState(() {
            if (isPickup) {
              _pickupLat = lat;
              _pickupLng = lng;
              _pickupAddress = label;
            } else {
              _dropoffLat = lat;
              _dropoffLng = lng;
              _dropoffAddress = label;
            }
          });
          await _refreshRouteAndEstimates();
        },
      ),
    );
  }

  String _paymentLabel(BuildContext context, String method) {
    switch (method) {
      case 'wallet':
        return context.tr('pay_wallet');
      case 'zain_cash':
        return context.tr('pay_zaincash');
      case 'qi_card':
        return context.tr('pay_qicard');
      case 'cash':
      default:
        return context.tr('pay_cash');
    }
  }

  @override
  Widget build(BuildContext context) {
    final activeTrip = ref.watch(taxiProvider).activeTrip;
    final hasActiveTrip = activeTrip != null && activeTrip.isActive;
    final isAr = context.isAr;

    return Scaffold(
      backgroundColor: AppColors.charcoalBlack,
      body: Stack(
        children: [
          // Top Real Google Map
          SizedBox(
            height: _isPickingPin
                ? MediaQuery.of(context).size.height
                : MediaQuery.of(context).size.height * 0.44,
            width: double.infinity,
            child: InteractiveMapView(
              pickupLat: _isPickingPin ? _pinnedLat : _pickupLat,
              pickupLng: _isPickingPin ? _pinnedLng : _pickupLng,
              pickupLabel: _pickupAddress,
              dropoffLat: _dropoffLat ?? _pickupLat,
              dropoffLng: _dropoffLng ?? _pickupLng,
              dropoffLabel: _dropoffAddress,
              showDropoff: _dropoffLat != null && _dropoffLng != null,
              showRoute: _dropoffLat != null && _dropoffLng != null,
              routePoints: _routePoints,
              myLocationEnabled: _hasGpsPermission,
              enablePinPicker: _isPickingPin,
              onCameraIdlePosition: (lat, lng) {
                _pinnedLat = lat;
                _pinnedLng = lng;
              },
              onRecenterPressed: _fetchCurrentLocation,
            ),
          ),

          // Header Bar
          SafeArea(
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
              child: Row(
                children: [
                  if (widget.showBackButton && Navigator.canPop(context)) ...[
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
                    const SizedBox(width: 12),
                  ],
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
                    decoration: BoxDecoration(
                      color: AppColors.charcoalBlack.withValues(alpha: 0.88),
                      borderRadius: BorderRadius.circular(20),
                      border: Border.all(color: AppColors.charcoalBorder),
                    ),
                    child: Text(
                      context.tr('request_taxi_title'),
                      style: const TextStyle(
                        color: AppColors.pureWhite,
                        fontSize: 14,
                        fontWeight: FontWeight.bold,
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ),

          // Pin Picker Confirm Bar
          if (_isPickingPin)
            Align(
              alignment: Alignment.bottomCenter,
              child: SafeArea(
                child: Padding(
                  padding: const EdgeInsets.all(20),
                  child: Row(
                    children: [
                      Expanded(
                        child: DarbiButton(
                          text: context.tr('cancel'),
                          isOutlined: true,
                          onPressed: () => setState(() => _isPickingPin = false),
                        ),
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        flex: 2,
                        child: DarbiButton(
                          text: context.tr('confirm_pin'),
                          onPressed: _confirmPinnedLocation,
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            )
          else
            // Bottom Booking Sheet
            Align(
              alignment: Alignment.bottomCenter,
              child: Container(
                height: MediaQuery.of(context).size.height * 0.60,
                decoration: const BoxDecoration(
                  color: AppColors.charcoalBlack,
                  borderRadius: BorderRadius.vertical(top: Radius.circular(26)),
                  border: Border(
                    top: BorderSide(color: AppColors.charcoalBorder, width: 1.5),
                  ),
                ),
                child: SingleChildScrollView(
                  padding: const EdgeInsets.fromLTRB(20, 14, 20, 24),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Center(
                        child: Container(
                          width: 44,
                          height: 4,
                          decoration: BoxDecoration(
                            color: AppColors.greyDark,
                            borderRadius: BorderRadius.circular(2),
                          ),
                        ),
                      ),
                      const SizedBox(height: 14),

                      // GPS permission/service warning banner
                      if (_gpsStatus != null && _gpsStatus != LocationAccessStatus.granted)
                        Container(
                          margin: const EdgeInsets.only(bottom: 12),
                          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
                          decoration: BoxDecoration(
                            color: AppColors.warning.withValues(alpha: 0.14),
                            borderRadius: BorderRadius.circular(12),
                            border: Border.all(color: AppColors.warning.withValues(alpha: 0.4)),
                          ),
                          child: Row(
                            children: [
                              const Icon(Icons.gps_off, color: AppColors.warning, size: 18),
                              const SizedBox(width: 8),
                              Expanded(
                                child: Text(
                                  _gpsStatus == LocationAccessStatus.serviceDisabled
                                      ? context.tr('gps_disabled')
                                      : context.tr('gps_denied'),
                                  style: const TextStyle(color: AppColors.pureWhite, fontSize: 11),
                                ),
                              ),
                              TextButton(
                                onPressed: () {
                                  if (_gpsStatus == LocationAccessStatus.serviceDisabled) {
                                    LocationService.openLocationSettings();
                                  } else {
                                    LocationService.openAppSettings();
                                  }
                                },
                                child: Text(
                                  context.tr('open_settings'),
                                  style: const TextStyle(
                                      color: AppColors.primaryGold, fontSize: 11),
                                ),
                              ),
                            ],
                          ),
                        ),

                      // Active trip lock notice
                      if (hasActiveTrip)
                        Container(
                          margin: const EdgeInsets.only(bottom: 14),
                          padding: const EdgeInsets.all(12),
                          decoration: BoxDecoration(
                            color: AppColors.primaryGold.withValues(alpha: 0.14),
                            borderRadius: BorderRadius.circular(14),
                            border: Border.all(color: AppColors.primaryGold),
                          ),
                          child: Row(
                            children: [
                              const Icon(Icons.info, color: AppColors.primaryGold, size: 20),
                              const SizedBox(width: 10),
                              Expanded(
                                child: Text(
                                  context.tr('active_trip_exists_msg'),
                                  style: const TextStyle(color: AppColors.pureWhite, fontSize: 12),
                                ),
                              ),
                              TextButton(
                                onPressed: () => _openTripScreen(activeTrip),
                                child: Text(
                                  context.tr('track_live'),
                                  style: const TextStyle(
                                      color: AppColors.primaryGold, fontWeight: FontWeight.bold),
                                ),
                              ),
                            ],
                          ),
                        ),

                      // Interactive Pickup & Dropoff Selector Card
                      Container(
                        padding: const EdgeInsets.all(14),
                        decoration: BoxDecoration(
                          color: AppColors.charcoalCard,
                          borderRadius: BorderRadius.circular(16),
                          border: Border.all(color: AppColors.charcoalBorder),
                        ),
                        child: Column(
                          children: [
                            InkWell(
                              onTap: () => _openLocationPickerSheet(isPickup: true),
                              child: Row(
                                children: [
                                  const Icon(Icons.radio_button_checked,
                                      color: Color(0xFF10B981), size: 18),
                                  const SizedBox(width: 10),
                                  Expanded(
                                    child: Text(
                                      _pickupAddress.isNotEmpty
                                          ? _pickupAddress
                                          : context.tr('select_pickup'),
                                      style: const TextStyle(
                                        color: AppColors.pureWhite,
                                        fontSize: 13,
                                        fontWeight: FontWeight.w600,
                                      ),
                                      maxLines: 1,
                                      overflow: TextOverflow.ellipsis,
                                    ),
                                  ),
                                  const Icon(Icons.edit_location_alt_outlined,
                                      color: AppColors.greyMedium, size: 18),
                                ],
                              ),
                            ),
                            const Padding(
                              padding: EdgeInsets.symmetric(vertical: 10),
                              child: Divider(color: AppColors.charcoalBorder, height: 1),
                            ),
                            InkWell(
                              onTap: () => _openLocationPickerSheet(isPickup: false),
                              child: Row(
                                children: [
                                  const Icon(Icons.location_on,
                                      color: AppColors.primaryGold, size: 18),
                                  const SizedBox(width: 10),
                                  Expanded(
                                    child: Text(
                                      _dropoffAddress.isNotEmpty
                                          ? _dropoffAddress
                                          : context.tr('select_dropoff'),
                                      style: TextStyle(
                                        color: _dropoffAddress.isNotEmpty
                                            ? AppColors.pureWhite
                                            : AppColors.greyMedium,
                                        fontSize: 13,
                                        fontWeight: FontWeight.bold,
                                      ),
                                      maxLines: 1,
                                      overflow: TextOverflow.ellipsis,
                                    ),
                                  ),
                                  const Icon(Icons.search,
                                      color: AppColors.primaryGold, size: 18),
                                ],
                              ),
                            ),
                          ],
                        ),
                      ),

                      if (_routeDistanceKm != null && _routeDurationMin != null) ...[
                        const SizedBox(height: 10),
                        Row(
                          children: [
                            Icon(
                              Icons.route,
                              color: _routeSource == 'fallback_estimate'
                                  ? AppColors.warning
                                  : AppColors.primaryGold,
                              size: 16,
                            ),
                            const SizedBox(width: 6),
                            Text(
                              '${_routeDistanceKm!.toStringAsFixed(1)} ${context.tr('km')} • $_routeDurationMin ${context.tr('min')}',
                              style: const TextStyle(
                                color: AppColors.greyLight,
                                fontSize: 12,
                                fontWeight: FontWeight.w600,
                              ),
                            ),
                          ],
                        ),
                      ],
                      const SizedBox(height: 16),

                      Text(
                        context.tr('choose_category'),
                        style: const TextStyle(
                          color: AppColors.pureWhite,
                          fontSize: 15,
                          fontWeight: FontWeight.bold,
                        ),
                      ),
                      const SizedBox(height: 10),

                      if (_errorMessage != null)
                        Container(
                          margin: const EdgeInsets.only(bottom: 12),
                          padding: const EdgeInsets.all(10),
                          decoration: BoxDecoration(
                            color: AppColors.error.withValues(alpha: 0.14),
                            borderRadius: BorderRadius.circular(10),
                          ),
                          child: Row(
                            children: [
                              const Icon(Icons.error_outline, color: AppColors.error, size: 18),
                              const SizedBox(width: 8),
                              Expanded(
                                child: Text(
                                  _errorMessage!,
                                  style: const TextStyle(color: AppColors.error, fontSize: 12),
                                ),
                              ),
                            ],
                          ),
                        ),

                      if (_isLoadingEstimates)
                        const Padding(
                          padding: EdgeInsets.symmetric(vertical: 20),
                          child: Center(
                            child: CircularProgressIndicator(color: AppColors.primaryGold),
                          ),
                        )
                      else if (_dropoffLat == null)
                        Padding(
                          padding: const EdgeInsets.symmetric(vertical: 16),
                          child: Center(
                            child: Text(
                              context.tr('select_dropoff'),
                              style: const TextStyle(color: AppColors.greyMedium, fontSize: 13),
                            ),
                          ),
                        )
                      else
                        Column(
                          children: List.generate(_categories.length, (index) {
                            final cat = _categories[index];
                            final isSelected = _selectedCategoryIndex == index;
                            final name = isAr
                                ? cat.nameAr
                                : (cat.nameEn.isNotEmpty ? cat.nameEn : cat.nameAr);
                            final desc = isAr
                                ? (cat.descriptionAr ?? '')
                                : (cat.descriptionEn ?? cat.descriptionAr ?? '');
                            return GestureDetector(
                              onTap: () => setState(() => _selectedCategoryIndex = index),
                              child: Container(
                                margin: const EdgeInsets.only(bottom: 10),
                                padding: const EdgeInsets.all(13),
                                decoration: BoxDecoration(
                                  color: isSelected
                                      ? AppColors.charcoalSurface
                                      : AppColors.charcoalCard,
                                  borderRadius: BorderRadius.circular(16),
                                  border: Border.all(
                                    color: isSelected
                                        ? AppColors.primaryGold
                                        : AppColors.charcoalBorder,
                                    width: isSelected ? 2 : 1,
                                  ),
                                ),
                                child: Row(
                                  children: [
                                    Container(
                                      width: 44,
                                      height: 44,
                                      decoration: BoxDecoration(
                                        color: isSelected
                                            ? AppColors.primaryGold.withValues(alpha: 0.15)
                                            : AppColors.charcoalDark,
                                        borderRadius: BorderRadius.circular(12),
                                      ),
                                      child: Icon(
                                        Icons.directions_car_filled_rounded,
                                        color: isSelected
                                            ? AppColors.primaryGold
                                            : AppColors.greyLight,
                                      ),
                                    ),
                                    const SizedBox(width: 12),
                                    Expanded(
                                      child: Column(
                                        crossAxisAlignment: CrossAxisAlignment.start,
                                        children: [
                                          Row(
                                            children: [
                                              Flexible(
                                                child: Text(
                                                  name,
                                                  style: TextStyle(
                                                    color: isSelected
                                                        ? AppColors.primaryGold
                                                        : AppColors.pureWhite,
                                                    fontSize: 14,
                                                    fontWeight: FontWeight.bold,
                                                  ),
                                                  overflow: TextOverflow.ellipsis,
                                                ),
                                              ),
                                              const SizedBox(width: 6),
                                              Container(
                                                padding: const EdgeInsets.symmetric(
                                                    horizontal: 6, vertical: 2),
                                                decoration: BoxDecoration(
                                                  color: AppColors.charcoalDark,
                                                  borderRadius: BorderRadius.circular(6),
                                                ),
                                                child: Text(
                                                  '${cat.etaMinutes} ${context.tr('min')}',
                                                  style: const TextStyle(
                                                      color: AppColors.greyLight, fontSize: 10),
                                                ),
                                              ),
                                              if (cat.surgeMultiplier > 1.0) ...[
                                                const SizedBox(width: 4),
                                                Container(
                                                  padding: const EdgeInsets.symmetric(
                                                      horizontal: 5, vertical: 2),
                                                  decoration: BoxDecoration(
                                                    color: AppColors.warning.withValues(alpha: 0.2),
                                                    borderRadius: BorderRadius.circular(6),
                                                  ),
                                                  child: Text(
                                                    '${cat.surgeMultiplier.toStringAsFixed(1)}x',
                                                    style: const TextStyle(
                                                        color: AppColors.warning,
                                                        fontSize: 10,
                                                        fontWeight: FontWeight.bold),
                                                  ),
                                                ),
                                              ],
                                            ],
                                          ),
                                          if (desc.isNotEmpty) ...[
                                            const SizedBox(height: 3),
                                            Text(
                                              desc,
                                              style: const TextStyle(
                                                  color: AppColors.greyMedium, fontSize: 11),
                                              maxLines: 1,
                                              overflow: TextOverflow.ellipsis,
                                            ),
                                          ],
                                        ],
                                      ),
                                    ),
                                    Column(
                                      crossAxisAlignment: CrossAxisAlignment.end,
                                      children: [
                                        Text(
                                          '${cat.estimatedFare.toInt()}',
                                          style: TextStyle(
                                            color: isSelected
                                                ? AppColors.primaryGold
                                                : AppColors.pureWhite,
                                            fontSize: 16,
                                            fontWeight: FontWeight.bold,
                                          ),
                                        ),
                                        Text(
                                          context.tr('iqd'),
                                          style: const TextStyle(
                                              color: AppColors.greyLight, fontSize: 11),
                                        ),
                                      ],
                                    ),
                                  ],
                                ),
                              ),
                            );
                          }),
                        ),

                      if (_categories.isNotEmpty) ...[
                        const SizedBox(height: 6),
                        Text(
                          context.tr('fare_estimate_notice'),
                          style: const TextStyle(color: AppColors.greyMedium, fontSize: 11),
                        ),
                        const SizedBox(height: 12),

                        // Promo code row
                        Row(
                          children: [
                            Expanded(
                              child: DarbiTextField(
                                controller: _couponController,
                                hintText: context.tr('promo_code_hint'),
                              ),
                            ),
                            const SizedBox(width: 10),
                            ElevatedButton(
                              onPressed: _applyCoupon,
                              child: Text(context.tr('apply')),
                            ),
                          ],
                        ),
                        if (_couponStatusText != null) ...[
                          const SizedBox(height: 6),
                          Text(
                            _couponStatusText!,
                            style: const TextStyle(
                              color: AppColors.success,
                              fontSize: 12,
                              fontWeight: FontWeight.bold,
                            ),
                          ),
                        ],
                        const SizedBox(height: 12),

                        // Payment Method Selector
                        Container(
                          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 6),
                          decoration: BoxDecoration(
                            color: AppColors.charcoalCard,
                            borderRadius: BorderRadius.circular(14),
                            border: Border.all(color: AppColors.charcoalBorder),
                          ),
                          child: Row(
                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                            children: [
                              Row(
                                children: [
                                  const Icon(Icons.payment, color: AppColors.primaryGold, size: 20),
                                  const SizedBox(width: 10),
                                  Text(
                                    _paymentLabel(context, _selectedPaymentMethod),
                                    style: const TextStyle(
                                      color: AppColors.pureWhite,
                                      fontSize: 13,
                                      fontWeight: FontWeight.w600,
                                    ),
                                  ),
                                ],
                              ),
                              DropdownButtonHideUnderline(
                                child: DropdownButton<String>(
                                  dropdownColor: AppColors.charcoalCard,
                                  value: _selectedPaymentMethod,
                                  items: [
                                    DropdownMenuItem(
                                      value: 'cash',
                                      child: Text(context.tr('pay_cash'),
                                          style: const TextStyle(color: Colors.white, fontSize: 12)),
                                    ),
                                    DropdownMenuItem(
                                      value: 'wallet',
                                      child: Text(context.tr('pay_wallet'),
                                          style: const TextStyle(color: Colors.white, fontSize: 12)),
                                    ),
                                    DropdownMenuItem(
                                      value: 'zain_cash',
                                      child: Text(context.tr('pay_zaincash'),
                                          style: const TextStyle(color: Colors.white, fontSize: 12)),
                                    ),
                                    DropdownMenuItem(
                                      value: 'qi_card',
                                      child: Text(context.tr('pay_qicard'),
                                          style: const TextStyle(color: Colors.white, fontSize: 12)),
                                    ),
                                  ],
                                  onChanged: (val) {
                                    if (val != null) setState(() => _selectedPaymentMethod = val);
                                  },
                                ),
                              ),
                            ],
                          ),
                        ),
                        const SizedBox(height: 16),
                        DarbiButton(
                          text: context.tr('confirm_ride'),
                          isLoading: _isSubmitting,
                          onPressed: (_categories.isEmpty || hasActiveTrip || _isSubmitting)
                              ? null
                              : _confirmBooking,
                        ),
                      ],
                    ],
                  ),
                ),
              ),
            ),
        ],
      ),
    );
  }
}

class _PlaceSearchSheet extends StatefulWidget {
  final ApiClient apiClient;
  final bool isPickup;
  final double biasLat;
  final double biasLng;
  final VoidCallback? onUseCurrentGps;
  final VoidCallback onPickOnMap;
  final void Function(String label, double lat, double lng) onSelectPlace;

  const _PlaceSearchSheet({
    required this.apiClient,
    required this.isPickup,
    required this.biasLat,
    required this.biasLng,
    this.onUseCurrentGps,
    required this.onPickOnMap,
    required this.onSelectPlace,
  });

  @override
  State<_PlaceSearchSheet> createState() => _PlaceSearchSheetState();
}

class _PlaceSearchSheetState extends State<_PlaceSearchSheet> {
  final _searchCtrl = TextEditingController();
  Timer? _debounce;
  List<PlaceSuggestionModel> _results = [];
  List<SavedAddressModel> _saved = [];
  bool _searching = false;

  @override
  void initState() {
    super.initState();
    unawaited(_loadSaved());
  }

  @override
  void dispose() {
    _debounce?.cancel();
    _searchCtrl.dispose();
    super.dispose();
  }

  Future<void> _loadSaved() async {
    try {
      final list = await widget.apiClient.getAddresses();
      if (mounted) setState(() => _saved = list);
    } catch (_) {}
  }

  void _onQueryChanged(String q) {
    _debounce?.cancel();
    if (q.trim().length < 2) {
      setState(() => _results = []);
      return;
    }
    _debounce = Timer(const Duration(milliseconds: 400), () async {
      if (!mounted) return;
      setState(() => _searching = true);
      try {
        final items = await widget.apiClient.searchPlaces(
          q.trim(),
          lat: widget.biasLat,
          lng: widget.biasLng,
        );
        if (mounted) setState(() => _results = items);
      } catch (_) {}
      if (mounted) setState(() => _searching = false);
    });
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: EdgeInsets.fromLTRB(
        20,
        16,
        20,
        MediaQuery.of(context).viewInsets.bottom + 20,
      ),
      child: SizedBox(
        height: MediaQuery.of(context).size.height * 0.65,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Center(
              child: Container(
                width: 40,
                height: 4,
                decoration: BoxDecoration(
                  color: AppColors.greyDark,
                  borderRadius: BorderRadius.circular(2),
                ),
              ),
            ),
            const SizedBox(height: 14),
            Text(
              widget.isPickup ? context.tr('pickup_location') : context.tr('dropoff_location'),
              style: const TextStyle(
                color: AppColors.pureWhite,
                fontSize: 17,
                fontWeight: FontWeight.bold,
              ),
            ),
            const SizedBox(height: 12),
            DarbiTextField(
              controller: _searchCtrl,
              autofocus: true,
              hintText: context.tr('search_place_hint'),
              prefixIcon: const Icon(Icons.search, color: AppColors.primaryGold),
              onChanged: _onQueryChanged,
            ),
            const SizedBox(height: 10),
            Row(
              children: [
                if (widget.onUseCurrentGps != null) ...[
                  Expanded(
                    child: OutlinedButton.icon(
                      onPressed: widget.onUseCurrentGps,
                      icon: const Icon(Icons.my_location, size: 16),
                      label: Text(context.tr('use_my_location'),
                          style: const TextStyle(fontSize: 12)),
                    ),
                  ),
                  const SizedBox(width: 8),
                ],
                Expanded(
                  child: OutlinedButton.icon(
                    onPressed: widget.onPickOnMap,
                    icon: const Icon(Icons.pin_drop_outlined, size: 16),
                    label: Text(context.tr('pick_on_map'),
                        style: const TextStyle(fontSize: 12)),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 12),
            if (_searching)
              const LinearProgressIndicator(color: AppColors.primaryGold),
            Expanded(
              child: ListView(
                children: [
                  if (_results.isNotEmpty)
                    ..._results.map(
                      (place) => ListTile(
                        leading: const Icon(Icons.location_on, color: AppColors.primaryGold),
                        title: Text(place.shortName,
                            style: const TextStyle(color: AppColors.pureWhite, fontSize: 14)),
                        subtitle: Text(place.displayName,
                            style: const TextStyle(color: AppColors.greyMedium, fontSize: 12),
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis),
                        onTap: () => widget.onSelectPlace(
                          place.displayName.isNotEmpty ? place.displayName : place.shortName,
                          place.lat,
                          place.lng,
                        ),
                      ),
                    )
                  else if (_saved.isNotEmpty) ...[
                    Padding(
                      padding: const EdgeInsets.symmetric(vertical: 6),
                      child: Text(
                        context.tr('saved_addresses'),
                        style: const TextStyle(
                            color: AppColors.primaryGold,
                            fontSize: 12,
                            fontWeight: FontWeight.bold),
                      ),
                    ),
                    ..._saved.map(
                      (addr) => ListTile(
                        leading: const Icon(Icons.bookmark, color: AppColors.primaryGold),
                        title: Text(addr.label,
                            style: const TextStyle(color: AppColors.pureWhite, fontSize: 14)),
                        subtitle: Text(addr.address,
                            style: const TextStyle(color: AppColors.greyMedium, fontSize: 12),
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis),
                        onTap: () => widget.onSelectPlace(addr.address, addr.lat, addr.lng),
                      ),
                    ),
                  ],
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

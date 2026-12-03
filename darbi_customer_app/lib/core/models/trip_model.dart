class VehicleCategoryModel {
  final int id;
  final String nameAr;
  final String nameEn;
  final String code;
  final int capacity;
  final String? iconUrl;
  final String? descriptionAr;
  final String? descriptionEn;
  final double baseFare;
  final double perKm;
  final double perMinute;
  final double minFare;
  final double estimatedFare;
  final double? originalFare;
  final double discountAmount;
  final double surgeMultiplier;
  final String currency;
  final int etaMinutes;
  final int availableNearby;

  const VehicleCategoryModel({
    required this.id,
    required this.nameAr,
    required this.nameEn,
    required this.code,
    this.capacity = 4,
    this.iconUrl,
    this.descriptionAr,
    this.descriptionEn,
    this.baseFare = 0.0,
    this.perKm = 0.0,
    this.perMinute = 0.0,
    this.minFare = 0.0,
    this.estimatedFare = 0.0,
    this.originalFare,
    this.discountAmount = 0.0,
    this.surgeMultiplier = 1.0,
    this.currency = 'IQD',
    this.etaMinutes = 5,
    this.availableNearby = 0,
  });

  factory VehicleCategoryModel.fromJson(Map<String, dynamic> json) {
    return VehicleCategoryModel(
      id: (json['id'] ?? json['category_id'] ?? 0) is num
          ? ((json['id'] ?? json['category_id'] ?? 0) as num).toInt()
          : 0,
      nameAr: (json['name_ar'] ?? json['name'] ?? '').toString(),
      nameEn: (json['name_en'] ?? json['name'] ?? '').toString(),
      code: (json['code'] ?? 'eco').toString(),
      capacity: (json['capacity'] is num) ? (json['capacity'] as num).toInt() : 4,
      iconUrl: json['icon_url']?.toString(),
      descriptionAr: json['description_ar']?.toString(),
      descriptionEn: json['description_en']?.toString(),
      baseFare: (json['base_fare'] is num) ? (json['base_fare'] as num).toDouble() : 0.0,
      perKm: (json['per_km'] is num) ? (json['per_km'] as num).toDouble() : 0.0,
      perMinute: (json['per_minute'] is num) ? (json['per_minute'] as num).toDouble() : 0.0,
      minFare: (json['min_fare'] is num) ? (json['min_fare'] as num).toDouble() : 0.0,
      estimatedFare: (json['estimated_fare'] is num)
          ? (json['estimated_fare'] as num).toDouble()
          : ((json['fare'] is num) ? (json['fare'] as num).toDouble() : 0.0),
      originalFare: (json['original_fare'] is num) ? (json['original_fare'] as num).toDouble() : null,
      discountAmount: (json['discount_amount'] is num) ? (json['discount_amount'] as num).toDouble() : 0.0,
      surgeMultiplier: (json['surge_multiplier'] is num) ? (json['surge_multiplier'] as num).toDouble() : 1.0,
      currency: (json['currency'] ?? 'IQD').toString(),
      etaMinutes: (json['eta_minutes'] is num) ? (json['eta_minutes'] as num).toInt() : 5,
      availableNearby: (json['available_nearby'] is num) ? (json['available_nearby'] as num).toInt() : 0,
    );
  }
}

class CaptainModel {
  final int id;
  final String name;
  final String phone;
  final String? avatar;
  final double rating;
  final int totalTrips;
  final double currentLat;
  final double currentLng;
  final double heading;
  final String vehicleModel;
  final String vehiclePlate;
  final String vehicleColor;

  const CaptainModel({
    required this.id,
    required this.name,
    required this.phone,
    this.avatar,
    this.rating = 5.0,
    this.totalTrips = 0,
    required this.currentLat,
    required this.currentLng,
    this.heading = 0.0,
    required this.vehicleModel,
    required this.vehiclePlate,
    this.vehicleColor = '',
  });

  factory CaptainModel.fromJson(Map<String, dynamic> json) {
    final vehicle = json['vehicle'] is Map ? json['vehicle'] as Map : const {};
    final make = (vehicle['make'] ?? vehicle['brand'] ?? '').toString();
    final model = (vehicle['model'] ?? '').toString();
    final year = vehicle['year'] != null ? ' ${vehicle['year']}' : '';
    final combinedModel = ('$make $model$year').trim();
    final plateNum = (vehicle['plate_number'] ?? json['vehicle_plate'] ?? '').toString();
    final plateGov = (vehicle['plate_governorate'] ?? '').toString();
    final formattedPlate = plateGov.isNotEmpty && plateNum.isNotEmpty
        ? '$plateNum ($plateGov)'
        : plateNum;

    return CaptainModel(
      id: (json['id'] is num) ? (json['id'] as num).toInt() : 0,
      name: (json['name'] ?? '').toString(),
      phone: (json['phone'] ?? '').toString(),
      avatar: json['avatar']?.toString(),
      rating: (json['rating'] is num) ? (json['rating'] as num).toDouble() : 5.0,
      totalTrips: (json['total_trips'] is num) ? (json['total_trips'] as num).toInt() : 0,
      currentLat: (json['current_lat'] is num) ? (json['current_lat'] as num).toDouble() : 33.3152,
      currentLng: (json['current_lng'] is num) ? (json['current_lng'] as num).toDouble() : 44.3661,
      heading: (json['heading'] is num) ? (json['heading'] as num).toDouble() : 0.0,
      vehicleModel: (vehicle['display_name'] ??
              json['vehicle_model'] ??
              combinedModel)
          .toString(),
      vehiclePlate: formattedPlate,
      vehicleColor: (vehicle['color'] ?? json['vehicle_color'] ?? '').toString(),
    );
  }
}

class TripModel {
  final int id;
  final String tripNumber;
  // 8-state machine: pending, accepted, arriving, arrived, waiting, in_progress,
  // completed, payment_confirmed (+ cancelled, no_driver_found)
  final String status;
  final String pickupAddress;
  final double pickupLat;
  final double pickupLng;
  final String dropoffAddress;
  final double dropoffLat;
  final double dropoffLng;
  final double distanceKm;
  final int durationMins;
  final double estimatedFare;
  final double? finalFare;
  final double fare;
  final double waitingFee;
  final double discountAmount;
  final double surgeMultiplier;
  final double tipAmount;
  final double cancellationFee;
  final String? cancellationReason;
  final String? couponCode;
  final String? vehicleCategoryName;
  final String currency;
  final String paymentMethod;
  final String paymentStatus;
  final CaptainModel? captain;
  final String? createdAt;
  final bool isRated;

  const TripModel({
    required this.id,
    required this.tripNumber,
    required this.status,
    required this.pickupAddress,
    required this.pickupLat,
    required this.pickupLng,
    required this.dropoffAddress,
    required this.dropoffLat,
    required this.dropoffLng,
    required this.distanceKm,
    required this.durationMins,
    this.estimatedFare = 0.0,
    this.finalFare,
    required this.fare,
    this.waitingFee = 0.0,
    this.discountAmount = 0.0,
    this.surgeMultiplier = 1.0,
    this.tipAmount = 0.0,
    this.cancellationFee = 0.0,
    this.cancellationReason,
    this.couponCode,
    this.vehicleCategoryName,
    this.currency = 'IQD',
    this.paymentMethod = 'cash',
    this.paymentStatus = 'pending',
    this.captain,
    this.createdAt,
    this.isRated = false,
  });

  bool get isSearching => status == 'pending';
  bool get isCancelledOrFailed => status == 'cancelled' || status == 'no_driver_found';
  bool get isCompletedOrPaid => status == 'completed' || status == 'payment_confirmed';
  bool get isActive =>
      status == 'pending' ||
      status == 'accepted' ||
      status == 'arriving' ||
      status == 'arrived' ||
      status == 'waiting' ||
      status == 'in_progress' ||
      (status == 'completed' && !isRated);

  factory TripModel.fromJson(Map<String, dynamic> json) {
    final pickup = json['pickup'] is Map ? json['pickup'] as Map : const {};
    final dropoff = json['dropoff'] is Map ? json['dropoff'] as Map : const {};
    final est = (json['estimated_fare'] is num) ? (json['estimated_fare'] as num).toDouble() : null;
    final fin = (json['final_fare'] is num) ? (json['final_fare'] as num).toDouble() : null;
    final fareVal = (json['fare'] is num)
        ? (json['fare'] as num).toDouble()
        : (fin ?? est ?? 0.0);

    return TripModel(
      id: (json['id'] is num) ? (json['id'] as num).toInt() : 0,
      tripNumber: (json['trip_number'] ?? '').toString(),
      status: (json['status'] ?? 'pending').toString(),
      pickupAddress: (pickup['address'] ?? json['pickup_address'] ?? '').toString(),
      pickupLat: (pickup['lat'] is num)
          ? (pickup['lat'] as num).toDouble()
          : ((json['pickup_lat'] is num) ? (json['pickup_lat'] as num).toDouble() : 33.3152),
      pickupLng: (pickup['lng'] is num)
          ? (pickup['lng'] as num).toDouble()
          : ((json['pickup_lng'] is num) ? (json['pickup_lng'] as num).toDouble() : 44.3661),
      dropoffAddress: (dropoff['address'] ?? json['dropoff_address'] ?? '').toString(),
      dropoffLat: (dropoff['lat'] is num)
          ? (dropoff['lat'] as num).toDouble()
          : ((json['dropoff_lat'] is num) ? (json['dropoff_lat'] as num).toDouble() : 33.3152),
      dropoffLng: (dropoff['lng'] is num)
          ? (dropoff['lng'] as num).toDouble()
          : ((json['dropoff_lng'] is num) ? (json['dropoff_lng'] as num).toDouble() : 44.3661),
      distanceKm: (json['distance_km'] is num) ? (json['distance_km'] as num).toDouble() : 0.0,
      durationMins: (json['duration_mins'] is num)
          ? (json['duration_mins'] as num).toInt()
          : ((json['duration_min'] is num) ? (json['duration_min'] as num).toInt() : 0),
      estimatedFare: est ?? fareVal,
      finalFare: fin,
      fare: fareVal,
      waitingFee: (json['waiting_fee'] is num) ? (json['waiting_fee'] as num).toDouble() : 0.0,
      discountAmount: (json['discount_amount'] is num) ? (json['discount_amount'] as num).toDouble() : 0.0,
      surgeMultiplier: (json['surge_multiplier'] is num) ? (json['surge_multiplier'] as num).toDouble() : 1.0,
      tipAmount: (json['tip_amount'] is num) ? (json['tip_amount'] as num).toDouble() : 0.0,
      cancellationFee: (json['cancellation_fee'] is num) ? (json['cancellation_fee'] as num).toDouble() : 0.0,
      cancellationReason: json['cancellation_reason']?.toString(),
      couponCode: json['coupon_code']?.toString(),
      vehicleCategoryName: (json['vehicle_category_name'] ??
              (json['vehicle_category'] is Map ? json['vehicle_category']['name_ar'] : null))
          ?.toString(),
      currency: (json['currency'] ?? 'IQD').toString(),
      paymentMethod: (json['payment_method'] ?? 'cash').toString(),
      paymentStatus: (json['payment_status'] ?? 'pending').toString(),
      captain: json['captain'] is Map<String, dynamic>
          ? CaptainModel.fromJson(json['captain'] as Map<String, dynamic>)
          : null,
      createdAt: json['created_at']?.toString(),
      isRated: json['rated'] == true || json['is_rated'] == true || json['rated'] == 1,
    );
  }
}

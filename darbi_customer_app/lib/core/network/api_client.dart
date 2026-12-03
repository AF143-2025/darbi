import 'dart:async';
import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:uuid/uuid.dart';
import '../constants/api_endpoints.dart';
import '../models/account_models.dart';
import '../models/delivery_package_model.dart';
import '../models/map_models.dart';
import '../models/order_model.dart';
import '../models/shop_model.dart';
import '../models/trip_model.dart';
import '../models/user_model.dart';
import '../models/wallet_model.dart';
import '../services/location_service.dart';
import 'api_exception.dart';
import 'sse_service.dart';

/// Production REST API client built with Dio, secure token storage,
/// strict HTTP status validation, 401 unauthorized handling, and Idempotency-Key support.
class ApiClient {
  static final ApiClient _instance = ApiClient._internal();
  factory ApiClient() => _instance;

  static const String _tokenStorageKey = 'darbi_customer_token';
  static const String _legacyTokenKey = 'auth_token';

  final FlutterSecureStorage _secureStorage = const FlutterSecureStorage();
  final Uuid _uuid = const Uuid();

  late Dio _dio;
  String? _authToken;
  String _localeCode = 'ar';
  VoidCallback? onUnauthorized;
  bool _initialized = false;

  ApiClient._internal() {
    _dio = _createDio();
  }

  Dio _createDio() {
    final dio = Dio(
      BaseOptions(
        connectTimeout: const Duration(seconds: 10),
        receiveTimeout: const Duration(seconds: 15),
        sendTimeout: const Duration(seconds: 10),
        headers: const {
          'Content-Type': 'application/json',
          'Accept': 'application/json',
        },
        validateStatus: (status) => status != null && status < 500,
      ),
    );

    dio.interceptors.add(
      InterceptorsWrapper(
        onRequest: (options, handler) {
          options.headers['Accept-Language'] = _localeCode;
          options.headers['X-App-Locale'] = _localeCode;
          if (_authToken != null && _authToken!.isNotEmpty) {
            options.headers['Authorization'] = 'Bearer $_authToken';
          }
          handler.next(options);
        },
      ),
    );
    return dio;
  }

  /// Allows unit tests to inject a custom Dio instance (e.g. with MockAdapter).
  @visibleForTesting
  void configureForTesting(Dio dio, {String? token}) {
    _dio = dio;
    _authToken = token;
    _initialized = true;
  }

  String? get authToken => _authToken;
  bool get hasToken => _authToken != null && _authToken!.isNotEmpty;

  void setLocale(String code) {
    _localeCode = code;
  }

  Future<void> init() async {
    if (_initialized) return;
    _initialized = true;
    try {
      _authToken = await _secureStorage.read(key: _tokenStorageKey);
    } catch (_) {
      _authToken = null;
    }

    // Clear legacy plaintext token if present so unverified demo tokens never persist
    try {
      final prefs = await SharedPreferences.getInstance();
      if (prefs.containsKey(_legacyTokenKey)) {
        await prefs.remove(_legacyTokenKey);
      }
      _localeCode = prefs.getString('user_locale') ?? 'ar';
    } catch (_) {}

    if (hasToken) {
      SseService().connect(_authToken!);
    }
  }

  Future<void> setToken(String token) async {
    _authToken = token;
    try {
      await _secureStorage.write(key: _tokenStorageKey, value: token);
    } catch (_) {}
    SseService().connect(token);
  }

  Future<void> clearSession() async {
    _authToken = null;
    SseService().disconnect();
    try {
      await _secureStorage.delete(key: _tokenStorageKey);
      final prefs = await SharedPreferences.getInstance();
      await prefs.remove(_legacyTokenKey);
    } catch (_) {}
  }

  dynamic _unwrapResponse(Response<dynamic> response) {
    final status = response.statusCode ?? 0;
    final body = response.data;

    if (status == 401) {
      unawaited(clearSession());
      onUnauthorized?.call();
      final msg = body is Map && body['message'] != null
          ? body['message'].toString()
          : 'انتهت جلسة الدخول، يرجى تسجيل الدخول مجدداً';
      throw ApiException(message: msg, statusCode: 401, data: body);
    }

    if (body is Map<String, dynamic>) {
      if (status >= 200 && status < 300 && body['success'] != false) {
        return body;
      }
      throw ApiException(
        message: (body['message'] ?? 'فشل تنفيذ الطلب ($status)').toString(),
        statusCode: status,
        data: body,
      );
    }

    if (status >= 200 && status < 300) {
      return body;
    }

    throw ApiException(
      message: 'استجابة غير صالحة من الخادم ($status)',
      statusCode: status,
      data: body,
    );
  }

  ApiException _mapDioError(DioException e) {
    if (e.response != null) {
      try {
        _unwrapResponse(e.response!);
      } on ApiException catch (apiErr) {
        return apiErr;
      }
    }
    return ApiException(
      message: e.type == DioExceptionType.connectionTimeout ||
              e.type == DioExceptionType.receiveTimeout ||
              e.type == DioExceptionType.sendTimeout
          ? 'انتهت مهلة الاتصال بالخادم، تحقق من الإنترنت'
          : 'تعذر الاتصال بالخادم، تحقق من الشبكة',
      statusCode: e.response?.statusCode,
      isNetworkError: true,
    );
  }

  Future<Map<String, dynamic>> _get(
    String url, {
    Map<String, dynamic>? query,
  }) async {
    try {
      final res = await _dio.get<dynamic>(url, queryParameters: query);
      final data = _unwrapResponse(res);
      return data is Map<String, dynamic> ? data : {'data': data};
    } on DioException catch (e) {
      throw _mapDioError(e);
    }
  }

  Future<Map<String, dynamic>> _post(
    String url, {
    Map<String, dynamic>? body,
    String? idempotencyKey,
  }) async {
    try {
      final res = await _dio.post<dynamic>(
        url,
        data: body ?? const <String, dynamic>{},
        options: idempotencyKey != null
            ? Options(headers: {'Idempotency-Key': idempotencyKey})
            : null,
      );
      final data = _unwrapResponse(res);
      return data is Map<String, dynamic> ? data : {'data': data};
    } on DioException catch (e) {
      throw _mapDioError(e);
    }
  }

  Future<Map<String, dynamic>> _delete(String url) async {
    try {
      final res = await _dio.delete<dynamic>(url);
      final data = _unwrapResponse(res);
      return data is Map<String, dynamic> ? data : {'data': data};
    } on DioException catch (e) {
      throw _mapDioError(e);
    }
  }

  // ---------------- Public & Maps ----------------

  Future<Map<String, dynamic>> getPublicConfig() async {
    final res = await _get(ApiEndpoints.publicConfig);
    return (res['data'] as Map<String, dynamic>?) ?? res;
  }

  Future<List<PlaceSuggestionModel>> searchPlaces(
    String query, {
    double? lat,
    double? lng,
  }) async {
    final res = await _get(
      ApiEndpoints.mapsSearch,
      query: {
        'q': query,
        if (lat != null) 'lat': lat,
        if (lng != null) 'lng': lng,
      },
    );
    final raw = res['data'];
    final list = raw is List ? raw : (raw is Map && raw['results'] is List ? raw['results'] as List : const []);
    return list.whereType<Map<String, dynamic>>().map(PlaceSuggestionModel.fromJson).toList();
  }

  Future<PlaceSuggestionModel> reverseGeocode(double lat, double lng) async {
    final res = await _get(
      ApiEndpoints.mapsReverse,
      query: {'lat': lat, 'lng': lng},
    );
    final data = (res['data'] as Map<String, dynamic>?) ?? res;
    return PlaceSuggestionModel.fromJson({
      ...data,
      'lat': data['lat'] ?? lat,
      'lng': data['lng'] ?? lng,
    });
  }

  Future<RouteInfoModel> getRoute(
    double pickupLat,
    double pickupLng,
    double dropoffLat,
    double dropoffLng,
  ) async {
    final res = await _post(
      ApiEndpoints.mapsRoute,
      body: {
        'pickup_lat': pickupLat,
        'pickup_lng': pickupLng,
        'dropoff_lat': dropoffLat,
        'dropoff_lng': dropoffLng,
      },
    );
    final data = (res['data'] as Map<String, dynamic>?) ?? res;
    return RouteInfoModel.fromJson(data);
  }

  // ---------------- Auth & Profile ----------------

  Future<Map<String, dynamic>> requestOtp(String phone) async {
    return _post(ApiEndpoints.requestOtp, body: {'phone': phone});
  }

  Future<Map<String, dynamic>> verifyOtp(
    String phone,
    String otp, {
    String? name,
  }) async {
    final res = await _post(
      ApiEndpoints.verifyOtp,
      body: {
        'phone': phone,
        'otp': otp,
        if (name != null && name.trim().isNotEmpty) 'name': name.trim(),
      },
    );
    final data = res['data'] as Map<String, dynamic>?;
    final token = data?['token']?.toString();
    if (token != null && token.isNotEmpty) {
      await setToken(token);
    }
    return res;
  }

  Future<void> logout() async {
    try {
      if (hasToken) {
        await _post(ApiEndpoints.logout);
      }
    } catch (_) {
      // Clear local session regardless of server reachability
    } finally {
      await clearSession();
    }
  }

  Future<UserModel> getProfile() async {
    if (!hasToken) {
      throw const ApiException(message: 'غير مسجل الدخول', statusCode: 401);
    }
    final res = await _get(ApiEndpoints.profile);
    final data = (res['data'] as Map<String, dynamic>?) ?? res;
    return UserModel.fromJson(data);
  }

  Future<UserModel> updateProfile({
    required String name,
    String? email,
  }) async {
    final res = await _post(
      ApiEndpoints.updateProfile,
      body: {
        'name': name.trim(),
        if (email != null) 'email': email.trim(),
      },
    );
    final data = (res['data'] as Map<String, dynamic>?) ?? res;
    return UserModel.fromJson(data);
  }

  // ---------------- Home & Notifications ----------------

  Future<Map<String, dynamic>> getHomeData() async {
    final res = await _get(ApiEndpoints.homeData);
    return (res['data'] as Map<String, dynamic>?) ?? {};
  }

  Future<List<NotificationItemModel>> getNotifications() async {
    final res = await _get(ApiEndpoints.notifications);
    final raw = res['data'];
    final list = raw is List ? raw : (raw is Map && raw['items'] is List ? raw['items'] as List : const []);
    return list.whereType<Map<String, dynamic>>().map(NotificationItemModel.fromJson).toList();
  }

  Future<void> markNotificationsRead({List<int>? ids}) async {
    await _post(
      ApiEndpoints.notificationsRead,
      body: {if (ids != null) 'ids': ids},
    );
  }

  // ---------------- Taxi & Chat ----------------

  Future<List<VehicleCategoryModel>> getTaxiEstimates(
    double pLat,
    double pLng,
    double dLat,
    double dLng, {
    String? couponCode,
  }) async {
    final res = await _post(
      ApiEndpoints.taxiEstimate,
      body: {
        'pickup_lat': pLat,
        'pickup_lng': pLng,
        'dropoff_lat': dLat,
        'dropoff_lng': dLng,
        if (couponCode != null && couponCode.trim().isNotEmpty)
          'coupon_code': couponCode.trim().toUpperCase(),
      },
    );
    final data = res['data'];
    final rawList = data is Map && data['categories'] is List
        ? data['categories'] as List
        : (data is List ? data : const []);
    return rawList.whereType<Map<String, dynamic>>().map(VehicleCategoryModel.fromJson).toList();
  }

  Future<TripModel> requestTrip({
    required int categoryId,
    required double pLat,
    required double pLng,
    required String pAddress,
    required double dLat,
    required double dLng,
    required String dAddress,
    required String paymentMethod,
    String? couponCode,
    String? idempotencyKey,
  }) async {
    final key = idempotencyKey ?? _uuid.v4();
    final res = await _post(
      ApiEndpoints.taxiRequestTrip,
      idempotencyKey: key,
      body: {
        'vehicle_category_id': categoryId,
        'pickup_lat': pLat,
        'pickup_lng': pLng,
        'pickup_address': pAddress,
        'dropoff_lat': dLat,
        'dropoff_lng': dLng,
        'dropoff_address': dAddress,
        'payment_method': paymentMethod,
        'idempotency_key': key,
        if (couponCode != null && couponCode.trim().isNotEmpty)
          'coupon_code': couponCode.trim().toUpperCase(),
      },
    );
    final data = (res['data'] as Map<String, dynamic>?) ?? res;
    return TripModel.fromJson(data);
  }

  Future<TripModel?> getActiveTrip() async {
    if (!hasToken) return null;
    final res = await _get(ApiEndpoints.taxiActiveTrip);
    final data = res['data'];
    if (data == null) return null;
    if (data is Map<String, dynamic>) {
      if (data.containsKey('trip') && data['trip'] == null) return null;
      final tripMap = data['trip'] is Map<String, dynamic>
          ? data['trip'] as Map<String, dynamic>
          : data;
      if (tripMap['id'] == null) return null;
      return TripModel.fromJson(tripMap);
    }
    return null;
  }

  Future<TripModel?> cancelTrip(int tripId, {required String reason}) async {
    final res = await _post(
      ApiEndpoints.taxiCancelTrip(tripId),
      body: {'reason': reason.trim()},
    );
    final data = res['data'];
    return data is Map<String, dynamic> ? TripModel.fromJson(data) : null;
  }

  Future<void> rateTrip(
    int tripId, {
    required int rating,
    String? comment,
    int tipAmount = 0,
  }) async {
    await _post(
      ApiEndpoints.taxiRateTrip(tripId),
      body: {
        'rating': rating,
        if (comment != null && comment.trim().isNotEmpty) 'comment': comment.trim(),
        'tip_amount': tipAmount,
      },
    );
  }

  Future<List<TripModel>> getTripHistory() async {
    final res = await _get(ApiEndpoints.taxiHistory);
    final data = res['data'];
    final list = data is List
        ? data
        : (data is Map && data['items'] is List
            ? data['items'] as List
            : (data is Map && data['trips'] is List
                ? data['trips'] as List
                : (data is Map && data['data'] is List ? data['data'] as List : const [])));
    return list.whereType<Map<String, dynamic>>().map(TripModel.fromJson).toList();
  }

  Future<List<TripMessageModel>> getTripMessages(int tripId) async {
    final res = await _get(ApiEndpoints.tripMessages(tripId));
    final data = res['data'];
    final list = data is List ? data : (data is Map && data['messages'] is List ? data['messages'] as List : const []);
    return list.whereType<Map<String, dynamic>>().map(TripMessageModel.fromJson).toList();
  }

  Future<TripMessageModel> sendTripMessage(int tripId, String message) async {
    final res = await _post(
      ApiEndpoints.tripMessages(tripId),
      body: {'message': message.trim()},
    );
    final data = (res['data'] as Map<String, dynamic>?) ?? res;
    return TripMessageModel.fromJson(data);
  }

  // ---------------- Wallet & Coupons ----------------

  Future<WalletModel> getWallet() async {
    final res = await _get(ApiEndpoints.wallet);
    final data = (res['data'] as Map<String, dynamic>?) ?? res;
    return WalletModel.fromJson(data);
  }

  Future<WalletModel> topUpWallet(
    double amount,
    String gateway, {
    String? reference,
    List<WalletTransactionModel>? existingTransactions,
  }) async {
    final key = _uuid.v4();
    final res = await _post(
      ApiEndpoints.walletTopup,
      idempotencyKey: key,
      body: {
        'amount': amount,
        'gateway': gateway,
        if (reference != null && reference.trim().isNotEmpty) 'reference': reference.trim(),
      },
    );
    final data = (res['data'] as Map<String, dynamic>?) ?? {};
    return WalletModel.fromJson(
      data,
      fallbackTransactions: existingTransactions,
    );
  }

  Future<CouponPreviewModel> applyCoupon(String code, double fare) async {
    final res = await _post(
      ApiEndpoints.applyCoupon,
      body: {
        'code': code.trim().toUpperCase(),
        'fare': fare,
      },
    );
    final data = (res['data'] as Map<String, dynamic>?) ?? {};
    return CouponPreviewModel.fromJson({
      ...data,
      'code': data['code'] ?? code.trim().toUpperCase(),
      'message': res['message'] ?? data['message'] ?? '',
    });
  }

  // ---------------- Saved Addresses & Complaints ----------------

  Future<List<SavedAddressModel>> getAddresses() async {
    final res = await _get(ApiEndpoints.addresses);
    final data = res['data'];
    final list = data is List ? data : (data is Map && data['addresses'] is List ? data['addresses'] as List : const []);
    return list.whereType<Map<String, dynamic>>().map(SavedAddressModel.fromJson).toList();
  }

  Future<SavedAddressModel> createAddress({
    required String label,
    String type = 'other',
    required String address,
    required double lat,
    required double lng,
    bool isDefault = false,
    String? floorOrApartment,
  }) async {
    final res = await _post(
      ApiEndpoints.addresses,
      body: {
        'title': label.trim(),
        'type': type,
        'address_text': address.trim(),
        'lat': lat,
        'lng': lng,
        'is_default': isDefault,
        if (floorOrApartment != null && floorOrApartment.trim().isNotEmpty)
          'floor_or_apartment': floorOrApartment.trim(),
      },
    );
    final data = (res['data'] as Map<String, dynamic>?) ?? res;
    return SavedAddressModel.fromJson(data);
  }

  Future<void> deleteAddress(int id) async {
    await _delete(ApiEndpoints.addressDelete(id));
  }

  Future<List<ComplaintModel>> getComplaints() async {
    final res = await _get(ApiEndpoints.complaints);
    final data = res['data'];
    final list = data is List ? data : (data is Map && data['complaints'] is List ? data['complaints'] as List : const []);
    return list.whereType<Map<String, dynamic>>().map(ComplaintModel.fromJson).toList();
  }

  Future<ComplaintModel> submitComplaint({
    required String subject,
    required String description,
    int? tripId,
  }) async {
    final res = await _post(
      ApiEndpoints.complaints,
      body: {
        'subject': subject.trim(),
        'description': description.trim(),
        if (tripId != null) 'trip_id': tripId,
      },
    );
    final data = (res['data'] as Map<String, dynamic>?) ?? res;
    return ComplaintModel.fromJson(data);
  }

  // ---------------- Food, Market & Delivery ----------------

  Future<List<ShopModel>> getShops(String type, {String? category, String? search}) async {
    final res = await _get(
      ApiEndpoints.shops,
      query: {
        'type': type,
        if (category != null && category != 'all') 'category': category,
        if (search != null && search.trim().isNotEmpty) 'search': search.trim(),
      },
    );
    final data = res['data'];
    final list = data is List ? data : (data is Map && data['shops'] is List ? data['shops'] as List : const []);
    return list.whereType<Map<String, dynamic>>().map(ShopModel.fromJson).toList();
  }

  Future<ShopModel> getShopDetails(int id) async {
    final res = await _get(ApiEndpoints.shopDetails(id));
    final data = (res['data'] as Map<String, dynamic>?) ?? res;
    return ShopModel.fromJson(data);
  }

  Future<OrderModel> placeOrder({
    required int shopId,
    required List<Map<String, dynamic>> items,
    required String deliveryAddress,
    double? deliveryLat,
    double? deliveryLng,
    String? customerPhone,
    String? notes,
    required String paymentMethod,
    String? couponCode,
  }) async {
    final key = _uuid.v4();
    final res = await _post(
      ApiEndpoints.placeOrder,
      idempotencyKey: key,
      body: {
        'shop_id': shopId,
        'items': items,
        'delivery_address': deliveryAddress,
        'delivery_lat': deliveryLat ?? LocationService.baghdadCenterLat,
        'delivery_lng': deliveryLng ?? LocationService.baghdadCenterLng,
        if (customerPhone != null && customerPhone.trim().isNotEmpty)
          'customer_phone': customerPhone.trim(),
        if (notes != null && notes.trim().isNotEmpty) 'notes': notes.trim(),
        'payment_method': paymentMethod,
        if (couponCode != null && couponCode.trim().isNotEmpty)
          'coupon_code': couponCode.trim().toUpperCase(),
      },
    );
    final data = (res['data'] as Map<String, dynamic>?) ?? res;
    return OrderModel.fromJson({
      'delivery_address': deliveryAddress,
      ...data,
    });
  }

  Future<List<OrderModel>> getActiveOrders() async {
    final res = await _get(ApiEndpoints.activeOrders);
    final data = res['data'];
    final list = data is List ? data : (data is Map && data['orders'] is List ? data['orders'] as List : const []);
    return list.whereType<Map<String, dynamic>>().map(OrderModel.fromJson).toList();
  }

  Future<OrderModel> trackOrder(int orderId) async {
    final res = await _get(ApiEndpoints.trackOrder(orderId));
    final data = (res['data'] as Map<String, dynamic>?) ?? res;
    return OrderModel.fromJson(data);
  }

  Future<double> estimateDelivery({
    required String packageType,
    required bool isFragile,
    double? pickupLat,
    double? pickupLng,
    double? dropoffLat,
    double? dropoffLng,
  }) async {
    final res = await _post(
      ApiEndpoints.deliveryEstimate,
      body: {
        'package_type': packageType,
        'is_fragile': isFragile,
        'pickup_lat': pickupLat ?? LocationService.baghdadCenterLat,
        'pickup_lng': pickupLng ?? LocationService.baghdadCenterLng,
        'dropoff_lat': dropoffLat ?? 33.3128,
        'dropoff_lng': dropoffLng ?? 44.3615,
      },
    );
    final data = (res['data'] as Map<String, dynamic>?) ?? res;
    final fee = data['delivery_fee'] ?? data['fare'] ?? data['estimated_fare'];
    return (fee is num) ? fee.toDouble() : 0.0;
  }

  Future<DeliveryPackageModel> requestDelivery({
    required String senderName,
    required String senderPhone,
    required String pickupAddress,
    double? pickupLat,
    double? pickupLng,
    required String recipientName,
    required String recipientPhone,
    required String dropoffAddress,
    double? dropoffLat,
    double? dropoffLng,
    required String packageType,
    required bool isFragile,
    double weightKg = 1.0,
    String paymentMethod = 'cash_delivery',
    String? notes,
  }) async {
    final key = _uuid.v4();
    final res = await _post(
      ApiEndpoints.deliveryRequest,
      idempotencyKey: key,
      body: {
        'sender_name': senderName.trim(),
        'sender_phone': senderPhone.trim(),
        'pickup_address': pickupAddress.trim(),
        'pickup_lat': pickupLat ?? LocationService.baghdadCenterLat,
        'pickup_lng': pickupLng ?? LocationService.baghdadCenterLng,
        'recipient_name': recipientName.trim(),
        'recipient_phone': recipientPhone.trim(),
        'dropoff_address': dropoffAddress.trim(),
        'dropoff_lat': dropoffLat ?? 33.3128,
        'dropoff_lng': dropoffLng ?? 44.3615,
        'package_type': packageType,
        'is_fragile': isFragile,
        'weight_kg': weightKg,
        'payment_method': paymentMethod,
        if (notes != null && notes.trim().isNotEmpty) 'package_description': notes.trim(),
      },
    );
    final data = (res['data'] as Map<String, dynamic>?) ?? res;
    return DeliveryPackageModel.fromJson(data);
  }
}

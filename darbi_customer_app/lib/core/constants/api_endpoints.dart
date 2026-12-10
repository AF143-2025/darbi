/// Centralized API endpoints for DARBI Customer App.
///
/// Configure at build/run time with:
/// `flutter run --dart-define=API_BASE_URL=http://<HOST>:8085/api/v1`
/// Defaults to Android emulator host alias (`10.0.2.2:8085`).
class ApiEndpoints {
  static const String baseUrl = String.fromEnvironment(
    'API_BASE_URL',
    defaultValue: 'http://10.0.2.2:8085/api/v1',
  );

  // Public & Config
  static const String health = '$baseUrl/health';
  static const String publicConfig = '$baseUrl/config/public';

  // Maps & Routing Proxy
  static const String mapsSearch = '$baseUrl/maps/search';
  static const String mapsReverse = '$baseUrl/maps/reverse';
  static const String mapsRoute = '$baseUrl/maps/route';

  // Real-time SSE Stream
  // Auth is sent via the Authorization header; never put tokens in URLs.
  static const String eventsStream = '$baseUrl/events/stream';

  // Auth & Profile
  static const String requestOtp = '$baseUrl/customer/auth/request-otp';
  static const String verifyOtp = '$baseUrl/customer/auth/verify-otp';
  static const String logout = '$baseUrl/auth/logout';
  static const String profile = '$baseUrl/customer/profile';
  static const String updateProfile = '$baseUrl/customer/profile/update';

  // Home & Notifications
  static const String homeData = '$baseUrl/customer/home';
  static const String notifications = '$baseUrl/notifications';
  static const String notificationsRead = '$baseUrl/notifications/read';

  // Taxi & Trip Chat
  static const String taxiEstimate = '$baseUrl/customer/taxi/estimate-fares';
  static const String taxiRequestTrip = '$baseUrl/customer/taxi/request-trip';
  static const String taxiActiveTrip = '$baseUrl/customer/taxi/active-trip';
  static String taxiCancelTrip(int id) => '$baseUrl/customer/taxi/trips/$id/cancel';
  static String taxiRateTrip(int id) => '$baseUrl/customer/taxi/trips/$id/rate';
  static const String taxiHistory = '$baseUrl/customer/taxi/history';
  static String tripMessages(int id) => '$baseUrl/trips/$id/messages';

  // Wallet & Coupons
  static const String wallet = '$baseUrl/customer/wallet';
  static const String walletTopup = '$baseUrl/customer/wallet/topup';
  static const String applyCoupon = '$baseUrl/customer/wallet/apply-coupon';

  // Saved Addresses & Complaints
  static const String addresses = '$baseUrl/customer/addresses';
  static String addressDelete(int id) => '$baseUrl/customer/addresses/$id';
  static const String complaints = '$baseUrl/customer/complaints';

  // Food & Market
  static const String shops = '$baseUrl/customer/shops';
  static String shopDetails(int id) => '$baseUrl/customer/shops/$id';
  static const String placeOrder = '$baseUrl/customer/orders/place';
  static const String activeOrders = '$baseUrl/customer/orders/active';
  static String trackOrder(int id) => '$baseUrl/customer/orders/$id/track';

  // Delivery (Package)
  static const String deliveryEstimate = '$baseUrl/customer/delivery/estimate';
  static const String deliveryRequest = '$baseUrl/customer/delivery/request';
  static String deliveryTrack(int id) => '$baseUrl/customer/delivery/packages/$id/track';
}

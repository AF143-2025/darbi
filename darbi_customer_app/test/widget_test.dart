import 'dart:convert';
import 'dart:typed_data';
import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:darbi_customer_app/core/constants/app_colors.dart';
import 'package:darbi_customer_app/core/localization/app_localizations.dart';
import 'package:darbi_customer_app/core/models/map_models.dart';
import 'package:darbi_customer_app/core/models/shop_model.dart';
import 'package:darbi_customer_app/core/models/trip_model.dart';
import 'package:darbi_customer_app/core/network/api_client.dart';
import 'package:darbi_customer_app/core/network/api_exception.dart';
import 'package:darbi_customer_app/core/widgets/darbi_badge.dart';
import 'package:darbi_customer_app/core/widgets/darbi_text_field.dart';

typedef _MockHandler = ResponseBody Function(RequestOptions options);

class _FakeDioAdapter implements HttpClientAdapter {
  final _MockHandler handler;
  RequestOptions? lastRequest;

  _FakeDioAdapter(this.handler);

  @override
  Future<ResponseBody> fetch(
    RequestOptions options,
    Stream<Uint8List>? requestStream,
    Future<void>? cancelFuture,
  ) async {
    lastRequest = options;
    return handler(options);
  }

  @override
  void close({bool force = false}) {}
}

void main() {
  group('DARBI Core Models & Maps Test Suite', () {
    test('VehicleCategoryModel parses dynamic pricing & surge fields', () {
      final json = {
        'id': 2,
        'name_ar': 'داربي كومفورت',
        'name_en': 'DARBI Comfort',
        'code': 'comfort',
        'capacity': 4,
        'base_fare': 2500.0,
        'per_km': 600.0,
        'per_minute': 100.0,
        'min_fare': 4000.0,
        'surge_multiplier': 1.25,
        'estimated_fare': 7500.0,
        'currency': 'IQD',
        'eta_minutes': 4,
        'available_nearby': 5,
      };

      final cat = VehicleCategoryModel.fromJson(json);

      expect(cat.id, 2);
      expect(cat.code, 'comfort');
      expect(cat.surgeMultiplier, 1.25);
      expect(cat.estimatedFare, 7500.0);
      expect(cat.baseFare, 2500.0);
    });

    test('TripModel parses 8-state lifecycle, waiting fee, and captain assignment', () {
      final json = {
        'id': 101,
        'trip_number': 'TRP-2026-9812',
        'status': 'waiting',
        'pickup': {'address': 'بغداد، الكرادة', 'lat': 33.3050, 'lng': 44.3720},
        'dropoff': {'address': 'مول المنصور', 'lat': 33.3128, 'lng': 44.3615},
        'distance_km': 6.2,
        'duration_mins': 15,
        'estimated_fare': 6000.0,
        'waiting_fee': 500.0,
        'discount_amount': 1500.0,
        'currency': 'IQD',
        'captain': {
          'id': 5,
          'name': 'علي الشمري',
          'phone': '+9647801234567',
          'rating': 4.95,
          'total_trips': 850,
          'current_lat': 33.3080,
          'current_lng': 44.3690,
          'vehicle': {
            'make': 'تويوتا',
            'model': 'كامري',
            'year': 2023,
            'color': 'أسود',
            'plate_number': '14829',
            'plate_governorate': 'بغداد',
            'display_name': 'تويوتا كامري (أسود)',
          }
        }
      };

      final trip = TripModel.fromJson(json);

      expect(trip.id, 101);
      expect(trip.status, 'waiting');
      expect(trip.isActive, isTrue);
      expect(trip.waitingFee, 500.0);
      expect(trip.discountAmount, 1500.0);
      expect(trip.captain?.name, 'علي الشمري');
      expect(trip.captain?.vehicleModel, 'تويوتا كامري (أسود)');
    });

    test('RouteInfoModel parses OSRM geometry and encoded_polyline', () {
      final osrm = RouteInfoModel.fromJson({
        'distance_km': 5.4,
        'duration_min': 12,
        'geometry': [
          [33.3050, 44.4250],
          [33.3128, 44.3615],
        ],
        'route_source': 'osrm',
      });
      expect(osrm.distanceKm, 5.4);
      expect(osrm.durationMin, 12);
      expect(osrm.points.length, 2);
      expect(osrm.points.first.latitude, closeTo(33.3050, 0.0001));

      final google = RouteInfoModel.fromJson({
        'distance_km': 5.4,
        'duration_min': 12,
        'encoded_polyline': '_p~iF~ps|U_ulLnnqC_mqNvxq`@',
        'route_source': 'google_routes',
      });
      expect(google.points.length, 3);
      expect(google.routeSource, 'google_routes');
    });

    test('ShopModel and ProductModel equality work for cart maps', () {
      final p1 = ProductModel.fromJson({'id': 77, 'name_ar': 'كباب', 'price': 15000});
      final p2 = ProductModel.fromJson({'id': 77, 'name_ar': 'كباب', 'price': 15000});
      final cart = <ProductModel, int>{p1: 2};
      expect(cart[p2], 2);
    });
  });

  group('ApiClient Security & Error Handling', () {
    test('rejects unauthenticated getProfile without silent mock fallback', () async {
      final client = ApiClient();
      final dio = Dio();
      client.configureForTesting(dio, token: null);

      expect(
        () => client.getProfile(),
        throwsA(isA<ApiException>().having((e) => e.isUnauthorized, '401', isTrue)),
      );
    });

    test('401 clears session and invokes onUnauthorized callback', () async {
      final client = ApiClient();
      bool unauthorizedCalled = false;
      client.onUnauthorized = () => unauthorizedCalled = true;

      final dio = Dio(BaseOptions(validateStatus: (s) => s != null && s < 500));
      dio.httpClientAdapter = _FakeDioAdapter((_) {
        return ResponseBody.fromString(
          jsonEncode({'success': false, 'message': 'Unauthorized'}),
          401,
          headers: {
            Headers.contentTypeHeader: [Headers.jsonContentType],
          },
        );
      });
      client.configureForTesting(dio, token: 'expired_token');

      await expectLater(
        () => client.getWallet(),
        throwsA(isA<ApiException>().having((e) => e.statusCode, 'status', 401)),
      );
      expect(unauthorizedCalled, isTrue);
      expect(client.hasToken, isFalse);
    });

    test('requestTrip attaches Idempotency-Key and parses pending trip', () async {
      final client = ApiClient();
      final dio = Dio(BaseOptions(validateStatus: (s) => s != null && s < 500));
      final adapter = _FakeDioAdapter((_) {
        return ResponseBody.fromString(
          jsonEncode({
            'success': true,
            'data': {
              'id': 55,
              'trip_number': 'TRP-55',
              'status': 'pending',
              'pickup_address': 'Karrada',
              'dropoff_address': 'Mansour',
              'estimated_fare': 5500,
            }
          }),
          201,
          headers: {
            Headers.contentTypeHeader: [Headers.jsonContentType],
          },
        );
      });
      dio.httpClientAdapter = adapter;
      client.configureForTesting(dio, token: 'valid_token');

      final trip = await client.requestTrip(
        categoryId: 1,
        pLat: 33.305,
        pLng: 44.425,
        pAddress: 'Karrada',
        dLat: 33.312,
        dLng: 44.361,
        dAddress: 'Mansour',
        paymentMethod: 'cash',
        idempotencyKey: 'idem-123',
      );

      expect(trip.id, 55);
      expect(trip.status, 'pending');
      expect(adapter.lastRequest?.headers['Idempotency-Key'], 'idem-123');
    });
  });

  group('Localization & Widget Contrast Checks', () {
    testWidgets('DarbiTextField maintains high contrast and DarbiBadge localizes EN/AR',
        (tester) async {
      await tester.pumpWidget(
        MaterialApp(
          locale: const Locale('en'),
          supportedLocales: const [Locale('ar'), Locale('en')],
          localizationsDelegates: const [
            AppLocalizations.delegate,
            GlobalMaterialLocalizations.delegate,
            GlobalWidgetsLocalizations.delegate,
            GlobalCupertinoLocalizations.delegate,
          ],
          home: Scaffold(
            backgroundColor: AppColors.charcoalBlack,
            body: Column(
              children: [
                const DarbiTextField(hintText: 'Phone'),
                DarbiBadge.status('payment_confirmed'),
              ],
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('Payment Confirmed'), findsOneWidget);

      final editable = tester.widget<EditableText>(find.byType(EditableText));
      expect(editable.style.color, AppColors.pureWhite);
    });
  });
}

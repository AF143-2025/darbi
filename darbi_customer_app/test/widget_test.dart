import 'dart:convert';
import 'dart:typed_data';
import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:darbi_customer_app/core/constants/app_colors.dart';
import 'package:darbi_customer_app/core/localization/app_localizations.dart';
import 'package:darbi_customer_app/core/models/account_models.dart';
import 'package:darbi_customer_app/core/models/delivery_package_model.dart';
import 'package:darbi_customer_app/core/models/map_models.dart';
import 'package:darbi_customer_app/core/models/order_model.dart';
import 'package:darbi_customer_app/core/models/shop_model.dart';
import 'package:darbi_customer_app/core/models/trip_model.dart';
import 'package:darbi_customer_app/core/models/wallet_model.dart';
import 'package:darbi_customer_app/core/network/api_client.dart';
import 'package:darbi_customer_app/core/network/api_exception.dart';
import 'package:darbi_customer_app/core/network/sse_service.dart';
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

ResponseBody _jsonResponse(Map<String, dynamic> body, [int status = 200]) {
  return ResponseBody.fromString(
    jsonEncode(body),
    status,
    headers: {
      Headers.contentTypeHeader: [Headers.jsonContentType],
    },
  );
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

    test('NotificationItemModel parses title_ar/en, body_ar/en, read_at with fallback', () {
      final serverItem = NotificationItemModel.fromJson({
        'id': 9,
        'title_ar': 'وصل الكابتن',
        'title_en': 'Captain Arrived',
        'body_ar': 'الكابتن بانتظارك',
        'body_en': 'Captain is waiting outside',
        'read_at': '2026-12-03T10:00:00Z',
        'created_at': '2026-12-03T09:59:00Z',
      });
      expect(serverItem.localizedTitle(true), 'وصل الكابتن');
      expect(serverItem.localizedTitle(false), 'Captain Arrived');
      expect(serverItem.localizedBody(true), 'الكابتن بانتظارك');
      expect(serverItem.localizedBody(false), 'Captain is waiting outside');
      expect(serverItem.isRead, isTrue);

      final legacyItem = NotificationItemModel.fromJson({
        'id': 10,
        'title': 'Fallback Title',
        'body': 'Fallback Body',
        'is_read': false,
      });
      expect(legacyItem.localizedTitle(false), 'Fallback Title');
      expect(legacyItem.localizedBody(true), 'Fallback Body');
      expect(legacyItem.isRead, isFalse);
    });

    test('SseService.parseRawFrame unwraps darbi_server envelope data payload', () {
      final wrapped = jsonEncode({
        'id': 42,
        'event': 'trip.updated',
        'data': {
          'id': 55,
          'trip_number': 'TRP-55',
          'status': 'arriving',
        },
        'timestamp': '2026-12-03T10:00:00Z',
      });

      final parsed = SseService.parseRawFrame('42', 'trip.updated', wrapped);
      expect(parsed.id, '42');
      expect(parsed.event, 'trip.updated');
      expect(parsed.data['id'], 55);
      expect(parsed.data['status'], 'arriving');

      final connected = SseService.parseRawFrame(
        null,
        'connected',
        jsonEncode({'user_id': 7, 'role': 'customer'}),
      );
      expect(connected.event, 'connected');
      expect(connected.data['user_id'], 7);
    });
  });

  group('ApiClient Security & Phase 2 Contract Alignment', () {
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
        return _jsonResponse({'success': false, 'message': 'Unauthorized'}, 401);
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
        return _jsonResponse({
          'success': true,
          'data': {
            'id': 55,
            'trip_number': 'TRP-55',
            'status': 'pending',
            'pickup_address': 'Karrada',
            'dropoff_address': 'Mansour',
            'estimated_fare': 5500,
          }
        }, 201);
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

    test('getTripHistory reads data.items pagination envelope', () async {
      final client = ApiClient();
      final dio = Dio(BaseOptions(validateStatus: (s) => s != null && s < 500));
      dio.httpClientAdapter = _FakeDioAdapter((_) {
        return _jsonResponse({
          'success': true,
          'data': {
            'items': [
              {
                'id': 88,
                'trip_number': 'TRP-88',
                'status': 'payment_confirmed',
                'pickup_address': 'Karrada',
                'dropoff_address': 'Jadriya',
                'final_fare': 6000,
              }
            ],
            'pagination': {'current_page': 1, 'per_page': 15, 'total': 1},
          }
        });
      });
      client.configureForTesting(dio, token: 'valid_token');

      final trips = await client.getTripHistory();
      expect(trips.length, 1);
      expect(trips.first.id, 88);
      expect(trips.first.status, 'payment_confirmed');
      expect(trips.first.finalFare, 6000.0);
    });

    test('createAddress sends title, type, address_text, lat, lng, is_default', () async {
      final client = ApiClient();
      final dio = Dio(BaseOptions(validateStatus: (s) => s != null && s < 500));
      final adapter = _FakeDioAdapter((opts) {
        return _jsonResponse({
          'success': true,
          'data': {
            'id': 3,
            'title': 'Home',
            'type': 'home',
            'address_text': 'Karrada St 14',
            'lat': 33.305,
            'lng': 44.425,
            'is_default': 1,
          }
        }, 201);
      });
      dio.httpClientAdapter = adapter;
      client.configureForTesting(dio, token: 'valid_token');

      final addr = await client.createAddress(
        label: 'Home',
        type: 'home',
        address: 'Karrada St 14',
        lat: 33.305,
        lng: 44.425,
        isDefault: true,
      );

      final sent = adapter.lastRequest?.data as Map<String, dynamic>;
      expect(sent['title'], 'Home');
      expect(sent['type'], 'home');
      expect(sent['address_text'], 'Karrada St 14');
      expect(sent['is_default'], true);
      expect(addr.id, 3);
      expect(addr.label, 'Home');
      expect(addr.address, 'Karrada St 14');
      expect(addr.isDefault, isTrue);
    });

    test('topUpWallet uses zain_cash/qi_card, parses new_balance, preserves transactions', () async {
      final client = ApiClient();
      final dio = Dio(BaseOptions(validateStatus: (s) => s != null && s < 500));
      final adapter = _FakeDioAdapter((_) {
        return _jsonResponse({
          'success': true,
          'data': {
            'new_balance': 100000.0,
            'currency': 'IQD',
            'points': 100,
            'transaction_number': 'TXN-NEW',
          }
        });
      });
      dio.httpClientAdapter = adapter;
      client.configureForTesting(dio, token: 'valid_token');

      final existingTxns = [
        const WalletTransactionModel(
          id: 1,
          transactionNumber: 'TXN-1',
          type: 'credit',
          category: 'topup_zain_cash',
          amount: 25000,
          balanceAfter: 75000,
          descriptionAr: 'شحن',
          descriptionEn: 'Top up',
          createdAt: '2026-12-03',
        ),
      ];

      final wallet = await client.topUpWallet(
        25000,
        'zain_cash',
        existingTransactions: existingTxns,
      );

      final sent = adapter.lastRequest?.data as Map<String, dynamic>;
      expect(sent['gateway'], 'zain_cash');
      expect(wallet.balance, 100000.0);
      expect(wallet.points, 100);
      expect(wallet.transactions.length, 1);
      expect(wallet.transactions.first.transactionNumber, 'TXN-1');
    });

    test('getShops, placeOrder, estimateDelivery, requestDelivery match darbi_server payloads',
        () async {
      final client = ApiClient();
      final dio = Dio(BaseOptions(validateStatus: (s) => s != null && s < 500));
      final adapter = _FakeDioAdapter((opts) {
        if (opts.path.contains('/customer/shops')) {
          return _jsonResponse({'success': true, 'data': []});
        }
        if (opts.path.contains('/orders/place')) {
          return _jsonResponse({
            'success': true,
            'data': {
              'order_id': 41,
              'order_number': 'ORD-41',
              'status': 'pending',
              'total_amount': 18500,
              'currency': 'IQD',
            }
          }, 201);
        }
        if (opts.path.contains('/delivery/estimate')) {
          return _jsonResponse({
            'success': true,
            'data': {'distance_km': 4.2, 'estimated_fare': 5500, 'currency': 'IQD'}
          });
        }
        return _jsonResponse({
          'success': true,
          'data': {
            'package_id': 91,
            'tracking_number': 'PKG-91',
            'fare': 5500,
            'currency': 'IQD',
            'status': 'pending',
          }
        }, 201);
      });
      dio.httpClientAdapter = adapter;
      client.configureForTesting(dio, token: 'valid_token');

      await client.getShops('food', search: 'kebab');
      expect(adapter.lastRequest?.queryParameters['search'], 'kebab');
      expect(adapter.lastRequest?.queryParameters.containsKey('q'), isFalse);

      final order = await client.placeOrder(
        shopId: 1,
        items: [
          {'product_id': 10, 'quantity': 1}
        ],
        deliveryAddress: 'Mansour',
        deliveryLat: 33.3128,
        deliveryLng: 44.3615,
        paymentMethod: 'cash',
      );
      final orderSent = adapter.lastRequest?.data as Map<String, dynamic>;
      expect(orderSent['delivery_lat'], 33.3128);
      expect(orderSent['delivery_lng'], 44.3615);
      expect(order.id, 41);
      expect(order.orderNumber, 'ORD-41');

      final fee = await client.estimateDelivery(
        packageType: 'small_box',
        isFragile: true,
        pickupLat: 33.305,
        pickupLng: 44.425,
        dropoffLat: 33.3128,
        dropoffLng: 44.3615,
      );
      expect(fee, 5500.0);
      final estSent = adapter.lastRequest?.data as Map<String, dynamic>;
      expect(estSent['pickup_lat'], 33.305);
      expect(estSent['dropoff_lng'], 44.3615);

      final pkg = await client.requestDelivery(
        senderName: 'Ali',
        senderPhone: '07801234567',
        pickupAddress: 'Karrada',
        pickupLat: 33.305,
        pickupLng: 44.425,
        recipientName: 'Omar',
        recipientPhone: '07701234567',
        dropoffAddress: 'Mansour',
        dropoffLat: 33.3128,
        dropoffLng: 44.3615,
        packageType: 'small_box',
        isFragile: true,
        notes: 'Handle gently',
      );
      final pkgSent = adapter.lastRequest?.data as Map<String, dynamic>;
      expect(pkgSent['package_description'], 'Handle gently');
      expect(pkgSent['pickup_lat'], 33.305);
      expect(pkgSent['dropoff_lat'], 33.3128);
      expect(pkg.id, 91);
      expect(pkg.trackingNumber, 'PKG-91');
      expect(pkg.deliveryFee, 5500.0);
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

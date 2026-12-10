import 'dart:async';
import 'package:material_ui/material_ui.dart';
import '../../../core/constants/app_colors.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/models/order_model.dart';
import '../../../core/models/trip_model.dart';
import '../../../core/network/api_client.dart';
import '../../../core/widgets/darbi_app_bar.dart';
import '../../../core/widgets/darbi_badge.dart';
import '../../../core/widgets/darbi_card.dart';

class TaxiHistoryScreen extends StatefulWidget {
  const TaxiHistoryScreen({super.key});

  @override
  State<TaxiHistoryScreen> createState() => _TaxiHistoryScreenState();
}

class _TaxiHistoryScreenState extends State<TaxiHistoryScreen>
    with SingleTickerProviderStateMixin {
  final ApiClient _apiClient = ApiClient();
  late TabController _tabController;

  List<TripModel> _trips = [];
  List<OrderModel> _orders = [];
  bool _loadingTrips = true;
  bool _loadingOrders = true;
  String? _tripsError;

  @override
  void initState() {
    super.initState();
    _tabController = TabController(length: 2, vsync: this);
    unawaited(_loadAll());
  }

  @override
  void dispose() {
    _tabController.dispose();
    super.dispose();
  }

  Future<void> _loadAll() async {
    await Future.wait([_loadTrips(), _loadOrders()]);
  }

  Future<void> _loadTrips() async {
    setState(() {
      _loadingTrips = true;
      _tripsError = null;
    });
    try {
      final list = await _apiClient.getTripHistory();
      if (mounted) {
        setState(() {
          _trips = list;
          _loadingTrips = false;
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _loadingTrips = false;
          _tripsError = e.toString();
        });
      }
    }
  }

  Future<void> _loadOrders() async {
    setState(() => _loadingOrders = true);
    try {
      final list = await _apiClient.getActiveOrders();
      if (mounted) {
        setState(() {
          _orders = list;
          _loadingOrders = false;
        });
      }
    } catch (_) {
      if (mounted) {
        setState(() {
          _orders = [];
          _loadingOrders = false;
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.charcoalBlack,
      appBar: DarbiAppBar(
        title: context.tr('activity_title'),
        showBackButton: false,
      ),
      body: Column(
        children: [
          Container(
            color: AppColors.charcoalCard,
            child: TabBar(
              controller: _tabController,
              indicatorColor: AppColors.primaryGold,
              labelColor: AppColors.primaryGold,
              unselectedLabelColor: AppColors.greyMedium,
              labelStyle: const TextStyle(fontWeight: FontWeight.bold, fontSize: 13),
              tabs: [
                Tab(text: context.tr('tab_taxi_trips')),
                Tab(text: context.tr('tab_food_orders')),
              ],
            ),
          ),
          Expanded(
            child: TabBarView(
              controller: _tabController,
              children: [
                // Real Taxi History
                RefreshIndicator(
                  color: AppColors.primaryGold,
                  backgroundColor: AppColors.charcoalCard,
                  onRefresh: _loadTrips,
                  child: _loadingTrips
                      ? const Center(child: CircularProgressIndicator(color: AppColors.primaryGold))
                      : _tripsError != null
                          ? Center(
                              child: Padding(
                                padding: const EdgeInsets.all(24),
                                child: Column(
                                  mainAxisSize: MainAxisSize.min,
                                  children: [
                                    Text(_tripsError!,
                                        textAlign: TextAlign.center,
                                        style: const TextStyle(color: AppColors.error)),
                                    const SizedBox(height: 12),
                                    ElevatedButton(
                                      onPressed: _loadTrips,
                                      child: Text(context.tr('retry')),
                                    ),
                                  ],
                                ),
                              ),
                            )
                          : _trips.isEmpty
                              ? ListView(
                                  children: [
                                    SizedBox(height: MediaQuery.of(context).size.height * 0.25),
                                    Center(
                                      child: Text(
                                        context.tr('no_trips'),
                                        style: const TextStyle(color: AppColors.greyMedium),
                                      ),
                                    ),
                                  ],
                                )
                              : ListView.builder(
                                  padding: const EdgeInsets.all(16),
                                  itemCount: _trips.length,
                                  itemBuilder: (context, index) {
                                    final trip = _trips[index];
                                    return DarbiCard(
                                      margin: const EdgeInsets.only(bottom: 14),
                                      child: Column(
                                        crossAxisAlignment: CrossAxisAlignment.start,
                                        children: [
                                          Row(
                                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                            children: [
                                              Row(
                                                children: [
                                                  const Icon(Icons.directions_car,
                                                      color: AppColors.primaryGold, size: 20),
                                                  const SizedBox(width: 8),
                                                  Text(
                                                    trip.vehicleCategoryName ??
                                                        trip.tripNumber,
                                                    style: const TextStyle(
                                                      color: AppColors.pureWhite,
                                                      fontSize: 14,
                                                      fontWeight: FontWeight.bold,
                                                    ),
                                                  ),
                                                ],
                                              ),
                                              DarbiBadge.status(trip.status),
                                            ],
                                          ),
                                          const SizedBox(height: 6),
                                          Text(
                                            '${trip.tripNumber} ${trip.createdAt != null ? "• ${trip.createdAt}" : ""}',
                                            style: const TextStyle(
                                                color: AppColors.greyMedium, fontSize: 11),
                                          ),
                                          const Divider(color: AppColors.charcoalBorder, height: 20),
                                          Row(
                                            crossAxisAlignment: CrossAxisAlignment.start,
                                            children: [
                                              Column(
                                                children: [
                                                  const Icon(Icons.circle,
                                                      size: 10, color: Color(0xFF10B981)),
                                                  Container(
                                                      width: 1.5,
                                                      height: 22,
                                                      color: AppColors.charcoalBorder),
                                                  const Icon(Icons.location_on,
                                                      size: 12, color: AppColors.primaryGold),
                                                ],
                                              ),
                                              const SizedBox(width: 10),
                                              Expanded(
                                                child: Column(
                                                  crossAxisAlignment: CrossAxisAlignment.start,
                                                  children: [
                                                    Text(
                                                      trip.pickupAddress,
                                                      style: const TextStyle(
                                                          color: AppColors.greyLight, fontSize: 13),
                                                      maxLines: 1,
                                                      overflow: TextOverflow.ellipsis,
                                                    ),
                                                    const SizedBox(height: 10),
                                                    Text(
                                                      trip.dropoffAddress,
                                                      style: const TextStyle(
                                                        color: AppColors.pureWhite,
                                                        fontSize: 13,
                                                        fontWeight: FontWeight.bold,
                                                      ),
                                                      maxLines: 1,
                                                      overflow: TextOverflow.ellipsis,
                                                    ),
                                                  ],
                                                ),
                                              ),
                                            ],
                                          ),
                                          const Divider(color: AppColors.charcoalBorder, height: 20),
                                          Row(
                                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                            children: [
                                              Text(
                                                trip.captain?.name ?? '',
                                                style: const TextStyle(
                                                    color: AppColors.greyMedium, fontSize: 12),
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
                                        ],
                                      ),
                                    );
                                  },
                                ),
                ),

                // Real Food/Market Orders
                RefreshIndicator(
                  color: AppColors.primaryGold,
                  backgroundColor: AppColors.charcoalCard,
                  onRefresh: _loadOrders,
                  child: _loadingOrders
                      ? const Center(child: CircularProgressIndicator(color: AppColors.primaryGold))
                      : _orders.isEmpty
                          ? ListView(
                              children: [
                                SizedBox(height: MediaQuery.of(context).size.height * 0.25),
                                Center(
                                  child: Text(
                                    context.tr('no_orders'),
                                    style: const TextStyle(color: AppColors.greyMedium),
                                  ),
                                ),
                              ],
                            )
                          : ListView.builder(
                              padding: const EdgeInsets.all(16),
                              itemCount: _orders.length,
                              itemBuilder: (context, index) {
                                final ord = _orders[index];
                                return DarbiCard(
                                  margin: const EdgeInsets.only(bottom: 12),
                                  child: Column(
                                    crossAxisAlignment: CrossAxisAlignment.start,
                                    children: [
                                      Row(
                                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                        children: [
                                          Text(
                                            ord.shopName,
                                            style: const TextStyle(
                                              color: Colors.white,
                                              fontSize: 15,
                                              fontWeight: FontWeight.bold,
                                            ),
                                          ),
                                          DarbiBadge.status(ord.status),
                                        ],
                                      ),
                                      const SizedBox(height: 6),
                                      Text(
                                        '${ord.orderNumber} • ${ord.deliveryAddress}',
                                        style: const TextStyle(
                                            color: AppColors.greyMedium, fontSize: 12),
                                      ),
                                      const Divider(color: AppColors.charcoalBorder, height: 18),
                                      Row(
                                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                        children: [
                                          Text(context.tr('total'),
                                              style: const TextStyle(
                                                  color: AppColors.greyLight, fontSize: 13)),
                                          Text(
                                            '${ord.totalAmount.toInt()} ${context.tr('iqd')}',
                                            style: const TextStyle(
                                              color: AppColors.primaryGold,
                                              fontSize: 15,
                                              fontWeight: FontWeight.bold,
                                            ),
                                          ),
                                        ],
                                      ),
                                    ],
                                  ),
                                );
                              },
                            ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

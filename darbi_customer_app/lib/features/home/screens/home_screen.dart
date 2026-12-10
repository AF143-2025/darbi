import 'dart:async';
import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/constants/app_colors.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/network/api_client.dart';
import '../../../core/router/app_router.dart';
import '../../../core/widgets/darbi_badge.dart';
import '../../../core/widgets/darbi_card.dart';
import '../../auth/providers/auth_provider.dart';
import '../../taxi/providers/taxi_provider.dart';
import '../../taxi/screens/taxi_active_trip_screen.dart';
import '../../taxi/screens/taxi_booking_screen.dart';
import '../../taxi/screens/taxi_searching_screen.dart';

class HomeScreen extends ConsumerStatefulWidget {
  final void Function(int tabIndex)? onNavigateTab;

  const HomeScreen({super.key, this.onNavigateTab});

  @override
  ConsumerState<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends ConsumerState<HomeScreen> {
  final ApiClient _apiClient = ApiClient();
  int _bannerIndex = 0;
  bool _isLoading = false;
  List<Map<String, dynamic>> _banners = [];
  List<Map<String, dynamic>> _recentDestinations = [];

  @override
  void initState() {
    super.initState();
    unawaited(_loadHome());
  }

  Future<void> _loadHome() async {
    setState(() => _isLoading = true);
    try {
      await Future.wait([
        ref.read(authProvider.notifier).refreshProfile(),
        ref.read(taxiProvider.notifier).refreshActiveTrip(),
      ]);
      final home = await _apiClient.getHomeData();
      if (!mounted) return;
      final rawBanners = home['banners'] as List? ?? [];
      final rawRecent = home['recent_destinations'] as List? ?? [];
      setState(() {
        _banners = rawBanners.whereType<Map<String, dynamic>>().toList();
        _recentDestinations = rawRecent.whereType<Map<String, dynamic>>().toList();
        _isLoading = false;
      });
    } catch (_) {
      if (mounted) setState(() => _isLoading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final authState = ref.watch(authProvider);
    final taxiState = ref.watch(taxiProvider);
    final user = authState.user;
    final activeTrip = taxiState.activeTrip;
    final isAr = context.isAr;

    return Scaffold(
      backgroundColor: AppColors.charcoalBlack,
      body: SafeArea(
        child: RefreshIndicator(
          color: AppColors.primaryGold,
          backgroundColor: AppColors.charcoalCard,
          onRefresh: _loadHome,
          child: SingleChildScrollView(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 14),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                // Header: Brand + Wallet Balance + Notifications Bell
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    Row(
                      children: [
                        Container(
                          width: 42,
                          height: 42,
                          decoration: BoxDecoration(
                            gradient: AppColors.goldGradient,
                            borderRadius: BorderRadius.circular(12),
                          ),
                          child: const Center(
                            child: Icon(
                              Icons.navigation_rounded,
                              color: AppColors.charcoalBlack,
                              size: 24,
                            ),
                          ),
                        ),
                        const SizedBox(width: 10),
                        Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              user != null && user.name.isNotEmpty
                                  ? '${context.tr('welcome')}، ${user.name}'
                                  : context.tr('app_name'),
                              style: const TextStyle(
                                color: AppColors.pureWhite,
                                fontSize: 15,
                                fontWeight: FontWeight.bold,
                              ),
                            ),
                            Text(
                              context.tr('app_slogan'),
                              style: const TextStyle(
                                color: AppColors.greyMedium,
                                fontSize: 11,
                              ),
                            ),
                          ],
                        ),
                      ],
                    ),
                    Row(
                      children: [
                        InkWell(
                          onTap: () {
                            if (widget.onNavigateTab != null) {
                              widget.onNavigateTab!(3);
                            } else {
                              Navigator.pushNamed(context, AppRouter.wallet);
                            }
                          },
                          borderRadius: BorderRadius.circular(20),
                          child: Container(
                            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 7),
                            decoration: BoxDecoration(
                              color: AppColors.charcoalCard,
                              borderRadius: BorderRadius.circular(20),
                              border: Border.all(color: AppColors.primaryGold.withValues(alpha: 0.5)),
                            ),
                            child: Row(
                              children: [
                                const Icon(Icons.account_balance_wallet,
                                    color: AppColors.primaryGold, size: 15),
                                const SizedBox(width: 6),
                                Text(
                                  '${(user?.walletBalance ?? 0).toInt()} ${context.tr('iqd')}',
                                  style: const TextStyle(
                                    color: AppColors.pureWhite,
                                    fontSize: 12,
                                    fontWeight: FontWeight.bold,
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ),
                        const SizedBox(width: 8),
                        IconButton(
                          onPressed: () => Navigator.pushNamed(context, AppRouter.notifications),
                          icon: const Icon(
                            Icons.notifications_none_rounded,
                            color: AppColors.primaryGold,
                          ),
                          style: IconButton.styleFrom(
                            backgroundColor: AppColors.charcoalCard,
                            side: const BorderSide(color: AppColors.charcoalBorder),
                          ),
                        ),
                      ],
                    ),
                  ],
                ),
                const SizedBox(height: 18),

                // Quick "Where to?" CTA Card
                DarbiCard(
                  onTap: () {
                    if (widget.onNavigateTab != null) {
                      widget.onNavigateTab!(1);
                    } else {
                      Navigator.pushNamed(context, AppRouter.taxi);
                    }
                  },
                  border: Border.all(color: AppColors.primaryGold.withValues(alpha: 0.6)),
                  child: Row(
                    children: [
                      Container(
                        width: 44,
                        height: 44,
                        decoration: BoxDecoration(
                          gradient: AppColors.goldGradient,
                          borderRadius: BorderRadius.circular(12),
                        ),
                        child: const Icon(Icons.search, color: AppColors.charcoalBlack),
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              context.tr('request_taxi_title'),
                              style: const TextStyle(
                                color: AppColors.pureWhite,
                                fontSize: 15,
                                fontWeight: FontWeight.bold,
                              ),
                            ),
                            Text(
                              context.tr('select_dropoff'),
                              style: const TextStyle(
                                color: AppColors.greyMedium,
                                fontSize: 12,
                              ),
                            ),
                          ],
                        ),
                      ),
                      const Icon(Icons.arrow_forward_ios, color: AppColors.primaryGold, size: 16),
                    ],
                  ),
                ),
                const SizedBox(height: 18),

                // Active Trip Banner from server/SSE
                if (activeTrip != null && activeTrip.isActive) ...[
                  Container(
                    margin: const EdgeInsets.only(bottom: 20),
                    padding: const EdgeInsets.all(16),
                    decoration: BoxDecoration(
                      color: AppColors.charcoalCard,
                      borderRadius: BorderRadius.circular(18),
                      border: Border.all(color: AppColors.primaryGold, width: 1.5),
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: [
                            Row(
                              children: [
                                const Icon(Icons.navigation, color: AppColors.primaryGold, size: 20),
                                const SizedBox(width: 8),
                                Text(
                                  context.tr('active_trip_banner'),
                                  style: const TextStyle(
                                    color: AppColors.pureWhite,
                                    fontSize: 15,
                                    fontWeight: FontWeight.bold,
                                  ),
                                ),
                              ],
                            ),
                            DarbiBadge.status(activeTrip.status),
                          ],
                        ),
                        const SizedBox(height: 10),
                        Text(
                          activeTrip.dropoffAddress,
                          style: const TextStyle(color: AppColors.greyLight, fontSize: 13),
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                        ),
                        const SizedBox(height: 12),
                        Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: [
                            Text(
                              activeTrip.captain != null && activeTrip.captain!.name.isNotEmpty
                                  ? activeTrip.captain!.name
                                  : activeTrip.tripNumber,
                              style: const TextStyle(color: AppColors.greyMedium, fontSize: 12),
                            ),
                            ElevatedButton(
                              onPressed: () {
                                Navigator.push(
                                  context,
                                  MaterialPageRoute(
                                    builder: (_) => activeTrip.isSearching
                                        ? TaxiSearchingScreen(initialTrip: activeTrip)
                                        : TaxiActiveTripScreen(initialTrip: activeTrip),
                                  ),
                                );
                              },
                              style: ElevatedButton.styleFrom(
                                padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 8),
                              ),
                              child: Text(
                                context.tr('track_live'),
                                style: const TextStyle(fontSize: 12, fontWeight: FontWeight.bold),
                              ),
                            ),
                          ],
                        ),
                      ],
                    ),
                  ),
                ],

                // Server-driven Banners (hidden if server returns none)
                if (_banners.isNotEmpty) ...[
                  SizedBox(
                    height: 130,
                    child: PageView.builder(
                      itemCount: _banners.length,
                      onPageChanged: (idx) => setState(() => _bannerIndex = idx),
                      itemBuilder: (context, index) {
                        final b = _banners[index];
                        final title = isAr
                            ? (b['title_ar'] ?? b['title'] ?? '').toString()
                            : (b['title_en'] ?? b['title'] ?? '').toString();
                        final subtitle = isAr
                            ? (b['subtitle_ar'] ?? b['subtitle'] ?? '').toString()
                            : (b['subtitle_en'] ?? b['subtitle'] ?? '').toString();
                        final badge = (b['badge'] ?? '').toString();
                        return Container(
                          margin: const EdgeInsets.only(right: 6),
                          padding: const EdgeInsets.all(16),
                          decoration: BoxDecoration(
                            gradient: LinearGradient(
                              colors: [
                                AppColors.charcoalCard,
                                AppColors.primaryGold.withValues(alpha: 0.18),
                              ],
                              begin: Alignment.topLeft,
                              end: Alignment.bottomRight,
                            ),
                            borderRadius: BorderRadius.circular(18),
                            border: Border.all(color: AppColors.primaryGold.withValues(alpha: 0.45)),
                          ),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                            children: [
                              if (badge.isNotEmpty)
                                Container(
                                  padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                                  decoration: BoxDecoration(
                                    color: AppColors.primaryGold.withValues(alpha: 0.22),
                                    borderRadius: BorderRadius.circular(10),
                                  ),
                                  child: Text(
                                    badge,
                                    style: const TextStyle(
                                      color: AppColors.primaryGold,
                                      fontSize: 11,
                                      fontWeight: FontWeight.bold,
                                    ),
                                  ),
                                ),
                              Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(
                                    title,
                                    style: const TextStyle(
                                      color: AppColors.pureWhite,
                                      fontSize: 15,
                                      fontWeight: FontWeight.bold,
                                    ),
                                    maxLines: 1,
                                    overflow: TextOverflow.ellipsis,
                                  ),
                                  const SizedBox(height: 4),
                                  Text(
                                    subtitle,
                                    style: const TextStyle(color: AppColors.greyLight, fontSize: 12),
                                    maxLines: 1,
                                    overflow: TextOverflow.ellipsis,
                                  ),
                                ],
                              ),
                            ],
                          ),
                        );
                      },
                    ),
                  ),
                  if (_banners.length > 1) ...[
                    const SizedBox(height: 8),
                    Row(
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: List.generate(
                        _banners.length,
                        (i) => Container(
                          width: _bannerIndex == i ? 18 : 6,
                          height: 6,
                          margin: const EdgeInsets.symmetric(horizontal: 3),
                          decoration: BoxDecoration(
                            color: _bannerIndex == i
                                ? AppColors.primaryGold
                                : AppColors.charcoalBorder,
                            borderRadius: BorderRadius.circular(3),
                          ),
                        ),
                      ),
                    ),
                  ],
                  const SizedBox(height: 20),
                ],

                // 4 Core Services
                Text(
                  context.tr('main_services'),
                  style: const TextStyle(
                    color: AppColors.pureWhite,
                    fontSize: 18,
                    fontWeight: FontWeight.bold,
                  ),
                ),
                const SizedBox(height: 14),
                Row(
                  children: [
                    Expanded(
                      child: _buildServiceCard(
                        title: context.tr('taxi_title'),
                        subtitle: context.tr('taxi_desc'),
                        icon: Icons.local_taxi_rounded,
                        accentColor: AppColors.primaryGold,
                        badgeText: context.tr('taxi_badge'),
                        onTap: () {
                          if (widget.onNavigateTab != null) {
                            widget.onNavigateTab!(1);
                          } else {
                            Navigator.pushNamed(context, AppRouter.taxi);
                          }
                        },
                      ),
                    ),
                    const SizedBox(width: 14),
                    Expanded(
                      child: _buildServiceCard(
                        title: context.tr('food_title'),
                        subtitle: context.tr('food_desc'),
                        icon: Icons.restaurant_rounded,
                        accentColor: AppColors.foodAccent,
                        badgeText: context.tr('food_badge'),
                        onTap: () => Navigator.pushNamed(context, AppRouter.food),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 14),
                Row(
                  children: [
                    Expanded(
                      child: _buildServiceCard(
                        title: context.tr('market_title'),
                        subtitle: context.tr('market_desc'),
                        icon: Icons.shopping_basket_rounded,
                        accentColor: AppColors.marketAccent,
                        badgeText: context.tr('market_badge'),
                        onTap: () => Navigator.pushNamed(context, AppRouter.market),
                      ),
                    ),
                    const SizedBox(width: 14),
                    Expanded(
                      child: _buildServiceCard(
                        title: context.tr('delivery_title'),
                        subtitle: context.tr('delivery_desc'),
                        icon: Icons.local_shipping_rounded,
                        accentColor: AppColors.deliveryAccent,
                        badgeText: context.tr('delivery_badge'),
                        onTap: () => Navigator.pushNamed(context, AppRouter.delivery),
                      ),
                    ),
                  ],
                ),

                // Recent Destinations from DB
                if (_recentDestinations.isNotEmpty) ...[
                  const SizedBox(height: 24),
                  Text(
                    context.tr('saved_addresses'),
                    style: const TextStyle(
                      color: AppColors.pureWhite,
                      fontSize: 16,
                      fontWeight: FontWeight.bold,
                    ),
                  ),
                  const SizedBox(height: 10),
                  ..._recentDestinations.map((dest) {
                    final addr = (dest['address'] ?? dest['title'] ?? '').toString();
                    final lat = (dest['lat'] is num) ? (dest['lat'] as num).toDouble() : null;
                    final lng = (dest['lng'] is num) ? (dest['lng'] as num).toDouble() : null;
                    return DarbiCard(
                      margin: const EdgeInsets.only(bottom: 10),
                      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
                      onTap: () {
                        Navigator.push(
                          context,
                          MaterialPageRoute(
                            builder: (_) => TaxiBookingScreen(
                              prefilledDestination: addr,
                              prefilledDropoffLat: lat,
                              prefilledDropoffLng: lng,
                            ),
                          ),
                        );
                      },
                      child: Row(
                        children: [
                          const Icon(Icons.history, color: AppColors.primaryGold, size: 20),
                          const SizedBox(width: 12),
                          Expanded(
                            child: Text(
                              addr,
                              style: const TextStyle(color: AppColors.pureWhite, fontSize: 13),
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                            ),
                          ),
                          const Icon(Icons.arrow_forward_ios,
                              color: AppColors.greyMedium, size: 14),
                        ],
                      ),
                    );
                  }),
                ],

                if (_isLoading)
                  const Padding(
                    padding: EdgeInsets.only(top: 16),
                    child: Center(
                      child: CircularProgressIndicator(color: AppColors.primaryGold),
                    ),
                  ),
                const SizedBox(height: 24),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Widget _buildServiceCard({
    required String title,
    required String subtitle,
    required IconData icon,
    required Color accentColor,
    required String badgeText,
    required VoidCallback onTap,
  }) {
    return DarbiCard(
      onTap: onTap,
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Container(
                width: 46,
                height: 46,
                decoration: BoxDecoration(
                  color: accentColor.withValues(alpha: 0.14),
                  borderRadius: BorderRadius.circular(14),
                  border: Border.all(color: accentColor.withValues(alpha: 0.35)),
                ),
                child: Icon(icon, color: accentColor, size: 26),
              ),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                decoration: BoxDecoration(
                  color: AppColors.charcoalDark,
                  borderRadius: BorderRadius.circular(6),
                ),
                child: Text(
                  badgeText,
                  style: TextStyle(color: accentColor, fontSize: 10, fontWeight: FontWeight.bold),
                ),
              ),
            ],
          ),
          const SizedBox(height: 14),
          Text(
            title,
            style: const TextStyle(
              color: AppColors.pureWhite,
              fontSize: 16,
              fontWeight: FontWeight.bold,
            ),
          ),
          const SizedBox(height: 4),
          Text(
            subtitle,
            style: const TextStyle(color: AppColors.greyMedium, fontSize: 12),
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
          ),
        ],
      ),
    );
  }
}

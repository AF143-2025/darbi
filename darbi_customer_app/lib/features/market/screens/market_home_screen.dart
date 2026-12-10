import 'dart:async';
import 'package:material_ui/material_ui.dart';
import '../../../core/constants/app_colors.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/models/shop_model.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/widgets/darbi_app_bar.dart';
import '../../../core/widgets/darbi_card.dart';
import '../../food/screens/restaurant_details_screen.dart';

class MarketHomeScreen extends StatefulWidget {
  const MarketHomeScreen({super.key});

  @override
  State<MarketHomeScreen> createState() => _MarketHomeScreenState();
}

class _MarketHomeScreenState extends State<MarketHomeScreen> {
  final ApiClient _apiClient = ApiClient();
  List<ShopModel> _stores = [];
  bool _isLoading = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    unawaited(_fetchStores());
  }

  Future<void> _fetchStores() async {
    setState(() {
      _isLoading = true;
      _error = null;
    });
    try {
      final list = await _apiClient.getShops('market');
      if (mounted) {
        setState(() {
          _stores = list;
          _isLoading = false;
        });
      }
    } on ApiException catch (e) {
      if (mounted) {
        setState(() {
          _isLoading = false;
          _error = e.message;
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _isLoading = false;
          _error = e.toString();
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final isAr = context.isAr;

    return Scaffold(
      backgroundColor: AppColors.charcoalBlack,
      appBar: DarbiAppBar(title: context.tr('market_app_title')),
      body: SafeArea(
        child: _isLoading
            ? const Center(child: CircularProgressIndicator(color: AppColors.primaryGold))
            : _error != null
                ? Center(
                    child: Padding(
                      padding: const EdgeInsets.all(24),
                      child: Column(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Text(_error!,
                              textAlign: TextAlign.center,
                              style: const TextStyle(color: AppColors.error)),
                          const SizedBox(height: 12),
                          ElevatedButton(
                            onPressed: _fetchStores,
                            child: Text(context.tr('retry')),
                          ),
                        ],
                      ),
                    ),
                  )
                : _stores.isEmpty
                    ? Center(
                        child: Text(
                          context.tr('no_data'),
                          style: const TextStyle(color: AppColors.greyMedium),
                        ),
                      )
                    : RefreshIndicator(
                        color: AppColors.primaryGold,
                        onRefresh: _fetchStores,
                        child: ListView.builder(
                          padding: const EdgeInsets.all(16),
                          itemCount: _stores.length,
                          itemBuilder: (context, index) {
                            final store = _stores[index];
                            final name = isAr
                                ? store.nameAr
                                : (store.nameEn.isNotEmpty ? store.nameEn : store.nameAr);
                            return DarbiCard(
                              margin: const EdgeInsets.only(bottom: 14),
                              onTap: () {
                                Navigator.push(
                                  context,
                                  MaterialPageRoute(
                                    builder: (_) => RestaurantDetailsScreen(shop: store),
                                  ),
                                );
                              },
                              child: Row(
                                children: [
                                  if (store.coverUrl != null && store.coverUrl!.isNotEmpty) ...[
                                    ClipRRect(
                                      borderRadius: BorderRadius.circular(12),
                                      child: Image.network(
                                        store.coverUrl!,
                                        width: 80,
                                        height: 80,
                                        fit: BoxFit.cover,
                                        errorBuilder: (_, _, _) => Container(
                                          width: 80,
                                          height: 80,
                                          color: AppColors.charcoalDark,
                                          child: const Icon(Icons.storefront,
                                              color: AppColors.marketAccent),
                                        ),
                                      ),
                                    ),
                                    const SizedBox(width: 14),
                                  ],
                                  Expanded(
                                    child: Column(
                                      crossAxisAlignment: CrossAxisAlignment.start,
                                      children: [
                                        Text(name,
                                            style: const TextStyle(
                                                color: Colors.white,
                                                fontSize: 15,
                                                fontWeight: FontWeight.bold)),
                                        const SizedBox(height: 4),
                                        Text(store.categoryTag,
                                            style: const TextStyle(
                                                color: AppColors.greyMedium, fontSize: 12)),
                                        const SizedBox(height: 8),
                                        Row(
                                          children: [
                                            const Icon(Icons.star,
                                                color: AppColors.primaryGold, size: 14),
                                            const SizedBox(width: 4),
                                            Text('${store.rating}',
                                                style: const TextStyle(
                                                    color: Colors.white,
                                                    fontSize: 12,
                                                    fontWeight: FontWeight.bold)),
                                            const SizedBox(width: 12),
                                            Text(
                                              '${context.tr('delivery_fee')}: ${store.deliveryFee.toInt()} ${context.tr('iqd')}',
                                              style: const TextStyle(
                                                  color: AppColors.marketAccent, fontSize: 12),
                                            ),
                                          ],
                                        ),
                                      ],
                                    ),
                                  ),
                                  const Icon(Icons.arrow_forward_ios,
                                      color: AppColors.greyMedium, size: 14),
                                ],
                              ),
                            );
                          },
                        ),
                      ),
      ),
    );
  }
}

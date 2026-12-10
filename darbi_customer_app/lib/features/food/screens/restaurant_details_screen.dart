import 'dart:async';
import 'package:material_ui/material_ui.dart';
import '../../../core/constants/app_colors.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/models/shop_model.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/widgets/darbi_card.dart';
import 'food_cart_screen.dart';

class RestaurantDetailsScreen extends StatefulWidget {
  final ShopModel shop;

  const RestaurantDetailsScreen({super.key, required this.shop});

  @override
  State<RestaurantDetailsScreen> createState() => _RestaurantDetailsScreenState();
}

class _RestaurantDetailsScreenState extends State<RestaurantDetailsScreen> {
  final ApiClient _apiClient = ApiClient();
  late ShopModel _shopDetails;
  bool _isLoading = true;
  String? _error;
  final Map<ProductModel, int> _cart = {};

  @override
  void initState() {
    super.initState();
    _shopDetails = widget.shop;
    unawaited(_fetchDetails());
  }

  Future<void> _fetchDetails() async {
    setState(() {
      _isLoading = true;
      _error = null;
    });
    try {
      final details = await _apiClient.getShopDetails(widget.shop.id);
      if (mounted) {
        setState(() {
          _shopDetails = details;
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

  void _addToCart(ProductModel product) {
    setState(() {
      _cart[product] = (_cart[product] ?? 0) + 1;
    });
  }

  double get _cartTotal {
    double total = 0.0;
    _cart.forEach((product, qty) => total += product.effectivePrice * qty);
    return total;
  }

  int get _cartCount {
    int count = 0;
    _cart.forEach((_, qty) => count += qty);
    return count;
  }

  @override
  Widget build(BuildContext context) {
    final isAr = context.isAr;
    final shopName = isAr
        ? _shopDetails.nameAr
        : (_shopDetails.nameEn.isNotEmpty ? _shopDetails.nameEn : _shopDetails.nameAr);

    return Scaffold(
      backgroundColor: AppColors.charcoalBlack,
      body: CustomScrollView(
        slivers: [
          SliverAppBar(
            expandedHeight: 190,
            pinned: true,
            backgroundColor: AppColors.charcoalBlack,
            leading: IconButton(
              icon: Container(
                padding: const EdgeInsets.all(8),
                decoration: BoxDecoration(
                  color: Colors.black.withValues(alpha: 0.6),
                  shape: BoxShape.circle,
                ),
                child: const Icon(Icons.arrow_back, color: Colors.white, size: 18),
              ),
              onPressed: () => Navigator.pop(context),
            ),
            flexibleSpace: FlexibleSpaceBar(
              background: _shopDetails.coverUrl != null && _shopDetails.coverUrl!.isNotEmpty
                  ? Image.network(
                      _shopDetails.coverUrl!,
                      fit: BoxFit.cover,
                      errorBuilder: (_, _, _) => Container(color: AppColors.charcoalCard),
                    )
                  : Container(color: AppColors.charcoalCard),
            ),
          ),
          SliverToBoxAdapter(
            child: Container(
              padding: const EdgeInsets.all(20),
              color: AppColors.charcoalBlack,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Expanded(
                        child: Text(
                          shopName,
                          style: const TextStyle(
                            color: AppColors.pureWhite,
                            fontSize: 20,
                            fontWeight: FontWeight.bold,
                          ),
                        ),
                      ),
                      Container(
                        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                        decoration: BoxDecoration(
                          color: AppColors.charcoalCard,
                          borderRadius: BorderRadius.circular(12),
                          border: Border.all(color: AppColors.primaryGold),
                        ),
                        child: Row(
                          children: [
                            const Icon(Icons.star, color: AppColors.primaryGold, size: 16),
                            const SizedBox(width: 4),
                            Text('${_shopDetails.rating}',
                                style: const TextStyle(
                                    color: Colors.white, fontWeight: FontWeight.bold)),
                          ],
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 6),
                  Text(
                    '${_shopDetails.categoryTag} • ${_shopDetails.address}',
                    style: const TextStyle(color: AppColors.greyMedium, fontSize: 13),
                  ),
                  const SizedBox(height: 12),
                  Row(
                    children: [
                      const Icon(Icons.delivery_dining, color: AppColors.primaryGold, size: 18),
                      const SizedBox(width: 6),
                      Text(
                        '${context.tr('delivery_fee')}: ${_shopDetails.deliveryFee.toInt()} ${context.tr('iqd')}',
                        style: const TextStyle(color: AppColors.pureWhite, fontSize: 13),
                      ),
                      const SizedBox(width: 16),
                      const Icon(Icons.access_time, color: AppColors.greyLight, size: 16),
                      const SizedBox(width: 6),
                      Text('${_shopDetails.estimatedDeliveryMins} ${context.tr('min')}',
                          style: const TextStyle(color: AppColors.greyLight, fontSize: 13)),
                    ],
                  ),
                  const Divider(color: AppColors.charcoalBorder, height: 26),
                ],
              ),
            ),
          ),
          if (_isLoading)
            const SliverFillRemaining(
              child: Center(child: CircularProgressIndicator(color: AppColors.primaryGold)),
            )
          else if (_error != null)
            SliverFillRemaining(
              child: Center(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Text(_error!, style: const TextStyle(color: AppColors.error)),
                    const SizedBox(height: 12),
                    ElevatedButton(onPressed: _fetchDetails, child: Text(context.tr('retry'))),
                  ],
                ),
              ),
            )
          else ...[
            for (final category in _shopDetails.categories ?? []) ...[
              SliverToBoxAdapter(
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(20, 10, 20, 8),
                  child: Text(
                    isAr
                        ? category.nameAr
                        : (category.nameEn.isNotEmpty ? category.nameEn : category.nameAr),
                    style: const TextStyle(
                      color: AppColors.primaryGold,
                      fontSize: 15,
                      fontWeight: FontWeight.bold,
                    ),
                  ),
                ),
              ),
              SliverList(
                delegate: SliverChildBuilderDelegate(
                  (context, index) {
                    final item = category.products[index];
                    final itemName =
                        isAr ? item.nameAr : (item.nameEn.isNotEmpty ? item.nameEn : item.nameAr);
                    return Container(
                      margin: const EdgeInsets.symmetric(horizontal: 20, vertical: 6),
                      child: DarbiCard(
                        padding: const EdgeInsets.all(12),
                        child: Row(
                          children: [
                            if (item.imageUrl != null && item.imageUrl!.isNotEmpty) ...[
                              ClipRRect(
                                borderRadius: BorderRadius.circular(10),
                                child: Image.network(
                                  item.imageUrl!,
                                  width: 72,
                                  height: 72,
                                  fit: BoxFit.cover,
                                  errorBuilder: (_, _, _) => Container(
                                    width: 72,
                                    height: 72,
                                    color: AppColors.charcoalDark,
                                    child: const Icon(Icons.fastfood, color: AppColors.greyMedium),
                                  ),
                                ),
                              ),
                              const SizedBox(width: 12),
                            ],
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(
                                    itemName,
                                    style: const TextStyle(
                                      color: AppColors.pureWhite,
                                      fontSize: 14,
                                      fontWeight: FontWeight.bold,
                                    ),
                                  ),
                                  if (item.descriptionAr != null &&
                                      item.descriptionAr!.isNotEmpty) ...[
                                    const SizedBox(height: 4),
                                    Text(
                                      item.descriptionAr!,
                                      maxLines: 2,
                                      overflow: TextOverflow.ellipsis,
                                      style: const TextStyle(
                                          color: AppColors.greyMedium, fontSize: 11),
                                    ),
                                  ],
                                  const SizedBox(height: 6),
                                  Text(
                                    '${item.effectivePrice.toInt()} ${context.tr('iqd')}',
                                    style: const TextStyle(
                                      color: AppColors.primaryGold,
                                      fontSize: 14,
                                      fontWeight: FontWeight.bold,
                                    ),
                                  ),
                                ],
                              ),
                            ),
                            IconButton(
                              onPressed: () => _addToCart(item),
                              icon: Container(
                                padding: const EdgeInsets.all(6),
                                decoration: BoxDecoration(
                                  color: AppColors.primaryGold,
                                  borderRadius: BorderRadius.circular(8),
                                ),
                                child: const Icon(Icons.add,
                                    color: AppColors.charcoalBlack, size: 18),
                              ),
                            ),
                          ],
                        ),
                      ),
                    );
                  },
                  childCount: category.products.length,
                ),
              ),
            ],
            const SliverToBoxAdapter(child: SizedBox(height: 90)),
          ],
        ],
      ),
      bottomNavigationBar: _cartCount > 0
          ? Container(
              padding: const EdgeInsets.all(16),
              decoration: const BoxDecoration(
                color: AppColors.charcoalDark,
                border: Border(top: BorderSide(color: AppColors.charcoalBorder)),
              ),
              child: SafeArea(
                child: Row(
                  children: [
                    Container(
                      padding: const EdgeInsets.all(10),
                      decoration: const BoxDecoration(
                        color: AppColors.primaryGold,
                        shape: BoxShape.circle,
                      ),
                      child: Text(
                        '$_cartCount',
                        style: const TextStyle(
                          color: AppColors.charcoalBlack,
                          fontWeight: FontWeight.bold,
                          fontSize: 14,
                        ),
                      ),
                    ),
                    const SizedBox(width: 14),
                    Column(
                      mainAxisSize: MainAxisSize.min,
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(context.tr('subtotal'),
                            style: const TextStyle(color: AppColors.greyLight, fontSize: 11)),
                        Text(
                          '${_cartTotal.toInt()} ${context.tr('iqd')}',
                          style: const TextStyle(
                              color: AppColors.pureWhite,
                              fontSize: 16,
                              fontWeight: FontWeight.bold),
                        ),
                      ],
                    ),
                    const Spacer(),
                    ElevatedButton(
                      onPressed: () {
                        Navigator.push(
                          context,
                          MaterialPageRoute(
                            builder: (_) => FoodCartScreen(
                              shop: _shopDetails,
                              cart: _cart,
                            ),
                          ),
                        );
                      },
                      child: Text(context.tr('cart'),
                          style: const TextStyle(fontWeight: FontWeight.bold, fontSize: 14)),
                    ),
                  ],
                ),
              ),
            )
          : null,
    );
  }
}

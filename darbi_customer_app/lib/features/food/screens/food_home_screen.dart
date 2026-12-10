import 'dart:async';
import 'package:material_ui/material_ui.dart';
import '../../../core/constants/app_colors.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/models/shop_model.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/widgets/darbi_app_bar.dart';
import '../../../core/widgets/darbi_card.dart';
import '../../../core/widgets/darbi_text_field.dart';
import 'restaurant_details_screen.dart';

class FoodHomeScreen extends StatefulWidget {
  const FoodHomeScreen({super.key});

  @override
  State<FoodHomeScreen> createState() => _FoodHomeScreenState();
}

class _FoodHomeScreenState extends State<FoodHomeScreen> {
  final ApiClient _apiClient = ApiClient();
  final _searchController = TextEditingController();
  List<ShopModel> _restaurants = [];
  bool _isLoading = true;
  String? _error;
  String _selectedCategory = 'all';

  @override
  void initState() {
    super.initState();
    unawaited(_fetchRestaurants());
  }

  @override
  void dispose() {
    _searchController.dispose();
    super.dispose();
  }

  Future<void> _fetchRestaurants() async {
    setState(() {
      _isLoading = true;
      _error = null;
    });
    try {
      final list = await _apiClient.getShops(
        'food',
        category: _selectedCategory,
        search: _searchController.text.trim(),
      );
      if (mounted) {
        setState(() {
          _restaurants = list;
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
    final query = _searchController.text.trim().toLowerCase();
    final filtered = query.isEmpty
        ? _restaurants
        : _restaurants.where((s) {
            return s.nameAr.toLowerCase().contains(query) ||
                s.nameEn.toLowerCase().contains(query) ||
                s.categoryTag.toLowerCase().contains(query);
          }).toList();

    final categories = [
      {'id': 'all', 'name': isAr ? 'الكل' : 'All'},
      {'id': 'grill', 'name': isAr ? 'مشاوي وكباب' : 'Grills'},
      {'id': 'shawarma', 'name': isAr ? 'شاورما وفطاير' : 'Shawarma'},
      {'id': 'burger', 'name': isAr ? 'برجر' : 'Burgers'},
      {'id': 'sweets', 'name': isAr ? 'حلويات وعصائر' : 'Sweets'},
    ];

    return Scaffold(
      backgroundColor: AppColors.charcoalBlack,
      appBar: DarbiAppBar(title: context.tr('food_app_title')),
      body: SafeArea(
        child: Column(
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 12, 16, 6),
              child: DarbiTextField(
                controller: _searchController,
                hintText: context.tr('search_food_hint'),
                prefixIcon: const Icon(Icons.search, color: AppColors.primaryGold),
                onChanged: (_) => setState(() {}),
                onFieldSubmitted: (_) => _fetchRestaurants(),
              ),
            ),
            SizedBox(
              height: 52,
              child: ListView.builder(
                padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
                scrollDirection: Axis.horizontal,
                itemCount: categories.length,
                itemBuilder: (context, index) {
                  final cat = categories[index];
                  final isSelected = _selectedCategory == cat['id'];
                  return Padding(
                    padding: const EdgeInsets.only(right: 8),
                    child: ChoiceChip(
                      label: Text(cat['name']!),
                      selected: isSelected,
                      selectedColor: AppColors.primaryGold,
                      backgroundColor: AppColors.charcoalCard,
                      labelStyle: TextStyle(
                        color: isSelected ? AppColors.charcoalBlack : AppColors.greyLight,
                        fontWeight: FontWeight.bold,
                        fontSize: 12,
                      ),
                      side: BorderSide(
                        color: isSelected ? AppColors.primaryGold : AppColors.charcoalBorder,
                      ),
                      onSelected: (_) {
                        setState(() => _selectedCategory = cat['id']!);
                        unawaited(_fetchRestaurants());
                      },
                    ),
                  );
                },
              ),
            ),
            Expanded(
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
                                  onPressed: _fetchRestaurants,
                                  child: Text(context.tr('retry')),
                                ),
                              ],
                            ),
                          ),
                        )
                      : filtered.isEmpty
                          ? Center(
                              child: Text(
                                context.tr('no_data'),
                                style: const TextStyle(color: AppColors.greyMedium),
                              ),
                            )
                          : RefreshIndicator(
                              color: AppColors.primaryGold,
                              onRefresh: _fetchRestaurants,
                              child: ListView.builder(
                                padding: const EdgeInsets.all(16),
                                itemCount: filtered.length,
                                itemBuilder: (context, index) {
                                  final shop = filtered[index];
                                  final name = isAr
                                      ? shop.nameAr
                                      : (shop.nameEn.isNotEmpty ? shop.nameEn : shop.nameAr);
                                  return DarbiCard(
                                    margin: const EdgeInsets.only(bottom: 16),
                                    padding: EdgeInsets.zero,
                                    onTap: () {
                                      Navigator.push(
                                        context,
                                        MaterialPageRoute(
                                          builder: (_) => RestaurantDetailsScreen(shop: shop),
                                        ),
                                      );
                                    },
                                    child: Column(
                                      crossAxisAlignment: CrossAxisAlignment.start,
                                      children: [
                                        if (shop.coverUrl != null && shop.coverUrl!.isNotEmpty)
                                          ClipRRect(
                                            borderRadius: const BorderRadius.vertical(
                                                top: Radius.circular(16)),
                                            child: Image.network(
                                              shop.coverUrl!,
                                              height: 140,
                                              width: double.infinity,
                                              fit: BoxFit.cover,
                                              errorBuilder: (_, _, _) => Container(
                                                height: 100,
                                                color: AppColors.charcoalBorder,
                                                child: const Center(
                                                  child: Icon(Icons.restaurant,
                                                      size: 40, color: AppColors.greyMedium),
                                                ),
                                              ),
                                            ),
                                          ),
                                        Padding(
                                          padding: const EdgeInsets.all(14),
                                          child: Column(
                                            crossAxisAlignment: CrossAxisAlignment.start,
                                            children: [
                                              Row(
                                                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                                children: [
                                                  Expanded(
                                                    child: Text(
                                                      name,
                                                      style: const TextStyle(
                                                        color: AppColors.pureWhite,
                                                        fontSize: 16,
                                                        fontWeight: FontWeight.bold,
                                                      ),
                                                    ),
                                                  ),
                                                  Row(
                                                    children: [
                                                      const Icon(Icons.star,
                                                          color: AppColors.primaryGold, size: 16),
                                                      const SizedBox(width: 4),
                                                      Text('${shop.rating}',
                                                          style: const TextStyle(
                                                              color: Colors.white,
                                                              fontWeight: FontWeight.bold,
                                                              fontSize: 13)),
                                                    ],
                                                  ),
                                                ],
                                              ),
                                              const SizedBox(height: 6),
                                              Text('${shop.categoryTag} • ${shop.address}',
                                                  style: const TextStyle(
                                                      color: AppColors.greyMedium, fontSize: 12)),
                                              const SizedBox(height: 10),
                                              Row(
                                                children: [
                                                  const Icon(Icons.access_time,
                                                      size: 14, color: AppColors.greyLight),
                                                  const SizedBox(width: 4),
                                                  Text(
                                                      '${shop.estimatedDeliveryMins} ${context.tr('min')}',
                                                      style: const TextStyle(
                                                          color: AppColors.greyLight,
                                                          fontSize: 12)),
                                                  const SizedBox(width: 16),
                                                  const Icon(Icons.delivery_dining,
                                                      size: 16, color: AppColors.primaryGold),
                                                  const SizedBox(width: 4),
                                                  Text(
                                                    '${context.tr('delivery_fee')}: ${shop.deliveryFee.toInt()} ${context.tr('iqd')}',
                                                    style: const TextStyle(
                                                      color: AppColors.primaryGold,
                                                      fontSize: 12,
                                                      fontWeight: FontWeight.bold,
                                                    ),
                                                  ),
                                                ],
                                              ),
                                            ],
                                          ),
                                        ),
                                      ],
                                    ),
                                  );
                                },
                              ),
                            ),
            ),
          ],
        ),
      ),
    );
  }
}

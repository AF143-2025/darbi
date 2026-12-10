import 'dart:async';
import 'package:material_ui/material_ui.dart';
import '../../../core/constants/app_colors.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/models/order_model.dart';
import '../../../core/network/api_client.dart';
import '../../../core/router/app_router.dart';
import '../../../core/widgets/darbi_app_bar.dart';
import '../../../core/widgets/darbi_badge.dart';
import '../../../core/widgets/darbi_button.dart';
import '../../../core/widgets/darbi_card.dart';

class FoodOrderTrackingScreen extends StatefulWidget {
  final OrderModel order;

  const FoodOrderTrackingScreen({super.key, required this.order});

  @override
  State<FoodOrderTrackingScreen> createState() => _FoodOrderTrackingScreenState();
}

class _FoodOrderTrackingScreenState extends State<FoodOrderTrackingScreen> {
  final ApiClient _apiClient = ApiClient();
  late OrderModel _order;
  Timer? _pollTimer;

  static const List<String> _orderStatuses = [
    'confirmed',
    'preparing',
    'out_for_delivery',
    'delivered',
  ];

  @override
  void initState() {
    super.initState();
    _order = widget.order;
    _pollTimer = Timer.periodic(const Duration(seconds: 6), (_) => _refresh());
  }

  @override
  void dispose() {
    _pollTimer?.cancel();
    super.dispose();
  }

  Future<void> _refresh() async {
    try {
      final updated = await _apiClient.trackOrder(_order.id);
      if (mounted) setState(() => _order = updated);
    } catch (_) {}
  }

  @override
  Widget build(BuildContext context) {
    final currentIdx = _orderStatuses.indexOf(_order.status);
    final stepTitles = [
      context.tr('order_confirmed'),
      context.tr('order_preparing'),
      context.tr('order_on_way'),
      context.tr('status_completed'),
    ];

    return Scaffold(
      backgroundColor: AppColors.charcoalBlack,
      appBar: DarbiAppBar(title: _order.orderNumber),
      body: SafeArea(
        child: RefreshIndicator(
          color: AppColors.primaryGold,
          onRefresh: _refresh,
          child: SingleChildScrollView(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.all(20),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                DarbiCard(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          Expanded(
                            child: Text(
                              _order.shopName,
                              style: const TextStyle(
                                color: Colors.white,
                                fontSize: 16,
                                fontWeight: FontWeight.bold,
                              ),
                            ),
                          ),
                          DarbiBadge.status(_order.status),
                        ],
                      ),
                      const SizedBox(height: 8),
                      Text(
                        _order.deliveryAddress,
                        style: const TextStyle(color: AppColors.greyLight, fontSize: 13),
                      ),
                      const Divider(color: AppColors.charcoalBorder, height: 20),
                      Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          Text(context.tr('total'),
                              style: const TextStyle(color: AppColors.greyLight)),
                          Text(
                            '${_order.totalAmount.toInt()} ${context.tr('iqd')}',
                            style: const TextStyle(
                              color: AppColors.primaryGold,
                              fontSize: 16,
                              fontWeight: FontWeight.bold,
                            ),
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 24),
                ...List.generate(stepTitles.length, (index) {
                  final isDone = currentIdx >= index;
                  final isLast = index == stepTitles.length - 1;
                  return Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Column(
                        children: [
                          Container(
                            width: 28,
                            height: 28,
                            decoration: BoxDecoration(
                              shape: BoxShape.circle,
                              color: isDone ? AppColors.primaryGold : AppColors.charcoalCard,
                              border: Border.all(
                                color: isDone ? AppColors.primaryGold : AppColors.charcoalBorder,
                                width: 2,
                              ),
                            ),
                            child: Center(
                              child: isDone
                                  ? const Icon(Icons.check,
                                      size: 16, color: AppColors.charcoalBlack)
                                  : Text('${index + 1}',
                                      style: const TextStyle(color: Colors.white, fontSize: 11)),
                            ),
                          ),
                          if (!isLast)
                            Container(
                              width: 2,
                              height: 36,
                              color: isDone ? AppColors.primaryGold : AppColors.charcoalBorder,
                            ),
                        ],
                      ),
                      const SizedBox(width: 14),
                      Padding(
                        padding: const EdgeInsets.only(top: 4),
                        child: Text(
                          stepTitles[index],
                          style: TextStyle(
                            color: isDone ? Colors.white : AppColors.greyMedium,
                            fontWeight: FontWeight.bold,
                            fontSize: 14,
                          ),
                        ),
                      ),
                    ],
                  );
                }),
                const SizedBox(height: 24),
                DarbiButton(
                  text: context.tr('back_home'),
                  onPressed: () {
                    Navigator.of(context).pushNamedAndRemoveUntil(
                      AppRouter.main,
                      (route) => false,
                    );
                  },
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

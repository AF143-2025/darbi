import 'dart:async';
import 'package:material_ui/material_ui.dart';
import '../../../core/constants/app_colors.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/models/order_model.dart';
import '../../../core/models/shop_model.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/services/location_service.dart';
import '../../../core/widgets/darbi_app_bar.dart';
import '../../../core/widgets/darbi_button.dart';
import '../../../core/widgets/darbi_card.dart';
import '../../../core/widgets/darbi_text_field.dart';
import 'food_order_tracking_screen.dart';

class FoodCartScreen extends StatefulWidget {
  final ShopModel shop;
  final Map<ProductModel, int> cart;

  const FoodCartScreen({
    super.key,
    required this.shop,
    required this.cart,
  });

  @override
  State<FoodCartScreen> createState() => _FoodCartScreenState();
}

class _FoodCartScreenState extends State<FoodCartScreen> {
  final ApiClient _apiClient = ApiClient();
  late Map<ProductModel, int> _items;
  String _paymentMethod = 'cash';
  final _couponController = TextEditingController();
  final _addressController = TextEditingController();
  double _deliveryLat = LocationService.baghdadCenterLat;
  double _deliveryLng = LocationService.baghdadCenterLng;
  double _discountAmount = 0.0;
  String? _appliedCoupon;
  bool _submitting = false;

  @override
  void initState() {
    super.initState();
    _items = Map.from(widget.cart);
    unawaited(_loadDefaultAddress());
  }

  Future<void> _loadDefaultAddress() async {
    try {
      final list = await _apiClient.getAddresses();
      if (mounted && list.isNotEmpty && _addressController.text.isEmpty) {
        setState(() {
          _addressController.text = list.first.address;
          _deliveryLat = list.first.lat;
          _deliveryLng = list.first.lng;
        });
        return;
      }
    } catch (_) {}

    final loc = await LocationService.getCurrentLocation();
    if (mounted && loc.hasCoordinates) {
      setState(() {
        _deliveryLat = loc.lat!;
        _deliveryLng = loc.lng!;
      });
    }
  }

  @override
  void dispose() {
    _couponController.dispose();
    _addressController.dispose();
    super.dispose();
  }

  double get _subtotal {
    double sum = 0.0;
    _items.forEach((p, q) => sum += p.effectivePrice * q);
    return sum;
  }

  double get _deliveryFee => widget.shop.deliveryFee;

  double get _total => (_subtotal + _deliveryFee - _discountAmount).clamp(0, double.infinity);

  Future<void> _applyCoupon() async {
    final code = _couponController.text.trim().toUpperCase();
    if (code.isEmpty) return;
    try {
      final preview = await _apiClient.applyCoupon(code, _subtotal);
      if (!mounted) return;
      setState(() {
        _discountAmount = preview.discountAmount;
        _appliedCoupon = preview.code;
      });
    } on ApiException catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(e.message), backgroundColor: AppColors.error),
      );
    }
  }

  Future<void> _checkout() async {
    if (_submitting || _items.isEmpty) return;
    if (_addressController.text.trim().isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(context.tr('address_text')), backgroundColor: AppColors.error),
      );
      return;
    }

    setState(() => _submitting = true);
    try {
      final order = await _apiClient.placeOrder(
        shopId: widget.shop.id,
        items: _items.entries
            .map((e) => {'product_id': e.key.id, 'quantity': e.value})
            .toList(),
        deliveryAddress: _addressController.text.trim(),
        deliveryLat: _deliveryLat,
        deliveryLng: _deliveryLng,
        paymentMethod: _paymentMethod,
        couponCode: _appliedCoupon,
      );
      final resolvedOrder = order.shopName.isNotEmpty
          ? order
          : OrderModel(
              id: order.id,
              orderNumber: order.orderNumber,
              orderType: widget.shop.type,
              status: order.status,
              shopName: widget.shop.nameAr,
              shopLogo: widget.shop.logoUrl,
              deliveryAddress: _addressController.text.trim(),
              subtotal: _subtotal,
              deliveryFee: _deliveryFee,
              totalAmount: order.totalAmount > 0 ? order.totalAmount : _total,
              currency: order.currency,
              estimatedDeliveryMins: order.estimatedDeliveryMins,
              items: order.items,
              createdAt: order.createdAt,
            );
      if (!mounted) return;
      Navigator.of(context).pushReplacement(
        MaterialPageRoute(
          builder: (_) => FoodOrderTrackingScreen(order: resolvedOrder),
        ),
      );
    } on ApiException catch (e) {
      if (!mounted) return;
      setState(() => _submitting = false);
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(e.message), backgroundColor: AppColors.error),
      );
    } catch (e) {
      if (mounted) setState(() => _submitting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final isAr = context.isAr;
    final shopName = isAr
        ? widget.shop.nameAr
        : (widget.shop.nameEn.isNotEmpty ? widget.shop.nameEn : widget.shop.nameAr);

    return Scaffold(
      backgroundColor: AppColors.charcoalBlack,
      appBar: DarbiAppBar(title: context.tr('cart')),
      body: _items.isEmpty
          ? Center(
              child: Text(context.tr('empty_cart'),
                  style: const TextStyle(color: Colors.white, fontSize: 16)),
            )
          : SingleChildScrollView(
              padding: const EdgeInsets.all(20),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    shopName,
                    style: const TextStyle(
                        color: AppColors.primaryGold, fontSize: 16, fontWeight: FontWeight.bold),
                  ),
                  const SizedBox(height: 14),
                  ..._items.entries.map((entry) {
                    final product = entry.key;
                    final qty = entry.value;
                    final pName = isAr
                        ? product.nameAr
                        : (product.nameEn.isNotEmpty ? product.nameEn : product.nameAr);
                    return DarbiCard(
                      margin: const EdgeInsets.only(bottom: 10),
                      padding: const EdgeInsets.all(12),
                      child: Row(
                        children: [
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(pName,
                                    style: const TextStyle(
                                        color: Colors.white,
                                        fontSize: 14,
                                        fontWeight: FontWeight.bold)),
                                const SizedBox(height: 4),
                                Text('${product.effectivePrice.toInt()} ${context.tr('iqd')}',
                                    style: const TextStyle(
                                        color: AppColors.primaryGold, fontSize: 13)),
                              ],
                            ),
                          ),
                          Row(
                            children: [
                              IconButton(
                                icon: const Icon(Icons.remove_circle_outline,
                                    color: AppColors.greyLight, size: 22),
                                onPressed: () {
                                  setState(() {
                                    if (qty > 1) {
                                      _items[product] = qty - 1;
                                    } else {
                                      _items.remove(product);
                                    }
                                  });
                                },
                              ),
                              Text('$qty',
                                  style: const TextStyle(
                                      color: Colors.white,
                                      fontWeight: FontWeight.bold,
                                      fontSize: 14)),
                              IconButton(
                                icon: const Icon(Icons.add_circle,
                                    color: AppColors.primaryGold, size: 22),
                                onPressed: () => setState(() => _items[product] = qty + 1),
                              ),
                            ],
                          ),
                        ],
                      ),
                    );
                  }),
                  const SizedBox(height: 14),
                  DarbiTextField(
                    controller: _addressController,
                    labelText: context.tr('address_text'),
                    prefixIcon: const Icon(Icons.location_on, color: AppColors.primaryGold),
                  ),
                  const SizedBox(height: 14),
                  Row(
                    children: [
                      Expanded(
                        child: DarbiTextField(
                          controller: _couponController,
                          hintText: context.tr('promo_code_hint'),
                        ),
                      ),
                      const SizedBox(width: 10),
                      ElevatedButton(
                        onPressed: _applyCoupon,
                        child: Text(context.tr('apply')),
                      ),
                    ],
                  ),
                  const SizedBox(height: 16),
                  DarbiCard(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(context.tr('payment_method'),
                            style: const TextStyle(
                                color: Colors.white, fontWeight: FontWeight.bold, fontSize: 14)),
                        RadioGroup<String>(
                          groupValue: _paymentMethod,
                          onChanged: (val) => setState(
                              () => _paymentMethod = val ?? _paymentMethod),
                          child: Column(
                            children: [
                            RadioListTile<String>(
                              value: 'cash',
                              activeColor: AppColors.primaryGold,
                              title: Text(context.tr('pay_cash'),
                                  style: const TextStyle(
                                      color: Colors.white, fontSize: 13)),
                            ),
                            RadioListTile<String>(
                              value: 'wallet',
                              activeColor: AppColors.primaryGold,
                              title: Text(context.tr('pay_wallet'),
                                  style: const TextStyle(
                                      color: Colors.white, fontSize: 13)),
                            ),
                            RadioListTile<String>(
                              value: 'zain_cash',
                              activeColor: AppColors.primaryGold,
                              title: Text(context.tr('pay_zaincash'),
                                  style: const TextStyle(
                                      color: Colors.white, fontSize: 13)),
                            ),
                            ],
                          ),
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(height: 16),
                  DarbiCard(
                    child: Column(
                      children: [
                        _summaryRow(context.tr('subtotal'),
                            '${_subtotal.toInt()} ${context.tr('iqd')}'),
                        const SizedBox(height: 8),
                        _summaryRow(context.tr('delivery_fee'),
                            '${_deliveryFee.toInt()} ${context.tr('iqd')}'),
                        if (_discountAmount > 0) ...[
                          const SizedBox(height: 8),
                          _summaryRow(context.tr('discount'),
                              '-${_discountAmount.toInt()} ${context.tr('iqd')}',
                              isDiscount: true),
                        ],
                        const Divider(color: AppColors.charcoalBorder, height: 22),
                        _summaryRow(context.tr('total'),
                            '${_total.toInt()} ${context.tr('iqd')}',
                            isTotal: true),
                      ],
                    ),
                  ),
                  const SizedBox(height: 20),
                  DarbiButton(
                    text: '${context.tr('checkout')} (${_total.toInt()} ${context.tr('iqd')})',
                    isLoading: _submitting,
                    onPressed: _checkout,
                  ),
                ],
              ),
            ),
    );
  }

  Widget _summaryRow(String label, String value, {bool isTotal = false, bool isDiscount = false}) {
    return Row(
      mainAxisAlignment: MainAxisAlignment.spaceBetween,
      children: [
        Text(
          label,
          style: TextStyle(
            color: isTotal ? Colors.white : AppColors.greyLight,
            fontWeight: isTotal ? FontWeight.bold : FontWeight.normal,
            fontSize: isTotal ? 16 : 14,
          ),
        ),
        Text(
          value,
          style: TextStyle(
            color: isDiscount
                ? AppColors.success
                : (isTotal ? AppColors.primaryGold : Colors.white),
            fontWeight: isTotal ? FontWeight.bold : FontWeight.w600,
            fontSize: isTotal ? 18 : 14,
          ),
        ),
      ],
    );
  }
}

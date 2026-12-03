class OrderItemModel {
  final String name;
  final int quantity;
  final double unitPrice;
  final double total;

  const OrderItemModel({
    required this.name,
    required this.quantity,
    required this.unitPrice,
    required this.total,
  });

  factory OrderItemModel.fromJson(Map<String, dynamic> json) {
    return OrderItemModel(
      name: (json['name'] ?? json['product_name_ar'] ?? '').toString(),
      quantity: (json['quantity'] is num) ? (json['quantity'] as num).toInt() : 1,
      unitPrice: (json['unit_price'] is num) ? (json['unit_price'] as num).toDouble() : 0.0,
      total: (json['total'] is num)
          ? (json['total'] as num).toDouble()
          : (json['total_price'] is num ? (json['total_price'] as num).toDouble() : 0.0),
    );
  }
}

class OrderModel {
  final int id;
  final String orderNumber;
  final String orderType; // food, market
  final String status; // pending, confirmed, preparing, ready_for_pickup, out_for_delivery, delivered
  final String shopName;
  final String? shopLogo;
  final String deliveryAddress;
  final double subtotal;
  final double deliveryFee;
  final double totalAmount;
  final String currency;
  final int estimatedDeliveryMins;
  final List<OrderItemModel> items;
  final String? createdAt;

  const OrderModel({
    required this.id,
    required this.orderNumber,
    required this.orderType,
    required this.status,
    required this.shopName,
    this.shopLogo,
    required this.deliveryAddress,
    required this.subtotal,
    required this.deliveryFee,
    required this.totalAmount,
    this.currency = 'IQD',
    this.estimatedDeliveryMins = 30,
    required this.items,
    this.createdAt,
  });

  factory OrderModel.fromJson(Map<String, dynamic> json) {
    final rawItems = json['items'] as List? ?? [];
    final shop = json['shop'] is Map ? json['shop'] as Map : const {};
    return OrderModel(
      id: (json['id'] ?? json['order_id'] ?? 0) is num
          ? ((json['id'] ?? json['order_id'] ?? 0) as num).toInt()
          : 0,
      orderNumber: (json['order_number'] ?? '').toString(),
      orderType: (json['order_type'] ?? 'food').toString(),
      status: (json['status'] ?? 'pending').toString(),
      shopName: (shop['name_ar'] ?? json['shop_name'] ?? '').toString(),
      shopLogo: shop['logo_url']?.toString(),
      deliveryAddress: (json['delivery_address'] ?? '').toString(),
      subtotal: (json['subtotal'] is num) ? (json['subtotal'] as num).toDouble() : 0.0,
      deliveryFee: (json['delivery_fee'] is num) ? (json['delivery_fee'] as num).toDouble() : 0.0,
      totalAmount: (json['total_amount'] is num) ? (json['total_amount'] as num).toDouble() : 0.0,
      currency: (json['currency'] ?? 'IQD').toString(),
      estimatedDeliveryMins: (json['estimated_delivery_mins'] is num)
          ? (json['estimated_delivery_mins'] as num).toInt()
          : 30,
      items: rawItems.whereType<Map<String, dynamic>>().map(OrderItemModel.fromJson).toList(),
      createdAt: json['created_at']?.toString(),
    );
  }
}

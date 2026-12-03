class DeliveryPackageModel {
  final int id;
  final String trackingNumber;
  final String status;
  final String senderName;
  final String senderPhone;
  final String pickupAddress;
  final String recipientName;
  final String recipientPhone;
  final String dropoffAddress;
  final String packageType;
  final bool isFragile;
  final double deliveryFee;
  final String currency;
  final String? createdAt;

  const DeliveryPackageModel({
    required this.id,
    required this.trackingNumber,
    required this.status,
    required this.senderName,
    required this.senderPhone,
    required this.pickupAddress,
    required this.recipientName,
    required this.recipientPhone,
    required this.dropoffAddress,
    required this.packageType,
    required this.isFragile,
    required this.deliveryFee,
    this.currency = 'IQD',
    this.createdAt,
  });

  factory DeliveryPackageModel.fromJson(Map<String, dynamic> json) {
    final sender = json['sender'] is Map ? json['sender'] as Map : const {};
    final recipient = json['recipient'] is Map ? json['recipient'] as Map : const {};

    return DeliveryPackageModel(
      id: (json['id'] ?? json['package_id'] ?? 0) is num
          ? ((json['id'] ?? json['package_id'] ?? 0) as num).toInt()
          : 0,
      trackingNumber: (json['tracking_number'] ?? '').toString(),
      status: (json['status'] ?? 'pending').toString(),
      senderName: (sender['name'] ?? json['sender_name'] ?? '').toString(),
      senderPhone: (sender['phone'] ?? json['sender_phone'] ?? '').toString(),
      pickupAddress: (json['pickup_address'] ?? '').toString(),
      recipientName: (recipient['name'] ?? json['recipient_name'] ?? '').toString(),
      recipientPhone: (recipient['phone'] ?? json['recipient_phone'] ?? '').toString(),
      dropoffAddress: (json['dropoff_address'] ?? '').toString(),
      packageType: (json['package_type'] ?? 'small_box').toString(),
      isFragile: json['is_fragile'] == true || json['is_fragile'] == 1,
      deliveryFee: (json['delivery_fee'] is num)
          ? (json['delivery_fee'] as num).toDouble()
          : (json['fare'] is num ? (json['fare'] as num).toDouble() : 0.0),
      currency: (json['currency'] ?? 'IQD').toString(),
      createdAt: json['created_at']?.toString(),
    );
  }
}

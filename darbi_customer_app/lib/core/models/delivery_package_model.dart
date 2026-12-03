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

  DeliveryPackageModel({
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
    var sender = json['sender'] ?? {};
    var recipient = json['recipient'] ?? {};

    return DeliveryPackageModel(
      id: json['id'] ?? 0,
      trackingNumber: json['tracking_number'] ?? '',
      status: json['status'] ?? 'pending',
      senderName: sender['name'] ?? json['sender_name'] ?? '',
      senderPhone: sender['phone'] ?? json['sender_phone'] ?? '',
      pickupAddress: json['pickup_address'] ?? '',
      recipientName: recipient['name'] ?? json['recipient_name'] ?? '',
      recipientPhone: recipient['phone'] ?? json['recipient_phone'] ?? '',
      dropoffAddress: json['dropoff_address'] ?? '',
      packageType: json['package_type'] ?? 'small_box',
      isFragile: json['is_fragile'] ?? false,
      deliveryFee: (json['delivery_fee'] is num)
          ? (json['delivery_fee'] as num).toDouble()
          : (json['fare'] is num ? (json['fare'] as num).toDouble() : 3500.0),
      currency: json['currency'] ?? 'IQD',
      createdAt: json['created_at'],
    );
  }
}

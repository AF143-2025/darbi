class SavedAddressModel {
  final int id;
  final String label;
  final String address;
  final double lat;
  final double lng;

  const SavedAddressModel({
    required this.id,
    required this.label,
    required this.address,
    required this.lat,
    required this.lng,
  });

  factory SavedAddressModel.fromJson(Map<String, dynamic> json) {
    return SavedAddressModel(
      id: (json['id'] is num) ? (json['id'] as num).toInt() : 0,
      label: (json['label'] ?? json['title'] ?? '').toString(),
      address: (json['address'] ?? json['address_text'] ?? '').toString(),
      lat: (json['lat'] is num) ? (json['lat'] as num).toDouble() : 33.3152,
      lng: (json['lng'] is num) ? (json['lng'] as num).toDouble() : 44.3661,
    );
  }
}

class NotificationItemModel {
  final int id;
  final String title;
  final String body;
  final String type;
  final bool isRead;
  final String createdAt;

  const NotificationItemModel({
    required this.id,
    required this.title,
    required this.body,
    this.type = 'general',
    this.isRead = false,
    required this.createdAt,
  });

  factory NotificationItemModel.fromJson(Map<String, dynamic> json) {
    return NotificationItemModel(
      id: (json['id'] is num) ? (json['id'] as num).toInt() : 0,
      title: (json['title'] ?? '').toString(),
      body: (json['body'] ?? json['message'] ?? '').toString(),
      type: (json['type'] ?? 'general').toString(),
      isRead: json['is_read'] == true || json['is_read'] == 1,
      createdAt: (json['created_at'] ?? '').toString(),
    );
  }
}

class TripMessageModel {
  final int id;
  final int tripId;
  final int senderId;
  final String senderRole;
  final String senderName;
  final String message;
  final String createdAt;

  const TripMessageModel({
    required this.id,
    required this.tripId,
    required this.senderId,
    required this.senderRole,
    required this.senderName,
    required this.message,
    required this.createdAt,
  });

  factory TripMessageModel.fromJson(Map<String, dynamic> json) {
    return TripMessageModel(
      id: (json['id'] is num) ? (json['id'] as num).toInt() : 0,
      tripId: (json['trip_id'] is num) ? (json['trip_id'] as num).toInt() : 0,
      senderId: (json['sender_id'] is num) ? (json['sender_id'] as num).toInt() : 0,
      senderRole: (json['sender_role'] ?? json['role'] ?? 'customer').toString(),
      senderName: (json['sender_name'] ?? '').toString(),
      message: (json['message'] ?? json['text'] ?? '').toString(),
      createdAt: (json['created_at'] ?? '').toString(),
    );
  }
}

class ComplaintModel {
  final int id;
  final int? tripId;
  final String subject;
  final String description;
  final String status;
  final String? resolutionNote;
  final String createdAt;

  const ComplaintModel({
    required this.id,
    this.tripId,
    required this.subject,
    required this.description,
    required this.status,
    this.resolutionNote,
    required this.createdAt,
  });

  factory ComplaintModel.fromJson(Map<String, dynamic> json) {
    return ComplaintModel(
      id: (json['id'] is num) ? (json['id'] as num).toInt() : 0,
      tripId: (json['trip_id'] is num) ? (json['trip_id'] as num).toInt() : null,
      subject: (json['subject'] ?? '').toString(),
      description: (json['description'] ?? '').toString(),
      status: (json['status'] ?? 'open').toString(),
      resolutionNote: json['resolution_note']?.toString(),
      createdAt: (json['created_at'] ?? '').toString(),
    );
  }
}

class CouponPreviewModel {
  final String code;
  final double discountAmount;
  final double finalFare;
  final String message;

  const CouponPreviewModel({
    required this.code,
    required this.discountAmount,
    required this.finalFare,
    required this.message,
  });

  factory CouponPreviewModel.fromJson(Map<String, dynamic> json) {
    return CouponPreviewModel(
      code: (json['code'] ?? json['coupon_code'] ?? '').toString(),
      discountAmount: (json['discount_amount'] is num)
          ? (json['discount_amount'] as num).toDouble()
          : (json['discount'] is num ? (json['discount'] as num).toDouble() : 0.0),
      finalFare: (json['final_fare'] is num)
          ? (json['final_fare'] as num).toDouble()
          : (json['fare_after_discount'] is num ? (json['fare_after_discount'] as num).toDouble() : 0.0),
      message: (json['message'] ?? '').toString(),
    );
  }
}

class SavedAddressModel {
  final int id;
  final String label;
  final String type;
  final String address;
  final double lat;
  final double lng;
  final bool isDefault;

  const SavedAddressModel({
    required this.id,
    required this.label,
    this.type = 'other',
    required this.address,
    required this.lat,
    required this.lng,
    this.isDefault = false,
  });

  factory SavedAddressModel.fromJson(Map<String, dynamic> json) {
    return SavedAddressModel(
      id: (json['id'] is num) ? (json['id'] as num).toInt() : 0,
      label: (json['title'] ?? json['label'] ?? '').toString(),
      type: (json['type'] ?? 'other').toString(),
      address: (json['address_text'] ?? json['address'] ?? '').toString(),
      lat: (json['lat'] is num) ? (json['lat'] as num).toDouble() : 33.3152,
      lng: (json['lng'] is num) ? (json['lng'] as num).toDouble() : 44.3661,
      isDefault: json['is_default'] == true || json['is_default'] == 1,
    );
  }
}

class NotificationItemModel {
  final int id;
  final String titleAr;
  final String titleEn;
  final String bodyAr;
  final String bodyEn;
  final String title;
  final String body;
  final String type;
  final bool isRead;
  final String? readAt;
  final String createdAt;

  const NotificationItemModel({
    required this.id,
    required this.titleAr,
    required this.titleEn,
    required this.bodyAr,
    required this.bodyEn,
    required this.title,
    required this.body,
    this.type = 'general',
    this.isRead = false,
    this.readAt,
    required this.createdAt,
  });

  String localizedTitle(bool isArabic) =>
      isArabic ? (titleAr.isNotEmpty ? titleAr : titleEn) : (titleEn.isNotEmpty ? titleEn : titleAr);

  String localizedBody(bool isArabic) =>
      isArabic ? (bodyAr.isNotEmpty ? bodyAr : bodyEn) : (bodyEn.isNotEmpty ? bodyEn : bodyAr);

  factory NotificationItemModel.fromJson(Map<String, dynamic> json) {
    final tAr = (json['title_ar'] ?? json['title'] ?? '').toString();
    final tEn = (json['title_en'] ?? json['title'] ?? json['title_ar'] ?? '').toString();
    final bAr = (json['body_ar'] ?? json['body'] ?? json['message'] ?? '').toString();
    final bEn = (json['body_en'] ?? json['body'] ?? json['message'] ?? json['body_ar'] ?? '').toString();
    final readAtVal = json['read_at']?.toString();
    return NotificationItemModel(
      id: (json['id'] is num) ? (json['id'] as num).toInt() : 0,
      titleAr: tAr,
      titleEn: tEn,
      bodyAr: bAr,
      bodyEn: bEn,
      title: tAr.isNotEmpty ? tAr : tEn,
      body: bAr.isNotEmpty ? bAr : bEn,
      type: (json['type'] ?? 'general').toString(),
      isRead: json['is_read'] == true ||
          json['is_read'] == 1 ||
          (readAtVal != null && readAtVal.isNotEmpty),
      readAt: readAtVal,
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
      finalFare: (json['final_amount'] is num)
          ? (json['final_amount'] as num).toDouble()
          : (json['final_fare'] is num)
              ? (json['final_fare'] as num).toDouble()
              : (json['fare_after_discount'] is num
                  ? (json['fare_after_discount'] as num).toDouble()
                  : 0.0),
      message: (json['message'] ?? '').toString(),
    );
  }
}

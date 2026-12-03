class UserModel {
  final int id;
  final String name;
  final String phone;
  final String? email;
  final String? avatar;
  final String role;
  final String status;
  final double rating;
  final double walletBalance;
  final int walletPoints;
  final String locale;

  const UserModel({
    required this.id,
    required this.name,
    required this.phone,
    this.email,
    this.avatar,
    this.role = 'customer',
    this.status = 'active',
    this.rating = 5.0,
    this.walletBalance = 0.0,
    this.walletPoints = 0,
    this.locale = 'ar',
  });

  factory UserModel.fromJson(Map<String, dynamic> json) {
    final wallet = json['wallet'] is Map ? json['wallet'] as Map : null;
    return UserModel(
      id: (json['id'] is num) ? (json['id'] as num).toInt() : 0,
      name: (json['name'] ?? '').toString(),
      phone: (json['phone'] ?? '').toString(),
      email: json['email']?.toString(),
      avatar: json['avatar']?.toString(),
      role: (json['role'] ?? 'customer').toString(),
      status: (json['status'] ?? 'active').toString(),
      rating: (json['rating'] is num) ? (json['rating'] as num).toDouble() : 5.0,
      walletBalance: (json['wallet_balance'] is num)
          ? (json['wallet_balance'] as num).toDouble()
          : (wallet?['balance'] is num ? (wallet!['balance'] as num).toDouble() : 0.0),
      walletPoints: (json['wallet_points'] is num)
          ? (json['wallet_points'] as num).toInt()
          : (wallet?['points'] is num ? (wallet!['points'] as num).toInt() : 0),
      locale: (json['locale'] ?? 'ar').toString(),
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'id': id,
      'name': name,
      'phone': phone,
      'email': email,
      'avatar': avatar,
      'role': role,
      'status': status,
      'rating': rating,
      'wallet_balance': walletBalance,
      'wallet_points': walletPoints,
      'locale': locale,
    };
  }
}

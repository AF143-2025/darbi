class ProductModel {
  final int id;
  final String nameAr;
  final String nameEn;
  final String? descriptionAr;
  final double price;
  final double? discountPrice;
  final double effectivePrice;
  final String? imageUrl;
  final int? calories;

  const ProductModel({
    required this.id,
    required this.nameAr,
    required this.nameEn,
    this.descriptionAr,
    required this.price,
    this.discountPrice,
    required this.effectivePrice,
    this.imageUrl,
    this.calories,
  });

  @override
  bool operator ==(Object other) =>
      identical(this, other) || (other is ProductModel && other.id == id);

  @override
  int get hashCode => id.hashCode;

  factory ProductModel.fromJson(Map<String, dynamic> json) {
    return ProductModel(
      id: (json['id'] is num) ? (json['id'] as num).toInt() : 0,
      nameAr: (json['name_ar'] ?? '').toString(),
      nameEn: (json['name_en'] ?? '').toString(),
      descriptionAr: json['description_ar']?.toString(),
      price: (json['price'] is num) ? (json['price'] as num).toDouble() : 0.0,
      discountPrice: (json['discount_price'] is num) ? (json['discount_price'] as num).toDouble() : null,
      effectivePrice: (json['effective_price'] is num)
          ? (json['effective_price'] as num).toDouble()
          : (json['price'] is num ? (json['price'] as num).toDouble() : 0.0),
      imageUrl: json['image_url']?.toString(),
      calories: (json['calories'] is num) ? (json['calories'] as num).toInt() : null,
    );
  }
}

class ProductCategoryModel {
  final int id;
  final String nameAr;
  final String nameEn;
  final List<ProductModel> products;

  const ProductCategoryModel({
    required this.id,
    required this.nameAr,
    required this.nameEn,
    required this.products,
  });

  factory ProductCategoryModel.fromJson(Map<String, dynamic> json) {
    final rawList = json['products'] as List? ?? [];
    return ProductCategoryModel(
      id: (json['id'] is num) ? (json['id'] as num).toInt() : 0,
      nameAr: (json['name_ar'] ?? '').toString(),
      nameEn: (json['name_en'] ?? '').toString(),
      products: rawList.whereType<Map<String, dynamic>>().map(ProductModel.fromJson).toList(),
    );
  }
}

class ShopModel {
  final int id;
  final String nameAr;
  final String nameEn;
  final String type; // food, market
  final String categoryTag;
  final String? logoUrl;
  final String? coverUrl;
  final double rating;
  final int reviewCount;
  final int estimatedDeliveryMins;
  final double deliveryFee;
  final double minOrderAmount;
  final String address;
  final bool isOpen;
  final bool isFeatured;
  final List<ProductCategoryModel>? categories;

  const ShopModel({
    required this.id,
    required this.nameAr,
    required this.nameEn,
    required this.type,
    required this.categoryTag,
    this.logoUrl,
    this.coverUrl,
    this.rating = 4.8,
    this.reviewCount = 0,
    this.estimatedDeliveryMins = 30,
    this.deliveryFee = 2500.0,
    this.minOrderAmount = 5000.0,
    required this.address,
    this.isOpen = true,
    this.isFeatured = false,
    this.categories,
  });

  factory ShopModel.fromJson(Map<String, dynamic> json) {
    final rawCats = json['categories'] as List? ?? [];
    return ShopModel(
      id: (json['id'] is num) ? (json['id'] as num).toInt() : 0,
      nameAr: (json['name_ar'] ?? '').toString(),
      nameEn: (json['name_en'] ?? '').toString(),
      type: (json['type'] ?? 'food').toString(),
      categoryTag: (json['category_tag'] ?? '').toString(),
      logoUrl: json['logo_url']?.toString(),
      coverUrl: json['cover_url']?.toString(),
      rating: (json['rating'] is num) ? (json['rating'] as num).toDouble() : 4.8,
      reviewCount: (json['review_count'] is num) ? (json['review_count'] as num).toInt() : 0,
      estimatedDeliveryMins: (json['estimated_delivery_mins'] is num)
          ? (json['estimated_delivery_mins'] as num).toInt()
          : 30,
      deliveryFee: (json['delivery_fee'] is num) ? (json['delivery_fee'] as num).toDouble() : 2500.0,
      minOrderAmount: (json['min_order_amount'] is num) ? (json['min_order_amount'] as num).toDouble() : 5000.0,
      address: (json['address'] ?? json['address_text'] ?? '').toString(),
      isOpen: json['is_open'] ?? true,
      isFeatured: json['is_featured'] ?? false,
      categories: rawCats.whereType<Map<String, dynamic>>().map(ProductCategoryModel.fromJson).toList(),
    );
  }
}

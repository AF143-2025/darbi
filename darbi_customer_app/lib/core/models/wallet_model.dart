class WalletTransactionModel {
  final int id;
  final String transactionNumber;
  final String type; // credit, debit
  final String category;
  final double amount;
  final double balanceAfter;
  final String currency;
  final String descriptionAr;
  final String descriptionEn;
  final String status;
  final String createdAt;

  const WalletTransactionModel({
    required this.id,
    required this.transactionNumber,
    required this.type,
    required this.category,
    required this.amount,
    required this.balanceAfter,
    this.currency = 'IQD',
    required this.descriptionAr,
    required this.descriptionEn,
    this.status = 'completed',
    required this.createdAt,
  });

  factory WalletTransactionModel.fromJson(Map<String, dynamic> json) {
    return WalletTransactionModel(
      id: (json['id'] is num) ? (json['id'] as num).toInt() : 0,
      transactionNumber: (json['transaction_number'] ?? '').toString(),
      type: (json['type'] ?? 'credit').toString(),
      category: (json['category'] ?? 'general').toString(),
      amount: (json['amount'] is num) ? (json['amount'] as num).toDouble() : 0.0,
      balanceAfter: (json['balance_after'] is num) ? (json['balance_after'] as num).toDouble() : 0.0,
      currency: (json['currency'] ?? 'IQD').toString(),
      descriptionAr: (json['description_ar'] ?? json['description'] ?? '').toString(),
      descriptionEn: (json['description_en'] ?? json['description'] ?? '').toString(),
      status: (json['status'] ?? 'completed').toString(),
      createdAt: (json['created_at'] ?? '').toString(),
    );
  }
}

class WalletModel {
  final double balance;
  final String currency;
  final int points;
  final List<WalletTransactionModel> transactions;

  const WalletModel({
    required this.balance,
    this.currency = 'IQD',
    this.points = 0,
    required this.transactions,
  });

  factory WalletModel.fromJson(
    Map<String, dynamic> json, {
    List<WalletTransactionModel>? fallbackTransactions,
  }) {
    final rawTxns = json['transactions'] as List?;
    return WalletModel(
      balance: (json['balance'] is num)
          ? (json['balance'] as num).toDouble()
          : ((json['new_balance'] is num) ? (json['new_balance'] as num).toDouble() : 0.0),
      currency: (json['currency'] ?? 'IQD').toString(),
      points: (json['points'] is num) ? (json['points'] as num).toInt() : 0,
      transactions: rawTxns != null
          ? rawTxns
              .whereType<Map<String, dynamic>>()
              .map(WalletTransactionModel.fromJson)
              .toList()
          : (fallbackTransactions ?? const []),
    );
  }
}

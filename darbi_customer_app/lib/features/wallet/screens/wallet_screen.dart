import 'dart:async';
import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/constants/app_colors.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/models/wallet_model.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/network/sse_service.dart';
import '../../../core/widgets/darbi_app_bar.dart';
import '../../../core/widgets/darbi_button.dart';
import '../../../core/widgets/darbi_card.dart';
import '../../../core/widgets/darbi_text_field.dart';
import '../../auth/providers/auth_provider.dart';

class WalletScreen extends ConsumerStatefulWidget {
  final bool showBackButton;

  const WalletScreen({super.key, this.showBackButton = true});

  @override
  ConsumerState<WalletScreen> createState() => _WalletScreenState();
}

class _WalletScreenState extends ConsumerState<WalletScreen> {
  final ApiClient _apiClient = ApiClient();
  WalletModel? _wallet;
  StreamSubscription<SseEvent>? _sseSub;
  bool _isLoading = true;
  String? _errorMessage;

  @override
  void initState() {
    super.initState();
    unawaited(_fetchWallet());
    _sseSub = SseService().events.listen((ev) {
      if (ev.event == 'wallet.updated' && mounted) {
        unawaited(_fetchWallet());
      }
    });
  }

  @override
  void dispose() {
    _sseSub?.cancel();
    super.dispose();
  }

  Future<void> _fetchWallet() async {
    setState(() {
      _isLoading = true;
      _errorMessage = null;
    });
    try {
      final w = await _apiClient.getWallet();
      if (!mounted) return;
      setState(() {
        _wallet = w;
        _isLoading = false;
      });
      await ref.read(authProvider.notifier).refreshProfile();
    } on ApiException catch (e) {
      if (!mounted) return;
      setState(() {
        _isLoading = false;
        _errorMessage = e.message;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _isLoading = false;
        _errorMessage = e.toString();
      });
    }
  }

  void _showTopUpModal() {
    double selectedAmount = 25000.0;
    String selectedGateway = 'zain_cash';
    bool submitting = false;

    showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: AppColors.charcoalBlack,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
      ),
      builder: (ctx) => StatefulBuilder(
        builder: (context, setModalState) {
          return Padding(
            padding: EdgeInsets.fromLTRB(
              20,
              20,
              20,
              MediaQuery.of(context).viewInsets.bottom + 24,
            ),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Center(
                  child: Container(
                    width: 40,
                    height: 4,
                    decoration: BoxDecoration(
                      color: AppColors.greyDark,
                      borderRadius: BorderRadius.circular(2),
                    ),
                  ),
                ),
                const SizedBox(height: 18),
                Text(
                  context.tr('top_up'),
                  style: const TextStyle(
                    color: Colors.white,
                    fontSize: 18,
                    fontWeight: FontWeight.bold,
                  ),
                ),
                const SizedBox(height: 6),
                Text(
                  context.tr('topup_note'),
                  style: const TextStyle(color: AppColors.greyLight, fontSize: 13),
                ),
                const SizedBox(height: 18),
                Row(
                  children: [10000.0, 25000.0, 50000.0, 100000.0].map((amt) {
                    final isSel = selectedAmount == amt;
                    return Expanded(
                      child: GestureDetector(
                        onTap: () => setModalState(() => selectedAmount = amt),
                        child: Container(
                          margin: const EdgeInsets.symmetric(horizontal: 4),
                          padding: const EdgeInsets.symmetric(vertical: 12),
                          decoration: BoxDecoration(
                            color: isSel ? AppColors.primaryGold : AppColors.charcoalCard,
                            borderRadius: BorderRadius.circular(12),
                            border: Border.all(
                              color: isSel ? AppColors.primaryGold : AppColors.charcoalBorder,
                            ),
                          ),
                          child: Center(
                            child: Text(
                              '${amt.toInt() ~/ 1000}K',
                              style: TextStyle(
                                color: isSel ? AppColors.charcoalBlack : Colors.white,
                                fontWeight: FontWeight.bold,
                                fontSize: 13,
                              ),
                            ),
                          ),
                        ),
                      ),
                    );
                  }).toList(),
                ),
                const SizedBox(height: 20),
                _gatewayOption(
                  id: 'zain_cash',
                  title: context.tr('pay_zaincash'),
                  icon: Icons.account_balance_wallet,
                  selected: selectedGateway,
                  onTap: () => setModalState(() => selectedGateway = 'zain_cash'),
                ),
                const SizedBox(height: 8),
                _gatewayOption(
                  id: 'qi_card',
                  title: context.tr('pay_qicard'),
                  icon: Icons.credit_card,
                  selected: selectedGateway,
                  onTap: () => setModalState(() => selectedGateway = 'qi_card'),
                ),
                const SizedBox(height: 22),
                DarbiButton(
                  text: '${context.tr('confirm_topup')} (${selectedAmount.toInt()} ${context.tr('iqd')})',
                  isLoading: submitting,
                  onPressed: () async {
                    final messenger = ScaffoldMessenger.of(context);
                    setModalState(() => submitting = true);
                    try {
                      final updated = await _apiClient.topUpWallet(
                        selectedAmount,
                        selectedGateway,
                        existingTransactions: _wallet?.transactions,
                      );
                      if (ctx.mounted) Navigator.pop(ctx);
                      if (mounted) {
                        setState(() => _wallet = updated);
                        unawaited(_fetchWallet());
                        await ref.read(authProvider.notifier).refreshProfile();
                      }
                    } on ApiException catch (e) {
                      setModalState(() => submitting = false);
                      if (mounted) {
                        messenger.showSnackBar(
                          SnackBar(content: Text(e.message), backgroundColor: AppColors.error),
                        );
                      }
                    }
                  },
                ),
              ],
            ),
          );
        },
      ),
    );
  }

  void _showCouponChecker() {
    final ctrl = TextEditingController();
    showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: AppColors.charcoalBlack,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
      ),
      builder: (ctx) => Padding(
        padding: EdgeInsets.fromLTRB(
          20,
          20,
          20,
          MediaQuery.of(context).viewInsets.bottom + 24,
        ),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(
              context.tr('promo_coupon'),
              style: const TextStyle(color: Colors.white, fontSize: 17, fontWeight: FontWeight.bold),
            ),
            const SizedBox(height: 14),
            DarbiTextField(
              controller: ctrl,
              hintText: context.tr('promo_code_hint'),
            ),
            const SizedBox(height: 16),
            DarbiButton(
              text: context.tr('apply'),
              onPressed: () async {
                final code = ctrl.text.trim();
                if (code.isEmpty) return;
                try {
                  final res = await _apiClient.applyCoupon(code, 10000);
                  if (ctx.mounted) Navigator.pop(ctx);
                  if (mounted) {
                    ScaffoldMessenger.of(context).showSnackBar(
                      SnackBar(
                        content: Text(
                          '${res.code}: -${res.discountAmount.toInt()} ${context.tr('iqd')}',
                        ),
                      ),
                    );
                  }
                } on ApiException catch (e) {
                  if (mounted) {
                    ScaffoldMessenger.of(context).showSnackBar(
                      SnackBar(content: Text(e.message), backgroundColor: AppColors.error),
                    );
                  }
                }
              },
            ),
          ],
        ),
      ),
    );
  }

  Widget _gatewayOption({
    required String id,
    required String title,
    required IconData icon,
    required String selected,
    required VoidCallback onTap,
  }) {
    final isSel = selected == id;
    return GestureDetector(
      onTap: onTap,
      child: Container(
        padding: const EdgeInsets.all(12),
        decoration: BoxDecoration(
          color: isSel ? AppColors.charcoalSurface : AppColors.charcoalCard,
          borderRadius: BorderRadius.circular(14),
          border: Border.all(
            color: isSel ? AppColors.primaryGold : AppColors.charcoalBorder,
            width: isSel ? 2 : 1,
          ),
        ),
        child: Row(
          children: [
            Icon(icon, color: isSel ? AppColors.primaryGold : AppColors.greyLight, size: 22),
            const SizedBox(width: 12),
            Expanded(
              child: Text(
                title,
                style: TextStyle(
                  color: isSel ? AppColors.primaryGold : Colors.white,
                  fontWeight: FontWeight.bold,
                  fontSize: 13,
                ),
              ),
            ),
            if (isSel) const Icon(Icons.check_circle, color: AppColors.primaryGold, size: 20),
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final user = ref.watch(authProvider).user;
    final isAr = context.isAr;

    return Scaffold(
      backgroundColor: AppColors.charcoalBlack,
      appBar: DarbiAppBar(
        title: context.tr('wallet_title'),
        showBackButton: widget.showBackButton,
      ),
      body: SafeArea(
        child: _isLoading
            ? const Center(child: CircularProgressIndicator(color: AppColors.primaryGold))
            : _errorMessage != null
                ? Center(
                    child: Padding(
                      padding: const EdgeInsets.all(24),
                      child: Column(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Text(_errorMessage!,
                              textAlign: TextAlign.center,
                              style: const TextStyle(color: AppColors.error)),
                          const SizedBox(height: 12),
                          ElevatedButton(
                            onPressed: _fetchWallet,
                            child: Text(context.tr('retry')),
                          ),
                        ],
                      ),
                    ),
                  )
                : RefreshIndicator(
                    color: AppColors.primaryGold,
                    backgroundColor: AppColors.charcoalCard,
                    onRefresh: _fetchWallet,
                    child: SingleChildScrollView(
                      physics: const AlwaysScrollableScrollPhysics(),
                      padding: const EdgeInsets.all(20),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Container(
                            width: double.infinity,
                            padding: const EdgeInsets.all(22),
                            decoration: BoxDecoration(
                              gradient: const LinearGradient(
                                colors: [Color(0xFF282828), Color(0xFF141414)],
                                begin: Alignment.topLeft,
                                end: Alignment.bottomRight,
                              ),
                              borderRadius: BorderRadius.circular(24),
                              border: Border.all(
                                color: AppColors.primaryGold.withValues(alpha: 0.5),
                                width: 1.5,
                              ),
                            ),
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Row(
                                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                                  children: [
                                    const Text(
                                      'DARBI WALLET',
                                      style: TextStyle(
                                        color: AppColors.primaryGold,
                                        fontSize: 15,
                                        fontWeight: FontWeight.w900,
                                        letterSpacing: 1.8,
                                      ),
                                    ),
                                    Container(
                                      padding:
                                          const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                                      decoration: BoxDecoration(
                                        color: AppColors.primaryGold.withValues(alpha: 0.2),
                                        borderRadius: BorderRadius.circular(12),
                                      ),
                                      child: Row(
                                        children: [
                                          const Icon(Icons.star,
                                              color: AppColors.primaryGold, size: 14),
                                          const SizedBox(width: 4),
                                          Text(
                                            '${_wallet?.points ?? user?.walletPoints ?? 0} ${context.tr('points')}',
                                            style: const TextStyle(
                                              color: AppColors.primaryGold,
                                              fontSize: 12,
                                              fontWeight: FontWeight.bold,
                                            ),
                                          ),
                                        ],
                                      ),
                                    ),
                                  ],
                                ),
                                const SizedBox(height: 18),
                                Text(
                                  context.tr('available_balance'),
                                  style: const TextStyle(color: AppColors.greyLight, fontSize: 12),
                                ),
                                const SizedBox(height: 4),
                                Row(
                                  children: [
                                    Text(
                                      '${(_wallet?.balance ?? user?.walletBalance ?? 0).toInt()}',
                                      style: const TextStyle(
                                        color: Colors.white,
                                        fontSize: 30,
                                        fontWeight: FontWeight.bold,
                                      ),
                                    ),
                                    const SizedBox(width: 8),
                                    Text(
                                      context.tr('iqd'),
                                      style: const TextStyle(
                                        color: AppColors.primaryGold,
                                        fontSize: 15,
                                        fontWeight: FontWeight.bold,
                                      ),
                                    ),
                                  ],
                                ),
                                if (user != null) ...[
                                  const SizedBox(height: 14),
                                  Text(
                                    '${user.name} • ${user.phone}',
                                    style: const TextStyle(
                                        color: AppColors.greyMedium, fontSize: 12),
                                  ),
                                ],
                              ],
                            ),
                          ),
                          const SizedBox(height: 18),
                          Row(
                            children: [
                              Expanded(
                                child: DarbiButton(
                                  text: context.tr('top_up'),
                                  icon: Icons.add_circle_outline,
                                  onPressed: _showTopUpModal,
                                ),
                              ),
                              const SizedBox(width: 12),
                              Expanded(
                                child: DarbiButton(
                                  text: context.tr('promo_coupon'),
                                  icon: Icons.local_offer_outlined,
                                  isOutlined: true,
                                  onPressed: _showCouponChecker,
                                ),
                              ),
                            ],
                          ),
                          const SizedBox(height: 26),
                          Text(
                            context.tr('transactions_history'),
                            style: const TextStyle(
                              color: Colors.white,
                              fontSize: 17,
                              fontWeight: FontWeight.bold,
                            ),
                          ),
                          const SizedBox(height: 12),
                          if (_wallet == null || _wallet!.transactions.isEmpty)
                            Center(
                              child: Padding(
                                padding: const EdgeInsets.symmetric(vertical: 20),
                                child: Text(
                                  context.tr('no_transactions'),
                                  style: const TextStyle(color: AppColors.greyMedium),
                                ),
                              ),
                            )
                          else
                            ListView.builder(
                              shrinkWrap: true,
                              physics: const NeverScrollableScrollPhysics(),
                              itemCount: _wallet!.transactions.length,
                              itemBuilder: (context, index) {
                                final txn = _wallet!.transactions[index];
                                final isCredit = txn.type == 'credit';
                                final desc = isAr
                                    ? (txn.descriptionAr.isNotEmpty
                                        ? txn.descriptionAr
                                        : txn.descriptionEn)
                                    : (txn.descriptionEn.isNotEmpty
                                        ? txn.descriptionEn
                                        : txn.descriptionAr);
                                return DarbiCard(
                                  margin: const EdgeInsets.only(bottom: 10),
                                  padding: const EdgeInsets.all(14),
                                  child: Row(
                                    children: [
                                      Container(
                                        padding: const EdgeInsets.all(10),
                                        decoration: BoxDecoration(
                                          color: (isCredit ? AppColors.success : AppColors.error)
                                              .withValues(alpha: 0.15),
                                          shape: BoxShape.circle,
                                        ),
                                        child: Icon(
                                          isCredit ? Icons.arrow_downward : Icons.arrow_upward,
                                          color: isCredit ? AppColors.success : AppColors.error,
                                          size: 20,
                                        ),
                                      ),
                                      const SizedBox(width: 12),
                                      Expanded(
                                        child: Column(
                                          crossAxisAlignment: CrossAxisAlignment.start,
                                          children: [
                                            Text(
                                              desc,
                                              style: const TextStyle(
                                                color: Colors.white,
                                                fontSize: 13,
                                                fontWeight: FontWeight.bold,
                                              ),
                                            ),
                                            const SizedBox(height: 3),
                                            Text(
                                              '${txn.transactionNumber} • ${txn.createdAt}',
                                              style: const TextStyle(
                                                  color: AppColors.greyMedium, fontSize: 11),
                                            ),
                                          ],
                                        ),
                                      ),
                                      Text(
                                        '${isCredit ? "+" : "-"}${txn.amount.toInt()} ${context.tr('iqd')}',
                                        style: TextStyle(
                                          color: isCredit ? AppColors.success : Colors.white,
                                          fontWeight: FontWeight.bold,
                                          fontSize: 13,
                                        ),
                                      ),
                                    ],
                                  ),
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

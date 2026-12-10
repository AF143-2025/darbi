import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/constants/app_colors.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/localization/language_provider.dart';
import '../../../core/router/app_router.dart';
import '../../../core/widgets/darbi_app_bar.dart';
import '../../../core/widgets/darbi_button.dart';
import '../../../core/widgets/darbi_card.dart';
import '../../../core/widgets/darbi_text_field.dart';
import '../../auth/providers/auth_provider.dart';

class ProfileScreen extends ConsumerWidget {
  const ProfileScreen({super.key});

  void _openEditProfile(BuildContext context, WidgetRef ref) {
    final user = ref.read(authProvider).user;
    final nameCtrl = TextEditingController(text: user?.name ?? '');
    final emailCtrl = TextEditingController(text: user?.email ?? '');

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
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              context.tr('edit_profile'),
              style: const TextStyle(color: Colors.white, fontSize: 17, fontWeight: FontWeight.bold),
            ),
            const SizedBox(height: 14),
            DarbiTextField(
              controller: nameCtrl,
              labelText: context.tr('full_name_label'),
            ),
            const SizedBox(height: 12),
            DarbiTextField(
              controller: emailCtrl,
              labelText: 'Email',
              keyboardType: TextInputType.emailAddress,
            ),
            const SizedBox(height: 20),
            DarbiButton(
              text: context.tr('save'),
              onPressed: () async {
                if (nameCtrl.text.trim().isEmpty) return;
                final ok = await ref.read(authProvider.notifier).updateProfile(
                      name: nameCtrl.text.trim(),
                      email: emailCtrl.text.trim(),
                    );
                if (ctx.mounted && ok) Navigator.pop(ctx);
              },
            ),
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final authState = ref.watch(authProvider);
    final user = authState.user;
    final langNotifier = ref.read(languageProvider.notifier);
    final isArabic = ref.watch(languageProvider).languageCode == 'ar';

    return Scaffold(
      backgroundColor: AppColors.charcoalBlack,
      appBar: DarbiAppBar(
        title: context.tr('profile_title'),
        showBackButton: false,
      ),
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(20),
          child: Column(
            children: [
              DarbiCard(
                onTap: () => _openEditProfile(context, ref),
                child: Row(
                  children: [
                    const CircleAvatar(
                      radius: 30,
                      backgroundColor: AppColors.charcoalDark,
                      child: Icon(Icons.person, size: 32, color: AppColors.primaryGold),
                    ),
                    const SizedBox(width: 14),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            user?.name.isNotEmpty == true ? user!.name : context.tr('welcome'),
                            style: const TextStyle(
                              color: Colors.white,
                              fontSize: 17,
                              fontWeight: FontWeight.bold,
                            ),
                          ),
                          const SizedBox(height: 4),
                          Text(
                            user?.phone ?? '',
                            style: const TextStyle(color: AppColors.greyLight, fontSize: 13),
                          ),
                          if (user?.email != null && user!.email!.isNotEmpty) ...[
                            const SizedBox(height: 2),
                            Text(
                              user.email!,
                              style: const TextStyle(color: AppColors.greyMedium, fontSize: 11),
                            ),
                          ],
                          const SizedBox(height: 6),
                          Row(
                            children: [
                              const Icon(Icons.star, color: AppColors.primaryGold, size: 14),
                              const SizedBox(width: 4),
                              Text(
                                '${(user?.rating ?? 5.0).toStringAsFixed(2)} • ${user?.walletPoints ?? 0} ${context.tr('points')}',
                                style: const TextStyle(
                                  color: AppColors.primaryGold,
                                  fontSize: 11,
                                  fontWeight: FontWeight.bold,
                                ),
                              ),
                            ],
                          ),
                        ],
                      ),
                    ),
                    const Icon(Icons.edit_outlined, color: AppColors.primaryGold, size: 20),
                  ],
                ),
              ),
              const SizedBox(height: 16),

              // Wallet Summary linking to real WalletScreen
              DarbiCard(
                onTap: () => Navigator.pushNamed(context, AppRouter.wallet),
                border: Border.all(color: AppColors.primaryGold.withValues(alpha: 0.4)),
                child: Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          context.tr('available_balance'),
                          style: const TextStyle(color: AppColors.greyLight, fontSize: 12),
                        ),
                        const SizedBox(height: 4),
                        Text(
                          '${(user?.walletBalance ?? 0).toInt()} ${context.tr('iqd')}',
                          style: const TextStyle(
                            color: AppColors.primaryGold,
                            fontSize: 22,
                            fontWeight: FontWeight.bold,
                          ),
                        ),
                      ],
                    ),
                    const Icon(Icons.account_balance_wallet,
                        color: AppColors.primaryGold, size: 28),
                  ],
                ),
              ),
              const SizedBox(height: 20),

              _buildMenuItem(
                icon: Icons.bookmark_border_rounded,
                title: context.tr('saved_addresses'),
                onTap: () => Navigator.pushNamed(context, AppRouter.addresses),
              ),
              _buildMenuItem(
                icon: Icons.notifications_none_rounded,
                title: context.tr('notifications'),
                onTap: () => Navigator.pushNamed(context, AppRouter.notifications),
              ),
              _buildMenuItem(
                icon: Icons.language_rounded,
                title: context.tr('language'),
                trailing: Container(
                  padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                  decoration: BoxDecoration(
                    color: AppColors.charcoalDark,
                    borderRadius: BorderRadius.circular(8),
                    border: Border.all(color: AppColors.charcoalBorder),
                  ),
                  child: Text(
                    isArabic ? 'العربية' : 'English',
                    style: const TextStyle(
                      color: AppColors.primaryGold,
                      fontSize: 12,
                      fontWeight: FontWeight.bold,
                    ),
                  ),
                ),
                onTap: () => langNotifier.toggleLanguage(),
              ),
              _buildMenuItem(
                icon: Icons.headset_mic_outlined,
                title: context.tr('support'),
                onTap: () => Navigator.pushNamed(context, AppRouter.support),
              ),
              _buildMenuItem(
                icon: Icons.privacy_tip_outlined,
                title: context.tr('privacy'),
                onTap: () {
                  showDialog(
                    context: context,
                    builder: (ctx) => AlertDialog(
                      backgroundColor: AppColors.charcoalCard,
                      title: Text(context.tr('privacy'),
                          style: const TextStyle(color: Colors.white, fontWeight: FontWeight.bold)),
                      content: Text(
                        context.tr('terms_notice'),
                        style: const TextStyle(color: AppColors.greyLight, fontSize: 13),
                      ),
                      actions: [
                        TextButton(
                          onPressed: () => Navigator.pop(ctx),
                          child: Text(context.tr('close'),
                              style: const TextStyle(color: AppColors.primaryGold)),
                        ),
                      ],
                    ),
                  );
                },
              ),
              const SizedBox(height: 14),
              DarbiCard(
                backgroundColor: AppColors.error.withValues(alpha: 0.08),
                border: Border.all(color: AppColors.error.withValues(alpha: 0.3)),
                onTap: () async {
                  await ref.read(authProvider.notifier).logout();
                  if (context.mounted) {
                    Navigator.of(context).pushNamedAndRemoveUntil(
                      AppRouter.login,
                      (route) => false,
                    );
                  }
                },
                child: Row(
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    const Icon(Icons.logout, color: AppColors.error, size: 20),
                    const SizedBox(width: 10),
                    Text(
                      context.tr('logout'),
                      style: const TextStyle(
                        color: AppColors.error,
                        fontSize: 14,
                        fontWeight: FontWeight.bold,
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 20),
              const Text(
                'DARBI Super App v1.0.0',
                style: TextStyle(color: AppColors.greyMedium, fontSize: 11),
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _buildMenuItem({
    required IconData icon,
    required String title,
    Widget? trailing,
    required VoidCallback onTap,
  }) {
    return Container(
      margin: const EdgeInsets.only(bottom: 12),
      child: DarbiCard(
        onTap: onTap,
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
        child: Row(
          children: [
            Icon(icon, color: AppColors.primaryGold, size: 22),
            const SizedBox(width: 14),
            Expanded(
              child: Text(
                title,
                style: const TextStyle(
                  color: Colors.white,
                  fontSize: 14,
                  fontWeight: FontWeight.w600,
                ),
              ),
            ),
            trailing ?? const Icon(Icons.arrow_forward_ios, color: AppColors.greyMedium, size: 14),
          ],
        ),
      ),
    );
  }
}

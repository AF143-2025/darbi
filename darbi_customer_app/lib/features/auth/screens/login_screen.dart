import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/constants/app_colors.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/localization/language_provider.dart';
import '../../../core/widgets/darbi_button.dart';
import '../../../core/widgets/darbi_text_field.dart';
import '../providers/auth_provider.dart';
import 'otp_screen.dart';

class LoginScreen extends ConsumerStatefulWidget {
  const LoginScreen({super.key});

  @override
  ConsumerState<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends ConsumerState<LoginScreen> {
  final _phoneController = TextEditingController();
  final _formKey = GlobalKey<FormState>();

  @override
  void dispose() {
    _phoneController.dispose();
    super.dispose();
  }

  String _normalizeIraqPhone(String raw) {
    final digits = raw.replaceAll(RegExp(r'\D'), '');
    if (digits.startsWith('964')) {
      return '+$digits';
    }
    if (digits.startsWith('0')) {
      return '+964${digits.substring(1)}';
    }
    return '+964$digits';
  }

  Future<void> _submit() async {
    if (!_formKey.currentState!.validate()) return;
    final fullPhone = _normalizeIraqPhone(_phoneController.text.trim());
    final success = await ref.read(authProvider.notifier).sendOtp(fullPhone);
    if (success && mounted) {
      Navigator.of(context).push(
        MaterialPageRoute(
          builder: (_) => OtpScreen(phone: fullPhone),
        ),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final authState = ref.watch(authProvider);
    final isAr = context.isAr;

    return Scaffold(
      backgroundColor: AppColors.charcoalBlack,
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 20),
          child: Form(
            key: _formKey,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    Container(
                      width: 60,
                      height: 60,
                      decoration: BoxDecoration(
                        gradient: AppColors.goldGradient,
                        borderRadius: BorderRadius.circular(16),
                      ),
                      child: const Center(
                        child: Icon(
                          Icons.navigation_rounded,
                          size: 32,
                          color: AppColors.charcoalBlack,
                        ),
                      ),
                    ),
                    OutlinedButton.icon(
                      onPressed: () => ref.read(languageProvider.notifier).toggleLanguage(),
                      style: OutlinedButton.styleFrom(
                        side: const BorderSide(color: AppColors.charcoalBorder),
                        foregroundColor: AppColors.primaryGold,
                        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                      ),
                      icon: const Icon(Icons.language, size: 18),
                      label: Text(isAr ? 'English' : 'العربية'),
                    ),
                  ],
                ),
                const SizedBox(height: 28),
                Text(
                  context.tr('login_title'),
                  style: const TextStyle(
                    color: AppColors.pureWhite,
                    fontSize: 26,
                    fontWeight: FontWeight.bold,
                  ),
                ),
                const SizedBox(height: 10),
                Text(
                  context.tr('login_subtitle'),
                  style: const TextStyle(
                    color: AppColors.greyLight,
                    fontSize: 15,
                    height: 1.5,
                  ),
                ),
                const SizedBox(height: 36),
                Container(
                  padding: const EdgeInsets.all(20),
                  decoration: BoxDecoration(
                    color: AppColors.charcoalCard,
                    borderRadius: BorderRadius.circular(18),
                    border: Border.all(color: AppColors.charcoalBorder),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        context.tr('phone_label'),
                        style: const TextStyle(
                          color: AppColors.greyLight,
                          fontSize: 14,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                      const SizedBox(height: 12),
                      Directionality(
                        textDirection: TextDirection.ltr,
                        child: Row(
                          children: [
                            Container(
                              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 15),
                              decoration: BoxDecoration(
                                color: AppColors.charcoalDark,
                                borderRadius: BorderRadius.circular(12),
                                border: Border.all(color: AppColors.charcoalBorder),
                              ),
                              child: const Row(
                                children: [
                                  Text('🇮🇶', style: TextStyle(fontSize: 18)),
                                  SizedBox(width: 8),
                                  Text(
                                    '+964',
                                    style: TextStyle(
                                      color: AppColors.pureWhite,
                                      fontSize: 15,
                                      fontWeight: FontWeight.bold,
                                    ),
                                  ),
                                ],
                              ),
                            ),
                            const SizedBox(width: 12),
                            Expanded(
                              child: DarbiTextField(
                                controller: _phoneController,
                                hintText: context.tr('phone_hint'),
                                keyboardType: TextInputType.phone,
                                textInputAction: TextInputAction.done,
                                onFieldSubmitted: (_) => _submit(),
                                validator: (val) {
                                  if (val == null || val.trim().isEmpty) {
                                    return context.tr('phone_required');
                                  }
                                  var clean = val.replaceAll(RegExp(r'\D'), '');
                                  if (clean.startsWith('964')) clean = clean.substring(3);
                                  if (clean.startsWith('0')) clean = clean.substring(1);
                                  if (!RegExp(r'^7[3-9][0-9]{8}$').hasMatch(clean)) {
                                    return context.tr('phone_invalid');
                                  }
                                  return null;
                                },
                              ),
                            ),
                          ],
                        ),
                      ),
                    ],
                  ),
                ),
                if (authState.errorMessage != null) ...[
                  const SizedBox(height: 16),
                  Container(
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(
                      color: AppColors.error.withValues(alpha: 0.12),
                      borderRadius: BorderRadius.circular(10),
                      border: Border.all(color: AppColors.error.withValues(alpha: 0.4)),
                    ),
                    child: Row(
                      children: [
                        const Icon(Icons.error_outline, color: AppColors.error, size: 20),
                        const SizedBox(width: 8),
                        Expanded(
                          child: Text(
                            authState.errorMessage!,
                            style: const TextStyle(color: AppColors.error, fontSize: 13),
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
                const SizedBox(height: 36),
                DarbiButton(
                  text: context.tr('send_otp_btn'),
                  isLoading: authState.isLoading,
                  onPressed: _submit,
                ),
                const SizedBox(height: 24),
                Center(
                  child: Text(
                    context.tr('terms_notice'),
                    textAlign: TextAlign.center,
                    style: const TextStyle(
                      color: AppColors.greyMedium,
                      fontSize: 12,
                      height: 1.5,
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

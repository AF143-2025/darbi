import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/constants/app_colors.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/router/app_router.dart';
import '../../../core/widgets/darbi_button.dart';
import '../../../core/widgets/darbi_text_field.dart';
import '../providers/auth_provider.dart';

class OtpScreen extends ConsumerStatefulWidget {
  final String phone;

  const OtpScreen({super.key, required this.phone});

  @override
  ConsumerState<OtpScreen> createState() => _OtpScreenState();
}

class _OtpScreenState extends ConsumerState<OtpScreen> {
  final _otpController = TextEditingController();
  final _nameController = TextEditingController();

  @override
  void dispose() {
    _otpController.dispose();
    _nameController.dispose();
    super.dispose();
  }

  Future<void> _verify() async {
    final otp = _otpController.text.trim();
    if (otp.length != 4) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(context.tr('otp_invalid'))),
      );
      return;
    }

    final success = await ref.read(authProvider.notifier).verifyOtp(
          otp,
          name: _nameController.text.trim(),
        );

    if (success && mounted) {
      Navigator.of(context).pushNamedAndRemoveUntil(
        AppRouter.main,
        (route) => false,
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final authState = ref.watch(authProvider);

    return Scaffold(
      backgroundColor: AppColors.charcoalBlack,
      appBar: AppBar(
        backgroundColor: Colors.transparent,
        elevation: 0,
        leading: IconButton(
          icon: const Icon(Icons.arrow_back, color: AppColors.pureWhite, size: 22),
          onPressed: () => Navigator.pop(context),
        ),
      ),
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 10),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                context.tr('otp_title'),
                style: const TextStyle(
                  color: AppColors.pureWhite,
                  fontSize: 24,
                  fontWeight: FontWeight.bold,
                ),
              ),
              const SizedBox(height: 8),
              RichText(
                text: TextSpan(
                  style: const TextStyle(color: AppColors.greyLight, fontSize: 14),
                  children: [
                    TextSpan(text: context.tr('otp_subtitle')),
                    TextSpan(
                      text: widget.phone,
                      style: const TextStyle(
                        color: AppColors.primaryGold,
                        fontWeight: FontWeight.bold,
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 28),
              Directionality(
                textDirection: TextDirection.ltr,
                child: DarbiTextField(
                  controller: _otpController,
                  hintText: context.tr('otp_hint'),
                  keyboardType: TextInputType.number,
                  maxLength: 4,
                  textInputAction: TextInputAction.next,
                  prefixIcon: const Icon(Icons.lock_outline, color: AppColors.primaryGold),
                ),
              ),
              if (authState.sandboxOtp != null && authState.sandboxOtp!.isNotEmpty) ...[
                const SizedBox(height: 12),
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                  decoration: BoxDecoration(
                    color: AppColors.primaryGold.withValues(alpha: 0.12),
                    borderRadius: BorderRadius.circular(10),
                    border: Border.all(color: AppColors.primaryGold.withValues(alpha: 0.35)),
                  ),
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      const Icon(Icons.developer_mode, color: AppColors.primaryGold, size: 16),
                      const SizedBox(width: 8),
                      Text(
                        'Sandbox OTP: ${authState.sandboxOtp}',
                        style: const TextStyle(
                          color: AppColors.primaryGold,
                          fontSize: 13,
                          fontWeight: FontWeight.bold,
                        ),
                      ),
                    ],
                  ),
                ),
              ],
              const SizedBox(height: 20),
              DarbiTextField(
                controller: _nameController,
                labelText: context.tr('full_name_label'),
                hintText: context.tr('full_name_hint'),
                textInputAction: TextInputAction.done,
                onFieldSubmitted: (_) => _verify(),
                prefixIcon: const Icon(Icons.person_outline, color: AppColors.greyLight),
              ),
              if (authState.errorMessage != null) ...[
                const SizedBox(height: 16),
                Text(
                  authState.errorMessage!,
                  style: const TextStyle(color: AppColors.error, fontSize: 13),
                ),
              ],
              const SizedBox(height: 32),
              DarbiButton(
                text: context.tr('verify_btn'),
                isLoading: authState.isLoading,
                onPressed: _verify,
              ),
              const SizedBox(height: 20),
              Center(
                child: TextButton(
                  onPressed: authState.isLoading
                      ? null
                      : () async {
                          final ok = await ref
                              .read(authProvider.notifier)
                              .sendOtp(widget.phone);
                          if (ok && context.mounted) {
                            ScaffoldMessenger.of(context).showSnackBar(
                              SnackBar(content: Text(context.tr('otp_resent'))),
                            );
                          }
                        },
                  child: Text(
                    context.tr('resend_otp'),
                    style: const TextStyle(
                      color: AppColors.primaryGold,
                      fontSize: 14,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

import 'dart:async';
import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';
import '../../../core/constants/app_colors.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/models/account_models.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/widgets/darbi_app_bar.dart';
import '../../../core/widgets/darbi_badge.dart';
import '../../../core/widgets/darbi_button.dart';
import '../../../core/widgets/darbi_card.dart';
import '../../../core/widgets/darbi_text_field.dart';

class SupportScreen extends StatefulWidget {
  const SupportScreen({super.key});

  @override
  State<SupportScreen> createState() => _SupportScreenState();
}

class _SupportScreenState extends State<SupportScreen> {
  final ApiClient _apiClient = ApiClient();
  final _subjectCtrl = TextEditingController();
  final _descCtrl = TextEditingController();
  List<ComplaintModel> _complaints = [];
  bool _loading = true;
  bool _submitting = false;

  @override
  void initState() {
    super.initState();
    unawaited(_loadComplaints());
  }

  @override
  void dispose() {
    _subjectCtrl.dispose();
    _descCtrl.dispose();
    super.dispose();
  }

  Future<void> _loadComplaints() async {
    setState(() => _loading = true);
    try {
      final list = await _apiClient.getComplaints();
      if (mounted) {
        setState(() {
          _complaints = list;
          _loading = false;
        });
      }
    } catch (_) {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _submitComplaint() async {
    if (_subjectCtrl.text.trim().isEmpty || _descCtrl.text.trim().isEmpty) return;
    setState(() => _submitting = true);
    try {
      await _apiClient.submitComplaint(
        subject: _subjectCtrl.text.trim(),
        description: _descCtrl.text.trim(),
      );
      _subjectCtrl.clear();
      _descCtrl.clear();
      if (mounted) {
        setState(() => _submitting = false);
        await _loadComplaints();
      }
    } on ApiException catch (e) {
      if (mounted) {
        setState(() => _submitting = false);
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(e.message), backgroundColor: AppColors.error),
        );
      }
    }
  }

  Future<void> _launchExternal(Uri uri) async {
    try {
      await launchUrl(uri, mode: LaunchMode.externalApplication);
    } catch (_) {}
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.charcoalBlack,
      appBar: DarbiAppBar(title: context.tr('support')),
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(20),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              DarbiCard(
                child: Column(
                  children: [
                    _supportTile(
                      icon: Icons.chat,
                      color: const Color(0xFF25D366),
                      title: 'WhatsApp',
                      subtitle: '+964 780 000 0000',
                      onTap: () => _launchExternal(Uri.parse('https://wa.me/9647800000000')),
                    ),
                    const Divider(color: AppColors.charcoalBorder, height: 20),
                    _supportTile(
                      icon: Icons.phone,
                      color: AppColors.primaryGold,
                      title: context.tr('call_captain'),
                      subtitle: '+964 780 000 0000',
                      onTap: () => _launchExternal(Uri(scheme: 'tel', path: '+9647800000000')),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 24),
              Text(
                context.tr('report_issue'),
                style: const TextStyle(
                  color: Colors.white,
                  fontSize: 16,
                  fontWeight: FontWeight.bold,
                ),
              ),
              const SizedBox(height: 12),
              DarbiCard(
                child: Column(
                  children: [
                    DarbiTextField(
                      controller: _subjectCtrl,
                      labelText: context.tr('complaint_subject'),
                    ),
                    const SizedBox(height: 12),
                    DarbiTextField(
                      controller: _descCtrl,
                      labelText: context.tr('complaint_desc'),
                      maxLines: 3,
                    ),
                    const SizedBox(height: 16),
                    DarbiButton(
                      text: context.tr('submit_complaint'),
                      isLoading: _submitting,
                      onPressed: _submitComplaint,
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 24),
              Text(
                context.tr('my_complaints'),
                style: const TextStyle(
                  color: Colors.white,
                  fontSize: 16,
                  fontWeight: FontWeight.bold,
                ),
              ),
              const SizedBox(height: 12),
              if (_loading)
                const Center(child: CircularProgressIndicator(color: AppColors.primaryGold))
              else if (_complaints.isEmpty)
                Text(
                  context.tr('no_data'),
                  style: const TextStyle(color: AppColors.greyMedium),
                )
              else
                ..._complaints.map(
                  (c) => DarbiCard(
                    margin: const EdgeInsets.only(bottom: 10),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          mainAxisAlignment: MainAxisAlignment.spaceBetween,
                          children: [
                            Expanded(
                              child: Text(
                                c.subject,
                                style: const TextStyle(
                                  color: Colors.white,
                                  fontWeight: FontWeight.bold,
                                  fontSize: 14,
                                ),
                              ),
                            ),
                            DarbiBadge.status(c.status),
                          ],
                        ),
                        const SizedBox(height: 6),
                        Text(c.description,
                            style: const TextStyle(color: AppColors.greyLight, fontSize: 12)),
                        if (c.resolutionNote != null && c.resolutionNote!.isNotEmpty) ...[
                          const Divider(color: AppColors.charcoalBorder, height: 16),
                          Text(
                            c.resolutionNote!,
                            style: const TextStyle(color: AppColors.primaryGold, fontSize: 12),
                          ),
                        ],
                      ],
                    ),
                  ),
                ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _supportTile({
    required IconData icon,
    required Color color,
    required String title,
    required String subtitle,
    required VoidCallback onTap,
  }) {
    return InkWell(
      onTap: onTap,
      child: Row(
        children: [
          Container(
            padding: const EdgeInsets.all(10),
            decoration: BoxDecoration(color: color.withValues(alpha: 0.15), shape: BoxShape.circle),
            child: Icon(icon, color: color, size: 22),
          ),
          const SizedBox(width: 14),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(title,
                    style: const TextStyle(
                        color: Colors.white, fontWeight: FontWeight.bold, fontSize: 14)),
                const SizedBox(height: 2),
                Text(subtitle, style: const TextStyle(color: AppColors.greyLight, fontSize: 12)),
              ],
            ),
          ),
          const Icon(Icons.arrow_forward_ios, color: AppColors.greyMedium, size: 14),
        ],
      ),
    );
  }
}

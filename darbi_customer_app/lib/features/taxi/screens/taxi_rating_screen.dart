import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/constants/app_colors.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/models/trip_model.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/router/app_router.dart';
import '../../../core/widgets/darbi_button.dart';
import '../../../core/widgets/darbi_text_field.dart';
import '../../auth/providers/auth_provider.dart';
import '../providers/taxi_provider.dart';

class TaxiRatingScreen extends ConsumerStatefulWidget {
  final TripModel trip;

  const TaxiRatingScreen({
    super.key,
    required this.trip,
  });

  @override
  ConsumerState<TaxiRatingScreen> createState() => _TaxiRatingScreenState();
}

class _TaxiRatingScreenState extends ConsumerState<TaxiRatingScreen> {
  final ApiClient _apiClient = ApiClient();
  final _commentController = TextEditingController();
  int _rating = 5;
  int _selectedTip = 0;
  final Set<String> _selectedTags = {};
  bool _isSubmitting = false;

  @override
  void dispose() {
    _commentController.dispose();
    super.dispose();
  }

  Future<void> _submitRating() async {
    if (_isSubmitting) return;
    setState(() => _isSubmitting = true);

    final tagsText = _selectedTags.join(' • ');
    final userComment = _commentController.text.trim();
    final combinedComment = [
      if (tagsText.isNotEmpty) tagsText,
      if (userComment.isNotEmpty) userComment,
    ].join(' — ');

    try {
      await _apiClient.rateTrip(
        widget.trip.id,
        rating: _rating,
        comment: combinedComment.isNotEmpty ? combinedComment : null,
        tipAmount: _selectedTip,
      );
      ref.read(taxiProvider.notifier).clearActiveTrip();
      await ref.read(authProvider.notifier).refreshProfile();
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(context.tr('rating_saved'))),
      );
      Navigator.of(context).pushNamedAndRemoveUntil(
        AppRouter.main,
        (route) => false,
      );
    } on ApiException catch (e) {
      if (!mounted) return;
      setState(() => _isSubmitting = false);
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(e.message), backgroundColor: AppColors.error),
      );
    } catch (e) {
      if (mounted) setState(() => _isSubmitting = false);
    }
  }

  void _openComplaintSheet() {
    final subjectCtrl = TextEditingController();
    final descCtrl = TextEditingController();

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
              context.tr('report_issue'),
              style: const TextStyle(
                color: AppColors.pureWhite,
                fontSize: 17,
                fontWeight: FontWeight.bold,
              ),
            ),
            const SizedBox(height: 14),
            DarbiTextField(
              controller: subjectCtrl,
              labelText: context.tr('complaint_subject'),
            ),
            const SizedBox(height: 12),
            DarbiTextField(
              controller: descCtrl,
              labelText: context.tr('complaint_desc'),
              maxLines: 3,
            ),
            const SizedBox(height: 18),
            DarbiButton(
              text: context.tr('submit_complaint'),
              onPressed: () async {
                if (subjectCtrl.text.trim().isEmpty || descCtrl.text.trim().isEmpty) return;
                try {
                  await _apiClient.submitComplaint(
                    tripId: widget.trip.id,
                    subject: subjectCtrl.text.trim(),
                    description: descCtrl.text.trim(),
                  );
                  if (ctx.mounted) Navigator.pop(ctx);
                  if (mounted) {
                    ScaffoldMessenger.of(context).showSnackBar(
                      SnackBar(content: Text(context.tr('rating_saved'))),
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

  @override
  Widget build(BuildContext context) {
    final feedbackTags = context.isAr
        ? ['قيادة ممتازة وآمنة', 'سيارة نظيفة ومكيفة', 'سلوك راقٍ ومحترم', 'وصول دقيق']
        : ['Safe driving', 'Clean A/C car', 'Polite captain', 'On-time pickup'];

    final captainName = widget.trip.captain?.name ?? '';
    final finalAmount = widget.trip.finalFare ?? widget.trip.fare;

    return Scaffold(
      backgroundColor: AppColors.charcoalBlack,
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 20),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.center,
            children: [
              const SizedBox(height: 12),
              Container(
                width: 72,
                height: 72,
                decoration: BoxDecoration(
                  color: AppColors.primaryGold.withValues(alpha: 0.15),
                  shape: BoxShape.circle,
                  border: Border.all(color: AppColors.primaryGold, width: 2),
                ),
                child: const Icon(Icons.check, color: AppColors.primaryGold, size: 40),
              ),
              const SizedBox(height: 18),
              Text(
                context.tr('arrived_safely'),
                style: const TextStyle(
                  color: AppColors.pureWhite,
                  fontSize: 22,
                  fontWeight: FontWeight.bold,
                ),
              ),
              if (captainName.isNotEmpty) ...[
                const SizedBox(height: 6),
                Text(
                  captainName,
                  style: const TextStyle(color: AppColors.greyLight, fontSize: 14),
                ),
              ],
              const SizedBox(height: 18),
              Container(
                padding: const EdgeInsets.all(16),
                decoration: BoxDecoration(
                  color: AppColors.charcoalCard,
                  borderRadius: BorderRadius.circular(16),
                  border: Border.all(color: AppColors.charcoalBorder),
                ),
                child: Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    Text(context.tr('final_fare'),
                        style: const TextStyle(color: AppColors.greyLight, fontSize: 14)),
                    Text(
                      '${finalAmount.toInt()} ${context.tr('iqd')}',
                      style: const TextStyle(
                        color: AppColors.primaryGold,
                        fontSize: 18,
                        fontWeight: FontWeight.bold,
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 22),
              Text(
                context.tr('how_was_captain'),
                style: const TextStyle(
                  color: AppColors.pureWhite,
                  fontSize: 16,
                  fontWeight: FontWeight.bold,
                ),
              ),
              const SizedBox(height: 10),
              Row(
                mainAxisAlignment: MainAxisAlignment.center,
                children: List.generate(5, (index) {
                  final starIndex = index + 1;
                  return IconButton(
                    iconSize: 38,
                    icon: Icon(
                      starIndex <= _rating ? Icons.star : Icons.star_border,
                      color: AppColors.primaryGold,
                    ),
                    onPressed: () => setState(() => _rating = starIndex),
                  );
                }),
              ),
              const SizedBox(height: 16),
              Wrap(
                spacing: 8,
                runSpacing: 8,
                alignment: WrapAlignment.center,
                children: feedbackTags.map((tag) {
                  final isChosen = _selectedTags.contains(tag);
                  return FilterChip(
                    label: Text(tag),
                    selected: isChosen,
                    selectedColor: AppColors.primaryGold,
                    backgroundColor: AppColors.charcoalCard,
                    labelStyle: TextStyle(
                      color: isChosen ? AppColors.charcoalBlack : AppColors.greyLight,
                      fontWeight: FontWeight.bold,
                      fontSize: 12,
                    ),
                    side: BorderSide(
                      color: isChosen ? AppColors.primaryGold : AppColors.charcoalBorder,
                    ),
                    onSelected: (val) {
                      setState(() {
                        if (val) {
                          _selectedTags.add(tag);
                        } else {
                          _selectedTags.remove(tag);
                        }
                      });
                    },
                  );
                }).toList(),
              ),
              const SizedBox(height: 22),
              Text(
                context.tr('add_tip'),
                style: const TextStyle(color: AppColors.greyLight, fontSize: 14),
              ),
              const SizedBox(height: 10),
              Row(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [0, 1000, 2000, 5000].map((tip) {
                  final isSelected = _selectedTip == tip;
                  return GestureDetector(
                    onTap: () => setState(() => _selectedTip = tip),
                    child: Container(
                      margin: const EdgeInsets.symmetric(horizontal: 5),
                      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                      decoration: BoxDecoration(
                        color: isSelected ? AppColors.primaryGold : AppColors.charcoalCard,
                        borderRadius: BorderRadius.circular(12),
                        border: Border.all(
                          color: isSelected ? AppColors.primaryGold : AppColors.charcoalBorder,
                        ),
                      ),
                      child: Text(
                        tip == 0 ? context.tr('no_tip') : '$tip ${context.tr('iqd')}',
                        style: TextStyle(
                          color: isSelected ? AppColors.charcoalBlack : AppColors.pureWhite,
                          fontWeight: FontWeight.bold,
                          fontSize: 12,
                        ),
                      ),
                    ),
                  );
                }).toList(),
              ),
              const SizedBox(height: 20),
              DarbiTextField(
                controller: _commentController,
                hintText: context.tr('comment_hint'),
                maxLines: 3,
              ),
              const SizedBox(height: 24),
              DarbiButton(
                text: context.tr('submit_rating'),
                isLoading: _isSubmitting,
                onPressed: _submitRating,
              ),
              const SizedBox(height: 12),
              TextButton.icon(
                onPressed: _openComplaintSheet,
                icon: const Icon(Icons.flag_outlined, color: AppColors.greyLight, size: 18),
                label: Text(
                  context.tr('report_issue'),
                  style: const TextStyle(color: AppColors.greyLight),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

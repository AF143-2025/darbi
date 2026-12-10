import 'dart:async';
import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/constants/app_colors.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/router/app_router.dart';
import '../../../core/services/location_service.dart';
import '../../../core/widgets/darbi_app_bar.dart';
import '../../../core/widgets/darbi_button.dart';
import '../../../core/widgets/darbi_card.dart';
import '../../../core/widgets/darbi_text_field.dart';
import '../../auth/providers/auth_provider.dart';

class DeliveryBookingScreen extends ConsumerStatefulWidget {
  const DeliveryBookingScreen({super.key});

  @override
  ConsumerState<DeliveryBookingScreen> createState() => _DeliveryBookingScreenState();
}

class _DeliveryBookingScreenState extends ConsumerState<DeliveryBookingScreen> {
  final ApiClient _apiClient = ApiClient();
  final _formKey = GlobalKey<FormState>();
  final _senderNameController = TextEditingController();
  final _senderPhoneController = TextEditingController();
  final _pickupController = TextEditingController();
  final _recipientNameController = TextEditingController();
  final _recipientPhoneController = TextEditingController();
  final _dropoffController = TextEditingController();
  final _notesController = TextEditingController();

  String _selectedPackageType = 'small_box';
  String _paymentMethod = 'cash_delivery';
  bool _isFragile = false;
  double _pickupLat = LocationService.baghdadCenterLat;
  double _pickupLng = LocationService.baghdadCenterLng;
  final double _dropoffLat = 33.3128;
  final double _dropoffLng = 44.3615;
  double? _estimatedFare;
  bool _isEstimating = false;
  bool _isSubmitting = false;

  @override
  void initState() {
    super.initState();
    final user = ref.read(authProvider).user;
    if (user != null) {
      _senderNameController.text = user.name;
      _senderPhoneController.text = user.phone;
    }
    unawaited(_initPickupAndEstimate());
  }

  Future<void> _initPickupAndEstimate() async {
    final loc = await LocationService.getCurrentLocation();
    if (mounted && loc.hasCoordinates) {
      _pickupLat = loc.lat!;
      _pickupLng = loc.lng!;
    }
    await _fetchEstimate();
  }

  @override
  void dispose() {
    _senderNameController.dispose();
    _senderPhoneController.dispose();
    _pickupController.dispose();
    _recipientNameController.dispose();
    _recipientPhoneController.dispose();
    _dropoffController.dispose();
    _notesController.dispose();
    super.dispose();
  }

  Future<void> _fetchEstimate() async {
    setState(() => _isEstimating = true);
    try {
      final fee = await _apiClient.estimateDelivery(
        packageType: _selectedPackageType,
        isFragile: _isFragile,
        pickupLat: _pickupLat,
        pickupLng: _pickupLng,
        dropoffLat: _dropoffLat,
        dropoffLng: _dropoffLng,
      );
      if (mounted) {
        setState(() {
          _estimatedFare = fee;
          _isEstimating = false;
        });
      }
    } catch (_) {
      if (mounted) {
        setState(() {
          _estimatedFare = null;
          _isEstimating = false;
        });
      }
    }
  }

  Future<void> _submitDelivery() async {
    if (_isSubmitting || !_formKey.currentState!.validate()) return;
    setState(() => _isSubmitting = true);
    try {
      final pkg = await _apiClient.requestDelivery(
        senderName: _senderNameController.text,
        senderPhone: _senderPhoneController.text,
        pickupAddress: _pickupController.text,
        pickupLat: _pickupLat,
        pickupLng: _pickupLng,
        recipientName: _recipientNameController.text,
        recipientPhone: _recipientPhoneController.text,
        dropoffAddress: _dropoffController.text,
        dropoffLat: _dropoffLat,
        dropoffLng: _dropoffLng,
        packageType: _selectedPackageType,
        isFragile: _isFragile,
        paymentMethod: _paymentMethod,
        notes: _notesController.text,
      );
      if (!mounted) return;
      setState(() => _isSubmitting = false);
      showDialog(
        context: context,
        builder: (ctx) => AlertDialog(
          backgroundColor: AppColors.charcoalCard,
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
          title: Row(
            children: [
              const Icon(Icons.check_circle, color: AppColors.primaryGold),
              const SizedBox(width: 8),
              Text(context.tr('order_confirmed'),
                  style: const TextStyle(color: Colors.white, fontSize: 16)),
            ],
          ),
          content: Text(
            pkg.trackingNumber,
            style: const TextStyle(color: AppColors.greyLight, fontSize: 14),
          ),
          actions: [
            ElevatedButton(
              onPressed: () {
                Navigator.pop(ctx);
                Navigator.of(context).pushNamedAndRemoveUntil(
                  AppRouter.main,
                  (route) => false,
                );
              },
              child: Text(context.tr('back_home')),
            ),
          ],
        ),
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

  String? _requiredField(String? v) {
    if (v == null || v.trim().isEmpty) return context.tr('phone_required');
    return null;
  }

  @override
  Widget build(BuildContext context) {
    final isAr = context.isAr;
    final packageTypes = [
      {
        'id': 'documents',
        'name': isAr ? 'مستندات وأوراق' : 'Documents',
        'icon': Icons.description_outlined,
      },
      {
        'id': 'small_box',
        'name': isAr ? 'طرد صغير (1-3 كغم)' : 'Small Box (1-3 kg)',
        'icon': Icons.inventory_2_outlined,
      },
      {
        'id': 'medium_box',
        'name': isAr ? 'طرد متوسط (3-10 كغم)' : 'Medium Box (3-10 kg)',
        'icon': Icons.all_inbox_outlined,
      },
      {
        'id': 'large_cargo',
        'name': isAr ? 'كرتون كبير (10-25 كغم)' : 'Large Cargo (10-25 kg)',
        'icon': Icons.local_shipping_outlined,
      },
    ];

    return Scaffold(
      backgroundColor: AppColors.charcoalBlack,
      appBar: DarbiAppBar(title: context.tr('delivery_app_title')),
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(20),
          child: Form(
            key: _formKey,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                DarbiCard(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      DarbiTextField(
                        controller: _pickupController,
                        labelText: context.tr('pickup_location'),
                        validator: _requiredField,
                        prefixIcon: const Icon(Icons.location_on, color: Color(0xFF10B981)),
                      ),
                      const SizedBox(height: 10),
                      Row(
                        children: [
                          Expanded(
                            child: DarbiTextField(
                              controller: _senderNameController,
                              labelText: context.tr('full_name_label'),
                              validator: _requiredField,
                            ),
                          ),
                          const SizedBox(width: 10),
                          Expanded(
                            child: DarbiTextField(
                              controller: _senderPhoneController,
                              labelText: context.tr('phone_label'),
                              keyboardType: TextInputType.phone,
                              validator: _requiredField,
                            ),
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 14),
                DarbiCard(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      DarbiTextField(
                        controller: _dropoffController,
                        labelText: context.tr('dropoff_location'),
                        validator: _requiredField,
                        prefixIcon: const Icon(Icons.location_on, color: AppColors.primaryGold),
                      ),
                      const SizedBox(height: 10),
                      Row(
                        children: [
                          Expanded(
                            child: DarbiTextField(
                              controller: _recipientNameController,
                              labelText: context.tr('full_name_label'),
                              validator: _requiredField,
                            ),
                          ),
                          const SizedBox(width: 10),
                          Expanded(
                            child: DarbiTextField(
                              controller: _recipientPhoneController,
                              labelText: context.tr('phone_label'),
                              keyboardType: TextInputType.phone,
                              validator: _requiredField,
                            ),
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 16),
                Column(
                  children: packageTypes.map((pkg) {
                    final isSelected = _selectedPackageType == pkg['id'];
                    return GestureDetector(
                      onTap: () {
                        setState(() => _selectedPackageType = pkg['id'] as String);
                        unawaited(_fetchEstimate());
                      },
                      child: Container(
                        margin: const EdgeInsets.only(bottom: 8),
                        padding: const EdgeInsets.all(12),
                        decoration: BoxDecoration(
                          color: isSelected ? AppColors.charcoalSurface : AppColors.charcoalCard,
                          borderRadius: BorderRadius.circular(14),
                          border: Border.all(
                            color: isSelected ? AppColors.primaryGold : AppColors.charcoalBorder,
                            width: isSelected ? 2 : 1,
                          ),
                        ),
                        child: Row(
                          children: [
                            Icon(pkg['icon'] as IconData,
                                color: isSelected ? AppColors.primaryGold : AppColors.greyLight,
                                size: 22),
                            const SizedBox(width: 12),
                            Expanded(
                              child: Text(
                                pkg['name'] as String,
                                style: TextStyle(
                                  color: isSelected ? AppColors.primaryGold : Colors.white,
                                  fontWeight: FontWeight.bold,
                                  fontSize: 13,
                                ),
                              ),
                            ),
                          ],
                        ),
                      ),
                    );
                  }).toList(),
                ),
                const SizedBox(height: 8),
                DarbiCard(
                  child: Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Row(
                        children: [
                          const Icon(Icons.warning_amber_rounded,
                              color: AppColors.warning, size: 22),
                          const SizedBox(width: 10),
                          Text(
                            isAr ? 'طرد قابل للكسر' : 'Fragile Item',
                            style: const TextStyle(
                                color: Colors.white, fontWeight: FontWeight.bold, fontSize: 13),
                          ),
                        ],
                      ),
                      Switch(
                        value: _isFragile,
                        activeThumbColor: AppColors.primaryGold,
                        onChanged: (val) {
                          setState(() => _isFragile = val);
                          unawaited(_fetchEstimate());
                        },
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 12),
                DarbiTextField(
                  controller: _notesController,
                  hintText: context.tr('comment_hint'),
                  maxLines: 2,
                ),
                const SizedBox(height: 12),
                DarbiCard(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        context.tr('payment_method'),
                        style: const TextStyle(
                          color: Colors.white,
                          fontWeight: FontWeight.bold,
                          fontSize: 13,
                        ),
                      ),
                      RadioGroup<String>(
                        groupValue: _paymentMethod,
                        onChanged: (v) =>
                            setState(() => _paymentMethod = v ?? _paymentMethod),
                        child: Column(
                          children: [
                            RadioListTile<String>(
                              dense: true,
                              contentPadding: EdgeInsets.zero,
                              value: 'cash_delivery',
                              activeColor: AppColors.primaryGold,
                              title: Text(context.tr('pay_cash'),
                                  style: const TextStyle(
                                      color: Colors.white, fontSize: 13)),
                            ),
                            RadioListTile<String>(
                              dense: true,
                              contentPadding: EdgeInsets.zero,
                              value: 'wallet',
                              activeColor: AppColors.primaryGold,
                              title: Text(context.tr('pay_wallet'),
                                  style: const TextStyle(
                                      color: Colors.white, fontSize: 13)),
                            ),
                          ],
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 16),
                if (_isEstimating)
                  const Center(child: CircularProgressIndicator(color: AppColors.primaryGold))
                else if (_estimatedFare != null)
                  Container(
                    padding: const EdgeInsets.all(14),
                    decoration: BoxDecoration(
                      gradient: AppColors.goldGradient,
                      borderRadius: BorderRadius.circular(14),
                    ),
                    child: Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Text(
                          context.tr('delivery_fee'),
                          style: const TextStyle(
                              color: AppColors.charcoalBlack, fontWeight: FontWeight.bold),
                        ),
                        Text(
                          '${_estimatedFare!.toInt()} ${context.tr('iqd')}',
                          style: const TextStyle(
                            color: AppColors.charcoalBlack,
                            fontSize: 18,
                            fontWeight: FontWeight.w900,
                          ),
                        ),
                      ],
                    ),
                  ),
                const SizedBox(height: 20),
                DarbiButton(
                  text: context.tr('send_package'),
                  isLoading: _isSubmitting,
                  onPressed: _submitDelivery,
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

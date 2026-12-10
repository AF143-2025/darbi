import 'dart:async';
import 'package:material_ui/material_ui.dart';
import '../../../core/constants/app_colors.dart';
import '../../../core/localization/app_localizations.dart';
import '../../../core/models/account_models.dart';
import '../../../core/models/map_models.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/services/location_service.dart';
import '../../../core/widgets/darbi_app_bar.dart';
import '../../../core/widgets/darbi_button.dart';
import '../../../core/widgets/darbi_card.dart';
import '../../../core/widgets/darbi_text_field.dart';

class SavedAddressesScreen extends StatefulWidget {
  const SavedAddressesScreen({super.key});

  @override
  State<SavedAddressesScreen> createState() => _SavedAddressesScreenState();
}

class _SavedAddressesScreenState extends State<SavedAddressesScreen> {
  final ApiClient _apiClient = ApiClient();
  List<SavedAddressModel> _addresses = [];
  bool _loading = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    unawaited(_load());
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final list = await _apiClient.getAddresses();
      if (mounted) {
        setState(() {
          _addresses = list;
          _loading = false;
        });
      }
    } on ApiException catch (e) {
      if (mounted) {
        setState(() {
          _loading = false;
          _error = e.message;
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _loading = false;
          _error = e.toString();
        });
      }
    }
  }

  Future<void> _delete(int id) async {
    try {
      await _apiClient.deleteAddress(id);
      await _load();
    } on ApiException catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text(e.message), backgroundColor: AppColors.error),
        );
      }
    }
  }

  void _openAddSheet() {
    final labelCtrl = TextEditingController();
    final addressCtrl = TextEditingController();
    double lat = LocationService.baghdadCenterLat;
    double lng = LocationService.baghdadCenterLng;
    String selectedType = 'home';
    List<PlaceSuggestionModel> suggestions = [];
    bool saving = false;
    final isAr = context.isAr;

    showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: AppColors.charcoalBlack,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
      ),
      builder: (ctx) => StatefulBuilder(
        builder: (context, setModalState) => Padding(
          padding: EdgeInsets.fromLTRB(
            20,
            20,
            20,
            MediaQuery.of(context).viewInsets.bottom + 24,
          ),
          child: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  context.tr('add_address'),
                  style: const TextStyle(
                    color: Colors.white,
                    fontSize: 17,
                    fontWeight: FontWeight.bold,
                  ),
                ),
                const SizedBox(height: 12),
                Wrap(
                  spacing: 8,
                  children: [
                    ('home', isAr ? 'المنزل' : 'Home'),
                    ('work', isAr ? 'العمل' : 'Work'),
                    ('other', isAr ? 'أخرى' : 'Other'),
                  ].map((entry) {
                    final sel = selectedType == entry.$1;
                    return ChoiceChip(
                      label: Text(entry.$2),
                      selected: sel,
                      selectedColor: AppColors.primaryGold,
                      backgroundColor: AppColors.charcoalCard,
                      labelStyle: TextStyle(
                        color: sel ? AppColors.charcoalBlack : AppColors.greyLight,
                        fontWeight: FontWeight.bold,
                        fontSize: 12,
                      ),
                      onSelected: (_) => setModalState(() => selectedType = entry.$1),
                    );
                  }).toList(),
                ),
                const SizedBox(height: 12),
                DarbiTextField(
                  controller: labelCtrl,
                  labelText: context.tr('address_label'),
                ),
                const SizedBox(height: 12),
                DarbiTextField(
                  controller: addressCtrl,
                  labelText: context.tr('address_text'),
                  hintText: context.tr('search_place_hint'),
                  onChanged: (q) async {
                    if (q.trim().length < 2) return;
                    try {
                      final res = await _apiClient.searchPlaces(q.trim());
                      if (ctx.mounted) setModalState(() => suggestions = res);
                    } catch (_) {}
                  },
                ),
                if (suggestions.isNotEmpty)
                  ...suggestions.take(3).map(
                        (p) => ListTile(
                          dense: true,
                          leading: const Icon(Icons.location_on, color: AppColors.primaryGold),
                          title: Text(p.shortName,
                              style: const TextStyle(color: Colors.white, fontSize: 13)),
                          onTap: () {
                            addressCtrl.text = p.displayName;
                            lat = p.lat;
                            lng = p.lng;
                            setModalState(() => suggestions = []);
                          },
                        ),
                      ),
                const SizedBox(height: 16),
                DarbiButton(
                  text: context.tr('save'),
                  isLoading: saving,
                  onPressed: () async {
                    if (labelCtrl.text.trim().isEmpty || addressCtrl.text.trim().isEmpty) return;
                    final messenger = ScaffoldMessenger.of(context);
                    setModalState(() => saving = true);
                    try {
                      await _apiClient.createAddress(
                        label: labelCtrl.text.trim(),
                        type: selectedType,
                        address: addressCtrl.text.trim(),
                        lat: lat,
                        lng: lng,
                      );
                      if (ctx.mounted) Navigator.pop(ctx);
                      await _load();
                    } on ApiException catch (e) {
                      setModalState(() => saving = false);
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
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.charcoalBlack,
      appBar: DarbiAppBar(title: context.tr('saved_addresses')),
      body: SafeArea(
        child: _loading
            ? const Center(child: CircularProgressIndicator(color: AppColors.primaryGold))
            : _error != null
                ? Center(
                    child: Column(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Text(_error!, style: const TextStyle(color: AppColors.error)),
                        const SizedBox(height: 12),
                        ElevatedButton(onPressed: _load, child: Text(context.tr('retry'))),
                      ],
                    ),
                  )
                : _addresses.isEmpty
                    ? Center(
                        child: Text(
                          context.tr('no_data'),
                          style: const TextStyle(color: AppColors.greyMedium),
                        ),
                      )
                    : ListView.builder(
                        padding: const EdgeInsets.all(20),
                        itemCount: _addresses.length,
                        itemBuilder: (context, index) {
                          final addr = _addresses[index];
                          return DarbiCard(
                            margin: const EdgeInsets.only(bottom: 12),
                            child: Row(
                              children: [
                                Container(
                                  padding: const EdgeInsets.all(10),
                                  decoration: BoxDecoration(
                                    color: AppColors.primaryGold.withValues(alpha: 0.15),
                                    shape: BoxShape.circle,
                                  ),
                                  child: const Icon(Icons.bookmark,
                                      color: AppColors.primaryGold, size: 22),
                                ),
                                const SizedBox(width: 14),
                                Expanded(
                                  child: Column(
                                    crossAxisAlignment: CrossAxisAlignment.start,
                                    children: [
                                      Text(addr.label,
                                          style: const TextStyle(
                                              color: Colors.white,
                                              fontWeight: FontWeight.bold,
                                              fontSize: 14)),
                                      const SizedBox(height: 4),
                                      Text(addr.address,
                                          style: const TextStyle(
                                              color: AppColors.greyLight, fontSize: 12)),
                                    ],
                                  ),
                                ),
                                IconButton(
                                  icon: const Icon(Icons.delete_outline,
                                      color: AppColors.error, size: 20),
                                  onPressed: () => _delete(addr.id),
                                ),
                              ],
                            ),
                          );
                        },
                      ),
      ),
      floatingActionButton: FloatingActionButton(
        backgroundColor: AppColors.primaryGold,
        onPressed: _openAddSheet,
        child: const Icon(Icons.add, color: AppColors.charcoalBlack),
      ),
    );
  }
}

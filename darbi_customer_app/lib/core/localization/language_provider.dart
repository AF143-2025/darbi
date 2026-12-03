import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:shared_preferences/shared_preferences.dart';
import '../network/api_client.dart';

final languageProvider = StateNotifierProvider<LanguageNotifier, Locale>((ref) {
  return LanguageNotifier();
});

class LanguageNotifier extends StateNotifier<Locale> {
  LanguageNotifier() : super(const Locale('ar')) {
    _loadSavedLanguage();
  }

  Future<void> _loadSavedLanguage() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      final code = prefs.getString('user_locale') ?? 'ar';
      final normalized = code == 'en' ? 'en' : 'ar';
      state = Locale(normalized);
      ApiClient().setLocale(normalized);
    } catch (_) {}
  }

  Future<void> setLanguage(String code) async {
    final normalized = code == 'en' ? 'en' : 'ar';
    state = Locale(normalized);
    ApiClient().setLocale(normalized);
    try {
      final prefs = await SharedPreferences.getInstance();
      await prefs.setString('user_locale', normalized);
    } catch (_) {}
  }

  void toggleLanguage() {
    setLanguage(state.languageCode == 'ar' ? 'en' : 'ar');
  }

  bool get isArabic => state.languageCode == 'ar';
}

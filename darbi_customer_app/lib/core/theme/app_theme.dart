import 'package:material_ui/material_ui.dart';
import 'package:google_fonts/google_fonts.dart';
import '../constants/app_colors.dart';

/// DARBI's original visual identity (pre-polish commit ddb41c1), restored:
/// charcoal/gold palette, dark theme as the app's primary look with the
/// original light theme kept alongside, original component shapes
/// (14px-radius buttons/inputs, flat centred app bar, fixed bottom nav).
///
/// The only deliberate improvements over the original are typography and
/// arrangement: an explicit IBM Plex Sans Arabic type scale with
/// Arabic-readable line heights (the original `copyWith` styles dropped
/// font sizes entirely), and consistent bottom-nav label sizing so labels
/// no longer jump when the selected tab changes. Colours, shapes and
/// component styling are the original ones; the component themes added by
/// the later polish pass (snack bar, dialog, bottom sheet, chip, divider,
/// progress indicator, text selection, list tile) were removed so those
/// components render as they originally did.
class AppTheme {
  /// Original colours/weights, with explicit sizes and line heights.
  /// Built on the Google Fonts text theme so every style keeps the
  /// IBM Plex Sans Arabic family.
  static TextTheme _textTheme({
    required Brightness brightness,
    required Color heading,
    required Color body,
    required Color muted,
  }) {
    final base = GoogleFonts.ibmPlexSansArabicTextTheme(
      brightness == Brightness.dark
          ? ThemeData.dark().textTheme
          : ThemeData.light().textTheme,
    );
    return base.copyWith(
      displayLarge: base.displayLarge?.copyWith(
        color: heading,
        fontSize: 32,
        height: 1.35,
        fontWeight: FontWeight.bold,
      ),
      displayMedium: base.displayMedium?.copyWith(
        color: heading,
        fontSize: 28,
        height: 1.35,
        fontWeight: FontWeight.bold,
      ),
      displaySmall: base.displaySmall?.copyWith(
        color: heading,
        fontSize: 24,
        height: 1.35,
        fontWeight: FontWeight.bold,
      ),
      headlineLarge: base.headlineLarge?.copyWith(
        color: heading,
        fontSize: 24,
        height: 1.4,
        fontWeight: FontWeight.bold,
      ),
      headlineMedium: base.headlineMedium?.copyWith(
        color: heading,
        fontSize: 20,
        height: 1.4,
        fontWeight: FontWeight.w700,
      ),
      headlineSmall: base.headlineSmall?.copyWith(
        color: heading,
        fontSize: 18,
        height: 1.4,
        fontWeight: FontWeight.w700,
      ),
      titleLarge: base.titleLarge?.copyWith(
        color: heading,
        fontSize: 18,
        height: 1.4,
        fontWeight: FontWeight.w600,
      ),
      titleMedium: base.titleMedium?.copyWith(
        color: heading,
        fontSize: 16,
        height: 1.45,
        fontWeight: FontWeight.w500,
      ),
      titleSmall: base.titleSmall?.copyWith(
        color: heading,
        fontSize: 14,
        height: 1.45,
        fontWeight: FontWeight.w600,
      ),
      bodyLarge: base.bodyLarge?.copyWith(
        color: body,
        fontSize: 16,
        height: 1.55,
      ),
      bodyMedium: base.bodyMedium?.copyWith(
        color: muted,
        fontSize: 14,
        height: 1.55,
      ),
      bodySmall: base.bodySmall?.copyWith(
        color: muted,
        fontSize: 12.5,
        height: 1.5,
      ),
      labelLarge: base.labelLarge?.copyWith(
        color: heading,
        fontSize: 14,
        height: 1.4,
        fontWeight: FontWeight.w600,
      ),
      labelMedium: base.labelMedium?.copyWith(
        color: muted,
        fontSize: 12,
        height: 1.4,
        fontWeight: FontWeight.w500,
      ),
      labelSmall: base.labelSmall?.copyWith(
        color: muted,
        fontSize: 11.5,
        height: 1.4,
        fontWeight: FontWeight.w500,
      ),
    );
  }

  static ThemeData get darkTheme {
    return ThemeData(
      brightness: Brightness.dark,
      scaffoldBackgroundColor: AppColors.charcoalBlack,
      primaryColor: AppColors.primaryGold,
      colorScheme: const ColorScheme.dark(
        primary: AppColors.primaryGold,
        secondary: AppColors.primaryGoldLight,
        surface: AppColors.charcoalCard,
        surfaceContainerHighest: AppColors.charcoalBorder,
        error: AppColors.error,
        onPrimary: AppColors.charcoalBlack,
        onSecondary: AppColors.charcoalBlack,
        onSurface: AppColors.pureWhite,
      ),
      fontFamily: GoogleFonts.ibmPlexSansArabic().fontFamily,
      textTheme: _textTheme(
        brightness: Brightness.dark,
        heading: AppColors.pureWhite,
        body: AppColors.pureWhite,
        muted: AppColors.greyLight,
      ),
      appBarTheme: const AppBarTheme(
        backgroundColor: AppColors.charcoalBlack,
        elevation: 0,
        centerTitle: true,
        iconTheme: IconThemeData(color: AppColors.pureWhite),
        titleTextStyle: TextStyle(
          color: AppColors.pureWhite,
          fontSize: 18,
          height: 1.35,
          fontWeight: FontWeight.bold,
        ),
      ),
      elevatedButtonTheme: ElevatedButtonThemeData(
        style: ElevatedButton.styleFrom(
          backgroundColor: AppColors.primaryGold,
          foregroundColor: AppColors.charcoalBlack,
          elevation: 2,
          padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 14),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(14),
          ),
          textStyle: const TextStyle(
            fontSize: 16,
            height: 1.35,
            fontWeight: FontWeight.bold,
          ),
        ),
      ),
      outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(
          foregroundColor: AppColors.primaryGold,
          side: const BorderSide(color: AppColors.primaryGold, width: 1.5),
          padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 14),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(14),
          ),
          textStyle: const TextStyle(
            fontSize: 16,
            height: 1.35,
            fontWeight: FontWeight.bold,
          ),
        ),
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: AppColors.charcoalCard,
        contentPadding: const EdgeInsets.symmetric(
          horizontal: 18,
          vertical: 16,
        ),
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: const BorderSide(color: AppColors.charcoalBorder),
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: const BorderSide(color: AppColors.charcoalBorder),
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: const BorderSide(color: AppColors.primaryGold, width: 2),
        ),
        errorBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: const BorderSide(color: AppColors.error),
        ),
        hintStyle: const TextStyle(
          color: AppColors.greyMedium,
          fontSize: 14,
          height: 1.45,
        ),
        labelStyle: const TextStyle(
          color: AppColors.greyLight,
          fontSize: 14,
          height: 1.45,
        ),
      ),
      bottomNavigationBarTheme: const BottomNavigationBarThemeData(
        backgroundColor: AppColors.charcoalDark,
        selectedItemColor: AppColors.primaryGold,
        unselectedItemColor: AppColors.greyMedium,
        type: BottomNavigationBarType.fixed,
        elevation: 8,
        selectedLabelStyle: TextStyle(
          fontSize: 12.5,
          height: 1.35,
          fontWeight: FontWeight.w600,
        ),
        unselectedLabelStyle: TextStyle(fontSize: 12.5, height: 1.35),
      ),
    );
  }

  static ThemeData get lightTheme {
    return ThemeData(
      brightness: Brightness.light,
      scaffoldBackgroundColor: AppColors.offWhite,
      primaryColor: AppColors.primaryGold,
      colorScheme: const ColorScheme.light(
        primary: AppColors.primaryGold,
        secondary: AppColors.charcoalBlack,
        surface: AppColors.pureWhite,
        error: AppColors.error,
        onPrimary: AppColors.charcoalBlack,
        onSurface: AppColors.charcoalBlack,
      ),
      fontFamily: GoogleFonts.ibmPlexSansArabic().fontFamily,
      textTheme: _textTheme(
        brightness: Brightness.light,
        heading: AppColors.charcoalBlack,
        body: AppColors.charcoalBlack,
        muted: AppColors.greyDark,
      ),
      appBarTheme: const AppBarTheme(
        backgroundColor: AppColors.pureWhite,
        elevation: 0,
        centerTitle: true,
        iconTheme: IconThemeData(color: AppColors.charcoalBlack),
        titleTextStyle: TextStyle(
          color: AppColors.charcoalBlack,
          fontSize: 18,
          height: 1.35,
          fontWeight: FontWeight.bold,
        ),
      ),
      elevatedButtonTheme: ElevatedButtonThemeData(
        style: ElevatedButton.styleFrom(
          backgroundColor: AppColors.primaryGold,
          foregroundColor: AppColors.charcoalBlack,
          elevation: 2,
          padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 14),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(14),
          ),
          textStyle: const TextStyle(
            fontSize: 16,
            height: 1.35,
            fontWeight: FontWeight.bold,
          ),
        ),
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: AppColors.pureWhite,
        contentPadding: const EdgeInsets.symmetric(
          horizontal: 18,
          vertical: 16,
        ),
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: const BorderSide(color: AppColors.greyLight),
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: const BorderSide(color: AppColors.greyLight),
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: const BorderSide(color: AppColors.primaryGold, width: 2),
        ),
        hintStyle: const TextStyle(
          color: AppColors.greyMedium,
          fontSize: 14,
          height: 1.45,
        ),
      ),
      bottomNavigationBarTheme: const BottomNavigationBarThemeData(
        backgroundColor: AppColors.pureWhite,
        selectedItemColor: AppColors.primaryGoldDark,
        unselectedItemColor: AppColors.greyDark,
        type: BottomNavigationBarType.fixed,
        elevation: 8,
        selectedLabelStyle: TextStyle(
          fontSize: 12.5,
          height: 1.35,
          fontWeight: FontWeight.w600,
        ),
        unselectedLabelStyle: TextStyle(fontSize: 12.5, height: 1.35),
      ),
    );
  }
}

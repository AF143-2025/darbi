import 'package:material_ui/material_ui.dart';

class AppColors {
  // Brand Identity Primary Colors
  static const Color primaryGold = Color(0xFFE9B832);
  static const Color primaryGoldLight = Color(0xFFF3D06D);
  static const Color primaryGoldDark = Color(0xFFB88E18);

  static const Color charcoalBlack = Color(0xFF171717);
  static const Color charcoalDark = Color(0xFF101010);
  static const Color charcoalCard = Color(0xFF232323);
  static const Color charcoalBorder = Color(0xFF2E2E2E);
  static const Color charcoalSurface = Color(0xFF1E1E1E);

  static const Color pureWhite = Color(0xFFFFFFFF);
  static const Color offWhite = Color(0xFFF8F9FA);
  static const Color greyLight = Color(0xFFE5E7EB);
  static const Color greyMedium = Color(0xFF9CA3AF);
  static const Color greyDark = Color(0xFF4B5563);

  // Status & Utility Colors
  static const Color success = Color(0xFF10B981);
  static const Color error = Color(0xFFEF4444);
  static const Color warning = Color(0xFFF59E0B);
  static const Color info = Color(0xFF3B82F6);

  // Service Brand Color Accents
  static const Color taxiAccent = Color(0xFFE9B832);
  static const Color foodAccent = Color(0xFFFF6B4A);
  static const Color marketAccent = Color(0xFF10B981);
  static const Color deliveryAccent = Color(0xFF6366F1);

  // Gradients
  static const LinearGradient goldGradient = LinearGradient(
    colors: [Color(0xFFF3D06D), Color(0xFFE9B832), Color(0xFFC7951B)],
    begin: Alignment.topLeft,
    end: Alignment.bottomRight,
  );

  static const LinearGradient darkCardGradient = LinearGradient(
    colors: [Color(0xFF262626), Color(0xFF1A1A1A)],
    begin: Alignment.topLeft,
    end: Alignment.bottomRight,
  );

  static const LinearGradient luxuryBlackGradient = LinearGradient(
    colors: [Color(0xFF212121), Color(0xFF141414)],
    begin: Alignment.topCenter,
    end: Alignment.bottomCenter,
  );
}

import 'package:material_ui/material_ui.dart';
import '../../features/auth/screens/splash_screen.dart';
import '../../features/auth/screens/login_screen.dart';
import '../../features/auth/screens/onboarding_screen.dart';
import '../../features/home/screens/main_navigation_screen.dart';
import '../../features/taxi/screens/taxi_booking_screen.dart';
import '../../features/food/screens/food_home_screen.dart';
import '../../features/market/screens/market_home_screen.dart';
import '../../features/delivery/screens/delivery_booking_screen.dart';
import '../../features/wallet/screens/wallet_screen.dart';
import '../../features/profile/screens/saved_addresses_screen.dart';
import '../../features/profile/screens/notifications_screen.dart';
import '../../features/profile/screens/support_screen.dart';

class AppRouter {
  static const String splash = '/';
  static const String onboarding = '/onboarding';
  static const String login = '/login';
  static const String main = '/main';
  static const String taxi = '/taxi';
  static const String food = '/food';
  static const String market = '/market';
  static const String delivery = '/delivery';
  static const String wallet = '/wallet';
  static const String addresses = '/addresses';
  static const String notifications = '/notifications';
  static const String support = '/support';

  static Route<dynamic> generateRoute(RouteSettings settings) {
    switch (settings.name) {
      case splash:
        return MaterialPageRoute(builder: (_) => const SplashScreen());
      case onboarding:
        return MaterialPageRoute(builder: (_) => const OnboardingScreen());
      case login:
        return MaterialPageRoute(builder: (_) => const LoginScreen());
      case main:
        return MaterialPageRoute(builder: (_) => const MainNavigationScreen());
      case taxi:
        return MaterialPageRoute(builder: (_) => const TaxiBookingScreen());
      case food:
        return MaterialPageRoute(builder: (_) => const FoodHomeScreen());
      case market:
        return MaterialPageRoute(builder: (_) => const MarketHomeScreen());
      case delivery:
        return MaterialPageRoute(builder: (_) => const DeliveryBookingScreen());
      case wallet:
        return MaterialPageRoute(builder: (_) => const WalletScreen());
      case addresses:
        return MaterialPageRoute(builder: (_) => const SavedAddressesScreen());
      case notifications:
        return MaterialPageRoute(builder: (_) => const NotificationsScreen());
      case support:
        return MaterialPageRoute(builder: (_) => const SupportScreen());
      default:
        return MaterialPageRoute(
          builder: (_) => const SplashScreen(),
        );
    }
  }
}

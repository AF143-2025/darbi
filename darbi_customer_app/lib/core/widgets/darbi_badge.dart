import 'package:material_ui/material_ui.dart';
import '../constants/app_colors.dart';
import '../localization/app_localizations.dart';

class DarbiBadge extends StatelessWidget {
  final String? text;
  final String? statusKey;
  final Color backgroundColor;
  final Color textColor;
  final IconData? icon;

  const DarbiBadge({
    super.key,
    this.text,
    this.statusKey,
    this.backgroundColor = AppColors.primaryGold,
    this.textColor = AppColors.charcoalBlack,
    this.icon,
  });

  factory DarbiBadge.status(String status) {
    switch (status.toLowerCase()) {
      case 'pending':
        return const DarbiBadge(
          statusKey: 'status_pending',
          backgroundColor: Color(0xFF3B82F6),
          textColor: Colors.white,
          icon: Icons.hourglass_top,
        );
      case 'accepted':
        return const DarbiBadge(
          statusKey: 'status_accepted',
          backgroundColor: AppColors.primaryGold,
          textColor: AppColors.charcoalBlack,
          icon: Icons.check_circle_outline,
        );
      case 'arriving':
        return const DarbiBadge(
          statusKey: 'status_arriving',
          backgroundColor: AppColors.primaryGold,
          textColor: AppColors.charcoalBlack,
          icon: Icons.directions_car,
        );
      case 'arrived':
        return const DarbiBadge(
          statusKey: 'status_arrived',
          backgroundColor: Color(0xFF10B981),
          textColor: Colors.white,
          icon: Icons.location_on,
        );
      case 'waiting':
        return const DarbiBadge(
          statusKey: 'status_waiting',
          backgroundColor: AppColors.warning,
          textColor: AppColors.charcoalBlack,
          icon: Icons.timer,
        );
      case 'in_progress':
      case 'out_for_delivery':
        return DarbiBadge(
          statusKey: status.toLowerCase() == 'out_for_delivery'
              ? 'order_on_way'
              : 'status_in_progress',
          backgroundColor: const Color(0xFF10B981),
          textColor: Colors.white,
          icon: Icons.navigation,
        );
      case 'completed':
      case 'delivered':
        return const DarbiBadge(
          statusKey: 'status_completed',
          backgroundColor: Color(0xFF10B981),
          textColor: Colors.white,
          icon: Icons.done_all,
        );
      case 'payment_confirmed':
        return const DarbiBadge(
          statusKey: 'status_payment_confirmed',
          backgroundColor: Color(0xFF10B981),
          textColor: Colors.white,
          icon: Icons.verified,
        );
      case 'cancelled':
        return const DarbiBadge(
          statusKey: 'status_cancelled',
          backgroundColor: AppColors.error,
          textColor: Colors.white,
          icon: Icons.cancel,
        );
      case 'no_driver_found':
        return const DarbiBadge(
          statusKey: 'status_no_driver',
          backgroundColor: AppColors.error,
          textColor: Colors.white,
          icon: Icons.location_searching,
        );
      case 'confirmed':
        return const DarbiBadge(
          statusKey: 'order_confirmed',
          backgroundColor: AppColors.primaryGold,
          textColor: AppColors.charcoalBlack,
          icon: Icons.receipt_long,
        );
      case 'preparing':
        return const DarbiBadge(
          statusKey: 'order_preparing',
          backgroundColor: AppColors.warning,
          textColor: AppColors.charcoalBlack,
          icon: Icons.restaurant,
        );
      default:
        return DarbiBadge(
          text: status,
          backgroundColor: AppColors.charcoalBorder,
          textColor: Colors.white,
        );
    }
  }

  @override
  Widget build(BuildContext context) {
    final resolvedText =
        statusKey != null ? AppLocalizations.of(context).translate(statusKey!) : (text ?? '');

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
      decoration: BoxDecoration(
        color: backgroundColor.withValues(alpha: 0.95),
        borderRadius: BorderRadius.circular(20),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          if (icon != null) ...[
            Icon(icon, size: 14, color: textColor),
            const SizedBox(width: 4),
          ],
          Text(
            resolvedText,
            style: TextStyle(
              color: textColor,
              fontSize: 12,
              height: 1.35,
              fontWeight: FontWeight.bold,
            ),
          ),
        ],
      ),
    );
  }
}

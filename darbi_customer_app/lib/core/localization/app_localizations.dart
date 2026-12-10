import 'package:material_ui/material_ui.dart';

class AppLocalizations {
  final Locale locale;

  AppLocalizations(this.locale);

  static AppLocalizations of(BuildContext context) {
    return Localizations.of<AppLocalizations>(context, AppLocalizations) ??
        AppLocalizations(const Locale('ar'));
  }

  bool get isArabic => locale.languageCode == 'ar';

  static const LocalizationsDelegate<AppLocalizations> delegate =
      _AppLocalizationsDelegate();

  static final Map<String, Map<String, String>> _localizedValues = {
    'ar': {
      'app_name': 'DARBI | دَرْبي',
      'app_slogan': 'كل احتياجاتك بطريق واحد',
      'iraq_badge': 'المنصة الشاملة لخدمات العراق 🇮🇶',
      'welcome': 'أهلاً بك',
      'skip': 'تخطي',
      'next': 'التالي',
      'get_started': 'ابدأ الآن',
      'save': 'حفظ',
      'cancel': 'إلغاء',
      'retry': 'إعادة المحاولة',
      'close': 'إغلاق',
      'send': 'إرسال',
      'apply': 'تطبيق',
      'back_home': 'العودة للصفحة الرئيسية',
      'loading': 'جاري التحميل...',
      'no_data': 'لا توجد بيانات حالياً',
      'error_generic': 'حدث خطأ، يرجى المحاولة لاحقاً',

      // Onboarding
      'onb_taxi_title': 'دَرْبي تكسي – تنقّل برفاهية وأمان',
      'onb_taxi_sub': 'احجز سيارتك الحديثة بنقرة واحدة، وتتبع كابتنك المباشر بتسعير شفاف بالدينار العراقي.',
      'onb_food_title': 'دَرْبي طعام – أشهى مأكولات العراق',
      'onb_food_sub': 'اطلب من أفضل المطاعم المحلية وتابع طلبك لحظة بلحظة.',
      'onb_market_title': 'دَرْبي تسوق – مقاضيك لباب بيتك',
      'onb_market_sub': 'تسوّق احتياجاتك اليومية من المتاجر والسوبرماركت المعتمدة.',
      'onb_delivery_title': 'دَرْبي توصيل – شحن الطرود فوراً',
      'onb_delivery_sub': 'أرسل واستلم مستنداتك وطرودك بأعلى معايير الأمان.',

      // Auth
      'login_title': 'تسجيل الدخول إلى دَرْبي',
      'login_subtitle': 'أدخل رقم هاتفك العراقي لاستلام رمز الدخول ومتابعة رحلاتك وطلباتك.',
      'phone_label': 'رقم الهاتف المحمول',
      'phone_hint': '7801234567',
      'phone_required': 'يرجى إدخال رقم الهاتف',
      'phone_invalid': 'رقم الهاتف غير صحيح',
      'send_otp_btn': 'إرسال رمز الدخول',
      'terms_notice': 'بمتابعتك فإنك توافق على شروط الخدمة وسياسة الخصوصية الخاصة بـ DARBI',
      'otp_title': 'تأكيد رمز التحقق',
      'otp_subtitle': 'أدخل رمز التحقق المرسل إلى ',
      'otp_hint': '• • • •',
      'otp_invalid': 'يرجى إدخال رمز التحقق المكون من 4 أرقام',
      'full_name_label': 'الاسم الكامل',
      'full_name_hint': 'مثال: أحمد علي',
      'verify_btn': 'تحقق ومتابعة',
      'resend_otp': 'لم يصلك الرمز؟ إعادة الإرسال',
      'otp_resent': 'تمت إعادة إرسال رمز التحقق',

      // Navigation & Home
      'nav_home': 'الرئيسية',
      'nav_taxi': 'تكسي',
      'nav_activity': 'نشاطاتي',
      'nav_wallet': 'المحفظة',
      'nav_profile': 'حسابي',
      'main_services': 'خدمات دَرْبي الرئيسية',
      'active_trip_banner': 'رحلة تكسي جارية الآن',
      'track_live': 'تتبع الرحلة',
      'recent_offers': 'العروض والتنبيهات',
      'taxi_title': 'دَرْبي تكسي',
      'taxi_desc': 'مشاوير وتنقلات',
      'taxi_badge': 'تتبع مباشر',
      'food_title': 'دَرْبي طعام',
      'food_desc': 'مطاعم ووجبات',
      'food_badge': 'مطاعم',
      'market_title': 'دَرْبي تسوق',
      'market_desc': 'سوبرماركت ومقاضي',
      'market_badge': 'متاجر',
      'delivery_title': 'دَرْبي توصيل',
      'delivery_desc': 'طرود وأغراض',
      'delivery_badge': 'شحن فوري',
      'iqd': 'د.ع',
      'min': 'دقيقة',
      'km': 'كم',

      // Taxi Booking & Map & GPS
      'request_taxi_title': 'طلب تكسي دَرْبي',
      'pickup_location': 'نقطة الانطلاق',
      'dropoff_location': 'نقطة الوصول',
      'select_pickup': 'اختر نقطة الانطلاق',
      'select_dropoff': 'اختر الوجهة',
      'search_place_hint': 'ابحث عن منطقة أو شارع أو معلم...',
      'use_my_location': 'موقعي الحالي (GPS)',
      'pick_on_map': 'تحديد على الخريطة',
      'confirm_pin': 'تأكيد الموقع المحدد',
      'saved_addresses': 'العناوين المحفوظة',
      'choose_category': 'اختر فئة السيارة',
      'fare_estimate_notice': 'الأجرة تقديرية وقد تتغير حسب المسافة الفعلية ووقت الانتظار',
      'promo_code_hint': 'كود الخصم (اختياري)',
      'payment_method': 'طريقة الدفع',
      'pay_cash': 'نقداً للكابتن',
      'pay_wallet': 'محفظة دَرْبي',
      'pay_zaincash': 'زين كاش (Zain Cash)',
      'pay_qicard': 'بطاقة كي كارد (Qi Card)',
      'confirm_ride': 'تأكيد طلب التكسي',
      'active_trip_exists_msg': 'لديك رحلة نشطة حالياً، سيتم توجيهك لمتابعتها.',
      'gps_disabled': 'خدمة الموقع (GPS) متوقفة، يرجى تفعيلها أو البحث يدوياً.',
      'gps_denied': 'تم رفض صلاحية الموقع. يمكنك تحديد الموقع يدوياً أو تفعيل الصلاحية.',
      'open_settings': 'الإعدادات',

      // Searching & 8-State Trip Lifecycle
      'searching_captain': 'جاري البحث عن كابتن دَرْبي قريب منك...',
      'cancel_search': 'إلغاء الطلب',
      'no_driver_title': 'لم يتم العثور على كابتن',
      'no_driver_msg': 'جميع الكباتن القريبين مشغولون حالياً. يمكنك المحاولة مجدداً.',
      'status_pending': 'جاري البحث عن كابتن',
      'status_accepted': 'تم قبول الطلب',
      'status_arriving': 'الكابتن في الطريق إليك',
      'status_arrived': 'وصل الكابتن لنقطة الانطلاق',
      'status_waiting': 'الكابتن بانتظارك',
      'status_in_progress': 'الرحلة جارية نحو وجهتك',
      'status_completed': 'تم الوصول — بانتظار تأكيد الدفع',
      'status_payment_confirmed': 'تم تأكيد الدفع واكتمال الرحلة',
      'status_cancelled': 'ملغية',
      'status_no_driver': 'لم يتوفر كابتن',
      'cancel_ride': 'إلغاء الرحلة',
      'cancel_reason_title': 'سبب إلغاء الرحلة',
      'cancel_warning': 'قد تطبق رسوم إلغاء حسب سياسة الخدمة إذا كان الكابتن قد وصل لموقعك.',
      'confirm_cancel': 'تأكيد الإلغاء',
      'call_captain': 'اتصال',
      'chat_captain': 'مراسلة',
      'sos_btn': 'طوارئ SOS',
      'sos_title': 'مركز السلامة والطوارئ',
      'sos_police': 'الشرطة العراقية (104)',
      'sos_ambulance': 'الإسعاف الفوري (115)',
      'sos_share': 'نسخ تفاصيل الرحلة للمشاركة',
      'trip_chat_title': 'محادثة مع الكابتن',
      'type_message': 'اكتب رسالتك هنا...',
      'live_baghdad_map': 'خريطة بغداد المباشرة',
      'waiting_fee': 'رسوم الانتظار',
      'discount': 'الخصم',
      'final_fare': 'الأجرة النهائية',

      // Rating & Complaints
      'arrived_safely': 'وصلت بأمان إلى وجهتك!',
      'rate_trip_title': 'تقييم الرحلة والكابتن',
      'how_was_captain': 'كيف تقيم تجربتك مع الكابتن؟',
      'add_tip': 'إضافة إكرامية للكابتن (اختياري)',
      'no_tip': 'بدون',
      'comment_hint': 'أضف ملاحظاتك أو تعليقك حول الرحلة...',
      'submit_rating': 'إرسال التقييم',
      'rating_saved': 'شكراً لك، تم حفظ تقييمك بنجاح!',
      'report_issue': 'تقديم شكوى أو بلاغ',
      'complaint_subject': 'عنوان الشكوى',
      'complaint_desc': 'تفاصيل المشكلة',
      'submit_complaint': 'إرسال الشكوى',
      'my_complaints': 'شكاواي وبلاغاتي',

      // History
      'activity_title': 'نشاطاتي وسجل الطلبات',
      'tab_taxi_trips': 'رحلات التكسي',
      'tab_food_orders': 'طلبات الطعام',
      'tab_delivery_pkgs': 'توصيل الطرود',
      'no_trips': 'لا توجد رحلات سابقة',
      'no_orders': 'لا توجد طلبات طعام سابقة',

      // Wallet
      'wallet_title': 'محفظة دَرْبي | DARBI WALLET',
      'available_balance': 'الرصيد المتاح للاستخدام',
      'points': 'نقطة',
      'top_up': 'شحن المحفظة',
      'promo_coupon': 'كوبون خصم',
      'transactions_history': 'سجل المعاملات والمدفوعات',
      'no_transactions': 'لا توجد معاملات سابقة',
      'confirm_topup': 'تأكيد الشحن',
      'topup_note': 'اختر المبلغ وبوابة الدفع المحلية',

      // Profile & Addresses & Notifications & Support
      'profile_title': 'الملف الشخصي',
      'edit_profile': 'تعديل الملف الشخصي',
      'notifications': 'الإشعارات والتنبيهات',
      'language': 'اللغة / Language',
      'support': 'مركز المساعدة والشكاوى',
      'privacy': 'سياسة الخصوصية وشروط الاستخدام',
      'logout': 'تسجيل الخروج',
      'add_address': 'إضافة عنوان جديد',
      'address_label': 'التسمية (المنزل، العمل...)',
      'address_text': 'العنوان التفصيلي',

      // Food, Market & Delivery
      'food_app_title': 'دَرْبي طعام | DARBI FOOD',
      'market_app_title': 'دَرْبي تسوق | DARBI MARKET',
      'delivery_app_title': 'دَرْبي توصيل | DARBI DELIVERY',
      'search_food_hint': 'ابحث عن مطعم أو صنف...',
      'cart': 'سلة الطلبات',
      'empty_cart': 'سلة الطلبات فارغة',
      'subtotal': 'المجموع الفرعي',
      'delivery_fee': 'أجرة التوصيل',
      'total': 'المجموع الكلي',
      'checkout': 'إتمام الطلب',
      'order_confirmed': 'تم تأكيد الطلب',
      'order_preparing': 'قيد التحضير',
      'order_on_way': 'المندوب في الطريق',
      'send_package': 'إرسال طلب التوصيل',
    },
    'en': {
      'app_name': 'DARBI | دَرْبي',
      'app_slogan': 'All your daily needs in one path',
      'iraq_badge': 'Iraq All-in-One Mobility & Services 🇮🇶',
      'welcome': 'Welcome',
      'skip': 'Skip',
      'next': 'Next',
      'get_started': 'Get Started',
      'save': 'Save',
      'cancel': 'Cancel',
      'retry': 'Retry',
      'close': 'Close',
      'send': 'Send',
      'apply': 'Apply',
      'back_home': 'Back to Home',
      'loading': 'Loading...',
      'no_data': 'No data available',
      'error_generic': 'An error occurred, please try again',

      // Onboarding
      'onb_taxi_title': 'DARBI Taxi – Ride in Comfort & Safety',
      'onb_taxi_sub': 'Book a ride in one tap and track your captain live with transparent IQD pricing.',
      'onb_food_title': 'DARBI Food – Top Iraqi Restaurants',
      'onb_food_sub': 'Order from favorite local spots and track delivery live.',
      'onb_market_title': 'DARBI Market – Groceries to Your Door',
      'onb_market_sub': 'Shop daily essentials from verified local supermarkets.',
      'onb_delivery_title': 'DARBI Delivery – Express Parcel Courier',
      'onb_delivery_sub': 'Send documents and packages safely across the city.',

      // Auth
      'login_title': 'Sign in to DARBI',
      'login_subtitle': 'Enter your Iraqi phone number to receive a verification code.',
      'phone_label': 'Mobile Number',
      'phone_hint': '7801234567',
      'phone_required': 'Please enter your phone number',
      'phone_invalid': 'Invalid phone number',
      'send_otp_btn': 'Send Verification Code',
      'terms_notice': 'By continuing, you agree to DARBI Terms of Service & Privacy Policy',
      'otp_title': 'Verify Code',
      'otp_subtitle': 'Enter the 4-digit code sent to ',
      'otp_hint': '• • • •',
      'otp_invalid': 'Please enter the 4-digit verification code',
      'full_name_label': 'Full Name',
      'full_name_hint': 'e.g. Ahmed Ali',
      'verify_btn': 'Verify & Continue',
      'resend_otp': 'Did not receive code? Resend',
      'otp_resent': 'Verification code resent',

      // Navigation & Home
      'nav_home': 'Home',
      'nav_taxi': 'Taxi',
      'nav_activity': 'Activity',
      'nav_wallet': 'Wallet',
      'nav_profile': 'Account',
      'main_services': 'DARBI Services',
      'active_trip_banner': 'Active Taxi Trip',
      'track_live': 'Track Live',
      'recent_offers': 'Offers & Highlights',
      'taxi_title': 'DARBI Taxi',
      'taxi_desc': 'Fast city rides',
      'taxi_badge': 'Live GPS',
      'food_title': 'DARBI Food',
      'food_desc': 'Meals & grills',
      'food_badge': 'Restaurants',
      'market_title': 'DARBI Market',
      'market_desc': 'Groceries & bakery',
      'market_badge': 'Stores',
      'delivery_title': 'DARBI Delivery',
      'delivery_desc': 'Instant parcels',
      'delivery_badge': 'Express',
      'iqd': 'IQD',
      'min': 'min',
      'km': 'km',

      // Taxi Booking & Map & GPS
      'request_taxi_title': 'Request DARBI Taxi',
      'pickup_location': 'Pickup Location',
      'dropoff_location': 'Destination',
      'select_pickup': 'Select pickup location',
      'select_dropoff': 'Select destination',
      'search_place_hint': 'Search street, area or landmark...',
      'use_my_location': 'Current Location (GPS)',
      'pick_on_map': 'Pick on Map',
      'confirm_pin': 'Confirm Pinned Location',
      'saved_addresses': 'Saved Addresses',
      'choose_category': 'Choose Vehicle Category',
      'fare_estimate_notice': 'Estimated fare; final fare depends on actual distance & waiting time',
      'promo_code_hint': 'Promo code (optional)',
      'payment_method': 'Payment Method',
      'pay_cash': 'Cash to Captain',
      'pay_wallet': 'DARBI Wallet',
      'pay_zaincash': 'Zain Cash',
      'pay_qicard': 'Qi Card',
      'confirm_ride': 'Confirm Taxi Request',
      'active_trip_exists_msg': 'You already have an active trip. Redirecting...',
      'gps_disabled': 'Location services (GPS) are disabled. Enable GPS or search manually.',
      'gps_denied': 'Location permission denied. You can search manually or enable it in settings.',
      'open_settings': 'Settings',

      // Searching & 8-State Trip Lifecycle
      'searching_captain': 'Searching for a nearby DARBI captain...',
      'cancel_search': 'Cancel Request',
      'no_driver_title': 'No Captain Available',
      'no_driver_msg': 'All nearby captains are busy right now. Please try again.',
      'status_pending': 'Searching Captain',
      'status_accepted': 'Captain Accepted',
      'status_arriving': 'Captain on the Way',
      'status_arrived': 'Captain Arrived',
      'status_waiting': 'Captain Waiting',
      'status_in_progress': 'Trip in Progress',
      'status_completed': 'Completed — Awaiting Payment Confirmation',
      'status_payment_confirmed': 'Payment Confirmed',
      'status_cancelled': 'Cancelled',
      'status_no_driver': 'No Captain Found',
      'cancel_ride': 'Cancel Trip',
      'cancel_reason_title': 'Cancellation Reason',
      'cancel_warning': 'A cancellation fee may apply if the captain has already arrived.',
      'confirm_cancel': 'Confirm Cancel',
      'call_captain': 'Call',
      'chat_captain': 'Chat',
      'sos_btn': 'SOS',
      'sos_title': 'Safety & Emergency Center',
      'sos_police': 'Iraq Police (104)',
      'sos_ambulance': 'Ambulance (115)',
      'sos_share': 'Copy Trip Details to Share',
      'trip_chat_title': 'Chat with Captain',
      'type_message': 'Type your message...',
      'live_baghdad_map': 'Baghdad Live Map',
      'waiting_fee': 'Waiting Fee',
      'discount': 'Discount',
      'final_fare': 'Final Fare',

      // Rating & Complaints
      'arrived_safely': 'You arrived safely!',
      'rate_trip_title': 'Rate Trip & Captain',
      'how_was_captain': 'How was your ride with the captain?',
      'add_tip': 'Add Captain Tip (Optional)',
      'no_tip': 'None',
      'comment_hint': 'Add feedback about your trip...',
      'submit_rating': 'Submit Rating',
      'rating_saved': 'Thank you, your rating has been saved!',
      'report_issue': 'Submit Complaint',
      'complaint_subject': 'Subject',
      'complaint_desc': 'Describe the issue',
      'submit_complaint': 'Submit Complaint',
      'my_complaints': 'My Complaints',

      // History
      'activity_title': 'My Activity & History',
      'tab_taxi_trips': 'Taxi Trips',
      'tab_food_orders': 'Food Orders',
      'tab_delivery_pkgs': 'Deliveries',
      'no_trips': 'No past trips yet',
      'no_orders': 'No past food orders yet',

      // Wallet
      'wallet_title': 'DARBI Wallet',
      'available_balance': 'Available Balance',
      'points': 'Points',
      'top_up': 'Top Up Wallet',
      'promo_coupon': 'Promo Coupon',
      'transactions_history': 'Transaction History',
      'no_transactions': 'No transactions yet',
      'confirm_topup': 'Confirm Top Up',
      'topup_note': 'Choose amount and Iraqi payment gateway',

      // Profile & Addresses & Notifications & Support
      'profile_title': 'Profile',
      'edit_profile': 'Edit Profile',
      'notifications': 'Notifications',
      'language': 'Language / اللغة',
      'support': 'Support & Complaints',
      'privacy': 'Terms & Privacy Policy',
      'logout': 'Sign Out',
      'add_address': 'Add New Address',
      'address_label': 'Label (Home, Work...)',
      'address_text': 'Full Address',

      // Food, Market & Delivery
      'food_app_title': 'DARBI FOOD',
      'market_app_title': 'DARBI MARKET',
      'delivery_app_title': 'DARBI DELIVERY',
      'search_food_hint': 'Search restaurants or items...',
      'cart': 'Shopping Cart',
      'empty_cart': 'Your cart is empty',
      'subtotal': 'Subtotal',
      'delivery_fee': 'Delivery Fee',
      'total': 'Total',
      'checkout': 'Checkout',
      'order_confirmed': 'Order Confirmed',
      'order_preparing': 'Preparing',
      'order_on_way': 'Courier on the way',
      'send_package': 'Submit Delivery Request',
    },
  };

  String translate(String key) {
    return _localizedValues[locale.languageCode]?[key] ??
        _localizedValues['ar']?[key] ??
        key;
  }
}

extension LocalizationContextExt on BuildContext {
  AppLocalizations get loc => AppLocalizations.of(this);
  String tr(String key) => loc.translate(key);
  bool get isAr => loc.isArabic;
}

class _AppLocalizationsDelegate
    extends LocalizationsDelegate<AppLocalizations> {
  const _AppLocalizationsDelegate();

  @override
  bool isSupported(Locale locale) => ['ar', 'en'].contains(locale.languageCode);

  @override
  Future<AppLocalizations> load(Locale locale) async {
    return AppLocalizations(locale);
  }

  @override
  bool shouldReload(_AppLocalizationsDelegate old) => false;
}

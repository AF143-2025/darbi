<?php

namespace Database\Seeders;

use App\Models\City;
use App\Models\Coupon;
use App\Models\SystemSetting;
use App\Models\User;
use App\Models\VehicleCategory;
use App\Models\Wallet;
use App\Models\Zone;
use Illuminate\Database\Seeder;
use Illuminate\Support\Facades\Hash;

class DarbiCompleteDatabaseSeeder extends Seeder
{
    public function run(): void
    {
        // 1. Cities (Idempotent)
        $baghdad = City::updateOrCreate(
            ['name_en' => 'Baghdad'],
            [
                'name_ar' => 'بغداد',
                'country_code' => 'IQ',
                'center_lat' => 33.3152,
                'center_lng' => 44.3661,
                'is_active' => true,
            ]
        );

        City::updateOrCreate(
            ['name_en' => 'Basra'],
            [
                'name_ar' => 'البصرة',
                'country_code' => 'IQ',
                'center_lat' => 30.5085,
                'center_lng' => 47.8177,
                'is_active' => true,
            ]
        );

        City::updateOrCreate(
            ['name_en' => 'Erbil'],
            [
                'name_ar' => 'أربيل',
                'country_code' => 'IQ',
                'center_lat' => 36.1911,
                'center_lng' => 44.0092,
                'is_active' => true,
            ]
        );

        // 2. Baghdad Operational Zones
        $zones = [
            ['name_ar' => 'الكرادة والعرصات', 'name_en' => 'Karrada & Arasat', 'lat' => 33.3050, 'lng' => 44.4250, 'radius_km' => 4.5, 'surge' => 1.00],
            ['name_ar' => 'المنصور والداوودي', 'name_en' => 'Mansour & Dawoodi', 'lat' => 33.3150, 'lng' => 44.3500, 'radius_km' => 4.5, 'surge' => 1.00],
            ['name_ar' => 'الجادرية وجامعة بغداد', 'name_en' => 'Jadriya & Baghdad Univ', 'lat' => 33.2750, 'lng' => 44.3800, 'radius_km' => 4.0, 'surge' => 1.00],
            ['name_ar' => 'الكاظمية المقدسة', 'name_en' => 'Kadhimiya', 'lat' => 33.3850, 'lng' => 44.3450, 'radius_km' => 4.5, 'surge' => 1.00],
            ['name_ar' => 'زيونة وشارع فلسطين', 'name_en' => 'Zayouna & Palestine St', 'lat' => 33.3400, 'lng' => 44.4350, 'radius_km' => 4.5, 'surge' => 1.00],
            ['name_ar' => 'مطار بغداد الدولي', 'name_en' => 'Baghdad Airport', 'lat' => 33.2625, 'lng' => 44.2344, 'radius_km' => 5.0, 'surge' => 1.00],
        ];

        foreach ($zones as $z) {
            Zone::updateOrCreate(
                ['city_id' => $baghdad->id, 'name_en' => $z['name_en']],
                [
                    'name_ar' => $z['name_ar'],
                    'center_lat' => $z['lat'],
                    'center_lng' => $z['lng'],
                    'radius_km' => $z['radius_km'],
                    'surge_multiplier' => $z['surge'],
                    'is_active' => true,
                ]
            );
        }

        // 3. Vehicle Categories
        $categories = [
            [
                'code' => 'eco',
                'name_ar' => 'داربي إيكو (توفير)',
                'name_en' => 'DARBI Eco',
                'base_fare' => 3000.00,
                'per_km_rate' => 500.00,
                'per_minute_rate' => 100.00,
                'minimum_fare' => 3500.00,
                'cancellation_fee' => 1500.00,
                'free_waiting_minutes' => 5,
                'waiting_fee_per_min' => 250.00,
                'capacity' => 4,
                'description_ar' => 'سيارات اقتصادية وموثوقة لمشاويرك اليومية بأفضل سعر',
                'description_en' => 'Affordable and reliable cars for your daily commutes',
                'sort_order' => 1,
                'is_active' => true,
            ],
            [
                'code' => 'comfort',
                'name_ar' => 'داربي كومفورت (راحة)',
                'name_en' => 'DARBI Comfort',
                'base_fare' => 4500.00,
                'per_km_rate' => 750.00,
                'per_minute_rate' => 150.00,
                'minimum_fare' => 5000.00,
                'cancellation_fee' => 2000.00,
                'free_waiting_minutes' => 5,
                'waiting_fee_per_min' => 250.00,
                'capacity' => 4,
                'description_ar' => 'سيارات حديثة ورحبة ومكيفة لرحلة مريحة وهادئة',
                'description_en' => 'Modern, spacious and air-conditioned sedans',
                'sort_order' => 2,
                'is_active' => true,
            ],
            [
                'code' => 'vip',
                'name_ar' => 'داربي VIP (رجال أعمال)',
                'name_en' => 'DARBI VIP',
                'base_fare' => 8000.00,
                'per_km_rate' => 1200.00,
                'per_minute_rate' => 250.00,
                'minimum_fare' => 10000.00,
                'cancellation_fee' => 3000.00,
                'free_waiting_minutes' => 5,
                'waiting_fee_per_min' => 500.00,
                'capacity' => 4,
                'description_ar' => 'سيارات فارهة وكباتن متميزون لرحلات العمل والمناسبات',
                'description_en' => 'Premium luxury vehicles and top rated captains',
                'sort_order' => 3,
                'is_active' => true,
            ],
            [
                'code' => 'women',
                'name_ar' => 'داربي نواعم (للسيدات)',
                'name_en' => 'DARBI Women',
                'base_fare' => 4000.00,
                'per_km_rate' => 650.00,
                'per_minute_rate' => 120.00,
                'minimum_fare' => 4500.00,
                'cancellation_fee' => 2000.00,
                'free_waiting_minutes' => 5,
                'waiting_fee_per_min' => 250.00,
                'capacity' => 4,
                'description_ar' => 'رحلات مخصصة للعائلات والسيدات تقودها كابتن سيدة',
                'description_en' => 'Exclusive rides driven by female captains for women',
                'sort_order' => 4,
                'is_active' => true,
            ],
        ];

        foreach ($categories as $cat) {
            VehicleCategory::updateOrCreate(['code' => $cat['code']], $cat);
        }

        // 4. Default Admin User (Hashed password; zero fake trips/earnings)
        $admin = User::updateOrCreate(
            ['email' => 'admin@darbi.iq'],
            [
                'name' => 'المدير العام | دَرْبي',
                'phone' => '+9647800000001',
                'password' => Hash::make(env('DARBI_ADMIN_PASSWORD', 'darbi2026')), // dev only; set env in production
                'role' => 'admin',
                'status' => 'active',
                'locale' => 'ar',
                'phone_verified_at' => now(),
            ]
        );
        Wallet::firstOrCreate(['user_id' => $admin->id], ['balance' => 0, 'currency' => 'IQD', 'points' => 0]);

        // 5. Promo Coupons
        Coupon::updateOrCreate(
            ['code' => 'DARBI25'],
            [
                'discount_type' => 'percentage',
                'discount_value' => 25.00,
                'min_spend' => 5000.00,
                'max_discount' => 3000.00,
                'service_type' => 'all',
                'max_uses' => 10000,
                'is_active' => true,
            ]
        );

        Coupon::updateOrCreate(
            ['code' => 'BAGHDAD'],
            [
                'discount_type' => 'fixed',
                'discount_value' => 2000.00,
                'min_spend' => 6000.00,
                'service_type' => 'taxi',
                'max_uses' => 5000,
                'is_active' => true,
            ]
        );

        // 6. System Settings
        SystemSetting::set('app_name', 'DARBI | دَرْبي', 'general');
        SystemSetting::set('support_phone', '+9647800000000', 'general');
        SystemSetting::set('currency', 'IQD', 'pricing');
        SystemSetting::set('captain_commission_rate', '15', 'commissions', 'Darbi percentage cut from completed trips');
        SystemSetting::set('sandbox_otp_enabled', '1', 'auth', 'Return demo_otp in sandbox environments only');
        SystemSetting::set('free_waiting_minutes', '5', 'pricing', 'Free waiting minutes before per-minute fee');
        SystemSetting::set('waiting_fee_per_min', '250', 'pricing', 'Waiting fee per extra minute in IQD');
        SystemSetting::set('delivery_base_fare', '3000', 'pricing');
        SystemSetting::set('delivery_per_km_rate', '500', 'pricing');
        SystemSetting::set('delivery_fragile_fee', '1000', 'pricing');
        SystemSetting::set('min_payout_iqd', '10000', 'commissions');
    }
}

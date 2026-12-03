<?php

namespace App\Http\Controllers\Api\V1\Customer;

use App\Models\Order;
use App\Models\Trip;
use Illuminate\Http\Request;
use Illuminate\Routing\Controller;

class HomeController extends Controller
{
    public function index(Request $request)
    {
        $user = $request->user();
        $wallet = $user ? $user->wallet : null;

        $activeTrip = null;
        if ($user) {
            $trip = Trip::with(['captain.user', 'captain.vehicle', 'vehicleCategory'])
                ->where('customer_id', $user->id)
                ->whereIn('status', Trip::ACTIVE_STATUSES)
                ->latest()
                ->first();

            if ($trip) {
                $activeTrip = [
                    'id' => $trip->id,
                    'trip_number' => $trip->trip_number,
                    'status' => $trip->status,
                    'dropoff_address' => $trip->dropoff_address,
                    'fare' => (float) ($trip->final_fare ?? $trip->estimated_fare),
                    'currency' => $trip->currency,
                    'captain_name' => $trip->captain?->user?->name,
                    'vehicle_info' => $trip->captain?->vehicle
                        ? "{$trip->captain->vehicle->make} {$trip->captain->vehicle->model}"
                        : null,
                ];
            }
        }

        $activeOrder = null;
        if ($user) {
            $order = Order::with('shop')
                ->where('customer_id', $user->id)
                ->whereIn('status', ['pending', 'confirmed', 'preparing', 'ready_for_pickup', 'out_for_delivery'])
                ->latest()
                ->first();

            if ($order) {
                $activeOrder = [
                    'id' => $order->id,
                    'order_number' => $order->order_number,
                    'shop_name' => $order->shop->name_ar,
                    'status' => $order->status,
                    'total_amount' => (float) $order->total_amount,
                    'currency' => $order->currency,
                ];
            }
        }

        $recentDestinations = $user
            ? Trip::where('customer_id', $user->id)
                ->whereIn('status', [Trip::STATUS_COMPLETED, Trip::STATUS_PAYMENT_CONFIRMED])
                ->latest()
                ->take(5)
                ->get(['dropoff_address', 'dropoff_lat', 'dropoff_lng'])
                ->unique('dropoff_address')
                ->values()
                ->map(fn ($t) => [
                    'title' => $t->dropoff_address,
                    'address' => $t->dropoff_address,
                    'lat' => (float) $t->dropoff_lat,
                    'lng' => (float) $t->dropoff_lng,
                ])
            : [];

        $banners = [
            [
                'id' => 1,
                'title_ar' => 'خصم 25% على رحلتك القادمة',
                'title_en' => '25% OFF on your next ride',
                'subtitle_ar' => 'استخدم الرمز: DARBI25',
                'subtitle_en' => 'Use promo code: DARBI25',
                'service' => 'taxi',
                'badge' => 'DARBI25',
                'background_gradient' => ['#171717', '#2A2A2A'],
                'accent_color' => '#E9B832',
            ],
        ];

        return response()->json([
            'success' => true,
            'data' => [
                'user' => $user ? [
                    'id' => $user->id,
                    'name' => $user->name,
                    'phone' => $user->phone,
                    'wallet_balance' => (float) ($wallet?->balance ?? 0),
                    'wallet_points' => $wallet?->points ?? 0,
                    'currency' => 'IQD',
                ] : null,
                'active_trip' => $activeTrip,
                'active_order' => $activeOrder,
                'banners' => $banners,
                'recent_destinations' => $recentDestinations,
                'services' => [
                    ['id' => 'taxi', 'name_ar' => 'تكسي', 'name_en' => 'Taxi', 'is_active' => true],
                    ['id' => 'food', 'name_ar' => 'طعام', 'name_en' => 'Food', 'is_active' => true],
                    ['id' => 'market', 'name_ar' => 'تسوق', 'name_en' => 'Market', 'is_active' => true],
                    ['id' => 'delivery', 'name_ar' => 'توصيل طرود', 'name_en' => 'Delivery', 'is_active' => true],
                ],
            ],
        ]);
    }
}

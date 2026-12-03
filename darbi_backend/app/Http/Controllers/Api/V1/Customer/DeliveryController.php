<?php

namespace App\Http\Controllers\Api\V1\Customer;

use App\Models\DeliveryPackage;
use App\Services\PricingEngineService;
use Illuminate\Http\Request;
use Illuminate\Routing\Controller;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Validator;

class DeliveryController extends Controller
{
    protected PricingEngineService $pricingService;

    public function __construct(PricingEngineService $pricingService)
    {
        $this->pricingService = $pricingService;
    }

    public function estimateDeliveryFare(Request $request)
    {
        $request->validate([
            'pickup_lat' => 'required|numeric|between:-90,90',
            'pickup_lng' => 'required|numeric|between:-180,180',
            'dropoff_lat' => 'required|numeric|between:-90,90',
            'dropoff_lng' => 'required|numeric|between:-180,180',
            'package_type' => 'required|in:documents,small_box,medium_box,large_cargo',
            'is_fragile' => 'nullable|boolean',
        ]);

        $distanceKm = $this->pricingService->calculateDistance(
            (float) $request->pickup_lat,
            (float) $request->pickup_lng,
            (float) $request->dropoff_lat,
            (float) $request->dropoff_lng
        );

        $isFragile = (bool) ($request->is_fragile ?? false);
        $fare = $this->pricingService->calculateDeliveryFare($distanceKm, $request->package_type, $isFragile);

        return response()->json([
            'success' => true,
            'data' => [
                'distance_km' => $distanceKm,
                'estimated_fare' => $fare,
                'currency' => 'IQD',
                'package_type' => $request->package_type,
                'is_fragile' => $isFragile,
            ],
        ]);
    }

    public function requestDelivery(Request $request)
    {
        $validator = Validator::make($request->all(), [
            'sender_name' => 'required|string|max:100',
            'sender_phone' => 'required|string|max:20',
            'pickup_address' => 'required|string|max:255',
            'pickup_lat' => 'required|numeric|between:-90,90',
            'pickup_lng' => 'required|numeric|between:-180,180',
            'recipient_name' => 'required|string|max:100',
            'recipient_phone' => 'required|string|max:20',
            'dropoff_address' => 'required|string|max:255',
            'dropoff_lat' => 'required|numeric|between:-90,90',
            'dropoff_lng' => 'required|numeric|between:-180,180',
            'package_type' => 'required|in:documents,small_box,medium_box,large_cargo',
            'weight_kg' => 'nullable|numeric|min:0.1|max:500',
            'package_description' => 'nullable|string|max:500',
            'is_fragile' => 'nullable|boolean',
            'payment_method' => 'required|in:cash_pickup,cash_delivery,wallet,zain_cash,qi_card',
        ]);

        if ($validator->fails()) {
            return response()->json([
                'success' => false,
                'message' => $validator->errors()->first(),
            ], 422);
        }

        $user = $request->user();

        return DB::transaction(function () use ($request, $user) {
            $distanceKm = $this->pricingService->calculateDistance(
                (float) $request->pickup_lat,
                (float) $request->pickup_lng,
                (float) $request->dropoff_lat,
                (float) $request->dropoff_lng
            );

            $isFragile = (bool) ($request->is_fragile ?? false);
            $fare = $this->pricingService->calculateDeliveryFare($distanceKm, $request->package_type, $isFragile);
            $trackingNumber = 'PKG-' . date('Ymd') . '-' . strtoupper(bin2hex(random_bytes(3)));

            $package = DeliveryPackage::create([
                'tracking_number' => $trackingNumber,
                'customer_id' => $user->id,
                'sender_name' => $request->sender_name,
                'sender_phone' => $request->sender_phone,
                'pickup_address' => $request->pickup_address,
                'pickup_lat' => $request->pickup_lat,
                'pickup_lng' => $request->pickup_lng,
                'recipient_name' => $request->recipient_name,
                'recipient_phone' => $request->recipient_phone,
                'dropoff_address' => $request->dropoff_address,
                'dropoff_lat' => $request->dropoff_lat,
                'dropoff_lng' => $request->dropoff_lng,
                'package_type' => $request->package_type,
                'weight_kg' => $request->input('weight_kg', 1.00),
                'package_description' => $request->package_description,
                'is_fragile' => $isFragile,
                'distance_km' => $distanceKm,
                'delivery_fee' => $fare,
                'currency' => 'IQD',
                'payment_method' => $request->payment_method,
                'payment_status' => 'pending',
                'status' => 'pending',
            ]);

            if ($request->payment_method === 'wallet') {
                $wallet = $user->wallet;
                if (!$wallet || !$wallet->debit(
                    $fare,
                    'delivery_payment',
                    'دفع رسوم توصيل طرد داربي',
                    'Darbi delivery payment',
                    (string) $package->id
                )) {
                    return response()->json([
                        'success' => false,
                        'message' => 'رصيد محفظتك غير كافٍ لدفع رسوم التوصيل',
                    ], 400);
                }
                $package->update(['payment_status' => 'paid']);
            }

            return response()->json([
                'success' => true,
                'message' => 'تم إنشاء طلب توصيل الطرد بنجاح',
                'data' => [
                    'package_id' => $package->id,
                    'tracking_number' => $package->tracking_number,
                    'fare' => (float) $package->delivery_fee,
                    'currency' => 'IQD',
                    'status' => $package->status,
                ],
            ]);
        });
    }

    public function trackPackage(Request $request, $id)
    {
        $user = $request->user();
        $package = DeliveryPackage::with('captain.user')
            ->where('customer_id', $user->id)
            ->findOrFail($id);

        return response()->json([
            'success' => true,
            'data' => [
                'id' => $package->id,
                'tracking_number' => $package->tracking_number,
                'status' => $package->status,
                'pickup_address' => $package->pickup_address,
                'dropoff_address' => $package->dropoff_address,
                'sender' => [
                    'name' => $package->sender_name,
                    'phone' => $package->sender_phone,
                ],
                'recipient' => [
                    'name' => $package->recipient_name,
                    'phone' => $package->recipient_phone,
                ],
                'package_type' => $package->package_type,
                'is_fragile' => (bool) $package->is_fragile,
                'delivery_fee' => (float) $package->delivery_fee,
                'currency' => $package->currency,
                'captain' => $package->captain ? [
                    'name' => $package->captain->user?->name,
                    'phone' => $package->captain->user?->phone,
                    'current_lat' => $package->captain->current_lat !== null ? (float) $package->captain->current_lat : null,
                    'current_lng' => $package->captain->current_lng !== null ? (float) $package->captain->current_lng : null,
                ] : null,
                'created_at' => $package->created_at?->toIso8601String(),
            ],
        ]);
    }
}

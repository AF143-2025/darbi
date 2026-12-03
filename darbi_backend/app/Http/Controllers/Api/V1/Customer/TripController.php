<?php

namespace App\Http\Controllers\Api\V1\Customer;

use App\Models\Coupon;
use App\Models\Trip;
use App\Models\VehicleCategory;
use App\Models\Wallet;
use App\Services\CaptainMatcherService;
use App\Services\PricingEngineService;
use Illuminate\Http\Request;
use Illuminate\Routing\Controller;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Validator;

class TripController extends Controller
{
    protected PricingEngineService $pricingService;
    protected CaptainMatcherService $matcherService;

    public function __construct(PricingEngineService $pricingService, CaptainMatcherService $matcherService)
    {
        $this->pricingService = $pricingService;
        $this->matcherService = $matcherService;
    }

    public function estimateFares(Request $request)
    {
        $request->validate([
            'pickup_lat' => 'required|numeric|between:-90,90',
            'pickup_lng' => 'required|numeric|between:-180,180',
            'dropoff_lat' => 'required|numeric|between:-90,90',
            'dropoff_lng' => 'required|numeric|between:-180,180',
            'coupon_code' => 'nullable|string|max:50',
        ]);

        $pickupLat = (float) $request->pickup_lat;
        $pickupLng = (float) $request->pickup_lng;
        $dropoffLat = (float) $request->dropoff_lat;
        $dropoffLng = (float) $request->dropoff_lng;

        $distanceKm = $this->pricingService->calculateDistance($pickupLat, $pickupLng, $dropoffLat, $dropoffLng);
        $durationMins = $this->pricingService->estimateDuration($distanceKm);

        $categories = VehicleCategory::where('is_active', true)->orderBy('sort_order')->get();
        $coupon = $request->filled('coupon_code')
            ? Coupon::where('code', strtoupper(trim($request->coupon_code)))->first()
            : null;

        $estimates = $categories->map(function ($category) use ($distanceKm, $durationMins, $pickupLat, $pickupLng, $coupon) {
            $fareDetails = $this->pricingService->calculateTaxiFare(
                $category,
                $distanceKm,
                $durationMins,
                $pickupLat,
                $pickupLng
            );

            $baseEstimate = $fareDetails['calculated_fare'];
            $discount = ($coupon && $coupon->isValidFor($baseEstimate, 'taxi'))
                ? $coupon->calculateDiscount($baseEstimate)
                : 0.0;

            $nearbyCaptains = $this->matcherService->findNearbyCaptains(
                $pickupLat,
                $pickupLng,
                $category->id,
                7.0,
                5
            );

            $eta = $nearbyCaptains->isNotEmpty() ? $nearbyCaptains->first()->eta_minutes : null;

            return [
                'category_id' => $category->id,
                'name_ar' => $category->name_ar,
                'name_en' => $category->name_en,
                'code' => $category->code,
                'capacity' => $category->capacity,
                'icon_url' => $category->icon_url,
                'description_ar' => $category->description_ar,
                'description_en' => $category->description_en,
                'base_fare' => $fareDetails['base_fare'],
                'per_km_rate' => (float) $category->per_km_rate,
                'per_minute_rate' => (float) $category->per_minute_rate,
                'minimum_fare' => $fareDetails['minimum_fare'],
                'surge_multiplier' => $fareDetails['surge_multiplier'],
                'discount_amount' => $discount,
                'estimated_fare' => max(0.0, $baseEstimate - $discount),
                'currency' => $fareDetails['currency'],
                'eta_minutes' => $eta,
                'available_nearby' => $nearbyCaptains->count(),
            ];
        });

        return response()->json([
            'success' => true,
            'data' => [
                'distance_km' => $distanceKm,
                'estimated_duration_mins' => $durationMins,
                'categories' => $estimates,
            ],
        ]);
    }

    public function requestTrip(Request $request)
    {
        $validator = Validator::make($request->all(), [
            'vehicle_category_id' => 'required|exists:vehicle_categories,id',
            'pickup_lat' => 'required|numeric|between:-90,90',
            'pickup_lng' => 'required|numeric|between:-180,180',
            'pickup_address' => 'required|string|max:255',
            'dropoff_lat' => 'required|numeric|between:-90,90',
            'dropoff_lng' => 'required|numeric|between:-180,180',
            'dropoff_address' => 'required|string|max:255',
            'payment_method' => 'required|in:cash,wallet,zain_cash,qi_card',
            'coupon_code' => 'nullable|string|max:50',
            'idempotency_key' => 'nullable|string|max:100',
        ]);

        if ($validator->fails()) {
            return response()->json([
                'success' => false,
                'message' => $validator->errors()->first(),
            ], 422);
        }

        $user = $request->user();
        $idempotencyKey = $request->input('idempotency_key') ?? $request->header('Idempotency-Key');

        if ($idempotencyKey) {
            $existing = Trip::with(['captain.user', 'captain.vehicle.category', 'vehicleCategory'])
                ->where('idempotency_key', $idempotencyKey)
                ->where('customer_id', $user->id)
                ->first();
            if ($existing) {
                return response()->json([
                    'success' => true,
                    'message' => 'تم استرجاع طلب الرحلة الحالي',
                    'data' => $this->formatTripResource($existing),
                ]);
            }
        }

        return DB::transaction(function () use ($request, $user, $idempotencyKey) {
            $hasActive = Trip::where('customer_id', $user->id)
                ->whereIn('status', Trip::ACTIVE_STATUSES)
                ->lockForUpdate()
                ->exists();

            if ($hasActive) {
                return response()->json([
                    'success' => false,
                    'message' => 'لديك رحلة جارية بالفعل، لا يمكنك طلب رحلة جديدة قبل اكتمال أو إلغاء الحالية',
                ], 409);
            }

            $category = VehicleCategory::where('is_active', true)->findOrFail($request->vehicle_category_id);

            $distanceKm = $this->pricingService->calculateDistance(
                (float) $request->pickup_lat,
                (float) $request->pickup_lng,
                (float) $request->dropoff_lat,
                (float) $request->dropoff_lng
            );
            $durationMins = $this->pricingService->estimateDuration($distanceKm);

            $fareDetails = $this->pricingService->calculateTaxiFare(
                $category,
                $distanceKm,
                $durationMins,
                (float) $request->pickup_lat,
                (float) $request->pickup_lng
            );

            $discount = 0.0;
            $appliedCouponCode = null;
            if ($request->filled('coupon_code')) {
                $coupon = Coupon::where('code', strtoupper(trim($request->coupon_code)))->lockForUpdate()->first();
                if (!$coupon || !$coupon->isValidFor($fareDetails['calculated_fare'], 'taxi')) {
                    return response()->json([
                        'success' => false,
                        'message' => 'كود الخصم غير صالح أو منتهي الصلاحية',
                    ], 400);
                }
                $discount = $coupon->calculateDiscount($fareDetails['calculated_fare']);
                $appliedCouponCode = $coupon->code;
                $coupon->increment('uses_count');
            }

            $estimatedFare = max(0.0, $fareDetails['calculated_fare'] - $discount);

            if ($request->payment_method === 'wallet') {
                $wallet = Wallet::where('user_id', $user->id)->lockForUpdate()->first();
                if (!$wallet || (float) $wallet->balance < $estimatedFare) {
                    return response()->json([
                        'success' => false,
                        'message' => 'رصيد محفظتك غير كافٍ لإتمام طلب الرحلة، يرجى شحن المحفظة أو اختيار الدفع نقداً',
                    ], 400);
                }
            }

            $tripNumber = 'TRP-' . date('Ymd') . '-' . strtoupper(bin2hex(random_bytes(3)));

            $trip = Trip::create([
                'trip_number' => $tripNumber,
                'idempotency_key' => $idempotencyKey,
                'customer_id' => $user->id,
                'vehicle_category_id' => $category->id,
                'pickup_lat' => $request->pickup_lat,
                'pickup_lng' => $request->pickup_lng,
                'pickup_address' => $request->pickup_address,
                'dropoff_lat' => $request->dropoff_lat,
                'dropoff_lng' => $request->dropoff_lng,
                'dropoff_address' => $request->dropoff_address,
                'estimated_distance_km' => $distanceKm,
                'estimated_duration_mins' => $durationMins,
                'base_fare' => $fareDetails['base_fare'],
                'distance_fare' => $fareDetails['distance_fare'],
                'time_fare' => $fareDetails['time_fare'],
                'surge_multiplier' => $fareDetails['surge_multiplier'],
                'coupon_code' => $appliedCouponCode,
                'discount_amount' => $discount,
                'estimated_fare' => $estimatedFare,
                'final_fare' => null,
                'currency' => $fareDetails['currency'],
                'payment_method' => $request->payment_method,
                'payment_status' => 'pending',
                'status' => Trip::STATUS_PENDING,
            ]);

            $nearbyCaptains = $this->matcherService->findNearbyCaptains(
                (float) $request->pickup_lat,
                (float) $request->pickup_lng,
                $category->id,
                10.0,
                5
            );

            foreach ($nearbyCaptains as $candidate) {
                $this->matcherService->dispatchTripToCaptain($trip, $candidate);
            }

            $trip->load(['vehicleCategory']);

            return response()->json([
                'success' => true,
                'message' => 'تم إرسال طلب الرحلة، بانتظار قبول أحد الكباتن',
                'data' => $this->formatTripResource($trip),
            ], 201);
        });
    }

    public function getActiveTrip(Request $request)
    {
        $user = $request->user();

        $trip = Trip::with(['captain.user', 'captain.vehicle.category', 'vehicleCategory'])
            ->where('customer_id', $user->id)
            ->whereIn('status', Trip::ACTIVE_STATUSES)
            ->latest()
            ->first();

        return response()->json([
            'success' => true,
            'data' => $trip ? $this->formatTripResource($trip) : null,
        ]);
    }

    public function cancelTrip(Request $request, $id)
    {
        $user = $request->user();

        return DB::transaction(function () use ($request, $user, $id) {
            $trip = Trip::with('vehicleCategory')
                ->where('customer_id', $user->id)
                ->lockForUpdate()
                ->findOrFail($id);

            if (!$trip->canBeCancelled()) {
                return response()->json([
                    'success' => false,
                    'message' => 'لا يمكن إلغاء الرحلة في هذه المرحلة بعد انطلاقها',
                ], 400);
            }

            $fee = 0.00;
            if (in_array($trip->status, [Trip::STATUS_ARRIVED, Trip::STATUS_WAITING], true) ||
                ($trip->status === Trip::STATUS_ARRIVING && $trip->accepted_at && now()->diffInSeconds($trip->accepted_at) >= 120)) {
                $fee = (float) $trip->vehicleCategory->cancellation_fee;
                if ($fee > 0 && $trip->payment_method === 'wallet' && $user->wallet) {
                    $user->wallet->debit(
                        $fee,
                        'cancellation_fee',
                        "رسوم إلغاء الرحلة {$trip->trip_number}",
                        "Cancellation fee for trip {$trip->trip_number}",
                        (string) $trip->id
                    );
                }
            }

            $trip->update([
                'status' => Trip::STATUS_CANCELLED,
                'cancelled_by' => 'customer',
                'cancellation_reason' => $request->input('reason', 'ألغيت بواسطة الزبون'),
                'cancellation_fee_applied' => $fee,
                'cancelled_at' => now(),
            ]);

            return response()->json([
                'success' => true,
                'message' => 'تم إلغاء الرحلة بنجاح',
                'data' => [
                    'trip_id' => $trip->id,
                    'status' => $trip->status,
                    'cancellation_fee' => $fee,
                    'currency' => $trip->currency,
                ],
            ]);
        });
    }

    public function rateTrip(Request $request, $id)
    {
        $validator = Validator::make($request->all(), [
            'rating' => 'required|numeric|min:1|max:5',
            'comment' => 'nullable|string|max:500',
            'tip_amount' => 'nullable|numeric|min:0|max:250000',
        ]);

        if ($validator->fails()) {
            return response()->json(['success' => false, 'message' => $validator->errors()->first()], 422);
        }

        $user = $request->user();

        return DB::transaction(function () use ($request, $user, $id) {
            $trip = Trip::with('captain.user')
                ->where('customer_id', $user->id)
                ->whereIn('status', [Trip::STATUS_COMPLETED, Trip::STATUS_PAYMENT_CONFIRMED])
                ->lockForUpdate()
                ->findOrFail($id);

            if ($trip->review()->exists()) {
                return response()->json([
                    'success' => false,
                    'message' => 'تم تقييم هذه الرحلة مسبقاً',
                ], 409);
            }

            $tip = (float) ($request->input('tip_amount') ?? 0);
            if ($tip > 0 && $trip->captain) {
                $customerWallet = $user->wallet;
                if (!$customerWallet || (float) $customerWallet->balance < $tip) {
                    return response()->json([
                        'success' => false,
                        'message' => 'رصيد محفظتك غير كافٍ لإرسال الإكرامية',
                    ], 400);
                }

                $customerWallet->debit(
                    $tip,
                    'tip_debit',
                    "إكرامية للكابتن في الرحلة {$trip->trip_number}",
                    "Driver tip for trip {$trip->trip_number}",
                    (string) $trip->id
                );

                $captainWallet = Wallet::firstOrCreate(
                    ['user_id' => $trip->captain->user_id],
                    ['balance' => 0, 'currency' => 'IQD', 'points' => 0]
                );
                $captainWallet->credit(
                    $tip,
                    'tip_credit',
                    "إكرامية من الزبون للرحلة {$trip->trip_number}",
                    "Customer tip for trip {$trip->trip_number}",
                    (string) $trip->id
                );
                $trip->update(['tip_amount' => $tip]);
            }

            $trip->review()->create([
                'user_id' => $user->id,
                'rating' => $request->rating,
                'comment' => $request->comment,
            ]);

            if ($trip->captain?->user) {
                $avgRating = Trip::join('reviews', function ($j) {
                    $j->on('reviews.reviewable_id', '=', 'trips.id')
                      ->where('reviews.reviewable_type', '=', Trip::class);
                })
                ->where('trips.captain_id', $trip->captain_id)
                ->avg('reviews.rating');

                if ($avgRating !== null) {
                    $trip->captain->user->update(['rating' => round((float) $avgRating, 2)]);
                }
            }

            return response()->json([
                'success' => true,
                'message' => 'شكراً لك، تم تسجيل تقييمك بنجاح',
            ]);
        });
    }

    public function tripHistory(Request $request)
    {
        $user = $request->user();

        $trips = Trip::with(['captain.user', 'captain.vehicle.category', 'vehicleCategory', 'review'])
            ->where('customer_id', $user->id)
            ->whereIn('status', [Trip::STATUS_COMPLETED, Trip::STATUS_PAYMENT_CONFIRMED, Trip::STATUS_CANCELLED, Trip::STATUS_NO_DRIVER_FOUND])
            ->latest()
            ->paginate(15);

        return response()->json([
            'success' => true,
            'data' => [
                'items' => $trips->getCollection()->map(fn ($t) => $this->formatTripResource($t))->values(),
                'pagination' => [
                    'current_page' => $trips->currentPage(),
                    'last_page' => $trips->lastPage(),
                    'per_page' => $trips->perPage(),
                    'total' => $trips->total(),
                ],
            ],
        ]);
    }

    private function formatTripResource(Trip $trip): array
    {
        $captainData = null;
        if ($trip->captain) {
            $capUser = $trip->captain->user;
            $vehicle = $trip->captain->vehicle;

            $captainData = [
                'id' => $trip->captain->id,
                'name' => $capUser?->name,
                'phone' => $capUser?->phone,
                'avatar' => $capUser?->avatar,
                'rating' => $capUser ? (float) $capUser->rating : null,
                'total_trips' => $trip->captain->total_trips_completed,
                'current_lat' => $trip->captain->current_lat !== null ? (float) $trip->captain->current_lat : null,
                'current_lng' => $trip->captain->current_lng !== null ? (float) $trip->captain->current_lng : null,
                'heading' => $trip->captain->heading !== null ? (float) $trip->captain->heading : 0.0,
                'vehicle' => $vehicle ? [
                    'make' => $vehicle->make,
                    'model' => $vehicle->model,
                    'year' => $vehicle->year,
                    'color' => $vehicle->color,
                    'plate_number' => $vehicle->plate_number,
                    'plate_governorate' => $vehicle->plate_governorate,
                    'display_name' => "{$vehicle->make} {$vehicle->model} ({$vehicle->color})",
                ] : null,
            ];
        }

        return [
            'id' => $trip->id,
            'trip_number' => $trip->trip_number,
            'status' => $trip->status,
            'category' => [
                'id' => $trip->vehicleCategory->id,
                'name_ar' => $trip->vehicleCategory->name_ar,
                'name_en' => $trip->vehicleCategory->name_en,
                'code' => $trip->vehicleCategory->code,
            ],
            'pickup' => [
                'lat' => (float) $trip->pickup_lat,
                'lng' => (float) $trip->pickup_lng,
                'address' => $trip->pickup_address,
            ],
            'dropoff' => [
                'lat' => (float) $trip->dropoff_lat,
                'lng' => (float) $trip->dropoff_lng,
                'address' => $trip->dropoff_address,
            ],
            'distance_km' => (float) $trip->estimated_distance_km,
            'duration_mins' => $trip->estimated_duration_mins,
            'estimated_fare' => (float) $trip->estimated_fare,
            'final_fare' => $trip->final_fare !== null ? (float) $trip->final_fare : null,
            'waiting_fee' => (float) $trip->waiting_fee,
            'discount_amount' => (float) $trip->discount_amount,
            'fare' => (float) ($trip->final_fare ?? $trip->estimated_fare),
            'currency' => $trip->currency,
            'payment_method' => $trip->payment_method,
            'payment_status' => $trip->payment_status,
            'captain' => $captainData,
            'created_at' => $trip->created_at?->toIso8601String(),
            'rated' => $trip->relationLoaded('review') ? $trip->review !== null : $trip->review()->exists(),
        ];
    }
}

<?php

namespace App\Http\Controllers\Api\V1\Captain;

use App\Models\Trip;
use App\Models\Wallet;
use App\Services\PricingEngineService;
use Illuminate\Http\Request;
use Illuminate\Routing\Controller;
use Illuminate\Support\Facades\DB;

class CaptainTripController extends Controller
{
    protected PricingEngineService $pricingService;

    public function __construct(PricingEngineService $pricingService)
    {
        $this->pricingService = $pricingService;
    }

    public function getPendingRequests(Request $request)
    {
        $captain = $request->user()->captain;
        if (!$captain || !$captain->is_active || $captain->verification_status !== 'approved') {
            return response()->json(['success' => false, 'message' => 'حساب الكابتن غير معتمد أو موقوف'], 403);
        }
        if (!$captain->is_online) {
            return response()->json(['success' => false, 'message' => 'يجب تفعيل وضع الاتصال لاستقبال الطلبات'], 400);
        }

        $trips = Trip::with('customer:id,name,phone,rating', 'vehicleCategory')
            ->where('status', Trip::STATUS_PENDING)
            ->whereNull('captain_id')
            ->where('vehicle_category_id', $captain->vehicle?->vehicle_category_id)
            ->latest()
            ->take(10)
            ->get()
            ->reject(fn ($t) => in_array($captain->id, $t->rejected_captain_ids ?? [], true))
            ->values();

        return response()->json([
            'success' => true,
            'data' => $trips,
        ]);
    }

    public function acceptTrip(Request $request, $id)
    {
        $captain = $request->user()->captain;
        if (!$captain || !$captain->is_active || $captain->verification_status !== 'approved') {
            return response()->json(['success' => false, 'message' => 'حساب الكابتن غير معتمد'], 403);
        }
        if (!$captain->is_online) {
            return response()->json(['success' => false, 'message' => 'يجب أن تكون متصلاً لقبول الرحلة'], 400);
        }

        return DB::transaction(function () use ($captain, $id) {
            $hasActive = Trip::where('captain_id', $captain->id)
                ->whereIn('status', [
                    Trip::STATUS_ACCEPTED,
                    Trip::STATUS_ARRIVING,
                    Trip::STATUS_ARRIVED,
                    Trip::STATUS_WAITING,
                    Trip::STATUS_IN_PROGRESS,
                    Trip::STATUS_COMPLETED,
                ])
                ->lockForUpdate()
                ->exists();

            if ($hasActive) {
                return response()->json([
                    'success' => false,
                    'message' => 'لديك رحلة نشطة بالفعل',
                ], 409);
            }

            $affected = Trip::where('id', $id)
                ->where('status', Trip::STATUS_PENDING)
                ->whereNull('captain_id')
                ->where('vehicle_category_id', $captain->vehicle?->vehicle_category_id)
                ->update([
                    'captain_id' => $captain->id,
                    'status' => Trip::STATUS_ACCEPTED,
                    'accepted_at' => now(),
                ]);

            if ($affected === 0) {
                return response()->json([
                    'success' => false,
                    'message' => 'الرحلة لم تعد متاحة أو تم قبولها من كابتن آخر',
                ], 409);
            }

            $trip = Trip::with('customer:id,name,phone,rating', 'vehicleCategory')->findOrFail($id);

            return response()->json([
                'success' => true,
                'message' => 'تم قبول الرحلة بنجاح',
                'data' => $trip,
            ]);
        });
    }

    public function rejectTrip(Request $request, $id)
    {
        $captain = $request->user()->captain;
        if (!$captain) {
            return response()->json(['success' => false, 'message' => 'ملف الكابتن غير موجود'], 403);
        }

        return DB::transaction(function () use ($captain, $id) {
            $trip = Trip::where('status', Trip::STATUS_PENDING)->lockForUpdate()->findOrFail($id);
            $rejected = $trip->rejected_captain_ids ?? [];
            if (!in_array($captain->id, $rejected, true)) {
                $rejected[] = $captain->id;
                $trip->update(['rejected_captain_ids' => $rejected]);
            }

            return response()->json([
                'success' => true,
                'message' => 'تم رفض الطلب',
            ]);
        });
    }

    public function updateStatus(Request $request, $id)
    {
        $request->validate([
            'status' => 'required|in:arriving,arrived,waiting,in_progress,completed,payment_confirmed,cancelled',
            'cancellation_reason' => 'required_if:status,cancelled|string|max:255',
            'lat' => 'nullable|numeric|between:-90,90',
            'lng' => 'nullable|numeric|between:-180,180',
        ]);

        $captain = $request->user()->captain;
        if (!$captain) {
            return response()->json(['success' => false, 'message' => 'ملف الكابتن غير موجود'], 403);
        }

        return DB::transaction(function () use ($request, $captain, $id) {
            $trip = Trip::with('vehicleCategory')
                ->where('captain_id', $captain->id)
                ->lockForUpdate()
                ->findOrFail($id);

            $nextStatus = $request->status;
            if (!$trip->canTransitionTo($nextStatus)) {
                return response()->json([
                    'success' => false,
                    'message' => "انتقال غير مسموح من {$trip->status} إلى {$nextStatus}",
                ], 422);
            }

            $updates = ['status' => $nextStatus];

            if ($nextStatus === Trip::STATUS_ARRIVED) {
                $updates['arrived_at'] = now();
            } elseif ($nextStatus === Trip::STATUS_WAITING) {
                $updates['waiting_started_at'] = now();
            } elseif ($nextStatus === Trip::STATUS_IN_PROGRESS) {
                $updates['started_at'] = now();
                if ($trip->waiting_started_at) {
                    $waitMins = max(0, (int) now()->diffInMinutes($trip->waiting_started_at));
                    $updates['waiting_minutes'] = $waitMins;
                }
            } elseif ($nextStatus === Trip::STATUS_COMPLETED) {
                $updates['completed_at'] = now();
                $actualMins = $trip->started_at
                    ? max(1, (int) now()->diffInMinutes($trip->started_at))
                    : $trip->estimated_duration_mins;
                $waitMins = (int) ($trip->waiting_minutes ?? 0);

                $fareDetails = $this->pricingService->calculateTaxiFare(
                    $trip->vehicleCategory,
                    (float) ($trip->actual_distance_km ?? $trip->estimated_distance_km),
                    $actualMins,
                    (float) $trip->pickup_lat,
                    (float) $trip->pickup_lng,
                    $waitMins
                );
                $finalFare = max(0.0, $fareDetails['calculated_fare'] - (float) $trip->discount_amount);
                $split = $this->pricingService->calculateCommissionSplit($finalFare, $trip->vehicleCategory);

                $updates['actual_duration_mins'] = $actualMins;
                $updates['waiting_fee'] = $fareDetails['waiting_fee'];
                $updates['final_fare'] = $finalFare;
                $updates['commission_rate'] = $split['commission_rate'];
                $updates['commission_amount'] = $split['commission_amount'];
                $updates['captain_net_amount'] = $split['captain_net_amount'];
            } elseif ($nextStatus === Trip::STATUS_PAYMENT_CONFIRMED) {
                $updates['payment_confirmed_at'] = now();
                $updates['payment_status'] = 'paid';

                $finalFare = (float) ($trip->final_fare ?? $trip->estimated_fare);
                $commissionAmount = (float) $trip->commission_amount;
                $captainNet = (float) $trip->captain_net_amount;

                if ($trip->payment_method === 'wallet') {
                    $customerWallet = Wallet::where('user_id', $trip->customer_id)->lockForUpdate()->first();
                    if (!$customerWallet || !$customerWallet->debit(
                        $finalFare,
                        'trip_payment',
                        "دفع أجرة الرحلة {$trip->trip_number}",
                        "Trip payment {$trip->trip_number}",
                        (string) $trip->id
                    )) {
                        return response()->json([
                            'success' => false,
                            'message' => 'رصيد محفظة الزبون غير كافٍ لإتمام التحصيل',
                        ], 400);
                    }
                    $captainWallet = Wallet::firstOrCreate(['user_id' => $captain->user_id], ['balance' => 0, 'currency' => 'IQD', 'points' => 0]);
                    if ($captainNet > 0) {
                        $captainWallet->credit(
                            $captainNet,
                            'captain_earning',
                            "صافي أرباح الرحلة {$trip->trip_number}",
                            "Net trip earning {$trip->trip_number}",
                            (string) $trip->id
                        );
                    }
                } elseif ($commissionAmount > 0) {
                    $captainWallet = Wallet::firstOrCreate(['user_id' => $captain->user_id], ['balance' => 0, 'currency' => 'IQD', 'points' => 0]);
                    $captainWallet->debit(
                        $commissionAmount,
                        'commission_deduction',
                        "عمولة المنصة للرحلة النقدية {$trip->trip_number}",
                        "Platform commission for cash trip {$trip->trip_number}",
                        (string) $trip->id
                    );
                }

                $captain->increment('total_trips_completed');
            } elseif ($nextStatus === Trip::STATUS_CANCELLED) {
                $updates['cancelled_at'] = now();
                $updates['cancelled_by'] = 'captain';
                $updates['cancellation_reason'] = $request->cancellation_reason;
            }

            $trip->update($updates);

            if ($request->filled('lat') && $request->filled('lng')) {
                $captain->update([
                    'current_lat' => $request->lat,
                    'current_lng' => $request->lng,
                    'last_location_at' => now(),
                ]);
            }

            return response()->json([
                'success' => true,
                'message' => 'تم تحديث حالة الرحلة بنجاح',
                'data' => $trip->fresh(),
            ]);
        });
    }

    public function updateLocation(Request $request)
    {
        $request->validate([
            'lat' => 'required|numeric|between:-90,90',
            'lng' => 'required|numeric|between:-180,180',
            'heading' => 'nullable|numeric|between:0,360',
        ]);

        $captain = $request->user()->captain;
        if (!$captain) {
            return response()->json(['success' => false, 'message' => 'ملف الكابتن غير موجود'], 403);
        }

        $captain->update([
            'current_lat' => $request->lat,
            'current_lng' => $request->lng,
            'heading' => $request->heading ?? 0,
            'last_location_at' => now(),
        ]);

        return response()->json(['success' => true]);
    }
}

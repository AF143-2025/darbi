<?php

namespace App\Http\Controllers\Api\V1\Admin;

use App\Models\Captain;
use App\Models\Order;
use App\Models\SystemSetting;
use App\Models\Trip;
use App\Models\User;
use App\Models\VehicleCategory;
use App\Models\Zone;
use Illuminate\Http\Request;
use Illuminate\Routing\Controller;
use Illuminate\Support\Facades\DB;

class AdminDashboardController extends Controller
{
    public function overview()
    {
        $completedStatuses = [Trip::STATUS_COMPLETED, Trip::STATUS_PAYMENT_CONFIRMED];

        return response()->json([
            'success' => true,
            'data' => [
                'total_customers' => User::where('role', 'customer')->count(),
                'total_captains' => Captain::count(),
                'active_captains_online' => Captain::where('is_online', true)->count(),
                'pending_kyc_count' => Captain::where('verification_status', 'pending')->count(),
                'total_trips' => Trip::count(),
                'active_trips' => Trip::whereIn('status', Trip::ACTIVE_STATUSES)->count(),
                'completed_trips' => Trip::whereIn('status', $completedStatuses)->count(),
                'cancelled_trips' => Trip::where('status', Trip::STATUS_CANCELLED)->count(),
                'total_orders' => Order::count(),
                'total_revenue_iqd' => (float) Trip::whereIn('status', $completedStatuses)->sum('final_fare'),
                'total_commission_iqd' => (float) Trip::whereIn('status', $completedStatuses)->sum('commission_amount'),
            ],
        ]);
    }

    public function updateVehiclePricing(Request $request, $id)
    {
        $category = VehicleCategory::findOrFail($id);

        $validated = $request->validate([
            'base_fare' => 'required|numeric|min:0',
            'per_km_rate' => 'required|numeric|min:0',
            'per_minute_rate' => 'required|numeric|min:0',
            'minimum_fare' => 'required|numeric|min:0',
            'cancellation_fee' => 'required|numeric|min:0',
            'free_waiting_minutes' => 'nullable|integer|min:0|max:60',
            'waiting_fee_per_min' => 'nullable|numeric|min:0',
            'commission_rate' => 'nullable|numeric|min:0|max:100',
        ]);

        $category->update($validated);

        return response()->json([
            'success' => true,
            'message' => 'تم تحديث أسعار الفئة بنجاح، وسينعكس التحديث مباشرة في تطبيق الزبون',
            'data' => $category->fresh(),
        ]);
    }

    public function updateZoneSurge(Request $request, $id)
    {
        $zone = Zone::findOrFail($id);

        $validated = $request->validate([
            'surge_multiplier' => 'required|numeric|min:1.0|max:5.0',
            'is_active' => 'nullable|boolean',
        ]);

        $zone->update($validated);

        return response()->json([
            'success' => true,
            'message' => 'تم تحديث مضاعف الذروة للمنطقة بنجاح',
            'data' => $zone->fresh(),
        ]);
    }

    public function updateSettings(Request $request)
    {
        $validated = $request->validate([
            'captain_commission_rate' => 'nullable|numeric|min:0|max:100',
            'free_waiting_minutes' => 'nullable|integer|min:0|max:60',
            'waiting_fee_per_min' => 'nullable|numeric|min:0',
            'min_payout_iqd' => 'nullable|numeric|min:1000',
            'sandbox_otp_enabled' => 'nullable|in:0,1',
        ]);

        foreach ($validated as $key => $val) {
            if ($val !== null) {
                SystemSetting::set($key, (string) $val, 'pricing');
            }
        }

        return response()->json([
            'success' => true,
            'message' => 'تم حفظ إعدادات النظام بنجاح',
        ]);
    }

    public function assignCaptain(Request $request, $id)
    {
        $request->validate(['captain_id' => 'required|exists:captains,id']);

        return DB::transaction(function () use ($request, $id) {
            $captain = Captain::where('is_active', true)
                ->where('verification_status', 'approved')
                ->findOrFail($request->captain_id);

            $affected = Trip::where('id', $id)
                ->where('status', Trip::STATUS_PENDING)
                ->whereNull('captain_id')
                ->update([
                    'captain_id' => $captain->id,
                    'status' => Trip::STATUS_ACCEPTED,
                    'accepted_at' => now(),
                ]);

            if ($affected === 0) {
                return response()->json([
                    'success' => false,
                    'message' => 'الرحلة غير متاحة للإسناد',
                ], 409);
            }

            return response()->json([
                'success' => true,
                'message' => 'تم إسناد الرحلة للكابتن بنجاح',
                'data' => Trip::with(['captain.user', 'customer'])->findOrFail($id),
            ]);
        });
    }

    public function kycDecision(Request $request, $captainId)
    {
        $request->validate([
            'decision' => 'required|in:approved,rejected',
            'reason' => 'required_if:decision,rejected|nullable|string|max:500',
        ]);

        $captain = Captain::findOrFail($captainId);
        $captain->update([
            'verification_status' => $request->decision,
            'rejection_reason' => $request->decision === 'rejected' ? $request->reason : null,
        ]);

        return response()->json([
            'success' => true,
            'message' => 'تم تحديث حالة توثيق الكابتن بنجاح',
            'data' => $captain->fresh(),
        ]);
    }
}

<?php

namespace App\Http\Controllers\Api\V1\Customer;

use App\Models\Coupon;
use App\Models\Wallet;
use Illuminate\Http\Request;
use Illuminate\Routing\Controller;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Validator;

class WalletController extends Controller
{
    public function getWallet(Request $request)
    {
        $user = $request->user();
        $wallet = $user->wallet ?? Wallet::create(['user_id' => $user->id, 'balance' => 0, 'points' => 0]);

        $filter = $request->query('filter', 'all');
        $query = $wallet->transactions()->latest();

        if (in_array($filter, ['credit', 'debit'], true)) {
            $query->where('type', $filter);
        }

        $transactions = $query->paginate(20);

        return response()->json([
            'success' => true,
            'data' => [
                'balance' => (float) $wallet->balance,
                'currency' => $wallet->currency,
                'points' => $wallet->points,
                'is_active' => (bool) $wallet->is_active,
                'transactions' => $transactions->getCollection()->map(fn ($t) => [
                    'id' => $t->id,
                    'transaction_number' => $t->transaction_number,
                    'type' => $t->type,
                    'category' => $t->category,
                    'amount' => (float) $t->amount,
                    'balance_after' => (float) $t->balance_after,
                    'currency' => $t->currency,
                    'description_ar' => $t->description_ar,
                    'description_en' => $t->description_en,
                    'status' => $t->status,
                    'created_at' => $t->created_at?->toIso8601String(),
                ])->values(),
                'pagination' => [
                    'current_page' => $transactions->currentPage(),
                    'last_page' => $transactions->lastPage(),
                    'total' => $transactions->total(),
                ],
            ],
        ]);
    }

    public function topUp(Request $request)
    {
        $validator = Validator::make($request->all(), [
            'amount' => 'required|numeric|min:1000|max:1000000',
            'gateway' => 'required|in:zain_cash,qi_card,mastercard,voucher',
            'voucher_code' => 'required_if:gateway,voucher|string',
        ]);

        if ($validator->fails()) {
            return response()->json([
                'success' => false,
                'message' => $validator->errors()->first(),
            ], 422);
        }

        $user = $request->user();
        $amount = (float) $request->amount;
        $category = 'topup_' . $request->gateway;

        $descAr = match ($request->gateway) {
            'zain_cash' => 'شحن المحفظة عبر زين كاش',
            'qi_card' => 'شحن المحفظة عبر بطاقة كي كارد Qi Card',
            'mastercard' => 'شحن المحفظة عبر ماستركارد',
            'voucher' => 'شحن المحفظة عبر كارت شحن داربي',
        };

        $descEn = match ($request->gateway) {
            'zain_cash' => 'Wallet top-up via Zain Cash',
            'qi_card' => 'Wallet top-up via Qi Card',
            'mastercard' => 'Wallet top-up via Mastercard',
            'voucher' => 'Wallet top-up via Darbi Voucher',
        };

        return DB::transaction(function () use ($user, $amount, $category, $descAr, $descEn) {
            $wallet = Wallet::firstOrCreate(['user_id' => $user->id], ['balance' => 0, 'currency' => 'IQD', 'points' => 0]);
            $transaction = $wallet->credit($amount, $category, $descAr, $descEn);
            $earnedPoints = (int) floor($amount / 1000);
            $wallet->increment('points', $earnedPoints);
            $fresh = $wallet->fresh();

            return response()->json([
                'success' => true,
                'message' => 'تم شحن المحفظة بنجاح بمبلغ ' . number_format($amount) . ' د.ع',
                'data' => [
                    'new_balance' => (float) $fresh->balance,
                    'currency' => $fresh->currency,
                    'points' => $fresh->points,
                    'transaction_number' => $transaction->transaction_number,
                ],
            ]);
        });
    }

    public function applyCoupon(Request $request)
    {
        $request->validate([
            'code' => 'required|string',
            'amount' => 'required|numeric|min:0',
            'service' => 'nullable|in:taxi,food,market,delivery',
        ]);

        $code = strtoupper(trim($request->code));
        $coupon = Coupon::where('code', $code)->first();

        if (!$coupon || !$coupon->isValidFor((float) $request->amount, $request->service ?? 'all')) {
            return response()->json([
                'success' => false,
                'message' => 'كود الخصم غير صالح أو منتهي الصلاحية أو لا ينطبق على هذه الخدمة',
            ], 400);
        }

        $discount = $coupon->calculateDiscount((float) $request->amount);

        return response()->json([
            'success' => true,
            'message' => 'تم تطبيق كود الخصم بنجاح',
            'data' => [
                'code' => $coupon->code,
                'discount_amount' => $discount,
                'currency' => 'IQD',
            ],
        ]);
    }
}

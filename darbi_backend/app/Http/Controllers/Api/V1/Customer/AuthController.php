<?php

namespace App\Http\Controllers\Api\V1\Customer;

use App\Models\SystemSetting;
use App\Models\User;
use App\Models\Wallet;
use Illuminate\Http\Request;
use Illuminate\Routing\Controller;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Hash;
use Illuminate\Support\Facades\Validator;

class AuthController extends Controller
{
    public function requestOtp(Request $request)
    {
        $validator = Validator::make($request->all(), [
            'phone' => ['required', 'string', 'regex:/^(\+964|0)?7[3-9][0-9]{8}$/'],
        ], [
            'phone.required' => 'رقم الهاتف مطلوب',
            'phone.regex' => 'يرجى إدخال رقم هاتف عراقي صحيح مثل 07701234567 أو 07801234567',
        ]);

        if ($validator->fails()) {
            return response()->json([
                'success' => false,
                'message' => $validator->errors()->first(),
                'errors' => $validator->errors(),
            ], 422);
        }

        $phone = $this->formatIraqPhone($request->phone);

        // Rate limit: max 5 active requests per phone in 10 mins
        $recentCount = DB::table('otp_verifications')
            ->where('phone', $phone)
            ->where('role', 'customer')
            ->where('created_at', '>=', now()->subMinutes(10))
            ->count();

        if ($recentCount >= 5) {
            return response()->json([
                'success' => false,
                'message' => 'تم تجاوز الحد المسموح لطلبات رمز التحقق، يرجى الانتظار',
            ], 429);
        }

        $sandbox = SystemSetting::get('sandbox_otp_enabled', '1') === '1';
        $otpCode = str_pad((string) random_int(1000, 9999), 4, '0', STR_PAD_LEFT);

        DB::table('otp_verifications')->insert([
            'phone' => $phone,
            'role' => 'customer',
            'code_hash' => Hash::make($otpCode),
            'attempts' => 0,
            'expires_at' => now()->addMinutes(5),
            'created_at' => now(),
            'updated_at' => now(),
        ]);

        $data = ['phone' => $phone, 'expires_in_seconds' => 300];
        if ($sandbox) {
            $data['demo_otp'] = $otpCode;
        }

        return response()->json([
            'success' => true,
            'message' => 'تم إرسال رمز التحقق بنجاح إلى هاتفك',
            'data' => $data,
        ]);
    }

    public function verifyOtp(Request $request)
    {
        $validator = Validator::make($request->all(), [
            'phone' => ['required', 'string', 'regex:/^(\+964|0)?7[3-9][0-9]{8}$/'],
            'otp' => ['required', 'string', 'size:4'],
            'name' => ['nullable', 'string', 'max:100'],
            'fcm_token' => ['nullable', 'string'],
        ]);

        if ($validator->fails()) {
            return response()->json([
                'success' => false,
                'message' => $validator->errors()->first(),
            ], 422);
        }

        $phone = $this->formatIraqPhone($request->phone);

        $record = DB::table('otp_verifications')
            ->where('phone', $phone)
            ->where('role', 'customer')
            ->whereNull('verified_at')
            ->orderByDesc('id')
            ->first();

        if (!$record || now()->gt($record->expires_at)) {
            return response()->json([
                'success' => false,
                'message' => 'رمز التحقق منتهي الصلاحية أو غير موجود',
            ], 400);
        }

        if ($record->attempts >= 5) {
            return response()->json([
                'success' => false,
                'message' => 'تم حظر الرمز مؤقتاً لكثرة المحاولات الخاطئة',
            ], 429);
        }

        if (!Hash::check($request->otp, $record->code_hash)) {
            DB::table('otp_verifications')->where('id', $record->id)->increment('attempts');
            return response()->json([
                'success' => false,
                'message' => 'رمز التحقق غير صحيح، يرجى المحاولة مرة أخرى',
            ], 400);
        }

        DB::table('otp_verifications')->where('id', $record->id)->update(['verified_at' => now()]);

        $existingUser = User::where('phone', $phone)->first();
        if ($existingUser && $existingUser->role !== 'customer') {
            return response()->json([
                'success' => false,
                'message' => 'رقم الهاتف مسجل لدور مختلف في المنصة',
            ], 403);
        }

        $user = $existingUser ?? User::create([
            'phone' => $phone,
            'name' => $request->name ?: 'زبون داربي',
            'role' => 'customer',
            'status' => 'active',
            'locale' => 'ar',
            'phone_verified_at' => now(),
        ]);

        if ($user->status !== 'active') {
            return response()->json([
                'success' => false,
                'message' => 'حسابك موقوف أو غير مفعل حالياً',
            ], 403);
        }

        if ($request->filled('fcm_token')) {
            $user->update(['fcm_token' => $request->fcm_token]);
        }

        $wallet = Wallet::firstOrCreate(
            ['user_id' => $user->id],
            ['balance' => 0.00, 'currency' => 'IQD', 'points' => 0]
        );

        $token = $user->createToken('darbi_customer_token', ['role:customer'])->plainTextToken;

        return response()->json([
            'success' => true,
            'message' => 'تم تسجيل الدخول بنجاح، مرحباً بك في دَرْبي',
            'data' => [
                'token' => $token,
                'user' => [
                    'id' => $user->id,
                    'name' => $user->name,
                    'phone' => $user->phone,
                    'role' => $user->role,
                    'avatar' => $user->avatar,
                    'rating' => (float) $user->rating,
                    'wallet_balance' => (float) $wallet->balance,
                    'wallet_points' => $wallet->points,
                    'locale' => $user->locale,
                ],
            ],
        ]);
    }

    public function logout(Request $request)
    {
        $request->user()?->currentAccessToken()?->delete();

        return response()->json([
            'success' => true,
            'message' => 'تم تسجيل الخروج بنجاح',
        ]);
    }

    public function profile(Request $request)
    {
        $user = $request->user();
        $wallet = $user->wallet ?? Wallet::create(['user_id' => $user->id]);

        return response()->json([
            'success' => true,
            'data' => [
                'id' => $user->id,
                'name' => $user->name,
                'phone' => $user->phone,
                'email' => $user->email,
                'role' => $user->role,
                'avatar' => $user->avatar,
                'rating' => (float) $user->rating,
                'locale' => $user->locale,
                'wallet' => [
                    'balance' => (float) $wallet->balance,
                    'currency' => $wallet->currency,
                    'points' => $wallet->points,
                ],
            ],
        ]);
    }

    public function updateProfile(Request $request)
    {
        $user = $request->user();

        $validated = $request->validate([
            'name' => 'nullable|string|min:2|max:100',
            'email' => 'nullable|email|unique:users,email,' . $user->id,
            'locale' => 'nullable|in:ar,en',
        ]);

        $updates = array_filter($validated, fn ($v) => $v !== null && $v !== '');
        if (!empty($updates)) {
            $user->update($updates);
        }

        return response()->json([
            'success' => true,
            'message' => 'تم تحديث الملف الشخصي بنجاح',
            'data' => $user->only(['id', 'name', 'phone', 'email', 'role', 'locale', 'rating']),
        ]);
    }

    private function formatIraqPhone(string $phone): string
    {
        $clean = preg_replace('/[^0-9]/', '', $phone);
        if (str_starts_with($clean, '964')) {
            return '+' . $clean;
        }
        if (str_starts_with($clean, '07')) {
            return '+964' . substr($clean, 1);
        }
        if (str_starts_with($clean, '7')) {
            return '+964' . $clean;
        }
        return '+' . $clean;
    }
}

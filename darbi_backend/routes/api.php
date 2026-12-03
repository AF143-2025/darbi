<?php

use Illuminate\Support\Facades\Route;
use App\Http\Controllers\Api\V1\Customer\AuthController;
use App\Http\Controllers\Api\V1\Customer\HomeController;
use App\Http\Controllers\Api\V1\Customer\TripController;
use App\Http\Controllers\Api\V1\Customer\FoodAndMarketController;
use App\Http\Controllers\Api\V1\Customer\DeliveryController;
use App\Http\Controllers\Api\V1\Customer\WalletController;
use App\Http\Controllers\Api\V1\Customer\AddressController;
use App\Http\Controllers\Api\V1\Captain\CaptainTripController;
use App\Http\Controllers\Api\V1\Admin\AdminDashboardController;
use App\Http\Middleware\EnsureUserHasRole;

/*
|--------------------------------------------------------------------------
| DARBI Central API Routes (V1)
|--------------------------------------------------------------------------
*/

Route::prefix('v1')->group(function () {

    // ==========================================
    // 1. CUSTOMER API ROUTES (role:customer)
    // ==========================================
    Route::prefix('customer')->group(function () {
        Route::post('/auth/request-otp', [AuthController::class, 'requestOtp']);
        Route::post('/auth/verify-otp', [AuthController::class, 'verifyOtp']);

        Route::middleware(['auth:sanctum', EnsureUserHasRole::class . ':customer'])->group(function () {
            Route::post('/auth/logout', [AuthController::class, 'logout']);
            Route::get('/profile', [AuthController::class, 'profile']);
            Route::post('/profile/update', [AuthController::class, 'updateProfile']);

            Route::get('/home', [HomeController::class, 'index']);

            // DARBI TAXI
            Route::post('/taxi/estimate-fares', [TripController::class, 'estimateFares']);
            Route::post('/taxi/request-trip', [TripController::class, 'requestTrip']);
            Route::get('/taxi/active-trip', [TripController::class, 'getActiveTrip']);
            Route::post('/taxi/trips/{id}/cancel', [TripController::class, 'cancelTrip']);
            Route::post('/taxi/trips/{id}/rate', [TripController::class, 'rateTrip']);
            Route::get('/taxi/history', [TripController::class, 'tripHistory']);

            // DARBI FOOD & DARBI MARKET
            Route::get('/shops', [FoodAndMarketController::class, 'listShops']);
            Route::get('/shops/{id}', [FoodAndMarketController::class, 'shopDetails']);
            Route::post('/orders/place', [FoodAndMarketController::class, 'placeOrder']);
            Route::get('/orders/active', [FoodAndMarketController::class, 'getActiveOrders']);
            Route::get('/orders/{id}/track', [FoodAndMarketController::class, 'trackOrder']);

            // DARBI DELIVERY
            Route::post('/delivery/estimate', [DeliveryController::class, 'estimateDeliveryFare']);
            Route::post('/delivery/request', [DeliveryController::class, 'requestDelivery']);
            Route::get('/delivery/packages/{id}/track', [DeliveryController::class, 'trackPackage']);

            // DARBI WALLET
            Route::get('/wallet', [WalletController::class, 'getWallet']);
            Route::post('/wallet/topup', [WalletController::class, 'topUp']);
            Route::post('/wallet/apply-coupon', [WalletController::class, 'applyCoupon']);

            // Saved Addresses
            Route::get('/addresses', [AddressController::class, 'index']);
            Route::post('/addresses', [AddressController::class, 'store']);
            Route::delete('/addresses/{id}', [AddressController::class, 'destroy']);
        });
    });

    // ==========================================
    // 2. CAPTAIN API ROUTES (role:captain)
    // ==========================================
    Route::prefix('captain')->middleware(['auth:sanctum', EnsureUserHasRole::class . ':captain'])->group(function () {
        Route::get('/trips/pending', [CaptainTripController::class, 'getPendingRequests']);
        Route::post('/trips/{id}/accept', [CaptainTripController::class, 'acceptTrip']);
        Route::post('/trips/{id}/reject', [CaptainTripController::class, 'rejectTrip']);
        Route::post('/trips/{id}/update-status', [CaptainTripController::class, 'updateStatus']);
        Route::post('/location/update', [CaptainTripController::class, 'updateLocation']);
    });

    // ==========================================
    // 3. ADMIN API ROUTES (role:admin)
    // ==========================================
    Route::prefix('admin')->middleware(['auth:sanctum', EnsureUserHasRole::class . ':admin'])->group(function () {
        Route::get('/overview', [AdminDashboardController::class, 'overview']);
        Route::put('/pricing/categories/{id}', [AdminDashboardController::class, 'updateVehiclePricing']);
        Route::put('/zones/{id}', [AdminDashboardController::class, 'updateZoneSurge']);
        Route::put('/settings', [AdminDashboardController::class, 'updateSettings']);
        Route::post('/trips/{id}/assign', [AdminDashboardController::class, 'assignCaptain']);
        Route::post('/kyc/{captainId}/decision', [AdminDashboardController::class, 'kycDecision']);
    });
});

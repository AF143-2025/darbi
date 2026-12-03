<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

return new class extends Migration
{
    public function up(): void
    {
        // 1. Users Table
        Schema::create('users', function (Blueprint $table) {
            $table->id();
            $table->string('name');
            $table->string('phone', 20)->unique();
            $table->string('email')->nullable()->unique();
            $table->string('password')->nullable();
            $table->string('avatar')->nullable();
            $table->enum('role', ['customer', 'captain', 'admin', 'dispatcher'])->default('customer');
            $table->enum('status', ['active', 'inactive', 'suspended', 'pending_verification'])->default('active');
            $table->decimal('rating', 3, 2)->default(5.00);
            $table->string('locale', 5)->default('ar');
            $table->string('fcm_token')->nullable();
            $table->timestamp('phone_verified_at')->nullable();
            $table->rememberToken();
            $table->timestamps();
            $table->softDeletes();
        });

        // Sanctum Personal Access Tokens
        Schema::create('personal_access_tokens', function (Blueprint $table) {
            $table->id();
            $table->morphs('tokenable');
            $table->string('name');
            $table->string('token', 64)->unique();
            $table->text('abilities')->nullable();
            $table->timestamp('last_used_at')->nullable();
            $table->timestamp('expires_at')->nullable();
            $table->timestamps();
        });

        // OTP Verifications
        Schema::create('otp_verifications', function (Blueprint $table) {
            $table->id();
            $table->string('phone', 20)->index();
            $table->enum('role', ['customer', 'captain'])->default('customer');
            $table->string('code_hash');
            $table->unsignedTinyInteger('attempts')->default(0);
            $table->timestamp('expires_at');
            $table->timestamp('verified_at')->nullable();
            $table->timestamps();
        });

        // 2. Cities & Operational Zones
        Schema::create('cities', function (Blueprint $table) {
            $table->id();
            $table->string('name_ar');
            $table->string('name_en');
            $table->string('country_code', 5)->default('IQ');
            $table->decimal('center_lat', 10, 8);
            $table->decimal('center_lng', 11, 8);
            $table->boolean('is_active')->default(true);
            $table->timestamps();
        });

        Schema::create('zones', function (Blueprint $table) {
            $table->id();
            $table->foreignId('city_id')->constrained()->cascadeOnDelete();
            $table->string('name_ar');
            $table->string('name_en');
            $table->decimal('center_lat', 10, 8)->nullable();
            $table->decimal('center_lng', 11, 8)->nullable();
            $table->decimal('radius_km', 6, 2)->default(4.00);
            $table->json('polygon_coordinates')->nullable();
            $table->decimal('surge_multiplier', 4, 2)->default(1.00);
            $table->boolean('is_active')->default(true);
            $table->timestamps();
        });

        // 3. Vehicle Categories (Taxi Classes)
        Schema::create('vehicle_categories', function (Blueprint $table) {
            $table->id();
            $table->string('name_ar');
            $table->string('name_en');
            $table->string('code')->unique(); // eco, comfort, vip, women
            $table->decimal('base_fare', 10, 2); // IQD
            $table->decimal('per_km_rate', 10, 2); // IQD per km
            $table->decimal('per_minute_rate', 10, 2); // IQD per min
            $table->decimal('minimum_fare', 10, 2); // IQD min fare
            $table->decimal('cancellation_fee', 10, 2)->default(1500.00);
            $table->integer('free_waiting_minutes')->default(5);
            $table->decimal('waiting_fee_per_min', 10, 2)->default(250.00);
            $table->decimal('commission_rate', 5, 2)->nullable(); // Optional per-category override %
            $table->integer('capacity')->default(4);
            $table->string('icon_url')->nullable();
            $table->text('description_ar')->nullable();
            $table->text('description_en')->nullable();
            $table->integer('sort_order')->default(0);
            $table->boolean('is_active')->default(true);
            $table->timestamps();
        });

        // 4. Captains Profile & State
        Schema::create('captains', function (Blueprint $table) {
            $table->id();
            $table->foreignId('user_id')->unique()->constrained('users')->cascadeOnDelete();
            $table->foreignId('city_id')->nullable()->constrained('cities')->nullOnDelete();
            $table->string('national_id_number')->nullable();
            $table->string('license_number')->nullable();
            $table->date('license_expiry')->nullable();
            $table->boolean('is_active')->default(true);
            $table->boolean('is_online')->default(false);
            $table->boolean('auto_accept')->default(false);
            $table->boolean('destination_mode_enabled')->default(false);
            $table->decimal('destination_lat', 10, 8)->nullable();
            $table->decimal('destination_lng', 11, 8)->nullable();
            $table->string('destination_label')->nullable();
            $table->decimal('current_lat', 10, 8)->nullable();
            $table->decimal('current_lng', 11, 8)->nullable();
            $table->decimal('heading', 5, 2)->nullable();
            $table->timestamp('last_location_at')->nullable();
            $table->timestamp('online_started_at')->nullable();
            $table->integer('total_trips_completed')->default(0);
            $table->decimal('acceptance_rate', 5, 2)->default(100.00);
            $table->decimal('cancellation_rate', 5, 2)->default(0.00);
            $table->enum('verification_status', ['pending', 'approved', 'rejected'])->default('pending');
            $table->text('rejection_reason')->nullable();
            $table->timestamps();

            $table->index(['is_online', 'is_active', 'verification_status'], 'captains_dispatch_idx');
        });

        // 4b. Captain KYC Documents
        Schema::create('captain_documents', function (Blueprint $table) {
            $table->id();
            $table->foreignId('captain_id')->constrained('captains')->cascadeOnDelete();
            $table->enum('doc_type', ['national_id', 'driver_license', 'vehicle_registration', 'vehicle_photo', 'profile_photo']);
            $table->string('file_url');
            $table->enum('status', ['pending', 'approved', 'rejected'])->default('pending');
            $table->text('rejection_reason')->nullable();
            $table->foreignId('reviewed_by')->nullable()->constrained('users')->nullOnDelete();
            $table->timestamp('reviewed_at')->nullable();
            $table->timestamps();
        });

        // 5. Captain Vehicles
        Schema::create('captain_vehicles', function (Blueprint $table) {
            $table->id();
            $table->foreignId('captain_id')->constrained('captains')->cascadeOnDelete();
            $table->foreignId('vehicle_category_id')->constrained('vehicle_categories')->restrictOnDelete();
            $table->string('make');
            $table->string('model');
            $table->integer('year');
            $table->string('color');
            $table->string('plate_number');
            $table->string('plate_letter')->nullable();
            $table->string('plate_governorate')->default('بغداد');
            $table->string('registration_card_url')->nullable();
            $table->string('vehicle_photo_url')->nullable();
            $table->boolean('is_active')->default(true);
            $table->timestamps();
        });

        // 6. Trips Table (DARBI TAXI — 8-State Lifecycle + Commission & Waiting Fee)
        Schema::create('trips', function (Blueprint $table) {
            $table->id();
            $table->string('trip_number')->unique();
            $table->string('idempotency_key', 100)->nullable()->unique();
            $table->foreignId('customer_id')->constrained('users')->restrictOnDelete();
            $table->foreignId('captain_id')->nullable()->constrained('captains')->nullOnDelete();
            $table->foreignId('vehicle_category_id')->constrained('vehicle_categories')->restrictOnDelete();

            // Locations
            $table->decimal('pickup_lat', 10, 8);
            $table->decimal('pickup_lng', 11, 8);
            $table->string('pickup_address');
            $table->decimal('dropoff_lat', 10, 8);
            $table->decimal('dropoff_lng', 11, 8);
            $table->string('dropoff_address');

            // Metrics
            $table->decimal('estimated_distance_km', 8, 2);
            $table->integer('estimated_duration_mins');
            $table->decimal('actual_distance_km', 8, 2)->nullable();
            $table->integer('actual_duration_mins')->nullable();
            $table->integer('waiting_minutes')->default(0);

            // Pricing (IQD)
            $table->decimal('base_fare', 10, 2);
            $table->decimal('distance_fare', 10, 2);
            $table->decimal('time_fare', 10, 2);
            $table->decimal('waiting_fee', 10, 2)->default(0.00);
            $table->decimal('surge_multiplier', 4, 2)->default(1.00);
            $table->string('coupon_code', 50)->nullable();
            $table->decimal('discount_amount', 10, 2)->default(0.00);
            $table->decimal('estimated_fare', 10, 2);
            $table->decimal('final_fare', 10, 2)->nullable();
            $table->decimal('commission_rate', 5, 2)->default(0.00);
            $table->decimal('commission_amount', 10, 2)->default(0.00);
            $table->decimal('captain_net_amount', 10, 2)->default(0.00);
            $table->decimal('tip_amount', 10, 2)->default(0.00);
            $table->string('currency', 5)->default('IQD');

            // Payment
            $table->enum('payment_method', ['cash', 'wallet', 'zain_cash', 'qi_card'])->default('cash');
            $table->enum('payment_status', ['pending', 'paid', 'refunded', 'failed'])->default('pending');

            // Unified 8-State Trip Lifecycle + pending/no_driver_found
            $table->enum('status', [
                'pending',
                'accepted',
                'arriving',
                'arrived',
                'waiting',
                'in_progress',
                'completed',
                'payment_confirmed',
                'cancelled',
                'no_driver_found'
            ])->default('pending')->index();

            $table->json('rejected_captain_ids')->nullable();
            $table->string('cancellation_reason')->nullable();
            $table->enum('cancelled_by', ['customer', 'captain', 'admin', 'system'])->nullable();
            $table->decimal('cancellation_fee_applied', 10, 2)->default(0.00);

            // Timestamps
            $table->timestamp('accepted_at')->nullable();
            $table->timestamp('arrived_at')->nullable();
            $table->timestamp('waiting_started_at')->nullable();
            $table->timestamp('started_at')->nullable();
            $table->timestamp('completed_at')->nullable();
            $table->timestamp('payment_confirmed_at')->nullable();
            $table->timestamp('cancelled_at')->nullable();
            $table->timestamps();
        });

        // 6b. Trip Chat Messages
        Schema::create('trip_messages', function (Blueprint $table) {
            $table->id();
            $table->foreignId('trip_id')->constrained('trips')->cascadeOnDelete();
            $table->foreignId('sender_id')->constrained('users')->cascadeOnDelete();
            $table->enum('sender_role', ['customer', 'captain', 'admin']);
            $table->text('message');
            $table->timestamps();
        });

        // 7. Restaurants and Market Shops
        Schema::create('shops', function (Blueprint $table) {
            $table->id();
            $table->string('name_ar');
            $table->string('name_en');
            $table->enum('type', ['food', 'market']);
            $table->string('category_tag')->nullable();
            $table->string('logo_url')->nullable();
            $table->string('cover_url')->nullable();
            $table->decimal('rating', 3, 2)->default(4.80);
            $table->integer('review_count')->default(0);
            $table->integer('estimated_delivery_mins')->default(30);
            $table->decimal('delivery_fee', 10, 2)->default(2500.00);
            $table->decimal('min_order_amount', 10, 2)->default(5000.00);
            $table->decimal('lat', 10, 8);
            $table->decimal('lng', 11, 8);
            $table->string('address_text');
            $table->boolean('is_open')->default(true);
            $table->boolean('is_featured')->default(false);
            $table->timestamps();
        });

        // 8. Product Categories
        Schema::create('product_categories', function (Blueprint $table) {
            $table->id();
            $table->foreignId('shop_id')->constrained('shops')->cascadeOnDelete();
            $table->string('name_ar');
            $table->string('name_en');
            $table->integer('sort_order')->default(0);
            $table->boolean('is_active')->default(true);
            $table->timestamps();
        });

        // 9. Products / Menu Items
        Schema::create('products', function (Blueprint $table) {
            $table->id();
            $table->foreignId('shop_id')->constrained('shops')->cascadeOnDelete();
            $table->foreignId('product_category_id')->constrained('product_categories')->cascadeOnDelete();
            $table->string('name_ar');
            $table->string('name_en');
            $table->text('description_ar')->nullable();
            $table->text('description_en')->nullable();
            $table->decimal('price', 10, 2);
            $table->decimal('discount_price', 10, 2)->nullable();
            $table->string('image_url')->nullable();
            $table->boolean('is_available')->default(true);
            $table->integer('calories')->nullable();
            $table->timestamps();
        });

        // 10. Orders Table
        Schema::create('orders', function (Blueprint $table) {
            $table->id();
            $table->string('order_number')->unique();
            $table->foreignId('customer_id')->constrained('users')->restrictOnDelete();
            $table->foreignId('shop_id')->constrained('shops')->restrictOnDelete();
            $table->foreignId('captain_id')->nullable()->constrained('captains')->nullOnDelete();
            $table->enum('order_type', ['food', 'market']);

            $table->enum('status', [
                'pending',
                'confirmed',
                'preparing',
                'ready_for_pickup',
                'out_for_delivery',
                'delivered',
                'cancelled'
            ])->default('pending');

            $table->string('delivery_address');
            $table->decimal('delivery_lat', 10, 8);
            $table->decimal('delivery_lng', 11, 8);
            $table->string('customer_phone', 20);
            $table->text('notes')->nullable();

            $table->decimal('subtotal', 10, 2);
            $table->decimal('delivery_fee', 10, 2);
            $table->string('coupon_code', 50)->nullable();
            $table->decimal('discount_amount', 10, 2)->default(0.00);
            $table->decimal('total_amount', 10, 2);
            $table->string('currency', 5)->default('IQD');

            $table->enum('payment_method', ['cash', 'wallet', 'zain_cash', 'qi_card'])->default('cash');
            $table->enum('payment_status', ['pending', 'paid', 'refunded'])->default('pending');

            $table->integer('estimated_delivery_mins')->default(35);
            $table->timestamp('delivered_at')->nullable();
            $table->timestamps();
        });

        // 11. Order Items
        Schema::create('order_items', function (Blueprint $table) {
            $table->id();
            $table->foreignId('order_id')->constrained('orders')->cascadeOnDelete();
            $table->foreignId('product_id')->constrained('products')->restrictOnDelete();
            $table->string('product_name_ar');
            $table->decimal('unit_price', 10, 2);
            $table->integer('quantity');
            $table->decimal('total_price', 10, 2);
            $table->text('special_notes')->nullable();
            $table->timestamps();
        });

        // 12. Delivery Packages
        Schema::create('delivery_packages', function (Blueprint $table) {
            $table->id();
            $table->string('tracking_number')->unique();
            $table->foreignId('customer_id')->constrained('users')->restrictOnDelete();
            $table->foreignId('captain_id')->nullable()->constrained('captains')->nullOnDelete();

            $table->string('sender_name');
            $table->string('sender_phone', 20);
            $table->string('pickup_address');
            $table->decimal('pickup_lat', 10, 8);
            $table->decimal('pickup_lng', 11, 8);

            $table->string('recipient_name');
            $table->string('recipient_phone', 20);
            $table->string('dropoff_address');
            $table->decimal('dropoff_lat', 10, 8);
            $table->decimal('dropoff_lng', 11, 8);

            $table->enum('package_type', ['documents', 'small_box', 'medium_box', 'large_cargo', 'fragile'])->default('small_box');
            $table->decimal('weight_kg', 5, 2)->default(1.00);
            $table->boolean('is_fragile')->default(false);
            $table->text('package_description')->nullable();

            $table->decimal('distance_km', 8, 2);
            $table->decimal('delivery_fee', 10, 2);
            $table->string('currency', 5)->default('IQD');
            $table->enum('payment_method', ['cash_pickup', 'cash_delivery', 'wallet', 'zain_cash', 'qi_card'])->default('wallet');
            $table->enum('payment_status', ['pending', 'paid', 'refunded', 'failed'])->default('pending');

            $table->enum('status', [
                'pending',
                'assigned',
                'picked_up',
                'in_transit',
                'delivered',
                'cancelled'
            ])->default('pending');

            $table->timestamp('delivered_at')->nullable();
            $table->timestamps();
        });

        // 13. Wallets & Transactions
        Schema::create('wallets', function (Blueprint $table) {
            $table->id();
            $table->foreignId('user_id')->unique()->constrained('users')->cascadeOnDelete();
            $table->decimal('balance', 12, 2)->default(0.00);
            $table->string('currency', 5)->default('IQD');
            $table->integer('points')->default(0);
            $table->boolean('is_active')->default(true);
            $table->timestamps();
        });

        Schema::create('wallet_transactions', function (Blueprint $table) {
            $table->id();
            $table->string('transaction_number')->unique();
            $table->foreignId('wallet_id')->constrained('wallets')->cascadeOnDelete();
            $table->enum('type', ['credit', 'debit']);
            $table->enum('category', [
                'topup_zain_cash',
                'topup_qi_card',
                'topup_mastercard',
                'topup_voucher',
                'trip_payment',
                'order_payment',
                'delivery_payment',
                'captain_earning',
                'commission_deduction',
                'captain_withdrawal',
                'admin_adjustment',
                'tip_credit',
                'tip_debit',
                'cancellation_fee',
                'refund',
                'cashback',
                'bonus'
            ]);
            $table->decimal('amount', 12, 2);
            $table->decimal('balance_after', 12, 2);
            $table->string('currency', 5)->default('IQD');
            $table->string('reference_id')->nullable();
            $table->string('description_ar');
            $table->string('description_en');
            $table->enum('status', ['completed', 'pending', 'failed'])->default('completed');
            $table->timestamps();
        });

        // 13b. Captain Payout Requests
        Schema::create('payout_requests', function (Blueprint $table) {
            $table->id();
            $table->foreignId('captain_id')->constrained('captains')->cascadeOnDelete();
            $table->foreignId('user_id')->constrained('users')->cascadeOnDelete();
            $table->enum('gateway', ['zain_cash', 'qi_card', 'bank_transfer']);
            $table->string('account_number');
            $table->decimal('amount', 12, 2);
            $table->enum('status', ['pending', 'approved', 'rejected'])->default('pending');
            $table->text('admin_notes')->nullable();
            $table->foreignId('processed_by')->nullable()->constrained('users')->nullOnDelete();
            $table->timestamp('processed_at')->nullable();
            $table->timestamps();
        });

        // 14. Saved Addresses
        Schema::create('saved_addresses', function (Blueprint $table) {
            $table->id();
            $table->foreignId('user_id')->constrained('users')->cascadeOnDelete();
            $table->string('title');
            $table->enum('type', ['home', 'work', 'other'])->default('other');
            $table->string('address_text');
            $table->decimal('lat', 10, 8);
            $table->decimal('lng', 11, 8);
            $table->string('floor_or_apartment')->nullable();
            $table->boolean('is_default')->default(false);
            $table->timestamps();
        });

        // 15. Reviews & Ratings (Unique per user + target)
        Schema::create('reviews', function (Blueprint $table) {
            $table->id();
            $table->foreignId('user_id')->constrained('users')->cascadeOnDelete();
            $table->morphs('reviewable');
            $table->decimal('rating', 2, 1);
            $table->text('comment')->nullable();
            $table->timestamps();

            $table->unique(['user_id', 'reviewable_type', 'reviewable_id'], 'reviews_unique_user_target');
        });

        // 16. Coupons & Discounts
        Schema::create('coupons', function (Blueprint $table) {
            $table->id();
            $table->string('code')->unique();
            $table->enum('discount_type', ['percentage', 'fixed']);
            $table->decimal('discount_value', 10, 2);
            $table->decimal('min_spend', 10, 2)->default(0.00);
            $table->decimal('max_discount', 10, 2)->nullable();
            $table->enum('service_type', ['all', 'taxi', 'food', 'market', 'delivery'])->default('all');
            $table->timestamp('valid_from')->nullable();
            $table->timestamp('valid_until')->nullable();
            $table->integer('max_uses')->default(1000);
            $table->integer('uses_count')->default(0);
            $table->boolean('is_active')->default(true);
            $table->timestamps();
        });

        // 17. System Settings & Dynamic Pricing Rules
        Schema::create('system_settings', function (Blueprint $table) {
            $table->id();
            $table->string('key')->unique();
            $table->text('value');
            $table->string('group')->default('general');
            $table->string('description')->nullable();
            $table->timestamps();
        });

        // 18. Complaints & Support Tickets
        Schema::create('complaints', function (Blueprint $table) {
            $table->id();
            $table->foreignId('user_id')->constrained('users')->cascadeOnDelete();
            $table->foreignId('trip_id')->nullable()->constrained('trips')->nullOnDelete();
            $table->enum('role', ['customer', 'captain']);
            $table->string('subject');
            $table->text('description');
            $table->enum('status', ['open', 'in_review', 'resolved', 'dismissed'])->default('open');
            $table->text('resolution_notes')->nullable();
            $table->foreignId('resolved_by')->nullable()->constrained('users')->nullOnDelete();
            $table->timestamp('resolved_at')->nullable();
            $table->timestamps();
        });

        // 19. Notifications & Audit Logs
        Schema::create('notifications', function (Blueprint $table) {
            $table->id();
            $table->foreignId('user_id')->constrained('users')->cascadeOnDelete();
            $table->string('title_ar');
            $table->string('title_en');
            $table->text('body_ar');
            $table->text('body_en');
            $table->string('type')->default('general');
            $table->json('data')->nullable();
            $table->timestamp('read_at')->nullable();
            $table->timestamps();
        });

        Schema::create('audit_logs', function (Blueprint $table) {
            $table->id();
            $table->foreignId('actor_id')->nullable()->constrained('users')->nullOnDelete();
            $table->string('action');
            $table->string('target_type')->nullable();
            $table->unsignedBigInteger('target_id')->nullable();
            $table->json('details')->nullable();
            $table->timestamp('created_at')->useCurrent();
        });
    }

    public function down(): void
    {
        Schema::dropIfExists('audit_logs');
        Schema::dropIfExists('notifications');
        Schema::dropIfExists('complaints');
        Schema::dropIfExists('system_settings');
        Schema::dropIfExists('coupons');
        Schema::dropIfExists('reviews');
        Schema::dropIfExists('saved_addresses');
        Schema::dropIfExists('payout_requests');
        Schema::dropIfExists('wallet_transactions');
        Schema::dropIfExists('wallets');
        Schema::dropIfExists('delivery_packages');
        Schema::dropIfExists('order_items');
        Schema::dropIfExists('orders');
        Schema::dropIfExists('products');
        Schema::dropIfExists('product_categories');
        Schema::dropIfExists('shops');
        Schema::dropIfExists('trip_messages');
        Schema::dropIfExists('trips');
        Schema::dropIfExists('captain_vehicles');
        Schema::dropIfExists('captain_documents');
        Schema::dropIfExists('captains');
        Schema::dropIfExists('vehicle_categories');
        Schema::dropIfExists('zones');
        Schema::dropIfExists('cities');
        Schema::dropIfExists('otp_verifications');
        Schema::dropIfExists('personal_access_tokens');
        Schema::dropIfExists('users');
    }
};

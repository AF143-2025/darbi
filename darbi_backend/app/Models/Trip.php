<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Factories\HasFactory;

class Trip extends Model
{
    use HasFactory;

    const STATUS_PENDING = 'pending';
    const STATUS_ACCEPTED = 'accepted';
    const STATUS_ARRIVING = 'arriving';
    const STATUS_ARRIVED = 'arrived';
    const STATUS_WAITING = 'waiting';
    const STATUS_IN_PROGRESS = 'in_progress';
    const STATUS_COMPLETED = 'completed';
    const STATUS_PAYMENT_CONFIRMED = 'payment_confirmed';
    const STATUS_CANCELLED = 'cancelled';
    const STATUS_NO_DRIVER_FOUND = 'no_driver_found';

    const ACTIVE_STATUSES = [
        self::STATUS_PENDING,
        self::STATUS_ACCEPTED,
        self::STATUS_ARRIVING,
        self::STATUS_ARRIVED,
        self::STATUS_WAITING,
        self::STATUS_IN_PROGRESS,
        self::STATUS_COMPLETED,
    ];

    const ALLOWED_TRANSITIONS = [
        self::STATUS_PENDING => [self::STATUS_ACCEPTED, self::STATUS_CANCELLED, self::STATUS_NO_DRIVER_FOUND],
        self::STATUS_ACCEPTED => [self::STATUS_ARRIVING, self::STATUS_CANCELLED],
        self::STATUS_ARRIVING => [self::STATUS_ARRIVED, self::STATUS_CANCELLED],
        self::STATUS_ARRIVED => [self::STATUS_WAITING, self::STATUS_IN_PROGRESS, self::STATUS_CANCELLED],
        self::STATUS_WAITING => [self::STATUS_IN_PROGRESS, self::STATUS_CANCELLED],
        self::STATUS_IN_PROGRESS => [self::STATUS_COMPLETED],
        self::STATUS_COMPLETED => [self::STATUS_PAYMENT_CONFIRMED],
        self::STATUS_PAYMENT_CONFIRMED => [],
        self::STATUS_CANCELLED => [],
        self::STATUS_NO_DRIVER_FOUND => [],
    ];

    protected $fillable = [
        'trip_number',
        'idempotency_key',
        'customer_id',
        'captain_id',
        'vehicle_category_id',
        'pickup_lat',
        'pickup_lng',
        'pickup_address',
        'dropoff_lat',
        'dropoff_lng',
        'dropoff_address',
        'estimated_distance_km',
        'estimated_duration_mins',
        'actual_distance_km',
        'actual_duration_mins',
        'waiting_minutes',
        'base_fare',
        'distance_fare',
        'time_fare',
        'waiting_fee',
        'surge_multiplier',
        'coupon_code',
        'discount_amount',
        'estimated_fare',
        'final_fare',
        'commission_rate',
        'commission_amount',
        'captain_net_amount',
        'tip_amount',
        'currency',
        'payment_method',
        'payment_status',
        'status',
        'rejected_captain_ids',
        'cancellation_reason',
        'cancelled_by',
        'cancellation_fee_applied',
        'accepted_at',
        'arrived_at',
        'waiting_started_at',
        'started_at',
        'completed_at',
        'payment_confirmed_at',
        'cancelled_at',
    ];

    protected $casts = [
        'pickup_lat' => 'decimal:8',
        'pickup_lng' => 'decimal:8',
        'dropoff_lat' => 'decimal:8',
        'dropoff_lng' => 'decimal:8',
        'estimated_distance_km' => 'decimal:2',
        'actual_distance_km' => 'decimal:2',
        'base_fare' => 'decimal:2',
        'distance_fare' => 'decimal:2',
        'time_fare' => 'decimal:2',
        'waiting_fee' => 'decimal:2',
        'surge_multiplier' => 'decimal:2',
        'discount_amount' => 'decimal:2',
        'estimated_fare' => 'decimal:2',
        'final_fare' => 'decimal:2',
        'commission_rate' => 'decimal:2',
        'commission_amount' => 'decimal:2',
        'captain_net_amount' => 'decimal:2',
        'tip_amount' => 'decimal:2',
        'cancellation_fee_applied' => 'decimal:2',
        'rejected_captain_ids' => 'array',
        'accepted_at' => 'datetime',
        'arrived_at' => 'datetime',
        'waiting_started_at' => 'datetime',
        'started_at' => 'datetime',
        'completed_at' => 'datetime',
        'payment_confirmed_at' => 'datetime',
        'cancelled_at' => 'datetime',
    ];

    public function customer()
    {
        return $this->belongsTo(User::class, 'customer_id');
    }

    public function captain()
    {
        return $this->belongsTo(Captain::class);
    }

    public function vehicleCategory()
    {
        return $this->belongsTo(VehicleCategory::class);
    }

    public function review()
    {
        return $this->morphOne(Review::class, 'reviewable');
    }

    public function canTransitionTo(string $nextStatus): bool
    {
        return in_array($nextStatus, self::ALLOWED_TRANSITIONS[$this->status] ?? [], true);
    }

    public function canBeCancelled(): bool
    {
        return in_array($this->status, [
            self::STATUS_PENDING,
            self::STATUS_ACCEPTED,
            self::STATUS_ARRIVING,
            self::STATUS_ARRIVED,
            self::STATUS_WAITING,
        ], true);
    }
}

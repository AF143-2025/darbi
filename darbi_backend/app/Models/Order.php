<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Factories\HasFactory;

class Order extends Model
{
    use HasFactory;

    const STATUS_PENDING = 'pending';
    const STATUS_CONFIRMED = 'confirmed';
    const STATUS_PREPARING = 'preparing';
    const STATUS_READY = 'ready_for_pickup';
    const STATUS_OUT_FOR_DELIVERY = 'out_for_delivery';
    const STATUS_DELIVERED = 'delivered';
    const STATUS_CANCELLED = 'cancelled';

    protected $fillable = [
        'order_number',
        'customer_id',
        'shop_id',
        'captain_id',
        'order_type',
        'status',
        'delivery_address',
        'delivery_lat',
        'delivery_lng',
        'customer_phone',
        'notes',
        'subtotal',
        'delivery_fee',
        'discount_amount',
        'total_amount',
        'currency',
        'payment_method',
        'payment_status',
        'estimated_delivery_mins',
        'delivered_at',
    ];

    protected $casts = [
        'delivery_lat' => 'decimal:8',
        'delivery_lng' => 'decimal:8',
        'subtotal' => 'decimal:2',
        'delivery_fee' => 'decimal:2',
        'discount_amount' => 'decimal:2',
        'total_amount' => 'decimal:2',
        'delivered_at' => 'datetime',
    ];

    public function customer()
    {
        return $this->belongsTo(User::class, 'customer_id');
    }

    public function shop()
    {
        return $this->belongsTo(Shop::class);
    }

    public function captain()
    {
        return $this->belongsTo(Captain::class);
    }

    public function items()
    {
        return $this->hasMany(OrderItem::class);
    }

    public function review()
    {
        return $this->morphOne(Review::class, 'reviewable');
    }
}

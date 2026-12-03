<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Factories\HasFactory;

class DeliveryPackage extends Model
{
    use HasFactory;

    protected $fillable = [
        'tracking_number',
        'customer_id',
        'captain_id',
        'sender_name',
        'sender_phone',
        'pickup_address',
        'pickup_lat',
        'pickup_lng',
        'recipient_name',
        'recipient_phone',
        'dropoff_address',
        'dropoff_lat',
        'dropoff_lng',
        'package_type',
        'weight_kg',
        'is_fragile',
        'package_description',
        'distance_km',
        'delivery_fee',
        'currency',
        'payment_method',
        'payment_status',
        'status',
        'delivered_at',
    ];

    protected $casts = [
        'pickup_lat' => 'decimal:8',
        'pickup_lng' => 'decimal:8',
        'dropoff_lat' => 'decimal:8',
        'dropoff_lng' => 'decimal:8',
        'weight_kg' => 'decimal:2',
        'is_fragile' => 'boolean',
        'distance_km' => 'decimal:2',
        'delivery_fee' => 'decimal:2',
        'delivered_at' => 'datetime',
    ];

    public function customer()
    {
        return $this->belongsTo(User::class, 'customer_id');
    }

    public function captain()
    {
        return $this->belongsTo(Captain::class);
    }
}

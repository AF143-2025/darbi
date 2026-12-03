<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Factories\HasFactory;

class VehicleCategory extends Model
{
    use HasFactory;

    protected $fillable = [
        'name_ar',
        'name_en',
        'code',
        'base_fare',
        'per_km_rate',
        'per_minute_rate',
        'minimum_fare',
        'cancellation_fee',
        'free_waiting_minutes',
        'waiting_fee_per_min',
        'commission_rate',
        'capacity',
        'icon_url',
        'description_ar',
        'description_en',
        'sort_order',
        'is_active',
    ];

    protected $casts = [
        'base_fare' => 'decimal:2',
        'per_km_rate' => 'decimal:2',
        'per_minute_rate' => 'decimal:2',
        'minimum_fare' => 'decimal:2',
        'cancellation_fee' => 'decimal:2',
        'free_waiting_minutes' => 'integer',
        'waiting_fee_per_min' => 'decimal:2',
        'commission_rate' => 'decimal:2',
        'is_active' => 'boolean',
    ];

    public function captainVehicles()
    {
        return $this->hasMany(CaptainVehicle::class);
    }

    public function trips()
    {
        return $this->hasMany(Trip::class);
    }
}

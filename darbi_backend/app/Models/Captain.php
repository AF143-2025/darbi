<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Factories\HasFactory;

class Captain extends Model
{
    use HasFactory;

    protected $fillable = [
        'user_id',
        'city_id',
        'national_id_number',
        'license_number',
        'license_expiry',
        'is_active',
        'is_online',
        'auto_accept',
        'destination_mode_enabled',
        'destination_lat',
        'destination_lng',
        'destination_label',
        'current_lat',
        'current_lng',
        'heading',
        'last_location_at',
        'online_started_at',
        'total_trips_completed',
        'acceptance_rate',
        'cancellation_rate',
        'verification_status',
        'rejection_reason',
    ];

    protected $casts = [
        'is_active' => 'boolean',
        'is_online' => 'boolean',
        'auto_accept' => 'boolean',
        'destination_mode_enabled' => 'boolean',
        'destination_lat' => 'decimal:8',
        'destination_lng' => 'decimal:8',
        'current_lat' => 'decimal:8',
        'current_lng' => 'decimal:8',
        'heading' => 'decimal:2',
        'last_location_at' => 'datetime',
        'online_started_at' => 'datetime',
        'license_expiry' => 'date',
    ];

    public function user()
    {
        return $this->belongsTo(User::class);
    }

    public function city()
    {
        return $this->belongsTo(City::class);
    }

    public function vehicle()
    {
        return $this->hasOne(CaptainVehicle::class)->where('is_active', true);
    }

    public function vehicles()
    {
        return $this->hasMany(CaptainVehicle::class);
    }

    public function trips()
    {
        return $this->hasMany(Trip::class);
    }

    public function orders()
    {
        return $this->hasMany(Order::class);
    }

    public function deliveryPackages()
    {
        return $this->hasMany(DeliveryPackage::class);
    }
}

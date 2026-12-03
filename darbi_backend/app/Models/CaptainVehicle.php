<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Factories\HasFactory;

class CaptainVehicle extends Model
{
    use HasFactory;

    protected $fillable = [
        'captain_id',
        'vehicle_category_id',
        'make',
        'model',
        'year',
        'color',
        'plate_number',
        'plate_letter',
        'plate_governorate',
        'registration_card_url',
        'vehicle_photo_url',
        'is_active',
    ];

    protected $casts = [
        'year' => 'integer',
        'is_active' => 'boolean',
    ];

    public function captain()
    {
        return $this->belongsTo(Captain::class);
    }

    public function category()
    {
        return $this->belongsTo(VehicleCategory::class, 'vehicle_category_id');
    }
}

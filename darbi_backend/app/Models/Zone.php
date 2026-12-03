<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Factories\HasFactory;

class Zone extends Model
{
    use HasFactory;

    protected $fillable = [
        'city_id',
        'name_ar',
        'name_en',
        'polygon_coordinates',
        'surge_multiplier',
        'is_active',
    ];

    protected $casts = [
        'polygon_coordinates' => 'array',
        'surge_multiplier' => 'decimal:2',
        'is_active' => 'boolean',
    ];

    public function city()
    {
        return $this->belongsTo(City::class);
    }
}

<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Factories\HasFactory;

class City extends Model
{
    use HasFactory;

    protected $fillable = [
        'name_ar',
        'name_en',
        'country_code',
        'center_lat',
        'center_lng',
        'is_active',
    ];

    protected $casts = [
        'center_lat' => 'decimal:8',
        'center_lng' => 'decimal:8',
        'is_active' => 'boolean',
    ];

    public function zones()
    {
        return $this->hasMany(Zone::class);
    }

    public function captains()
    {
        return $this->hasMany(Captain::class);
    }
}

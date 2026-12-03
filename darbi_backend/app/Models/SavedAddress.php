<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Factories\HasFactory;

class SavedAddress extends Model
{
    use HasFactory;

    protected $fillable = [
        'user_id',
        'title',
        'type', // home, work, other
        'address_text',
        'lat',
        'lng',
        'floor_or_apartment',
        'is_default',
    ];

    protected $casts = [
        'lat' => 'decimal:8',
        'lng' => 'decimal:8',
        'is_default' => 'boolean',
    ];

    public function user()
    {
        return $this->belongsTo(User::class);
    }
}

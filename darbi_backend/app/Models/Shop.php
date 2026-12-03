<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Factories\HasFactory;

class Shop extends Model
{
    use HasFactory;

    protected $fillable = [
        'name_ar',
        'name_en',
        'type', // food, market
        'category_tag',
        'logo_url',
        'cover_url',
        'rating',
        'review_count',
        'estimated_delivery_mins',
        'delivery_fee',
        'min_order_amount',
        'lat',
        'lng',
        'address_text',
        'is_open',
        'is_featured',
    ];

    protected $casts = [
        'rating' => 'decimal:2',
        'delivery_fee' => 'decimal:2',
        'min_order_amount' => 'decimal:2',
        'lat' => 'decimal:8',
        'lng' => 'decimal:8',
        'is_open' => 'boolean',
        'is_featured' => 'boolean',
    ];

    public function categories()
    {
        return $this->hasMany(ProductCategory::class)->orderBy('sort_order');
    }

    public function products()
    {
        return $this->hasMany(Product::class);
    }

    public function orders()
    {
        return $this->hasMany(Order::class);
    }
}

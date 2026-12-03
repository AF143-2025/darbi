<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Factories\HasFactory;

class Coupon extends Model
{
    use HasFactory;

    protected $fillable = [
        'code',
        'discount_type',
        'discount_value',
        'min_spend',
        'max_discount',
        'service_type',
        'valid_from',
        'valid_until',
        'max_uses',
        'uses_count',
        'is_active',
    ];

    protected $casts = [
        'discount_value' => 'decimal:2',
        'min_spend' => 'decimal:2',
        'max_discount' => 'decimal:2',
        'valid_from' => 'datetime',
        'valid_until' => 'datetime',
        'is_active' => 'boolean',
    ];

    public function isValidFor(float $amount, string $service = 'all'): bool
    {
        if (!$this->is_active) return false;
        if ($this->uses_count >= $this->max_uses) return false;
        if ($this->valid_from && now()->lt($this->valid_from)) return false;
        if ($this->valid_until && now()->gt($this->valid_until)) return false;
        if ($this->min_spend > 0 && $amount < $this->min_spend) return false;
        if ($this->service_type !== 'all' && $this->service_type !== $service) return false;

        return true;
    }

    public function calculateDiscount(float $amount): float
    {
        if ($this->discount_type === 'fixed') {
            return min((float) $this->discount_value, $amount);
        }

        $discount = ($amount * (float) $this->discount_value) / 100;
        if ($this->max_discount && $discount > (float) $this->max_discount) {
            $discount = (float) $this->max_discount;
        }

        return round($discount, 2);
    }
}

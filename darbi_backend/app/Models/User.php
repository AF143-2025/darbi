<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Factories\HasFactory;
use Illuminate\Foundation\Auth\User as Authenticatable;
use Illuminate\Notifications\Notifiable;
use Laravel\Sanctum\HasApiTokens;
use Illuminate\Database\Eloquent\SoftDeletes;

class User extends Authenticatable
{
    use HasApiTokens, HasFactory, Notifiable, SoftDeletes;

    protected $fillable = [
        'name',
        'phone',
        'email',
        'password',
        'avatar',
        'role',
        'status',
        'rating',
        'locale',
        'fcm_token',
        'phone_verified_at',
    ];

    protected $hidden = [
        'password',
        'remember_token',
    ];

    protected $casts = [
        'phone_verified_at' => 'datetime',
        'rating' => 'decimal:2',
        'password' => 'hashed',
    ];

    public function hasRole(string ...$roles): bool
    {
        return in_array($this->role, $roles, true);
    }

    public function isAdmin(): bool
    {
        return $this->role === 'admin';
    }

    public function isCaptain(): bool
    {
        return $this->role === 'captain';
    }

    public function isCustomer(): bool
    {
        return $this->role === 'customer';
    }

    public function captain()
    {
        return $this->hasOne(Captain::class);
    }

    public function wallet()
    {
        return $this->hasOne(Wallet::class);
    }

    public function customerTrips()
    {
        return $this->hasMany(Trip::class, 'customer_id');
    }

    public function orders()
    {
        return $this->hasMany(Order::class, 'customer_id');
    }

    public function packages()
    {
        return $this->hasMany(DeliveryPackage::class, 'customer_id');
    }

    public function savedAddresses()
    {
        return $this->hasMany(SavedAddress::class);
    }

    public function reviewsGiven()
    {
        return $this->hasMany(Review::class, 'user_id');
    }
}

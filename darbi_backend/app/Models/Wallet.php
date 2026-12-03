<?php

namespace App\Models;

use Illuminate\Database\Eloquent\Model;
use Illuminate\Database\Eloquent\Factories\HasFactory;
use Illuminate\Support\Facades\DB;

class Wallet extends Model
{
    use HasFactory;

    protected $fillable = [
        'user_id',
        'balance',
        'currency',
        'points',
        'is_active',
    ];

    protected $casts = [
        'balance' => 'decimal:2',
        'points' => 'integer',
        'is_active' => 'boolean',
    ];

    public function user()
    {
        return $this->belongsTo(User::class);
    }

    public function transactions()
    {
        return $this->hasMany(WalletTransaction::class)->latest();
    }

    public function credit(float $amount, string $category, string $descAr, string $descEn, ?string $ref = null): WalletTransaction
    {
        if ($amount <= 0) {
            throw new \InvalidArgumentException('Credit amount must be positive.');
        }

        return DB::transaction(function () use ($amount, $category, $descAr, $descEn, $ref) {
            $locked = static::where('id', $this->id)->lockForUpdate()->firstOrFail();
            $locked->balance = round((float) $locked->balance + $amount, 2);
            $locked->save();
            $this->balance = $locked->balance;

            return $locked->transactions()->create([
                'transaction_number' => 'TXN-' . strtoupper(bin2hex(random_bytes(5))),
                'type' => 'credit',
                'category' => $category,
                'amount' => $amount,
                'balance_after' => $locked->balance,
                'currency' => $locked->currency,
                'reference_id' => $ref,
                'description_ar' => $descAr,
                'description_en' => $descEn,
                'status' => 'completed',
            ]);
        });
    }

    public function debit(float $amount, string $category, string $descAr, string $descEn, ?string $ref = null): ?WalletTransaction
    {
        if ($amount <= 0) {
            throw new \InvalidArgumentException('Debit amount must be positive.');
        }

        return DB::transaction(function () use ($amount, $category, $descAr, $descEn, $ref) {
            $locked = static::where('id', $this->id)->lockForUpdate()->firstOrFail();
            if ((float) $locked->balance < $amount) {
                return null; // Insufficient funds
            }

            $locked->balance = round((float) $locked->balance - $amount, 2);
            $locked->save();
            $this->balance = $locked->balance;

            return $locked->transactions()->create([
                'transaction_number' => 'TXN-' . strtoupper(bin2hex(random_bytes(5))),
                'type' => 'debit',
                'category' => $category,
                'amount' => $amount,
                'balance_after' => $locked->balance,
                'currency' => $locked->currency,
                'reference_id' => $ref,
                'description_ar' => $descAr,
                'description_en' => $descEn,
                'status' => 'completed',
            ]);
        });
    }
}

<?php

namespace App\Services;

use App\Models\SystemSetting;
use App\Models\VehicleCategory;
use App\Models\Zone;

class PricingEngineService
{
    public function calculateDistance(float $lat1, float $lon1, float $lat2, float $lon2): float
    {
        $earthRadius = 6371.0;

        $dLat = deg2rad($lat2 - $lat1);
        $dLon = deg2rad($lon2 - $lon1);

        $a = sin($dLat / 2) * sin($dLat / 2) +
            cos(deg2rad($lat1)) * cos(deg2rad($lat2)) *
            sin($dLon / 2) * sin($dLon / 2);

        $c = 2 * atan2(sqrt($a), sqrt(1 - $a));

        return round($earthRadius * $c, 2);
    }

    public function estimateDuration(float $distanceKm): int
    {
        return max(5, (int) round(2 + ($distanceKm * 2.2)));
    }

    public function calculateTaxiFare(
        VehicleCategory $category,
        float $distanceKm,
        int $durationMins,
        float $pickupLat,
        float $pickupLng,
        int $waitingMinutes = 0
    ): array {
        $baseFare = (float) $category->base_fare;
        $distanceFare = $distanceKm * (float) $category->per_km_rate;
        $timeFare = $durationMins * (float) $category->per_minute_rate;

        $freeWait = (int) ($category->free_waiting_minutes ?? SystemSetting::get('free_waiting_minutes', 5));
        $waitRate = (float) ($category->waiting_fee_per_min ?? SystemSetting::get('waiting_fee_per_min', 250));
        $billableWaitMins = max(0, $waitingMinutes - $freeWait);
        $waitingFee = round($billableWaitMins * $waitRate, 2);

        $surgeMultiplier = $this->determineSurgeMultiplier($pickupLat, $pickupLng);

        $subtotal = ($baseFare + $distanceFare + $timeFare) * $surgeMultiplier + $waitingFee;
        $minFare = (float) $category->minimum_fare;

        $roundedFare = (float) (ceil((max($subtotal, $minFare) - 1e-6) / 250) * 250);

        return [
            'base_fare' => $baseFare,
            'distance_fare' => round($distanceFare, 2),
            'time_fare' => round($timeFare, 2),
            'waiting_fee' => $waitingFee,
            'surge_multiplier' => $surgeMultiplier,
            'minimum_fare' => $minFare,
            'calculated_fare' => $roundedFare,
            'currency' => (string) SystemSetting::get('currency', 'IQD'),
        ];
    }

    public function calculateCommissionSplit(float $finalFare, ?VehicleCategory $category = null): array
    {
        $rate = $category?->commission_rate !== null
            ? (float) $category->commission_rate
            : (float) SystemSetting::get('captain_commission_rate', 15);
        $rate = max(0.0, min(100.0, $rate));

        $commissionAmount = round(($finalFare * $rate) / 100.0, 2);
        $captainNetAmount = round($finalFare - $commissionAmount, 2);

        return [
            'commission_rate' => $rate,
            'commission_amount' => $commissionAmount,
            'captain_net_amount' => $captainNetAmount,
        ];
    }

    public function calculateDeliveryFare(float $distanceKm, string $packageType, bool $isFragile): float
    {
        $base = (float) SystemSetting::get('delivery_base_fare', 3000.00);
        $perKm = (float) SystemSetting::get('delivery_per_km_rate', 500.00);
        $fragileFee = $isFragile ? (float) SystemSetting::get('delivery_fragile_fee', 1000.00) : 0.00;

        $typeMultiplier = match ($packageType) {
            'documents' => 1.0,
            'small_box' => 1.0,
            'medium_box' => 1.3,
            'large_cargo' => 1.8,
            default => 1.0,
        };

        $fare = ($base + ($distanceKm * $perKm)) * $typeMultiplier + $fragileFee;

        return (float) (ceil(($fare - 1e-6) / 250) * 250);
    }

    public function determineSurgeMultiplier(float $lat, float $lng): float
    {
        $zones = Zone::where('is_active', true)->get();
        $bestMultiplier = 1.00;
        $bestDist = INF;

        foreach ($zones as $zone) {
            if ($zone->center_lat !== null && $zone->center_lng !== null) {
                $dist = $this->calculateDistance($lat, $lng, (float) $zone->center_lat, (float) $zone->center_lng);
                $radius = (float) ($zone->radius_km ?? 4.0);
                if ($dist <= $radius && $dist < $bestDist) {
                    $bestDist = $dist;
                    $bestMultiplier = (float) $zone->surge_multiplier;
                }
            }
        }

        return round(max(1.00, $bestMultiplier), 2);
    }
}

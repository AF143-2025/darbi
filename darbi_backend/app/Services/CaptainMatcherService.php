<?php

namespace App\Services;

use App\Models\Captain;
use App\Models\Trip;
use Illuminate\Support\Collection;

class CaptainMatcherService
{
    protected PricingEngineService $pricingService;

    public function __construct(?PricingEngineService $pricingService = null)
    {
        $this->pricingService = $pricingService ?? new PricingEngineService();
    }

    public function findNearbyCaptains(
        float $pickupLat,
        float $pickupLng,
        int $categoryId,
        float $radiusKm = 7.0,
        int $limit = 10,
        array $excludeCaptainIds = []
    ): Collection {
        $busyCaptainIds = Trip::whereIn('status', [
            Trip::STATUS_ACCEPTED,
            Trip::STATUS_ARRIVING,
            Trip::STATUS_ARRIVED,
            Trip::STATUS_WAITING,
            Trip::STATUS_IN_PROGRESS,
            Trip::STATUS_COMPLETED,
        ])->whereNotNull('captain_id')->pluck('captain_id')->all();

        $excluded = array_unique(array_merge($busyCaptainIds, $excludeCaptainIds));

        $captains = Captain::with(['user', 'vehicle.category'])
            ->where('is_online', true)
            ->where('is_active', true)
            ->where('verification_status', 'approved')
            ->whereHas('user', fn ($q) => $q->where('status', 'active'))
            ->whereHas('vehicle', function ($q) use ($categoryId) {
                $q->where('vehicle_category_id', $categoryId)
                  ->where('is_active', true);
            })
            ->whereNotNull('current_lat')
            ->whereNotNull('current_lng')
            ->where('last_location_at', '>=', now()->subMinutes(5))
            ->when(!empty($excluded), fn ($q) => $q->whereNotIn('id', $excluded))
            ->get();

        return $captains->map(function ($captain) use ($pickupLat, $pickupLng) {
            $dist = $this->pricingService->calculateDistance(
                $pickupLat,
                $pickupLng,
                (float) $captain->current_lat,
                (float) $captain->current_lng
            );
            $captain->distance_km = $dist;
            $captain->eta_minutes = max(2, (int) round($dist * 2.5));
            return $captain;
        })
        ->filter(fn ($c) => $c->distance_km <= $radiusKm)
        ->sortBy('distance_km')
        ->take($limit)
        ->values();
    }

    public function dispatchTripToCaptain(Trip $trip, Captain $captain): bool
    {
        // SSE / BroadcastChannel handled by central runtime event bus
        return true;
    }
}

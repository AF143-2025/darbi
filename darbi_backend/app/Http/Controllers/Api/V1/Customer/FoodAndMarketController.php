<?php

namespace App\Http\Controllers\Api\V1\Customer;

use App\Models\Order;
use App\Models\Product;
use App\Models\Shop;
use Illuminate\Http\Request;
use Illuminate\Routing\Controller;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Validator;

class FoodAndMarketController extends Controller
{
    public function listShops(Request $request)
    {
        $type = $request->query('type', 'food');
        $search = $request->query('search');
        $tag = $request->query('category');

        $query = Shop::where('type', $type)->where('is_open', true);

        if ($search) {
            $escaped = str_replace(['\\', '%', '_'], ['\\\\', '\\%', '\\_'], $search);
            $query->where(function ($q) use ($escaped) {
                $q->where('name_ar', 'like', "%{$escaped}%")
                  ->orWhere('name_en', 'like', "%{$escaped}%")
                  ->orWhere('category_tag', 'like', "%{$escaped}%");
            });
        }

        if ($tag && $tag !== 'all') {
            $escapedTag = str_replace(['\\', '%', '_'], ['\\\\', '\\%', '\\_'], $tag);
            $query->where('category_tag', 'like', "%{$escapedTag}%");
        }

        $shops = $query->orderBy('is_featured', 'desc')->orderBy('rating', 'desc')->get();

        return response()->json([
            'success' => true,
            'data' => $shops->map(fn ($shop) => [
                'id' => $shop->id,
                'name_ar' => $shop->name_ar,
                'name_en' => $shop->name_en,
                'type' => $shop->type,
                'category_tag' => $shop->category_tag,
                'logo_url' => $shop->logo_url,
                'cover_url' => $shop->cover_url,
                'rating' => (float) $shop->rating,
                'review_count' => $shop->review_count,
                'estimated_delivery_mins' => $shop->estimated_delivery_mins,
                'delivery_fee' => (float) $shop->delivery_fee,
                'min_order_amount' => (float) $shop->min_order_amount,
                'currency' => 'IQD',
                'address' => $shop->address_text,
                'is_open' => (bool) $shop->is_open,
                'is_featured' => (bool) $shop->is_featured,
            ]),
        ]);
    }

    public function shopDetails($id)
    {
        $shop = Shop::with(['categories' => function ($q) {
            $q->where('is_active', true);
        }, 'categories.products' => function ($q) {
            $q->where('is_available', true);
        }])->findOrFail($id);

        return response()->json([
            'success' => true,
            'data' => [
                'id' => $shop->id,
                'name_ar' => $shop->name_ar,
                'name_en' => $shop->name_en,
                'type' => $shop->type,
                'category_tag' => $shop->category_tag,
                'logo_url' => $shop->logo_url,
                'cover_url' => $shop->cover_url,
                'rating' => (float) $shop->rating,
                'review_count' => $shop->review_count,
                'estimated_delivery_mins' => $shop->estimated_delivery_mins,
                'delivery_fee' => (float) $shop->delivery_fee,
                'min_order_amount' => (float) $shop->min_order_amount,
                'currency' => 'IQD',
                'categories' => $shop->categories->map(fn ($cat) => [
                    'id' => $cat->id,
                    'name_ar' => $cat->name_ar,
                    'name_en' => $cat->name_en,
                    'products' => $cat->products->map(fn ($prod) => [
                        'id' => $prod->id,
                        'name_ar' => $prod->name_ar,
                        'name_en' => $prod->name_en,
                        'description_ar' => $prod->description_ar,
                        'price' => (float) $prod->price,
                        'discount_price' => $prod->discount_price ? (float) $prod->discount_price : null,
                        'effective_price' => (float) $prod->effective_price,
                        'image_url' => $prod->image_url,
                        'calories' => $prod->calories,
                    ]),
                ]),
            ],
        ]);
    }

    public function placeOrder(Request $request)
    {
        $validator = Validator::make($request->all(), [
            'shop_id' => 'required|exists:shops,id',
            'delivery_address' => 'required|string|max:255',
            'delivery_lat' => 'required|numeric|between:-90,90',
            'delivery_lng' => 'required|numeric|between:-180,180',
            'customer_phone' => 'required|string|max:20',
            'payment_method' => 'required|in:cash,wallet,zain_cash,qi_card',
            'items' => 'required|array|min:1',
            'items.*.product_id' => 'required|exists:products,id',
            'items.*.quantity' => 'required|integer|min:1|max:50',
            'items.*.notes' => 'nullable|string|max:255',
        ]);

        if ($validator->fails()) {
            return response()->json([
                'success' => false,
                'message' => $validator->errors()->first(),
            ], 422);
        }

        $user = $request->user();

        return DB::transaction(function () use ($request, $user) {
            $shop = Shop::where('is_open', true)->find($request->shop_id);
            if (!$shop) {
                return response()->json(['success' => false, 'message' => 'المتجر مغلق حالياً'], 400);
            }

            $subtotal = 0.00;
            $orderItemsData = [];

            foreach ($request->items as $itemData) {
                $product = Product::where('shop_id', $shop->id)
                    ->where('is_available', true)
                    ->find($itemData['product_id']);
                if (!$product) {
                    return response()->json([
                        'success' => false,
                        'message' => 'أحد المنتجات المختارة غير متوفر أو لا يتبع لهذا المتجر',
                    ], 422);
                }
                $price = (float) $product->effective_price;
                $itemTotal = $price * $itemData['quantity'];
                $subtotal += $itemTotal;

                $orderItemsData[] = [
                    'product_id' => $product->id,
                    'product_name_ar' => $product->name_ar,
                    'unit_price' => $price,
                    'quantity' => $itemData['quantity'],
                    'total_price' => $itemTotal,
                    'special_notes' => $itemData['notes'] ?? null,
                ];
            }

            if ($subtotal < (float) $shop->min_order_amount) {
                return response()->json([
                    'success' => false,
                    'message' => 'الحد الأدنى للطلب من هذا المتجر هو ' . number_format($shop->min_order_amount) . ' د.ع',
                ], 400);
            }

            $deliveryFee = (float) $shop->delivery_fee;
            $totalAmount = $subtotal + $deliveryFee;
            $orderNumber = 'ORD-' . date('Ymd') . '-' . strtoupper(bin2hex(random_bytes(3)));

            $order = Order::create([
                'order_number' => $orderNumber,
                'customer_id' => $user->id,
                'shop_id' => $shop->id,
                'order_type' => $shop->type,
                'status' => Order::STATUS_PENDING,
                'delivery_address' => $request->delivery_address,
                'delivery_lat' => $request->delivery_lat,
                'delivery_lng' => $request->delivery_lng,
                'customer_phone' => $request->customer_phone,
                'notes' => $request->notes,
                'subtotal' => $subtotal,
                'delivery_fee' => $deliveryFee,
                'discount_amount' => 0.00,
                'total_amount' => $totalAmount,
                'currency' => 'IQD',
                'payment_method' => $request->payment_method,
                'payment_status' => 'pending',
                'estimated_delivery_mins' => $shop->estimated_delivery_mins,
            ]);

            foreach ($orderItemsData as $item) {
                $order->items()->create($item);
            }

            if ($request->payment_method === 'wallet') {
                $wallet = $user->wallet;
                if (!$wallet || !$wallet->debit(
                    $totalAmount,
                    'order_payment',
                    "دفع قيمة الطلب من {$shop->name_ar}",
                    "Order payment for {$shop->name_en}",
                    (string) $order->id
                )) {
                    throw new \RuntimeException('INSUFFICIENT_WALLET');
                }
                $order->update(['payment_status' => 'paid']);
            }

            return response()->json([
                'success' => true,
                'message' => 'تم إرسال طلبك بنجاح',
                'data' => [
                    'order_id' => $order->id,
                    'order_number' => $order->order_number,
                    'status' => $order->status,
                    'total_amount' => (float) $order->total_amount,
                    'currency' => 'IQD',
                    'estimated_delivery_mins' => $order->estimated_delivery_mins,
                ],
            ]);
        });
    }

    public function trackOrder(Request $request, $id)
    {
        $user = $request->user();
        $order = Order::with(['shop', 'items', 'captain.user'])
            ->where('customer_id', $user->id)
            ->findOrFail($id);

        return response()->json([
            'success' => true,
            'data' => [
                'id' => $order->id,
                'order_number' => $order->order_number,
                'status' => $order->status,
                'order_type' => $order->order_type,
                'shop' => [
                    'name_ar' => $order->shop->name_ar,
                    'logo_url' => $order->shop->logo_url,
                    'address' => $order->shop->address_text,
                ],
                'captain' => $order->captain ? [
                    'name' => $order->captain->user?->name,
                    'phone' => $order->captain->user?->phone,
                    'current_lat' => $order->captain->current_lat !== null ? (float) $order->captain->current_lat : null,
                    'current_lng' => $order->captain->current_lng !== null ? (float) $order->captain->current_lng : null,
                ] : null,
                'delivery_address' => $order->delivery_address,
                'subtotal' => (float) $order->subtotal,
                'delivery_fee' => (float) $order->delivery_fee,
                'total_amount' => (float) $order->total_amount,
                'currency' => $order->currency,
                'items' => $order->items->map(fn ($item) => [
                    'name' => $item->product_name_ar,
                    'quantity' => $item->quantity,
                    'unit_price' => (float) $item->unit_price,
                    'total' => (float) $item->total_price,
                ]),
                'created_at' => $order->created_at?->toIso8601String(),
            ],
        ]);
    }

    public function getActiveOrders(Request $request)
    {
        $user = $request->user();

        $orders = Order::with('shop')
            ->where('customer_id', $user->id)
            ->whereIn('status', ['pending', 'confirmed', 'preparing', 'ready_for_pickup', 'out_for_delivery'])
            ->latest()
            ->get();

        return response()->json([
            'success' => true,
            'data' => $orders->map(fn ($o) => [
                'id' => $o->id,
                'order_number' => $o->order_number,
                'shop_name' => $o->shop->name_ar,
                'order_type' => $o->order_type,
                'status' => $o->status,
                'total_amount' => (float) $o->total_amount,
                'currency' => 'IQD',
            ]),
        ]);
    }
}

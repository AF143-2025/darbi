<?php

namespace App\Http\Controllers\Api\V1\Customer;

use Illuminate\Http\Request;
use Illuminate\Routing\Controller;
use Illuminate\Support\Facades\Validator;

class AddressController extends Controller
{
    public function index(Request $request)
    {
        $addresses = $request->user()->savedAddresses()->latest()->get();

        return response()->json([
            'success' => true,
            'data' => $addresses,
        ]);
    }

    public function store(Request $request)
    {
        $validator = Validator::make($request->all(), [
            'title' => 'required|string|max:50',
            'type' => 'required|in:home,work,other',
            'address_text' => 'required|string|max:255',
            'lat' => 'required|numeric|between:-90,90',
            'lng' => 'required|numeric|between:-180,180',
            'floor_or_apartment' => 'nullable|string|max:100',
            'is_default' => 'nullable|boolean',
        ]);

        if ($validator->fails()) {
            return response()->json(['success' => false, 'message' => $validator->errors()->first()], 422);
        }

        $user = $request->user();
        $data = $validator->validated();

        if (!empty($data['is_default'])) {
            $user->savedAddresses()->update(['is_default' => false]);
        }

        $address = $user->savedAddresses()->create($data);

        return response()->json([
            'success' => true,
            'message' => 'تم حفظ العنوان بنجاح',
            'data' => $address,
        ]);
    }

    public function destroy(Request $request, $id)
    {
        $address = $request->user()->savedAddresses()->findOrFail($id);
        $address->delete();

        return response()->json([
            'success' => true,
            'message' => 'تم حذف العنوان بنجاح',
        ]);
    }
}

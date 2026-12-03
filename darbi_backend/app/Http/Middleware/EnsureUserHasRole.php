<?php

namespace App\Http\Middleware;

use Closure;
use Illuminate\Http\Request;

class EnsureUserHasRole
{
    public function handle(Request $request, Closure $next, string ...$roles)
    {
        $user = $request->user();

        if (!$user || $user->status !== 'active') {
            return response()->json([
                'success' => false,
                'message' => 'غير مصرح بالوصول أو الحساب غير نشط',
            ], 401);
        }

        if (!in_array($user->role, $roles, true)) {
            return response()->json([
                'success' => false,
                'message' => 'ليس لديك صلاحية تنفيذ هذا الإجراء',
            ], 403);
        }

        return $next($request);
    }
}

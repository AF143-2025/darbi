import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../core/models/user_model.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';

final authProvider =
    NotifierProvider<AuthNotifier, AuthState>(AuthNotifier.new);

class AuthState {
  final bool isLoading;
  final bool isInitialized;
  final bool isAuthenticated;
  final UserModel? user;
  final String? errorMessage;
  final String? verificationPhone;
  final String? sandboxOtp;

  const AuthState({
    this.isLoading = false,
    this.isInitialized = false,
    this.isAuthenticated = false,
    this.user,
    this.errorMessage,
    this.verificationPhone,
    this.sandboxOtp,
  });

  AuthState copyWith({
    bool? isLoading,
    bool? isInitialized,
    bool? isAuthenticated,
    UserModel? user,
    String? errorMessage,
    bool clearError = false,
    String? verificationPhone,
    String? sandboxOtp,
    bool clearSandboxOtp = false,
  }) {
    return AuthState(
      isLoading: isLoading ?? this.isLoading,
      isInitialized: isInitialized ?? this.isInitialized,
      isAuthenticated: isAuthenticated ?? this.isAuthenticated,
      user: user ?? this.user,
      errorMessage: clearError ? null : (errorMessage ?? this.errorMessage),
      verificationPhone: verificationPhone ?? this.verificationPhone,
      sandboxOtp: clearSandboxOtp ? null : (sandboxOtp ?? this.sandboxOtp),
    );
  }
}

class AuthNotifier extends Notifier<AuthState> {
  final ApiClient _apiClient = ApiClient();

  @override
  AuthState build() {
    _apiClient.onUnauthorized = () {
      state = const AuthState(isInitialized: true, isAuthenticated: false);
    };
    Future.microtask(checkAuth);
    return const AuthState();
  }

  Future<void> checkAuth() async {
    state = state.copyWith(isLoading: true, clearError: true);
    await _apiClient.init();

    if (!_apiClient.hasToken) {
      state = const AuthState(
        isLoading: false,
        isInitialized: true,
        isAuthenticated: false,
      );
      return;
    }

    try {
      final user = await _apiClient.getProfile();
      if (user.role != 'customer') {
        await _apiClient.clearSession();
        state = const AuthState(
          isLoading: false,
          isInitialized: true,
          isAuthenticated: false,
        );
        return;
      }
      state = AuthState(
        isLoading: false,
        isInitialized: true,
        isAuthenticated: true,
        user: user,
      );
    } on ApiException catch (e) {
      if (e.isUnauthorized || e.isForbidden) {
        await _apiClient.clearSession();
      }
      state = AuthState(
        isLoading: false,
        isInitialized: true,
        isAuthenticated: false,
        errorMessage: e.message,
      );
    } catch (e) {
      state = AuthState(
        isLoading: false,
        isInitialized: true,
        isAuthenticated: false,
        errorMessage: e.toString(),
      );
    }
  }

  Future<bool> sendOtp(String phone) async {
    state = state.copyWith(isLoading: true, clearError: true, clearSandboxOtp: true);
    try {
      final res = await _apiClient.requestOtp(phone);
      final data = res['data'] as Map<String, dynamic>?;
      final demoOtp = data?['demo_otp']?.toString();
      state = state.copyWith(
        isLoading: false,
        verificationPhone: (data?['phone'] ?? phone).toString(),
        sandboxOtp: demoOtp,
      );
      return true;
    } on ApiException catch (e) {
      state = state.copyWith(isLoading: false, errorMessage: e.message);
      return false;
    } catch (e) {
      state = state.copyWith(isLoading: false, errorMessage: e.toString());
      return false;
    }
  }

  Future<bool> verifyOtp(String otp, {String? name}) async {
    final phone = state.verificationPhone;
    if (phone == null || phone.isEmpty) return false;
    state = state.copyWith(isLoading: true, clearError: true);
    try {
      final res = await _apiClient.verifyOtp(phone, otp, name: name);
      final data = res['data'] as Map<String, dynamic>?;
      UserModel user;
      if (data?['user'] is Map<String, dynamic>) {
        user = UserModel.fromJson(data!['user'] as Map<String, dynamic>);
      } else {
        user = await _apiClient.getProfile();
      }
      state = AuthState(
        isLoading: false,
        isInitialized: true,
        isAuthenticated: true,
        user: user,
      );
      return true;
    } on ApiException catch (e) {
      state = state.copyWith(isLoading: false, errorMessage: e.message);
      return false;
    } catch (e) {
      state = state.copyWith(isLoading: false, errorMessage: e.toString());
      return false;
    }
  }

  Future<void> refreshProfile() async {
    if (!_apiClient.hasToken) return;
    try {
      final user = await _apiClient.getProfile();
      state = state.copyWith(user: user, isAuthenticated: true);
    } catch (_) {}
  }

  Future<bool> updateProfile({required String name, String? email}) async {
    state = state.copyWith(isLoading: true, clearError: true);
    try {
      final updated = await _apiClient.updateProfile(name: name, email: email);
      state = state.copyWith(isLoading: false, user: updated);
      return true;
    } on ApiException catch (e) {
      state = state.copyWith(isLoading: false, errorMessage: e.message);
      return false;
    } catch (e) {
      state = state.copyWith(isLoading: false, errorMessage: e.toString());
      return false;
    }
  }

  Future<void> logout() async {
    await _apiClient.logout();
    state = const AuthState(isInitialized: true, isAuthenticated: false);
  }
}

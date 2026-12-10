import 'package:geolocator/geolocator.dart';

enum LocationAccessStatus {
  granted,
  serviceDisabled,
  denied,
  deniedForever,
  error,
}

class LocationResult {
  final LocationAccessStatus status;
  final double? lat;
  final double? lng;
  final String? errorMessage;

  const LocationResult({
    required this.status,
    this.lat,
    this.lng,
    this.errorMessage,
  });

  bool get hasCoordinates => status == LocationAccessStatus.granted && lat != null && lng != null;
}

class LocationService {
  static const double baghdadCenterLat = 33.3152;
  static const double baghdadCenterLng = 44.3661;

  static Future<LocationResult> getCurrentLocation() async {
    try {
      final serviceEnabled = await Geolocator.isLocationServiceEnabled();
      if (!serviceEnabled) {
        return const LocationResult(status: LocationAccessStatus.serviceDisabled);
      }

      var permission = await Geolocator.checkPermission();
      if (permission == LocationPermission.denied) {
        permission = await Geolocator.requestPermission();
        if (permission == LocationPermission.denied) {
          return const LocationResult(status: LocationAccessStatus.denied);
        }
      }

      if (permission == LocationPermission.deniedForever) {
        return const LocationResult(status: LocationAccessStatus.deniedForever);
      }

      final pos = await Geolocator.getCurrentPosition(
        locationSettings: const LocationSettings(
          accuracy: LocationAccuracy.high,
          timeLimit: Duration(seconds: 10),
        ),
      );
      return LocationResult(
        status: LocationAccessStatus.granted,
        lat: pos.latitude,
        lng: pos.longitude,
      );
    } catch (e) {
      return LocationResult(
        status: LocationAccessStatus.error,
        errorMessage: e.toString(),
      );
    }
  }

  static Future<bool> openLocationSettings() => Geolocator.openLocationSettings();

  static Future<bool> openAppSettings() => Geolocator.openAppSettings();
}

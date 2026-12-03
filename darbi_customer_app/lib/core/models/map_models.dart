import 'package:google_maps_flutter/google_maps_flutter.dart';

class PlaceSuggestionModel {
  final String displayName;
  final String shortName;
  final double lat;
  final double lng;

  const PlaceSuggestionModel({
    required this.displayName,
    required this.shortName,
    required this.lat,
    required this.lng,
  });

  factory PlaceSuggestionModel.fromJson(Map<String, dynamic> json) {
    final full = (json['display_name'] ??
            json['address'] ??
            json['label'] ??
            json['name'] ??
            json['title'] ??
            '')
        .toString();
    final short = (json['short_name'] ??
            json['title'] ??
            json['name'] ??
            (full.contains(',') ? full.split(',').first.trim() : full))
        .toString();
    return PlaceSuggestionModel(
      displayName: full,
      shortName: short.isNotEmpty ? short : full,
      lat: (json['lat'] is num)
          ? (json['lat'] as num).toDouble()
          : double.tryParse('${json['lat']}') ?? 33.3152,
      lng: (json['lng'] is num)
          ? (json['lng'] as num).toDouble()
          : (json['lon'] is num)
              ? (json['lon'] as num).toDouble()
              : double.tryParse('${json['lng'] ?? json['lon']}') ?? 44.3661,
    );
  }
}

class RouteInfoModel {
  final double distanceKm;
  final int durationMin;
  final List<LatLng> points;
  final String routeSource;

  const RouteInfoModel({
    required this.distanceKm,
    required this.durationMin,
    required this.points,
    required this.routeSource,
  });

  factory RouteInfoModel.fromJson(Map<String, dynamic> json) {
    final parsedPoints = <LatLng>[];
    final encodedPoly = json['encoded_polyline'];
    final geom = json['geometry'];

    if (encodedPoly is String && encodedPoly.isNotEmpty) {
      parsedPoints.addAll(_decodePolyline(encodedPoly));
    } else if (geom is Map && geom['coordinates'] is List) {
      for (final coord in (geom['coordinates'] as List)) {
        if (coord is List && coord.length >= 2 && coord[0] is num && coord[1] is num) {
          parsedPoints.add(LatLng((coord[1] as num).toDouble(), (coord[0] as num).toDouble()));
        }
      }
    } else if (geom is List) {
      for (final coord in geom) {
        if (coord is List && coord.length >= 2 && coord[0] is num && coord[1] is num) {
          parsedPoints.add(LatLng((coord[0] as num).toDouble(), (coord[1] as num).toDouble()));
        } else if (coord is Map && coord['lat'] is num && coord['lng'] is num) {
          parsedPoints.add(LatLng((coord['lat'] as num).toDouble(), (coord['lng'] as num).toDouble()));
        }
      }
    } else if (geom is String && geom.isNotEmpty) {
      parsedPoints.addAll(_decodePolyline(geom));
    } else if (json['points'] is List) {
      for (final coord in (json['points'] as List)) {
        if (coord is List && coord.length >= 2 && coord[0] is num && coord[1] is num) {
          parsedPoints.add(LatLng((coord[0] as num).toDouble(), (coord[1] as num).toDouble()));
        }
      }
    }

    return RouteInfoModel(
      distanceKm: (json['distance_km'] is num) ? (json['distance_km'] as num).toDouble() : 0.0,
      durationMin: (json['duration_min'] is num)
          ? (json['duration_min'] as num).round()
          : ((json['duration_mins'] is num) ? (json['duration_mins'] as num).round() : 0),
      points: parsedPoints,
      routeSource: (json['route_source'] ?? 'osrm').toString(),
    );
  }

  static List<LatLng> _decodePolyline(String encoded) {
    final poly = <LatLng>[];
    int index = 0;
    int lat = 0;
    int lng = 0;

    while (index < encoded.length) {
      int b;
      int shift = 0;
      int result = 0;
      do {
        b = encoded.codeUnitAt(index++) - 63;
        result |= (b & 0x1f) << shift;
        shift += 5;
      } while (b >= 0x20 && index < encoded.length);
      final dlat = (result & 1) != 0 ? ~(result >> 1) : (result >> 1);
      lat += dlat;

      shift = 0;
      result = 0;
      do {
        if (index >= encoded.length) break;
        b = encoded.codeUnitAt(index++) - 63;
        result |= (b & 0x1f) << shift;
        shift += 5;
      } while (b >= 0x20 && index < encoded.length);
      final dlng = (result & 1) != 0 ? ~(result >> 1) : (result >> 1);
      lng += dlng;

      poly.add(LatLng(lat / 1E5, lng / 1E5));
    }
    return poly;
  }
}

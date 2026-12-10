import 'dart:math' as math;

import 'package:material_ui/material_ui.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:latlong2/latlong.dart';

import '../constants/app_colors.dart';
import '../localization/app_localizations.dart';

/// Global, keyless map for DARBI (pickup, dropoff, backend road route and
/// live captain marker).
///
/// Tiles are CARTO's dark basemap built on OpenStreetMap data, which covers
/// the whole world and needs no API key — unlike the previous Google Maps
/// integration, which shipped with a placeholder key and rendered blank.
/// Attribution for OSM/CARTO is shown on the map as their licences require.
class InteractiveMapView extends StatefulWidget {
  final double pickupLat;
  final double pickupLng;
  final String? pickupLabel;
  final double dropoffLat;
  final double dropoffLng;
  final String? dropoffLabel;
  final double? captainLat;
  final double? captainLng;
  final double captainHeading;
  final String? captainVehicleText;
  final List<LatLng> routePoints;
  final String? status;
  final bool showRoute;
  final bool showCaptain;
  final bool showDropoff;

  /// Kept for API compatibility; the device-location dot is rendered by the
  /// pickup marker, which callers already centre on the GPS fix.
  final bool myLocationEnabled;
  final bool enablePinPicker;
  final void Function(double lat, double lng)? onMapTap;
  final void Function(double lat, double lng)? onCameraIdlePosition;
  final VoidCallback? onRecenterPressed;

  const InteractiveMapView({
    super.key,
    required this.pickupLat,
    required this.pickupLng,
    this.pickupLabel,
    required this.dropoffLat,
    required this.dropoffLng,
    this.dropoffLabel,
    this.captainLat,
    this.captainLng,
    this.captainHeading = 0.0,
    this.captainVehicleText,
    this.routePoints = const [],
    this.status,
    this.showRoute = true,
    this.showCaptain = false,
    this.showDropoff = true,
    this.myLocationEnabled = false,
    this.enablePinPicker = false,
    this.onMapTap,
    this.onCameraIdlePosition,
    this.onRecenterPressed,
  });

  @override
  State<InteractiveMapView> createState() => _InteractiveMapViewState();
}

class _InteractiveMapViewState extends State<InteractiveMapView> {
  final MapController _controller = MapController();
  bool _mapReady = false;

  LatLng get _pickup => LatLng(widget.pickupLat, widget.pickupLng);
  LatLng get _dropoff => LatLng(widget.dropoffLat, widget.dropoffLng);

  @override
  void didUpdateWidget(covariant InteractiveMapView oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (!_mapReady || widget.enablePinPicker) return;
    final endpointsMoved =
        oldWidget.pickupLat != widget.pickupLat ||
        oldWidget.pickupLng != widget.pickupLng ||
        oldWidget.dropoffLat != widget.dropoffLat ||
        oldWidget.dropoffLng != widget.dropoffLng ||
        oldWidget.routePoints.length != widget.routePoints.length;
    if (endpointsMoved) _fitCamera();
  }

  void _fitCamera() {
    if (!_mapReady) return;
    final points = <LatLng>[
      _pickup,
      if (widget.showDropoff) _dropoff,
      if (widget.showCaptain &&
          widget.captainLat != null &&
          widget.captainLng != null)
        LatLng(widget.captainLat!, widget.captainLng!),
      ...widget.routePoints,
    ];
    if (points.length <= 1) {
      _controller.move(points.first, 15);
      return;
    }
    _controller.fitCamera(
      CameraFit.coordinates(
        coordinates: points,
        padding: const EdgeInsets.fromLTRB(56, 72, 56, 72),
        maxZoom: 16,
      ),
    );
  }

  List<Marker> _buildMarkers(BuildContext context) {
    return [
      Marker(
        point: _pickup,
        width: 160,
        height: 64,
        alignment: Alignment.topCenter,
        child: _PinMarker(
          label: widget.pickupLabel ?? context.tr('pickup_location'),
          color: AppColors.success,
          icon: Icons.my_location,
        ),
      ),
      if (widget.showDropoff)
        Marker(
          point: _dropoff,
          width: 160,
          height: 64,
          alignment: Alignment.topCenter,
          child: _PinMarker(
            label: widget.dropoffLabel ?? context.tr('dropoff_location'),
            color: AppColors.primaryGold,
            icon: Icons.location_on,
          ),
        ),
      if (widget.showCaptain &&
          widget.captainLat != null &&
          widget.captainLng != null)
        Marker(
          point: LatLng(widget.captainLat!, widget.captainLng!),
          width: 44,
          height: 44,
          child: Semantics(
            label: widget.captainVehicleText ?? context.tr('taxi_title'),
            child: Container(
              decoration: BoxDecoration(
                color: AppColors.charcoalBlack,
                shape: BoxShape.circle,
                border: Border.all(color: AppColors.primaryGold, width: 2),
                boxShadow: [
                  BoxShadow(
                    color: Colors.black.withValues(alpha: 0.45),
                    blurRadius: 8,
                    offset: const Offset(0, 3),
                  ),
                ],
              ),
              child: Transform.rotate(
                angle: widget.captainHeading * math.pi / 180,
                child: const Icon(
                  Icons.navigation,
                  color: AppColors.primaryGold,
                  size: 22,
                ),
              ),
            ),
          ),
        ),
    ];
  }

  List<Polyline> _buildPolylines() {
    if (!widget.showRoute || !widget.showDropoff) return const [];
    final hasRoadRoute = widget.routePoints.length >= 2;
    return [
      Polyline(
        points: hasRoadRoute ? widget.routePoints : [_pickup, _dropoff],
        strokeWidth: 5,
        color: AppColors.primaryGold,
        borderStrokeWidth: 2,
        borderColor: AppColors.charcoalBlack.withValues(alpha: 0.65),
        pattern: hasRoadRoute
            ? const StrokePattern.solid()
            : StrokePattern.dashed(segments: const [14, 10]),
      ),
    ];
  }

  @override
  Widget build(BuildContext context) {
    return Stack(
      children: [
        FlutterMap(
          mapController: _controller,
          options: MapOptions(
            initialCenter: _pickup,
            initialZoom: 14.5,
            minZoom: 3,
            maxZoom: 18,
            backgroundColor: AppColors.charcoalBlack,
            interactionOptions: const InteractionOptions(
              flags: InteractiveFlag.all & ~InteractiveFlag.rotate,
            ),
            onMapReady: () {
              _mapReady = true;
              _fitCamera();
            },
            onTap: (_, point) =>
                widget.onMapTap?.call(point.latitude, point.longitude),
            onPositionChanged: (camera, _) {
              if (widget.enablePinPicker) {
                widget.onCameraIdlePosition?.call(
                  camera.center.latitude,
                  camera.center.longitude,
                );
              }
            },
          ),
          children: [
            TileLayer(
              // CARTO dark basemap (OpenStreetMap data): global coverage,
              // matches the app's charcoal/gold theme, no API key needed.
              urlTemplate:
                  'https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png',
              subdomains: const ['a', 'b', 'c', 'd'],
              userAgentPackageName: 'com.darbi.customer',
              retinaMode: true,
              maxNativeZoom: 20,
            ),
            if (!widget.enablePinPicker) ...[
              CircleLayer(
                circles: [
                  CircleMarker(
                    point: _pickup,
                    radius: 26,
                    useRadiusInMeter: false,
                    color: AppColors.success.withValues(alpha: 0.16),
                    borderColor: AppColors.success.withValues(alpha: 0.35),
                    borderStrokeWidth: 1,
                  ),
                ],
              ),
              PolylineLayer(polylines: _buildPolylines()),
              MarkerLayer(markers: _buildMarkers(context)),
            ],
            ExpandableAttributionLayer(
              alignment: Alignment.bottomLeft,
              backgroundColor: AppColors.charcoalCard,
              foregroundColor: AppColors.greyLight,
              expandedBuilder: (context) => const Text(
                '© OpenStreetMap contributors © CARTO',
                style: TextStyle(fontSize: 11),
              ),
            ),
          ],
        ),
        if (widget.enablePinPicker)
          const Center(
            child: IgnorePointer(
              child: Padding(
                padding: EdgeInsets.only(bottom: 36),
                child: Icon(
                  Icons.location_on,
                  color: AppColors.primaryGold,
                  size: 46,
                  shadows: [
                    Shadow(
                      color: Colors.black54,
                      blurRadius: 10,
                      offset: Offset(0, 4),
                    ),
                  ],
                ),
              ),
            ),
          ),
        if (widget.onRecenterPressed != null)
          PositionedDirectional(
            bottom: 40,
            end: 16,
            child: FloatingActionButton.small(
              heroTag: 'map_recenter_btn',
              backgroundColor: AppColors.charcoalBlack.withValues(alpha: 0.9),
              foregroundColor: AppColors.primaryGold,
              shape: RoundedRectangleBorder(
                borderRadius: BorderRadius.circular(14),
                side: const BorderSide(color: AppColors.charcoalBorder),
              ),
              onPressed: () {
                widget.onRecenterPressed?.call();
                _fitCamera();
              },
              child: const Icon(Icons.my_location, size: 20),
            ),
          ),
      ],
    );
  }
}

/// Label pill + pin, anchored so the pin tip sits on the coordinate.
class _PinMarker extends StatelessWidget {
  final String label;
  final Color color;
  final IconData icon;

  const _PinMarker({
    required this.label,
    required this.color,
    required this.icon,
  });

  @override
  Widget build(BuildContext context) {
    return Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        if (label.trim().isNotEmpty)
          Container(
            constraints: const BoxConstraints(maxWidth: 150),
            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
            decoration: BoxDecoration(
              color: AppColors.charcoalBlack.withValues(alpha: 0.88),
              borderRadius: BorderRadius.circular(10),
              border: Border.all(color: color.withValues(alpha: 0.7)),
            ),
            child: Text(
              label,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              textAlign: TextAlign.center,
              style: const TextStyle(
                color: AppColors.pureWhite,
                fontSize: 11,
                fontWeight: FontWeight.w600,
              ),
            ),
          ),
        Icon(
          icon,
          color: color,
          size: 34,
          shadows: const [
            Shadow(color: Colors.black54, blurRadius: 8, offset: Offset(0, 3)),
          ],
        ),
      ],
    );
  }
}

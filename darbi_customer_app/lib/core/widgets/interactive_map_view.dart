import 'package:flutter/material.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';
import '../constants/app_colors.dart';
import '../localization/app_localizations.dart';

/// Real Google Maps widget (`google_maps_flutter`) showing pickup, dropoff,
/// backend road route polyline, and live captain location marker.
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
  GoogleMapController? _controller;
  LatLng? _lastCameraCenter;

  static const String _darkMapStyle = '''[
    {"elementType":"geometry","stylers":[{"color":"#1d2128"}]},
    {"elementType":"labels.text.fill","stylers":[{"color":"#9ca3af"}]},
    {"elementType":"labels.text.stroke","stylers":[{"color":"#171717"}]},
    {"featureType":"road","elementType":"geometry","stylers":[{"color":"#2d3440"}]},
    {"featureType":"road.highway","elementType":"geometry","stylers":[{"color":"#3d4654"}]},
    {"featureType":"water","elementType":"geometry","stylers":[{"color":"#111827"}]}
  ]''';

  @override
  void didUpdateWidget(covariant InteractiveMapView oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (_controller != null &&
        (oldWidget.pickupLat != widget.pickupLat ||
            oldWidget.pickupLng != widget.pickupLng ||
            oldWidget.dropoffLat != widget.dropoffLat ||
            oldWidget.dropoffLng != widget.dropoffLng ||
            oldWidget.routePoints.length != widget.routePoints.length)) {
      _fitCamera();
    }
  }

  Future<void> _fitCamera() async {
    final ctrl = _controller;
    if (ctrl == null) return;

    final points = <LatLng>[
      LatLng(widget.pickupLat, widget.pickupLng),
      if (widget.showDropoff) LatLng(widget.dropoffLat, widget.dropoffLng),
      if (widget.showCaptain && widget.captainLat != null && widget.captainLng != null)
        LatLng(widget.captainLat!, widget.captainLng!),
      ...widget.routePoints,
    ];

    if (points.length <= 1) {
      await ctrl.animateCamera(
        CameraUpdate.newLatLngZoom(points.first, 15),
      );
      return;
    }

    double minLat = points.first.latitude;
    double maxLat = points.first.latitude;
    double minLng = points.first.longitude;
    double maxLng = points.first.longitude;

    for (final p in points) {
      if (p.latitude < minLat) minLat = p.latitude;
      if (p.latitude > maxLat) maxLat = p.latitude;
      if (p.longitude < minLng) minLng = p.longitude;
      if (p.longitude > maxLng) maxLng = p.longitude;
    }

    if ((maxLat - minLat).abs() < 0.0005 && (maxLng - minLng).abs() < 0.0005) {
      await ctrl.animateCamera(
        CameraUpdate.newLatLngZoom(points.first, 15),
      );
      return;
    }

    try {
      await ctrl.animateCamera(
        CameraUpdate.newLatLngBounds(
          LatLngBounds(
            southwest: LatLng(minLat, minLng),
            northeast: LatLng(maxLat, maxLng),
          ),
          64,
        ),
      );
    } catch (_) {}
  }

  Set<Marker> _buildMarkers(BuildContext context) {
    final markers = <Marker>{
      Marker(
        markerId: const MarkerId('pickup'),
        position: LatLng(widget.pickupLat, widget.pickupLng),
        infoWindow: InfoWindow(
          title: widget.pickupLabel ?? context.tr('pickup_location'),
        ),
        icon: BitmapDescriptor.defaultMarkerWithHue(BitmapDescriptor.hueGreen),
      ),
    };

    if (widget.showDropoff) {
      markers.add(
        Marker(
          markerId: const MarkerId('dropoff'),
          position: LatLng(widget.dropoffLat, widget.dropoffLng),
          infoWindow: InfoWindow(
            title: widget.dropoffLabel ?? context.tr('dropoff_location'),
          ),
          icon: BitmapDescriptor.defaultMarkerWithHue(BitmapDescriptor.hueOrange),
        ),
      );
    }

    if (widget.showCaptain && widget.captainLat != null && widget.captainLng != null) {
      markers.add(
        Marker(
          markerId: const MarkerId('captain'),
          position: LatLng(widget.captainLat!, widget.captainLng!),
          rotation: widget.captainHeading,
          anchor: const Offset(0.5, 0.5),
          infoWindow: InfoWindow(
            title: widget.captainVehicleText ?? context.tr('taxi_title'),
          ),
          icon: BitmapDescriptor.defaultMarkerWithHue(BitmapDescriptor.hueAzure),
        ),
      );
    }

    return markers;
  }

  Set<Polyline> _buildPolylines() {
    if (!widget.showRoute || !widget.showDropoff) return {};
    final pts = widget.routePoints.isNotEmpty
        ? widget.routePoints
        : [
            LatLng(widget.pickupLat, widget.pickupLng),
            LatLng(widget.dropoffLat, widget.dropoffLng),
          ];
    return {
      Polyline(
        polylineId: const PolylineId('darbi_route'),
        points: pts,
        color: AppColors.primaryGold,
        width: 5,
        patterns: widget.routePoints.isEmpty
            ? [PatternItem.dash(18), PatternItem.gap(10)]
            : const [],
      ),
    };
  }

  @override
  Widget build(BuildContext context) {
    return Stack(
      children: [
        GoogleMap(
          initialCameraPosition: CameraPosition(
            target: LatLng(widget.pickupLat, widget.pickupLng),
            zoom: 14.5,
          ),
          style: _darkMapStyle,
          myLocationEnabled: widget.myLocationEnabled,
          myLocationButtonEnabled: false,
          zoomControlsEnabled: false,
          mapToolbarEnabled: false,
          compassEnabled: true,
          markers: widget.enablePinPicker ? const {} : _buildMarkers(context),
          polylines: widget.enablePinPicker ? const {} : _buildPolylines(),
          onMapCreated: (ctrl) {
            _controller = ctrl;
            _fitCamera();
          },
          onTap: (latLng) => widget.onMapTap?.call(latLng.latitude, latLng.longitude),
          onCameraMove: (pos) {
            _lastCameraCenter = pos.target;
          },
          onCameraIdle: () {
            if (widget.enablePinPicker && _lastCameraCenter != null) {
              widget.onCameraIdlePosition?.call(
                _lastCameraCenter!.latitude,
                _lastCameraCenter!.longitude,
              );
            }
          },
        ),

        if (widget.enablePinPicker)
          const Center(
            child: IgnorePointer(
              child: Padding(
                padding: EdgeInsets.only(bottom: 28),
                child: Icon(
                  Icons.location_on,
                  color: AppColors.primaryGold,
                  size: 42,
                ),
              ),
            ),
          ),

        // Recenter GPS Button
        if (widget.onRecenterPressed != null)
          Positioned(
            bottom: 16,
            right: 16,
            child: FloatingActionButton.small(
              heroTag: 'map_recenter_btn',
              backgroundColor: AppColors.charcoalBlack.withOpacity(0.9),
              foregroundColor: AppColors.primaryGold,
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

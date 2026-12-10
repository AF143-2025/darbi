/* DARBI global map helpers — shared by customer / captain / admin.
 *
 * Basemaps are worldwide and key-free. Override any tile URL before this
 * script loads, e.g. window.DARBI_MAP_CONFIG = { tiles: { light: { url: '…' } } }
 * (for a self-hosted / paid tile provider). No API keys are baked in.
 *   light     CARTO Voyager        © OpenStreetMap contributors © CARTO
 *   dark      CARTO Dark Matter    © OpenStreetMap contributors © CARTO
 *   satellite Esri World Imagery   © Esri, Maxar, Earthstar Geographics
 *   osm       OSM standard tiles   © OpenStreetMap contributors (fallback)
 * If a layer keeps failing, we swap to OSM once and notify via onFallback;
 * if OSM also fails we notify via onUnavailable so the UI can explain.
 */
(function () {
  'use strict';

  var DEFAULTS = {
    worldCenter: [24, 14], /* sensible world framing, no country lock-in */
    worldZoom: 3,
    minZoom: 2,
    maxZoom: 19,
    tiles: {
      light: {
        url: 'https://{s}.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}{r}.png',
        subdomains: 'abcd',
        maxZoom: 20,
        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a> contributors &copy; <a href="https://carto.com/attributions" target="_blank" rel="noopener">CARTO</a>'
      },
      dark: {
        url: 'https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png',
        subdomains: 'abcd',
        maxZoom: 20,
        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a> contributors &copy; <a href="https://carto.com/attributions" target="_blank" rel="noopener">CARTO</a>'
      },
      satellite: {
        url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
        maxZoom: 18,
        attribution: 'Tiles &copy; Esri &mdash; Source: Esri, Maxar, Earthstar Geographics, and the GIS User Community'
      },
      osm: {
        url: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
        maxZoom: 19,
        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a> contributors'
      }
    }
  };

  var userCfg = (typeof window !== 'undefined' && window.DARBI_MAP_CONFIG) || {};
  var CONFIG = {
    worldCenter: userCfg.worldCenter || DEFAULTS.worldCenter,
    worldZoom: userCfg.worldZoom || DEFAULTS.worldZoom,
    minZoom: userCfg.minZoom != null ? userCfg.minZoom : DEFAULTS.minZoom,
    maxZoom: userCfg.maxZoom || DEFAULTS.maxZoom,
    tiles: {}
  };
  Object.keys(DEFAULTS.tiles).forEach(function (k) {
    CONFIG.tiles[k] = Object.assign({}, DEFAULTS.tiles[k], (userCfg.tiles || {})[k] || {});
  });

  /* Legacy mode names used by the three apps -> canonical basemap. */
  function normalizeMode(mode) {
    var m = String(mode || 'light').toLowerCase();
    if (m === 'streets' || m === 'street' || m === 'm' || m === 'light' || m === 'voyager') return 'light';
    if (m === 'y' || m === 'satellite' || m === 'hybrid') return 'satellite';
    if (m === 'dark') return 'dark';
    if (m === 'osm') return 'osm';
    return 'light';
  }

  var MODE_CYCLE = ['light', 'dark', 'satellite'];
  function nextMode(mode) {
    var cur = normalizeMode(mode);
    var i = MODE_CYCLE.indexOf(cur);
    return MODE_CYCLE[(i + 1) % MODE_CYCLE.length];
  }

  function isValidLatLng(lat, lng) {
    if (lat == null || lng == null || lat === '' || lng === '' ||
        typeof lat === 'boolean' || typeof lng === 'boolean') return false;
    var la = Number(lat), ln = Number(lng);
    return Number.isFinite(la) && Number.isFinite(ln) &&
      la >= -90 && la <= 90 && ln >= -180 && ln <= 180;
  }
  function toLatLng(lat, lng) {
    return isValidLatLng(lat, lng) ? [Number(lat), Number(lng)] : null;
  }

  function createTileLayer(mode, hooks) {
    hooks = hooks || {};
    var canonical = normalizeMode(mode);
    var cfg = CONFIG.tiles[canonical];
    var layer = L.tileLayer(cfg.url, {
      subdomains: cfg.subdomains || 'abc',
      maxZoom: cfg.maxZoom || CONFIG.maxZoom,
      minZoom: CONFIG.minZoom,
      attribution: cfg.attribution,
      crossOrigin: true
    });
    layer._darbiMode = canonical;
    var errors = 0, settled = false;
    layer.on('tileload', function () { errors = 0; });
    layer.on('tileerror', function () {
      if (settled) return;
      errors += 1;
      if (errors < 4) return;
      settled = true;
      var map = layer._map;
      if (canonical !== 'osm' && map) {
        map.removeLayer(layer);
        var fallback = createTileLayer('osm', hooks);
        fallback.addTo(map);
        if (hooks.onFallback) hooks.onFallback(fallback, canonical);
      } else if (hooks.onUnavailable) {
        hooks.onUnavailable(canonical);
      }
    });
    return layer;
  }

  /* Create a map with global defaults: no geographic bounds (pan the whole world,
     wrapping across the antimeridian), attribution always visible. */
  function createMap(el, opts) {
    opts = opts || {};
    var map = L.map(el, {
      center: opts.center || CONFIG.worldCenter,
      zoom: opts.zoom != null ? opts.zoom : CONFIG.worldZoom,
      minZoom: CONFIG.minZoom,
      maxZoom: CONFIG.maxZoom,
      zoomControl: false,
      attributionControl: true,
      worldCopyJump: true,
      zoomSnap: 0.5,
      zoomDelta: 0.5,
      wheelPxPerZoomLevel: 90,
      inertia: true,
      tapTolerance: 18
    });
    map.attributionControl.setPrefix(false);
    if (opts.zoomControl !== false) {
      L.control.zoom({ position: opts.zoomPosition || 'bottomleft' }).addTo(map);
    }
    return map;
  }

  function pinIcon(kind, label, opts) {
    opts = opts || {};
    var cls = 'darbi-pin darbi-pin--' + (kind || 'place') + (opts.pulse ? ' darbi-pin--pulse' : '');
    var size = opts.size || 34;
    return L.divIcon({
      className: '',
      html: '<div class="' + cls + '" style="width:' + size + 'px;height:' + size + 'px"><span>' +
        String(label == null ? '' : label) + '</span></div>',
      iconSize: [size, size],
      iconAnchor: [size / 2, size - 2]
    });
  }

  var CAR_SVG = '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M18.92 6.01C18.72 5.42 18.16 5 17.5 5h-11c-.66 0-1.21.42-1.42 1.01L3 12v8c0 .55.45 1 1 1h1c.55 0 1-.45 1-1v-1h12v1c0 .55.45 1 1 1h1c.55 0 1-.45 1-1v-8l-2.08-5.99zM6.85 7h10.29l1.04 3H5.81l1.04-3zM7.5 16c-.83 0-1.5-.67-1.5-1.5S6.67 13 7.5 13s1.5.67 1.5 1.5S8.33 16 7.5 16zm9 0c-.83 0-1.5-.67-1.5-1.5s.67-1.5 1.5-1.5 1.5.67 1.5 1.5-.67 1.5-1.5 1.5z"/></svg>';
  function captainIcon(heading, opts) {
    opts = opts || {};
    var size = opts.size || 40;
    var deg = Number.isFinite(Number(heading)) ? Math.round(Number(heading)) : 0;
    return L.divIcon({
      className: '',
      html: '<div class="darbi-captain-marker" style="width:' + size + 'px;height:' + size +
        'px;transform:rotate(' + deg + 'deg)">' + CAR_SVG + '</div>',
      iconSize: [size, size],
      iconAnchor: [size / 2, size / 2]
    });
  }

  function gpsIcon() {
    return L.divIcon({ className: '', html: '<div class="gps-pulse-dot"></div>', iconSize: [16, 16], iconAnchor: [8, 8] });
  }

  /* Cased gold route with a subtle animated flow line. Returns the group. */
  function drawRoute(target, coords, opts) {
    opts = opts || {};
    var pts = (coords || []).filter(function (c) {
      return Array.isArray(c) && isValidLatLng(c[0], c[1]);
    }).map(function (c) { return [Number(c[0]), Number(c[1])]; });
    if (pts.length < 2) return null;
    var group = L.layerGroup();
    L.polyline(pts, { color: '#171717', weight: 8, opacity: 0.55, lineCap: 'round', lineJoin: 'round' }).addTo(group);
    L.polyline(pts, {
      color: opts.color || '#e9b832', weight: 5, opacity: 0.98,
      lineCap: 'round', lineJoin: 'round', dashArray: opts.dashed ? '7 8' : null
    }).addTo(group);
    if (!opts.dashed && opts.flow !== false) {
      L.polyline(pts, { color: '#ffffff', weight: 2, opacity: 0.85, className: 'darbi-route-flow', interactive: false }).addTo(group);
    }
    group.addTo(target);
    group._darbiCoords = pts;
    return group;
  }

  function fitPoints(map, points, opts) {
    opts = opts || {};
    var pts = (points || []).filter(function (p) {
      return Array.isArray(p) && isValidLatLng(p[0], p[1]);
    });
    if (!map || !pts.length) return;
    if (pts.length === 1) {
      map.flyTo(pts[0], opts.singleZoom || 15, { duration: 0.7 });
      return;
    }
    map.flyToBounds(L.latLngBounds(pts), {
      padding: opts.padding || [48, 48],
      maxZoom: opts.maxZoom || 16,
      duration: 0.7
    });
  }

  /* Dismissible notice over a map pane (tile fallback / search errors). */
  function showNotice(mapEl, message) {
    if (!mapEl || !message) return;
    var host = mapEl.parentElement || mapEl;
    if (getComputedStyle(host).position === 'static') host.style.position = 'relative';
    var old = host.querySelector('.darbi-map-notice');
    if (old) old.remove();
    var el = document.createElement('div');
    el.className = 'darbi-map-notice';
    el.setAttribute('role', 'status');
    var text = document.createElement('span');
    text.textContent = message;
    var btn = document.createElement('button');
    btn.type = 'button';
    btn.setAttribute('aria-label', 'Dismiss / إغلاق');
    btn.textContent = '✕';
    btn.addEventListener('click', function () { el.remove(); });
    el.appendChild(text);
    el.appendChild(btn);
    host.appendChild(el);
    setTimeout(function () { if (el.parentNode) el.remove(); }, 9000);
  }

  function showUnavailable(mapEl, message) {
    if (!mapEl) return;
    mapEl.innerHTML = '';
    var el = document.createElement('div');
    el.className = 'darbi-map-unavailable';
    el.setAttribute('role', 'alert');
    el.textContent = message ||
      'تعذر تحميل الخريطة حالياً. تحقق من الاتصال ثم أعد المحاولة. / Map unavailable — check your connection and retry.';
    mapEl.appendChild(el);
  }

  /* Locate-me control: flies to the device position anywhere on Earth,
     drops a GPS dot + accuracy circle, reports errors via onError. */
  function addLocateControl(map, opts) {
    opts = opts || {};
    var marker = null, circle = null;
    var Control = L.Control.extend({
      options: { position: opts.position || 'bottomleft' },
      onAdd: function () {
        var btn = L.DomUtil.create('button', 'darbi-locate-btn');
        btn.type = 'button';
        btn.title = opts.title || 'موقعي / My location';
        btn.setAttribute('aria-label', btn.title);
        btn.innerHTML = '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="7"/><circle cx="12" cy="12" r="2.5" fill="currentColor" stroke="none"/><line x1="12" y1="2" x2="12" y2="5"/><line x1="12" y1="19" x2="12" y2="22"/><line x1="2" y1="12" x2="5" y2="12"/><line x1="19" y1="12" x2="22" y2="12"/></svg>';
        L.DomEvent.disableClickPropagation(btn);
        L.DomEvent.on(btn, 'click', function () {
          if (!navigator.geolocation) {
            if (opts.onError) opts.onError(new Error('geolocation-unsupported'));
            return;
          }
          btn.setAttribute('aria-busy', 'true');
          navigator.geolocation.getCurrentPosition(function (pos) {
            btn.removeAttribute('aria-busy');
            var ll = [pos.coords.latitude, pos.coords.longitude];
            if (marker) map.removeLayer(marker);
            if (circle) map.removeLayer(circle);
            marker = L.marker(ll, { icon: gpsIcon(), interactive: false }).addTo(map);
            if (pos.coords.accuracy) {
              circle = L.circle(ll, { radius: pos.coords.accuracy, color: '#2563eb', weight: 1, fillOpacity: 0.08 }).addTo(map);
            }
            map.flyTo(ll, Math.max(map.getZoom(), 15), { duration: 0.8 });
            if (opts.onLocate) opts.onLocate(ll, pos);
          }, function (err) {
            btn.removeAttribute('aria-busy');
            if (opts.onError) opts.onError(err);
          }, { enableHighAccuracy: true, timeout: 10000, maximumAge: 15000 });
        });
        return btn;
      }
    });
    var control = new Control();
    control.addTo(map);
    return control;
  }

  window.DarbiMap = {
    CONFIG: CONFIG,
    normalizeMode: normalizeMode,
    nextMode: nextMode,
    isValidLatLng: isValidLatLng,
    toLatLng: toLatLng,
    createTileLayer: createTileLayer,
    createMap: createMap,
    pinIcon: pinIcon,
    captainIcon: captainIcon,
    gpsIcon: gpsIcon,
    drawRoute: drawRoute,
    fitPoints: fitPoints,
    showNotice: showNotice,
    showUnavailable: showUnavailable,
    addLocateControl: addLocateControl
  };
})();

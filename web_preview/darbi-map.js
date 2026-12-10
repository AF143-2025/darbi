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

  function escapeMarkerLabel(label) {
    return String(label == null ? '' : label)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  }

  /* Original DARBI marker: flat coloured circle, white ring, centred label
     (customer A/B pins, admin trip pins). Colours live in darbi-theme.css. */
  function pinIcon(kind, label, opts) {
    opts = opts || {};
    var cls = 'darbi-pin darbi-pin--' + (kind || 'place') + (opts.pulse ? ' darbi-pin--pulse' : '');
    var size = opts.size || 28;
    var hex = function (v) { return /^#[0-9a-fA-F]{6}$/.test(v || '') ? v : null; };
    var style = 'width:' + size + 'px;height:' + size + 'px' +
      (hex(opts.bg) ? ';background:' + opts.bg : '') +
      (hex(opts.border) ? ';border-color:' + opts.border : '') +
      (hex(opts.color) ? ';color:' + opts.color : '');
    return L.divIcon({
      className: '',
      html: '<div class="' + cls + '" style="' + style + '">' +
        escapeMarkerLabel(label) + '</div>',
      iconSize: [size, size],
      iconAnchor: [size / 2, size / 2]
    });
  }

  /* Original captain marker: dark circle with gold ring (🚕 for customers,
     gold ▲ heading arrow in the captain app, status colour in admin).
     opts: { size, label, bg, rotate } — rotation only for the ▲ arrow. */
  function captainIcon(heading, opts) {
    opts = opts || {};
    var size = opts.size || 38;
    var deg = opts.rotate && Number.isFinite(Number(heading)) ? Math.round(Number(heading)) : 0;
    var bg = /^#[0-9a-fA-F]{6}$/.test(opts.bg || '') ? opts.bg : null;
    var style = 'width:' + size + 'px;height:' + size + 'px' +
      (deg ? ';transform:rotate(' + deg + 'deg)' : '') +
      (bg ? ';background:' + bg + ';border-color:#ffffff' : '');
    return L.divIcon({
      className: '',
      html: '<div class="darbi-captain-marker" style="' + style + '">' +
        escapeMarkerLabel(opts.label == null ? '🚕' : opts.label) + '</div>',
      iconSize: [size, size],
      iconAnchor: [size / 2, size / 2]
    });
  }

  function gpsIcon() {
    return L.divIcon({ className: '', html: '<div class="gps-pulse-dot"></div>', iconSize: [16, 16], iconAnchor: [8, 8] });
  }

  /* Original route line. Default is the customer style: dark casing
     (#171717, weight 7, opacity .7) under a gold line (#E9B832, weight 4,
     opacity .95). Captain/admin pass their original single-line styles via
     { color, weight, opacity, casing: false, dashed }. Returns the group. */
  function drawRoute(target, coords, opts) {
    opts = opts || {};
    var pts = (coords || []).filter(function (c) {
      return Array.isArray(c) && isValidLatLng(c[0], c[1]);
    }).map(function (c) { return [Number(c[0]), Number(c[1])]; });
    if (pts.length < 2) return null;
    var group = L.layerGroup();
    if (opts.casing !== false) {
      L.polyline(pts, { color: '#171717', weight: 7, opacity: 0.7, lineCap: 'round', lineJoin: 'round' }).addTo(group);
    }
    L.polyline(pts, {
      color: opts.color || '#E9B832',
      weight: opts.weight || 4,
      opacity: opts.opacity != null ? opts.opacity : 0.95,
      lineCap: 'round', lineJoin: 'round', dashArray: opts.dashed ? '6,6' : null
    }).addTo(group);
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

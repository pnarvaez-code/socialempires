/*
 * Social Empires: elige entre Flash Player nativo y Ruffle (WebAssembly).
 *
 * Debe cargarse ANTES de ruffle.js: la extensión Ruffle (y el polyfill de
 * Ruffle cuando `polyfills: true`) registran un plugin falso "Shockwave Flash"
 * cuyo `filename` es "ruffle.js". Ese plugin no cuenta como Flash nativo.
 *
 * Escrito en ES5 a propósito: también lo ejecutan Chrome 87, Firefox 84,
 * Basilisk e Internet Explorer 11, que son los navegadores con Flash real.
 */
(function (root) {
    'use strict';

    var STORAGE_KEY = 'se.playerMode';
    var MODES = {auto: true, ruffle: true, flash: true};

    function readStoredMode(storage) {
        try {
            var value = storage && storage.getItem(STORAGE_KEY);
            return MODES[value] ? value : null;
        } catch (error) {
            return null; // Safari privado, cookies bloqueadas o contexto sandbox.
        }
    }

    function storeMode(storage, mode) {
        try {
            if (!storage) return;
            if (mode === 'auto') storage.removeItem(STORAGE_KEY);
            else storage.setItem(STORAGE_KEY, mode);
        } catch (error) { /* preferencia solo para esta visita */ }
    }

    function isRufflePlugin(plugin) {
        if (!plugin) return false;
        var filename = String(plugin.filename || '').toLowerCase();
        var description = String(plugin.description || '').toLowerCase();
        return filename === 'ruffle.js' || description.indexOf('ruffle') !== -1;
    }

    function nativePlugin(nav) {
        if (!nav) return null;
        var plugin = null;
        try {
            var plugins = nav.plugins;
            if (plugins) {
                plugin = typeof plugins.namedItem === 'function'
                    ? plugins.namedItem('Shockwave Flash') : plugins['Shockwave Flash'];
            }
            if (!plugin && nav.mimeTypes) {
                var mime = nav.mimeTypes['application/x-shockwave-flash'];
                plugin = mime && mime.enabledPlugin;
            }
        } catch (error) {
            return null;
        }
        return plugin && !isRufflePlugin(plugin) ? plugin : null;
    }

    function hasActiveXFlash(win) {
        // Internet Explorer 11 / modo IE de Edge con el control ActiveX instalado.
        try {
            if (!win || typeof win.ActiveXObject === 'undefined') return false;
            return Boolean(new win.ActiveXObject('ShockwaveFlash.ShockwaveFlash'));
        } catch (error) {
            return false;
        }
    }

    function parseVersion(text) {
        var match = /(\d+)[.,](\d+)(?:[.,\sr]+(\d+))?/.exec(String(text || ''));
        return match ? [Number(match[1]), Number(match[2]), Number(match[3] || 0)] : null;
    }

    function detect(win) {
        win = win || root;
        var nav = win && win.navigator;
        var plugin = nativePlugin(nav);
        var activeX = !plugin && hasActiveXFlash(win);
        var rufflePresent = false;
        try {
            var any = nav && nav.plugins && (typeof nav.plugins.namedItem === 'function'
                ? nav.plugins.namedItem('Shockwave Flash') : nav.plugins['Shockwave Flash']);
            rufflePresent = isRufflePlugin(any);
        } catch (error) { /* ignorar */ }
        return {
            nativeFlash: Boolean(plugin) || activeX,
            source: plugin ? 'plugin' : (activeX ? 'activex' : 'none'),
            version: plugin ? parseVersion(plugin.description || plugin.version) : null,
            ruffleExtension: rufflePresent,
            webAssembly: typeof win.WebAssembly === 'object'
        };
    }

    function queryMode(win) {
        var match = /[?&]mode=(auto|ruffle|flash)(?:&|$)/.exec((win.location && win.location.search) || '');
        return match ? match[1] : null;
    }

    /*
     * Prioridad: ?mode= (y se recuerda) > preferencia guardada > detección.
     * Devuelve {mode: 'flash'|'ruffle', reason, detection}.
     */
    function choose(win) {
        win = win || root;
        var storage = null;
        try { storage = win.localStorage; } catch (error) { storage = null; }
        var requested = queryMode(win);
        if (requested) storeMode(storage, requested);
        var preferred = requested || readStoredMode(storage) || 'auto';
        var detection = detect(win);
        if (preferred === 'flash') {
            return {mode: 'flash', reason: detection.nativeFlash ? 'user' : 'user-without-plugin', detection: detection};
        }
        if (preferred === 'ruffle') return {mode: 'ruffle', reason: 'user', detection: detection};
        return {mode: detection.nativeFlash ? 'flash' : 'ruffle', reason: 'detected', detection: detection};
    }

    root.SEFlashDetect = {
        detect: detect,
        choose: choose,
        isRufflePlugin: isRufflePlugin,
        STORAGE_KEY: STORAGE_KEY
    };
}(typeof window !== 'undefined' ? window : this));

/*
 * Motion Pack runtime.
 *
 * Each template calls MP.define({...}). The page follows the HyperFrames composition
 * format (a #stage with data-composition-id / data-width / data-height / data-duration and
 * a paused GSAP timeline on window.__timelines[id]), so the renderer can seek it frame by
 * frame. Nothing here reads the clock: every moving thing is on the timeline.
 *
 * Inputs, later sources win:
 *   template defaults  <  ?p=<url-encoded JSON>  <  single ?key=value  <  window.__MP_PARAMS
 * Reserved inputs: aspect ("9:16" | "4:5" | "1:1" | "16:9"), bg ("scene" | "none").
 * Render mode (?render=1 or window.__MP_RENDER): transparent page at native size, no
 * controls, timeline paused at 0, and window.__mp.ready resolves once fonts are loaded.
 */
(function () {
  "use strict";
  var ASPECTS = { "9:16": [1080, 1920], "4:5": [1080, 1350], "1:1": [1080, 1080], "16:9": [1920, 1080] };
  var FPS = 30;
  var q = new URLSearchParams(location.search);
  var RENDER = !!(window.__MP_RENDER || q.get("render"));
  var THUMB = !!q.get("thumb"); // gallery tiles: fit the whole window, loop, no controls
  // 2D transforms only: 3D transforms promote elements to GPU layers whose text antialiasing
  // depends on paint history, which would make a frame differ depending on how we seeked to it.
  // (The 3D card turn in #04 sets its own rotationX/Y, which still uses 3D.)
  gsap.config({ force3D: false });

  function readParams(defaults) {
    var p = {}, k;
    for (k in defaults) p[k] = defaults[k];
    if (q.get("p")) {
      try { var j = JSON.parse(q.get("p")); for (k in j) p[k] = j[k]; } catch (e) { console.warn("bad ?p", e); }
    }
    q.forEach(function (v, key) {
      if (key === "p" || key === "render" || key === "thumb") return;
      var d = defaults[key];
      if (typeof d === "number") p[key] = Number(v);
      else if (Array.isArray(d) || (d && typeof d === "object")) { try { p[key] = JSON.parse(v); } catch (e) { p[key] = v; } }
      else p[key] = v;
    });
    var w = window.__MP_PARAMS || {};
    for (k in w) p[k] = w[k];
    return p;
  }

  // Seeded random so every render of the same inputs is identical.
  function rng(seed) {
    var s = seed >>> 0 || 1;
    return function () { s = (s * 1664525 + 1013904223) >>> 0; return s / 4294967296; };
  }

  function el(tag, cls, parent, html) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (html != null) e.innerHTML = html;
    if (parent) parent.appendChild(e);
    return e;
  }
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  // A slowly drifting blurred backdrop that stands in for video in previews.
  function blurScene(ctx, colors, base, opts) {
    opts = opts || {};
    var sc = el("div", "mp-scene", ctx.stage);
    sc.style.background = base;
    var r = ctx.rand, W = ctx.W, H = ctx.H, big = Math.max(W, H);
    colors.forEach(function (c, i) {
      var b = el("div", "blob", sc);
      var s = big * (0.45 + r() * 0.35);
      b.style.width = b.style.height = s + "px";
      b.style.background = c;
      b.style.opacity = opts.opacity || 0.85;
      var x0 = r() * W - s / 2, y0 = r() * H - s / 2;
      gsap.set(b, { x: x0, y: y0 });
      ctx.tl.to(b, { x: x0 + (r() - 0.5) * W * 0.35, y: y0 + (r() - 0.5) * H * 0.25,
        scale: 0.9 + r() * 0.3, duration: ctx.duration, ease: "sine.inOut" }, 0);
    });
    if (opts.grain !== false) el("div", "grain", sc);
    if (opts.vignette !== false) el("div", "vignette", sc);
    return sc;
  }

  // A fingertip that glides to (x, y), presses at time t, and leaves. Returns press time.
  function touch(ctx, layer, x, y, t) {
    var u = ctx.u, s = 116 * u;
    var f = el("div", "mp-touch", layer);
    var ring = el("div", "mp-touch-ring", layer);
    [f, ring].forEach(function (e) {
      e.style.cssText = "position:absolute;left:0;top:0;border-radius:50%;width:" + s + "px;height:" + s + "px;pointer-events:none;";
    });
    f.style.background = "radial-gradient(circle at 40% 35%, rgba(255,255,255,.95), rgba(235,238,245,.8) 60%, rgba(200,205,215,.6))";
    f.style.boxShadow = "0 " + 10 * u + "px " + 30 * u + "px rgba(0,0,0,.35)";
    ring.style.border = 4 * u + "px solid rgba(255,255,255,.9)";
    var cx = x - s / 2, cy = y - s / 2;
    var tl = ctx.tl;
    tl.fromTo(f, { x: cx + 260 * u, y: cy + 320 * u, opacity: 0, scale: 1.15 },
      { x: cx, y: cy, opacity: 1, scale: 1, duration: 0.55, ease: "power3.out" }, t - 0.6);
    tl.to(f, { scale: 0.82, duration: 0.1, ease: "power2.in" }, t);
    tl.to(f, { scale: 1, duration: 0.25, ease: "power2.out" }, t + 0.12);
    gsap.set(ring, { x: cx, y: cy, opacity: 0, scale: 0.6 });
    tl.to(ring, { keyframes: [{ opacity: 0.9, scale: 0.8, duration: 0.06 },
      { opacity: 0, scale: 2.2, duration: 0.5, ease: "power2.out" }] }, t + 0.04);
    tl.to(f, { x: cx + 200 * u, y: cy + 260 * u, opacity: 0, duration: 0.45, ease: "power2.in" }, t + 0.55);
    return t;
  }

  function fit(stage, W, H) {
    var vw = window.innerWidth, vh = window.innerHeight - (THUMB ? 0 : 52);
    var s = Math.min(vw / W, vh / H);
    stage.style.transform = "translate(" + (vw - W * s) / 2 + "px," + (vh - H * s) / 2 + "px) scale(" + s + ")";
  }

  function controls(def, ctx, tl) {
    var bar = el("div", "mp-bar", document.body);
    el("b", "", bar, esc(def.title || def.id));
    Object.keys(ASPECTS).forEach(function (a) {
      var b = el("button", a === ctx.aspect ? "on" : "", bar, a);
      b.onclick = function () { q.set("aspect", a); location.search = q.toString(); };
    });
    var play = el("button", "", bar, "Pause");
    var range = el("input", "", bar); range.type = "range"; range.min = 0; range.max = 1000; range.value = 0;
    var t = el("span", "t", bar, "0.0s");
    el("a", "", bar, "All").href = "index.html";
    var playing = true, hold = 0;
    play.onclick = function () {
      playing = !playing; play.textContent = playing ? "Pause" : "Play";
      if (playing) { if (tl.progress() >= 1) tl.restart(); else tl.play(); } else tl.pause();
    };
    range.oninput = function () {
      playing = false; play.textContent = "Play"; tl.pause(); tl.progress(range.value / 1000);
    };
    gsap.ticker.add(function () {
      range.value = Math.round(tl.progress() * 1000);
      t.textContent = tl.time().toFixed(1) + "s";
      if (playing && tl.progress() >= 1) { hold += 1; if (hold > 45) { hold = 0; tl.restart(); } }
    });
    tl.play(0);
  }

  var MP = {
    ASPECTS: ASPECTS, el: el, esc: esc, blurScene: blurScene, touch: touch,
    define: function (def) {
      var params = readParams(def.params || {});
      var aspect = ASPECTS[params.aspect] ? params.aspect : (def.aspect || "16:9");
      var W = ASPECTS[aspect][0], H = ASPECTS[aspect][1];
      var duration = Number(params.duration) || def.duration || 4;
      var bg = params.bg || (RENDER ? (def.renderBg || "none") : "scene");

      if (RENDER) document.documentElement.classList.add("mp-render");
      var stage = document.getElementById("stage") || el("div", "", document.body);
      stage.id = "stage";
      stage.className = (stage.className + " mp-" + def.id + (bg === "none" ? " mp-nobg" : "")).trim();
      stage.setAttribute("data-composition-id", def.id);
      stage.setAttribute("data-width", W);
      stage.setAttribute("data-height", H);
      stage.setAttribute("data-start", "0");
      stage.setAttribute("data-duration", String(duration));
      stage.setAttribute("data-aspect", aspect);
      var u = Math.min(W, H) / 1080;
      stage.style.setProperty("--W", W);
      stage.style.setProperty("--H", H);
      stage.style.setProperty("--u", u);
      document.title = (def.title || def.id) + " · Motion Pack";

      var tl = gsap.timeline({ paused: true });
      var ctx = {
        stage: stage, tl: tl, params: params, aspect: aspect, W: W, H: H, u: u,
        vertical: H > W * 1.2, wide: W > H * 1.2, duration: duration, render: RENDER, bg: bg,
        rand: rng(def.seed || 7), px: function (n) { return n * u; },
      };

      var fonts = (def.fonts || ['900 20px "Inter Display"', '500 20px "Inter"']).map(function (f) { return document.fonts.load(f); });
      var ready = Promise.all(fonts).then(function () { return document.fonts.ready; }).then(function () {
        def.build(ctx);
        tl.to({}, { duration: 0 }, duration); // pad so the timeline lasts exactly `duration`
        if (tl.duration() > duration + 1e-6) console.warn(def.id + ": timeline runs past duration", tl.duration());
        window.__timelines = window.__timelines || {};
        window.__timelines[def.id] = tl;
        tl.seek(0, false);
        // Optional: the part of the frame the graphic ever draws in, {x, y, w, h} in layout px.
        window.__mp.bounds = ctx.bounds || null;
        if (!RENDER) {
          var refit = function () { fit(stage, W, H); };
          refit(); window.addEventListener("resize", refit);
          if (THUMB) { tl.eventCallback("onComplete", function () { gsap.delayedCall(0.8, function () { tl.restart(); }); }); tl.play(0); }
          else controls(def, ctx, tl);
        }
        return true;
      });

      window.__mp = {
        id: def.id, title: def.title, width: W, height: H, aspect: aspect, fps: FPS,
        duration: duration, params: params, ready: ready,
        seek: function (t) { tl.seek(t, false); },
      };
    },
  };
  window.MP = MP;
})();

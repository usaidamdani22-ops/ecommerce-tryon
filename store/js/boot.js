/* Loads the two optional services (virtual try-on and the Sam assistant) from the addresses in js/config.js.
   If a service is offline the shop keeps working. */
(function () {
  var S = (typeof SERVICES !== "undefined" && SERVICES) || {};
  var tryon = String(S.tryon || "").replace(/\/+$/, ""), sam = String(S.assistant || "").replace(/\/+$/, "");
  function add(src, attrs, cb) {
    var el = document.createElement("script"); el.src = src;
    for (var k in attrs) el.setAttribute(k, attrs[k]);
    el.onload = function () { cb && cb(true); }; el.onerror = function () { cb && cb(false); };
    document.body.appendChild(el);
  }
  window.TRYON_STATUS = tryon ? "loading" : "offline";
  if (tryon) add(tryon + "/widget.js", {"data-api": tryon, "data-color": "#0e7490"}, function (ok) { window.TRYON_STATUS = ok ? "ready" : "offline"; });
  if (sam) {
    var l = document.createElement("link"); l.rel = "stylesheet"; l.href = sam + "/widget/assistant.css"; document.head.appendChild(l);
    add(sam + "/widget/assistant.js", {"data-api": sam, "data-name": (typeof ASSISTANT !== "undefined" && ASSISTANT.name) || "Sam"});
  }
})();

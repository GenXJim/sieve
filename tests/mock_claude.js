/* Fake of the claude.ai capability object. Injected before the page script runs.
   Seed data comes from window.__seed = { collection: { id: doc } }. */
(function () {
  var seed = window.__seed || {};
  var store = {}, listeners = {};
  window.__writes = [];
  window.__samples = [];
  window.__answer = "Canned answer from the fake model. It streams a few words at a time.";
  Object.keys(seed).forEach(function (c) { store[c] = JSON.parse(JSON.stringify(seed[c])); });

  function clone(x) { return JSON.parse(JSON.stringify(x)); }
  function snap(path) {
    var col = store[path] || {};
    var docs = Object.keys(col).map(function (id) {
      return { id: id, exists: true, data: function () { return clone(col[id]); } };
    });
    return { docs: docs, size: docs.length, empty: !docs.length, forEach: function (f) { docs.forEach(f); } };
  }
  function fire(path) {
    setTimeout(function () {
      (listeners[path] || []).slice().forEach(function (l) { l.ok(snap(path)); });
    }, 0);
  }
  function collection(path) {
    return {
      doc: function (id) {
        return {
          set: function (data) {
            store[path] = store[path] || {};
            store[path][id] = clone(data);
            window.__writes.push({ op: "set", path: path, id: id, data: clone(data) });
            fire(path);
            return Promise.resolve();
          },
          delete: function () {
            if (store[path]) delete store[path][id];
            window.__writes.push({ op: "delete", path: path, id: id });
            fire(path);
            return Promise.resolve();
          },
          get: function () {
            var has = !!(store[path] && store[path][id]);
            return Promise.resolve({ id: id, exists: has, data: function () { return has ? clone(store[path][id]) : undefined; } });
          }
        };
      },
      get: function () { return Promise.resolve(snap(path)); },
      onSnapshot: function (ok, err) {
        var l = { ok: ok, err: err };
        (listeners[path] = listeners[path] || []).push(l);
        setTimeout(function () { ok(snap(path)); }, 0);
        return function () { listeners[path] = listeners[path].filter(function (x) { return x !== l; }); };
      }
    };
  }
  /* Plays another writer (the runner, a second tab): sets or, with null, deletes a doc and tells the listeners,
     without adding to __writes, which records only what the page itself wrote. Seed a collection with
     window.__seed = { runs: { check: {...} } }; an unseeded collection starts empty. */
  window.__remote = function (path, id, data) {
    store[path] = store[path] || {};
    if (data == null) delete store[path][id]; else store[path][id] = clone(data);
    fire(path);
  };
  var sleep = function (ms) { return new Promise(function (r) { setTimeout(r, ms); }); };
  var caps = {
    db: { collection: collection },
    user: { can: function () { return Promise.resolve(window.__canWrite !== false); }, id: function () { return Promise.resolve("u_test"); } },
    sample: function (input, opts) {
      opts = opts || {};
      window.__samples.push(input);
      var words = window.__answer.split(" "), text = "";
      return (async function () {
        for (var i = 0; i < words.length; i++) {
          if (opts.signal && opts.signal.aborted) { var e = new Error("cancelled"); e.code = "cancelled"; e.text = text; throw e; }
          var piece = (i ? " " : "") + words[i]; text += piece;
          if (opts.onText) opts.onText({ text: text, delta: piece });
          await sleep(15);
        }
        return { text: window.__answer, truncated: false };
      })();
    }
  };
  window.claude = { use: function (name) { return Promise.resolve(caps[name]); } };
})();

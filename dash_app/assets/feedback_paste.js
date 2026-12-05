/*
 * AxisBench feedback form: paste screenshots from the clipboard.
 *
 * While the feedback modal is open, images in a paste (Ctrl+V / Cmd+V) are
 * read as data URLs and handed to the #feedback-paste store; the Dash
 * callback checks type, size and count like a picked file. Text pastes are
 * left alone so the message box still works normally.
 */
(function () {
  "use strict";

  var TYPES = { "image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp" };

  function modalOpen() {
    var modal = document.querySelector(".feedback-modal");
    return !!(modal && modal.closest(".modal.show"));
  }

  function readAsDataUrl(file) {
    return new Promise(function (resolve, reject) {
      var reader = new FileReader();
      reader.onload = function () { resolve(reader.result); };
      reader.onerror = function () { reject(reader.error); };
      reader.readAsDataURL(file);
    });
  }

  document.addEventListener("paste", function (event) {
    if (!modalOpen() || !event.clipboardData || !window.dash_clientside) {
      return;
    }
    var files = [];
    var items = event.clipboardData.items || [];
    for (var i = 0; i < items.length; i += 1) {
      if (items[i].kind === "file" && TYPES[items[i].type]) {
        var file = items[i].getAsFile();
        if (file) { files.push(file); }
      }
    }
    if (!files.length) {
      return;
    }
    var stamp = new Date().toISOString().slice(0, 19).replace(/[-:T]/g, "");
    Promise.all(files.map(readAsDataUrl)).then(function (urls) {
      window.dash_clientside.set_props("feedback-paste", {
        data: {
          ts: Date.now(),
          items: urls.map(function (url, index) {
            return {
              filename: "pasted-" + stamp + (files.length > 1 ? "-" + (index + 1) : "") + TYPES[files[index].type],
              content: url,
            };
          }),
        },
      });
    }).catch(function () { /* unreadable clipboard item: nothing to attach */ });
  });
})();

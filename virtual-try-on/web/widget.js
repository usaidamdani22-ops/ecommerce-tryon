
(() => {
  const script = document.currentScript;
  const apiBase = (
    script?.dataset.api || new URL(script.src).origin
  ).replace(/\/+$/, "");

  document.addEventListener("click", async (event) => {
    const button = event.target.closest(
      "button[data-tryon-garment]"
    );

    if (!button) return;

    event.preventDefault();
    event.stopImmediatePropagation();

    const details = document.querySelector("#qv");
    if (details?.open) details.close();

    const overlay = document.createElement("div");
    overlay.style.cssText = `
      position:fixed;inset:0;z-index:999999;
      background:rgba(0,0,0,.72);
      display:flex;align-items:center;justify-content:center;
      padding:12px;
    `;

    const panel = document.createElement("div");
    panel.style.cssText = `
      position:relative;width:min(100%,1100px);
      height:92vh;background:white;border-radius:14px;
      overflow:hidden;
    `;

    const close = document.createElement("button");
    close.textContent = "✕ Close";
    close.style.cssText = `
      position:absolute;right:12px;top:12px;z-index:2;
      padding:10px 14px;border:0;border-radius:8px;
      background:#171923;color:white;cursor:pointer;
    `;

    const status = document.createElement("p");
    status.textContent = "Opening Virtual Try-On...";
    status.style.cssText = `
      position:absolute;left:12px;bottom:4px;z-index:2;
      background:white;color:#0f172a;padding:6px 10px;border-radius:8px;
      font:13px system-ui,Arial;
    `;

    const frame = document.createElement("iframe");
    frame.title = "Virtual Try-On";
    frame.allow = "camera; fullscreen";
    frame.style.cssText = `
      width:100%;height:100%;border:0;
    `;

    const closeAll = () => { overlay.remove(); document.removeEventListener("keydown", onKey); };
    const onKey = (e) => { if (e.key === "Escape") closeAll(); };
    document.addEventListener("keydown", onKey);
    overlay.addEventListener("click", (e) => { if (e.target === overlay) closeAll(); });
    close.onclick = closeAll;

    panel.append(frame, close, status);
    overlay.append(panel);
    document.body.append(overlay);

    try {
      const ready = new Promise((resolve, reject) => {
        frame.addEventListener("load", resolve, { once: true });
        frame.addEventListener("error", reject, { once: true });
      });

      frame.src = `${apiBase}/?embed=1`;
      await ready;

      const imageURL = new URL(
        button.dataset.tryonGarment,
        document.baseURI
      );

      const response = await fetch(imageURL.href);

      if (!response.ok) {
        throw new Error("Product image could not be loaded.");
      }

      const blob = await response.blob();

      if (!blob.type.startsWith("image/")) {
        throw new Error("Selected product is not an image.");
      }

      frame.contentWindow.postMessage(
        {
          type: "tryon:garment",
          blob,
          name: imageURL.pathname.split("/").pop(),
          gender: button.dataset.tryonGender || ""
        },
        new URL(apiBase).origin
      );

      status.textContent =
        "Product loaded. Upload your photo or choose Live try-on. (Esc to close)";
    } catch (error) {
      status.textContent = "Error: " + error.message + " (is the try-on server running on port 8000?)";
    }
  }, true);
})();

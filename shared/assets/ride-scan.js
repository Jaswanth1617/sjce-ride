"use strict";
// Decode locally on supported phones. Manual entry works on all browsers.
function addQrReader(form) {
  if (!window.BarcodeDetector) return;
  const file = document.createElement("input");
  file.type = "file";
  file.accept = "image/*";
  file.setAttribute("capture", "environment");
  const label = document.createElement("label");
  label.textContent = "Scan QR with camera";
  label.append(file);
  form.elements.code.parentElement.after(label);
  file.onchange = async () => {
    if (!file.files.length) return;
    try {
      const image = await createImageBitmap(file.files[0]);
      const [found] = await new BarcodeDetector({
        formats: ["qr_code"],
      }).detect(image);
      image.close();
      if (!/^[A-F0-9]{12}$/.test(found?.rawValue)) throw Error();
      form.elements.code.value = found.rawValue;
      form.requestSubmit();
    } catch {
      form.querySelector("[role=alert]").textContent =
        "Could not read QR. Enter the code manually.";
    }
  };
}

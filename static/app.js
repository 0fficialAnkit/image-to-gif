(() => {
  const dropzone = document.getElementById("dropzone");
  const fileInput = document.getElementById("fileInput");
  const fileNameBadge = document.getElementById("fileNameBadge");

  const effectGrid = document.getElementById("effectGrid");
  const aspectGrid = document.getElementById("aspectGrid");

  const intensityRange = document.getElementById("intensityRange");
  const intensityVal = document.getElementById("intensityVal");
  const fpsRange = document.getElementById("fpsRange");
  const fpsVal = document.getElementById("fpsVal");
  const framesRange = document.getElementById("framesRange");
  const framesVal = document.getElementById("framesVal");
  const sizeRange = document.getElementById("sizeRange");
  const sizeVal = document.getElementById("sizeVal");
  const bgColorInput = document.getElementById("bgColorInput");

  const convertBtn = document.getElementById("convertBtn");
  const errorBox = document.getElementById("errorBox");

  const sourceStage = document.getElementById("sourceStage");
  const focusWrapper = document.getElementById("focusWrapper");
  const sourcePreview = document.getElementById("sourcePreview");
  const focusPin = document.getElementById("focusPin");
  const resetFocusBtn = document.getElementById("resetFocusBtn");
  const focusCoords = document.getElementById("focusCoords");
  const origDims = document.getElementById("origDims");

  const resultStage = document.getElementById("resultStage");
  const resultPlaceholder = document.getElementById("resultPlaceholder");
  const loadingOverlay = document.getElementById("loadingOverlay");
  const gifPreview = document.getElementById("gifPreview");
  const downloadBtn = document.getElementById("downloadBtn");
  const gifDims = document.getElementById("gifDims");
  const gifStats = document.getElementById("gifStats");

  const MAX_BYTES = 15 * 1024 * 1024;
  let selectedFile = null;
  let selectedEffect = "cinematic";
  let selectedAspect = "original";
  let focusX = 0.5;
  let focusY = 0.5;
  let sourceObjectUrl = null;
  let gifObjectUrl = null;

  function showError(msg) {
    errorBox.textContent = msg;
    errorBox.classList.remove("hidden");
  }

  function clearError() {
    errorBox.textContent = "";
    errorBox.classList.add("hidden");
  }

  function updateFocusPin() {
    focusPin.style.left = `${(focusX * 100).toFixed(1)}%`;
    focusPin.style.top = `${(focusY * 100).toFixed(1)}%`;
    focusCoords.textContent = `${Math.round(focusX * 100)}%, ${Math.round(focusY * 100)}%`;
  }

  function formatBytes(bytes) {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  }

  function handleFile(file) {
    clearError();
    if (!file) return;

    const lower = file.name.toLowerCase();
    const validExt = lower.endsWith(".jpg") || lower.endsWith(".jpeg") || lower.endsWith(".png");
    const validMime = file.type === "image/jpeg" || file.type === "image/png" || file.type === "";
    if (!validExt && !validMime) {
      showError("Please upload a JPG, JPEG, or PNG image.");
      return;
    }
    if (file.size > MAX_BYTES) {
      showError("Image exceeds the 15 MB limit. Please choose a smaller image.");
      return;
    }

    selectedFile = file;
    fileNameBadge.textContent = `${file.name} (${formatBytes(file.size)})`;
    fileNameBadge.classList.remove("hidden");

    if (sourceObjectUrl) URL.revokeObjectURL(sourceObjectUrl);
    sourceObjectUrl = URL.createObjectURL(file);

    sourcePreview.onload = () => {
      origDims.textContent = `${sourcePreview.naturalWidth} × ${sourcePreview.naturalHeight} px`;
      sourceStage.querySelector(".placeholder-text").classList.add("hidden");
      focusWrapper.classList.remove("hidden");
      sourceStage.classList.remove("empty");
      convertBtn.disabled = false;
    };
    sourcePreview.src = sourceObjectUrl;
  }

  // Dropzone events
  dropzone.addEventListener("click", () => fileInput.click());
  dropzone.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      fileInput.click();
    }
  });
  fileInput.addEventListener("change", (e) => handleFile(e.target.files[0]));

  dropzone.addEventListener("dragover", (e) => {
    e.preventDefault();
    dropzone.classList.add("dragover");
  });
  dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
  dropzone.addEventListener("drop", (e) => {
    e.preventDefault();
    dropzone.classList.remove("dragover");
    handleFile(e.dataTransfer.files[0]);
  });

  // Preset cards
  effectGrid.addEventListener("click", (e) => {
    const btn = e.target.closest(".preset-card");
    if (!btn) return;
    effectGrid.querySelectorAll(".preset-card").forEach((el) => el.classList.remove("active"));
    btn.classList.add("active");
    selectedEffect = btn.dataset.effect;
  });

  // Aspect pills
  aspectGrid.addEventListener("click", (e) => {
    const btn = e.target.closest(".pill");
    if (!btn) return;
    aspectGrid.querySelectorAll(".pill").forEach((el) => el.classList.remove("active"));
    btn.classList.add("active");
    selectedAspect = btn.dataset.aspect;
  });

  // Sliders
  intensityRange.addEventListener("input", () => {
    intensityVal.textContent = `${parseFloat(intensityRange.value).toFixed(1)}x`;
  });
  fpsRange.addEventListener("input", () => {
    fpsVal.textContent = `${fpsRange.value} fps`;
  });
  framesRange.addEventListener("input", () => {
    framesVal.textContent = `${framesRange.value} frames`;
  });
  sizeRange.addEventListener("input", () => {
    sizeVal.textContent = `${sizeRange.value} px`;
  });

  // Color swatches
  document.querySelectorAll(".swatch").forEach((btn) => {
    btn.addEventListener("click", () => {
      bgColorInput.value = btn.dataset.color;
    });
  });

  // Interactive focal point picker
  focusWrapper.addEventListener("click", (e) => {
    const rect = sourcePreview.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    focusX = Math.min(1, Math.max(0, (e.clientX - rect.left) / rect.width));
    focusY = Math.min(1, Math.max(0, (e.clientY - rect.top) / rect.height));
    updateFocusPin();
  });

  resetFocusBtn.addEventListener("click", () => {
    focusX = 0.5;
    focusY = 0.5;
    updateFocusPin();
  });

  // Convert action
  convertBtn.addEventListener("click", async () => {
    if (!selectedFile) return;
    clearError();
    convertBtn.disabled = true;
    convertBtn.textContent = "Converting...";
    loadingOverlay.classList.remove("hidden");
    resultPlaceholder.classList.add("hidden");

    const params = new URLSearchParams({
      filename: selectedFile.name,
      effect: selectedEffect,
      focus_x: focusX.toFixed(4),
      focus_y: focusY.toFixed(4),
      intensity: intensityRange.value,
      frames: framesRange.value,
      fps: fpsRange.value,
      max_size: sizeRange.value,
      aspect: selectedAspect,
      bg_color: bgColorInput.value,
    });

    try {
      const resp = await fetch(`/api/convert?${params.toString()}`, {
        method: "POST",
        headers: {
          "Content-Type": selectedFile.type || "application/octet-stream",
        },
        body: selectedFile,
      });

      if (!resp.ok) {
        let message = "Conversion failed. Please try another image or settings.";
        try {
          const errData = await resp.json();
          if (errData.detail) message = errData.detail;
        } catch (_) {}
        throw new Error(message);
      }

      const blob = await resp.blob();
      if (gifObjectUrl) URL.revokeObjectURL(gifObjectUrl);
      gifObjectUrl = URL.createObjectURL(blob);

      const baseName = selectedFile.name.replace(/\.[^/.]+$/, "") || "animation";
      const outName = `${baseName}_${selectedEffect}.gif`;

      gifPreview.src = gifObjectUrl;
      gifPreview.classList.remove("hidden");
      resultStage.classList.remove("empty");

      downloadBtn.href = gifObjectUrl;
      downloadBtn.download = outName;
      downloadBtn.classList.remove("disabled");
      downloadBtn.removeAttribute("aria-disabled");

      const w = resp.headers.get("X-Gif-Width") || "?";
      const h = resp.headers.get("X-Gif-Height") || "?";
      const sizeBytes = Number(resp.headers.get("X-Gif-Size-Bytes") || blob.size);
      const renderSec = resp.headers.get("X-Render-Seconds") || "?";

      gifDims.textContent = `Dimensions: ${w} × ${h} px`;
      gifStats.textContent = `Size: ${formatBytes(sizeBytes)} (${renderSec}s)`;
    } catch (err) {
      showError(err.message);
      if (!gifPreview.src) {
        resultPlaceholder.classList.remove("hidden");
      }
    } finally {
      loadingOverlay.classList.add("hidden");
      convertBtn.disabled = false;
      convertBtn.textContent = "Convert to GIF";
    }
  });

  updateFocusPin();
})();

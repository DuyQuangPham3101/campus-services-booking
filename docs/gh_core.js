/* Shared GitHub Private Repo Storage + Browser Barcode/OCR Engine for GitHub Pages */
(function (global) {
  const DEFAULT_REPO = "DuyQuangPham3101/in-n-shopee";
  const INDEX_FILE = "shopee_labels_index.json";

  function initFromHash() {
    const hash = window.location.hash || "";
    if (!hash.includes("token=")) return;
    const params = new URLSearchParams(hash.replace(/^#/, ""));
    const token = (params.get("token") || "").trim();
    const repo = (params.get("repo") || "").trim();
    if (token) {
      saveConfig(repo || DEFAULT_REPO, token);
      try {
        history.replaceState(null, "", window.location.pathname + window.location.search);
      } catch (_) {}
    }
  }

  initFromHash();

  function getConfig() {
    return {
      repo: localStorage.getItem("shopee_gh_repo") || DEFAULT_REPO,
      token: localStorage.getItem("shopee_gh_token") || "",
    };
  }

  function saveConfig(repo, token) {
    localStorage.setItem("shopee_gh_repo", (repo || DEFAULT_REPO).trim());
    localStorage.setItem("shopee_gh_token", (token || "").trim());
  }

  function clearConfig() {
    localStorage.removeItem("shopee_gh_token");
  }

  function isConfigured() {
    const cfg = getConfig();
    return Boolean(cfg.repo && cfg.token);
  }

  function apiUrl(repo, path) {
    const clean = path.replace(/^\/+/, "");
    return `https://api.github.com/repos/${repo}/contents/${clean}`;
  }

  function headers(token) {
    return {
      Authorization: `Bearer ${token}`,
      Accept: "application/vnd.github+json",
    };
  }

  async function ghGetFile(path) {
    const { repo, token } = getConfig();
    const res = await fetch(`${apiUrl(repo, path)}?t=${Date.now()}`, {
      headers: headers(token),
    });
    if (res.status === 404) return null;
    if (!res.ok) {
      const txt = await res.text();
      throw new Error(`GitHub API (${res.status}): ${txt}`);
    }
    return res.json();
  }

  function utf8ToBase64(str) {
    const bytes = new TextEncoder().encode(str);
    let bin = "";
    bytes.forEach((b) => (bin += String.fromCharCode(b)));
    return btoa(bin);
  }

  function base64ToUtf8(b64) {
    const bin = atob(b64.replace(/\n/g, ""));
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    return new TextDecoder().decode(bytes);
  }

  function blobToBase64(blob) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => {
        const res = reader.result;
        resolve(res.split(",")[1]);
      };
      reader.onerror = reject;
      reader.readAsDataURL(blob);
    });
  }

  async function ghPutFile(path, base64Content, message) {
    const { repo, token } = getConfig();
    let sha = null;
    try {
      const existing = await ghGetFile(path);
      if (existing && existing.sha) sha = existing.sha;
    } catch (_) {}

    const body = {
      message,
      content: base64Content,
      branch: "main",
    };
    if (sha) body.sha = sha;

    const res = await fetch(apiUrl(repo, path), {
      method: "PUT",
      headers: {
        ...headers(token),
        "Content-Type": "application/json",
      },
      body: JSON.stringify(body),
    });
    if (!res.ok) {
      const txt = await res.text();
      throw new Error(`Lỗi lưu GitHub (${res.status}): ${txt}`);
    }
    return res.json();
  }

  async function loadIndex() {
    const file = await ghGetFile(INDEX_FILE);
    if (!file || !file.content) return [];
    try {
      const parsed = JSON.parse(base64ToUtf8(file.content));
      return Array.isArray(parsed.records) ? parsed.records : [];
    } catch {
      return [];
    }
  }

  async function saveIndex(records) {
    const payload = JSON.stringify(
      { updated_at: Date.now() / 1000, records },
      null,
      2
    );
    await ghPutFile(
      INDEX_FILE,
      utf8ToBase64(payload),
      `Update Shopee labels index (${records.length} labels)`
    );
  }

  async function fetchImageElement(imageName) {
    const file = await ghGetFile(`uploads/${imageName}`);
    if (!file) throw new Error("Không tìm thấy ảnh trên GitHub: " + imageName);

    let dataUrl;
    if (file.content) {
      dataUrl = "data:image/jpeg;base64," + file.content.replace(/\n/g, "");
    } else if (file.download_url) {
      const { token } = getConfig();
      const r = await fetch(file.download_url, { headers: headers(token) });
      const blob = await r.blob();
      dataUrl = URL.createObjectURL(blob);
    } else {
      throw new Error("Không đọc được nội dung ảnh");
    }

    return new Promise((resolve, reject) => {
      const img = new Image();
      img.onload = () => resolve(img);
      img.onerror = () => reject(new Error("Không thể giải mã file ảnh"));
      img.src = dataUrl;
    });
  }

  function findWhitestRow(ctx, w, yStart, yEnd) {
    const y1 = Math.max(0, Math.floor(yStart));
    const y2 = Math.max(y1 + 1, Math.floor(yEnd));
    const data = ctx.getImageData(0, y1, w, y2 - y1).data;
    let bestY = y1;
    let bestMean = -1;
    for (let row = 0; row < y2 - y1; row++) {
      let sum = 0;
      const offset = row * w * 4;
      for (let col = 0; col < w; col += 2) {
        const idx = offset + col * 4;
        sum += data[idx] + data[idx + 1] + data[idx + 2];
      }
      if (sum > bestMean) {
        bestMean = sum;
        bestY = y1 + row;
      }
    }
    return bestY;
  }

  function groupBarcodesByLabel(barcodes, imgH) {
    if (!barcodes || barcodes.length === 0) return [];
    const sorted = [...barcodes].sort(
      (a, b) => a.position.topLeft.y - b.position.topLeft.y
    );
    const groups = [];
    for (const bc of sorted) {
      const text = (bc.text || "").trim().toUpperCase();
      const yCenter =
        (bc.position.topLeft.y + bc.position.bottomRight.y) / 2;
      const fmt = bc.format || "";
      const match = groups.find(
        (g) =>
          text &&
          text === g.text &&
          Math.abs(yCenter - g.yRef) < Math.max(900, imgH * 0.25)
      );
      if (match) {
        if (fmt === "QRCode") match.qrY = yCenter;
        match.yMax = Math.max(match.yMax, yCenter);
      } else {
        groups.push({
          text,
          qrY: fmt === "QRCode" ? yCenter : null,
          yRef: yCenter,
          yMax: yCenter,
        });
      }
    }
    return groups;
  }

  function splitLabelBboxes(canvas, barcodes) {
    const w = canvas.width;
    const h = canvas.height;
    const groups = groupBarcodesByLabel(barcodes, h);
    if (groups.length <= 1) {
      return [
        {
          bbox: [0, 0, w, h],
          barcodeText: groups[0] ? groups[0].text : "",
        },
      ];
    }

    const ctx = canvas.getContext("2d");
    const anchors = groups.map((g) => (g.qrY !== null ? g.qrY : g.yMax));
    const cuts = [0];
    for (let i = 0; i < anchors.length - 1; i++) {
      const step = anchors[i + 1] - anchors[i];
      const cutY = findWhitestRow(
        ctx,
        w,
        anchors[i] + 0.45 * step,
        anchors[i] + 0.72 * step
      );
      cuts.push(cutY);
    }
    cuts.push(h);

    const out = [];
    for (let i = 0; i < groups.length; i++) {
      const y1 = Math.max(0, cuts[i]);
      const y2 = Math.min(h, cuts[i + 1]);
      if (y2 - y1 >= 50) {
        out.push({ bbox: [0, y1, w, y2], barcodeText: groups[i].text });
      }
    }
    return out.length ? out : [{ bbox: [0, 0, w, h], barcodeText: "" }];
  }

  function extractHeaderIds(ocrText, barcodeText) {
    const upper = (ocrText || "").toUpperCase();
    let trackingId = (barcodeText || "").trim().toUpperCase();

    if (!trackingId) {
      const mSpx = upper.match(/\b(SPXVN[A-Z0-9]{8,20})\b/);
      if (mSpx) trackingId = mSpx[1];
    }

    let orderId = "";
    const mOrder = upper.match(/MA\s*DON\s*H\w{1,5}\s*[:;]?\s*([A-Z0-9]{8,24})/);
    if (mOrder) {
      orderId = mOrder[1];
    } else {
      const mFallback = upper.match(/\b(2\d{5}[A-Z0-9]{6,12})\b/);
      if (mFallback && mFallback[1] !== trackingId) {
        orderId = mFallback[1];
      }
    }
    return { trackingId, orderId };
  }

  async function processAndUploadImage(blob, origName, onStatus) {
    if (onStatus) onStatus("Đang đọc ảnh...");
    const imgUrl = URL.createObjectURL(blob);
    let img;
    try {
      img = await new Promise((resolve, reject) => {
        const el = new Image();
        el.onload = () => resolve(el);
        el.onerror = () => reject(new Error("Không thể đọc ảnh đã ghép"));
        el.src = imgUrl;
      });
    } finally {
      URL.revokeObjectURL(imgUrl);
    }

    const canvas = document.createElement("canvas");
    canvas.width = img.naturalWidth;
    canvas.height = img.naturalHeight;
    const ctx = canvas.getContext("2d", { willReadFrequently: true });
    ctx.drawImage(img, 0, 0);

    // Scan barcodes in vertical chunks (<= 2800px) so iPhone Safari doesn't run out of WASM memory
    let barcodes = [];
    if (global.ZXingWASM && global.ZXingWASM.readBarcodesFromImageData) {
      const chunkH = 2800;
      const overlap = 400;
      for (let sy = 0; sy < canvas.height; sy += chunkH - overlap) {
        const sh = Math.min(chunkH, canvas.height - sy);
        if (sh < 50) break;
        try {
          if (onStatus) {
            onStatus(`Đang quét mã vạch (${Math.min(100, Math.round(((sy + sh) / canvas.height) * 100))}%)...`);
          }
          const imgData = ctx.getImageData(0, sy, canvas.width, sh);
          const found = await global.ZXingWASM.readBarcodesFromImageData(imgData);
          for (const bc of found || []) {
            if (bc && bc.position && bc.position.topLeft && bc.position.bottomRight) {
              bc.position.topLeft.y += sy;
              bc.position.bottomRight.y += sy;
            }
            barcodes.push(bc);
          }
        } catch (e) {
          console.warn("ZXingWASM chunk error:", e);
        }
        if (sy + sh >= canvas.height) break;
      }
    }

    const splits = splitLabelBboxes(canvas, barcodes);
    const safePrefix = Math.random().toString(36).slice(2, 10);
    const cleanName = origName.replace(/[^a-zA-Z0-9._-]/g, "_");
    const safeName = `${safePrefix}_${cleanName}`;

    const newRecords = [];
    for (let i = 0; i < splits.length; i++) {
      if (onStatus) {
        onStatus(`Đang nhận diện phiếu ${i + 1}/${splits.length}...`);
      }
      const { bbox, barcodeText } = splits[i];
      const [x1, y1, x2, y2] = bbox;
      const cw = x2 - x1;
      const ch = y2 - y1;

      // Crop top-right 16% header for fast Tesseract OCR
      const hdrCanvas = document.createElement("canvas");
      const hx = Math.floor(x1 + cw * 0.4);
      const hw = Math.max(40, Math.floor(cw * 0.6));
      const hh = Math.max(40, Math.floor(ch * 0.16));
      hdrCanvas.width = hw;
      hdrCanvas.height = hh;
      hdrCanvas.getContext("2d").drawImage(canvas, hx, y1, hw, hh, 0, 0, hw, hh);

      let ocrText = "";
      if (global.Tesseract) {
        try {
          const res = await global.Tesseract.recognize(hdrCanvas, "eng");
          ocrText = res && res.data ? res.data.text : "";
        } catch (e) {
          console.warn("Tesseract error:", e);
        }
      }

      const { trackingId, orderId } = extractHeaderIds(ocrText, barcodeText);
      newRecords.push({
        record_id: `${safeName}#${i + 1}`,
        image_name: safeName,
        label_index: i + 1,
        total_labels_in_image: splits.length,
        bbox,
        tracking_id: trackingId,
        order_id: orderId,
        buyer_name: "",
        search_blob: `${trackingId} ${orderId} ${ocrText}`.toLowerCase(),
      });
    }

    if (onStatus) onStatus("Đang lưu ảnh lên kho GitHub Private...");
    const b64 = await blobToBase64(blob);
    await ghPutFile(`uploads/${safeName}`, b64, `Upload ${safeName}`);

    if (onStatus) onStatus("Đang cập nhật danh mục tra cứu...");
    const existing = await loadIndex();
    const merged = [...newRecords, ...existing];
    await saveIndex(merged);

    return { added: newRecords, total: merged.length };
  }

  async function getRepoSizeMB() {
    const { repo, token } = getConfig();
    const res = await fetch(`https://api.github.com/repos/${repo}?t=${Date.now()}`, {
      headers: headers(token),
    });
    if (!res.ok) return null;
    const data = await res.json();
    return typeof data.size === "number" ? data.size / 1024 : null;
  }

  global.ShopeeGH = {
    DEFAULT_REPO,
    getConfig,
    saveConfig,
    clearConfig,
    isConfigured,
    loadIndex,
    getRepoSizeMB,
    fetchImageElement,
    processAndUploadImage,
  };
})(window);

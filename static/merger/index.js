// Biến toàn cục lưu trữ danh sách hình ảnh
let imagesList = [];

// DOM Elements
const dragZone = document.getElementById('dragZone');
const fileInput = document.getElementById('fileInput');
const listCard = document.getElementById('listCard');
const imageListContainer = document.getElementById('imageList');
const imageCountSpan = document.getElementById('imageCount');
const clearAllBtn = document.getElementById('clearAllBtn');

const widthPresetSelect = document.getElementById('widthPreset');
const spacingSelect = document.getElementById('spacing');
const showCutLineCheckbox = document.getElementById('showCutLine');
const autoCropCheckbox = document.getElementById('autoCrop');
const cropPaddingSelect = document.getElementById('cropPadding');
const cropPaddingGroup = document.getElementById('cropPaddingGroup');
const monochromeModeCheckbox = document.getElementById('monochromeMode');
const textContrastSelect = document.getElementById('textContrast');
const textContrastGroup = document.getElementById('textContrastGroup');

const emptyState = document.getElementById('emptyState');
const canvasWrapper = document.getElementById('canvasWrapper');
const mergeCanvas = document.getElementById('mergeCanvas');
const canvasSizeBadge = document.getElementById('canvasSizeBadge');
const downloadBtn = document.getElementById('downloadBtn');
const downloadPdfBtn = document.getElementById('downloadPdfBtn');

// Đăng ký các sự kiện kéo thả file
dragZone.addEventListener('click', () => fileInput.click());
dragZone.addEventListener('dragover', (e) => {
    e.preventDefault();
    dragZone.classList.add('dragover');
});
dragZone.addEventListener('dragleave', () => {
    dragZone.classList.remove('dragover');
});
dragZone.addEventListener('drop', (e) => {
    e.preventDefault();
    dragZone.classList.remove('dragover');
    if (e.dataTransfer.files.length > 0) {
        handleFiles(e.dataTransfer.files);
    }
});

fileInput.addEventListener('change', (e) => {
    if (e.target.files.length > 0) {
        handleFiles(e.target.files);
    }
});

// Sự kiện thay đổi cài đặt
widthPresetSelect.addEventListener('change', updateStitchedImage);
spacingSelect.addEventListener('change', updateStitchedImage);
showCutLineCheckbox.addEventListener('change', updateStitchedImage);
autoCropCheckbox.addEventListener('change', () => {
    toggleCropPaddingVisibility();
    updateStitchedImage();
});
cropPaddingSelect.addEventListener('change', updateStitchedImage);
monochromeModeCheckbox.addEventListener('change', () => {
    toggleMonochromeOptionsVisibility();
    updateStitchedImage();
});
textContrastSelect.addEventListener('change', updateStitchedImage);

function toggleCropPaddingVisibility() {
    if (cropPaddingGroup) {
        cropPaddingGroup.style.display = autoCropCheckbox.checked ? 'flex' : 'none';
    }
}
toggleCropPaddingVisibility();

function toggleMonochromeOptionsVisibility() {
    if (textContrastGroup) {
        textContrastGroup.style.display = monochromeModeCheckbox.checked ? 'flex' : 'none';
    }
}
toggleMonochromeOptionsVisibility();

// Xóa tất cả ảnh
clearAllBtn.addEventListener('click', () => {
    imagesList = [];
    fileInput.value = '';
    renderImageList();
    updateStitchedImage();
});

// Nút Tải ảnh ghép
downloadBtn.addEventListener('click', downloadMergedImage);
downloadPdfBtn.addEventListener('click', downloadMergedPdf);

// Hàm định dạng kích thước tệp tin
function formatFileSize(bytes) {
    if (bytes === 0) return '0 Bytes';
    const k = 1024;
    const sizes = ['Bytes', 'KB', 'MB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(1)) + ' ' + sizes[i];
}

// Xử lý các tệp tin được tải lên
function handleFiles(files) {
    const filesArray = Array.from(files).filter(file => file.type.startsWith('image/'));
    
    if (filesArray.length === 0) return;

    filesArray.forEach(file => {
        const reader = new FileReader();
        reader.onload = function(e) {
            const img = new Image();
            img.onload = function() {
                try {
                    // Tự động phát hiện biên lề hóa đơn
                    const bounds = detectReceiptBounds(img);
                    imagesList.push({
                        id: Date.now() + Math.random().toString(36).substring(2, 11),
                        name: file.name,
                        sizeText: formatFileSize(file.size),
                        img: img,
                        bounds: bounds
                    });
                } catch (err) {
                    console.error("Lỗi khi xử lý cắt lề ảnh:", err);
                    imagesList.push({
                        id: Date.now() + Math.random().toString(36).substring(2, 11),
                        name: file.name,
                        sizeText: formatFileSize(file.size),
                        img: img,
                        bounds: { left: 0, top: 0, right: img.naturalWidth - 1, bottom: img.naturalHeight - 1 }
                    });
                }
                
                // Cập nhật UI ngay lập tức khi mỗi ảnh load xong để không bị nghẽn
                renderImageList();
                updateStitchedImage();
            };
            img.src = e.target.result;
        };
        reader.readAsDataURL(file);
    });
}

// Render danh sách ảnh quản lý lên giao diện
function renderImageList() {
    if (imagesList.length === 0) {
        listCard.style.display = 'none';
        return;
    }

    listCard.style.display = 'block';
    imageCountSpan.textContent = imagesList.length;
    imageListContainer.innerHTML = '';

    imagesList.forEach((item, index) => {
        const itemEl = document.createElement('div');
        itemEl.className = 'image-item';
        
        // Trạng thái nút lên xuống
        const isFirst = index === 0;
        const isLast = index === imagesList.length - 1;

        itemEl.innerHTML = `
            <span class="item-index">${index + 1}</span>
            <img class="item-thumb" src="${item.img.src}" alt="${item.name}">
            <div class="item-info">
                <div class="item-name">${item.name}</div>
                <div class="item-size">${item.sizeText}</div>
            </div>
            <div class="item-actions">
                <button class="btn btn-icon" onclick="moveItem(${index}, -1)" ${isFirst ? 'disabled' : ''} title="Di chuyển lên">
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="18 15 12 9 6 15"/></svg>
                </button>
                <button class="btn btn-icon" onclick="moveItem(${index}, 1)" ${isLast ? 'disabled' : ''} title="Di chuyển xuống">
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="6 9 12 15 18 9"/></svg>
                </button>
                <button class="btn btn-icon btn-danger-icon" onclick="deleteItem(${index})" title="Xóa ảnh">
                    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/><line x1="10" y1="11" x2="10" y2="17"/><line x1="14" y1="11" x2="14" y2="17"/></svg>
                </button>
            </div>
        `;
        imageListContainer.appendChild(itemEl);
    });
}

// Di chuyển thứ tự ảnh trong danh sách
window.moveItem = function(index, direction) {
    const targetIndex = index + direction;
    if (targetIndex < 0 || targetIndex >= imagesList.length) return;
    
    // Swap vị trí
    const temp = imagesList[index];
    imagesList[index] = imagesList[targetIndex];
    imagesList[targetIndex] = temp;
    
    renderImageList();
    updateStitchedImage();
};

// Xóa ảnh khỏi danh sách
window.deleteItem = function(index) {
    imagesList.splice(index, 1);
    renderImageList();
    updateStitchedImage();
};

// Tự động phát hiện biên hóa đơn (khung màu tối ngoài cùng)
function detectReceiptBounds(img) {
    const w = img.naturalWidth;
    const h = img.naturalHeight;

    // Nếu ảnh không có kích thước hợp lệ, trả về mặc định
    if (!w || !h) {
        return { left: 0, top: 0, right: 0, bottom: 0 };
    }

    let imgData;
    try {
        const canvas = document.createElement('canvas');
        const ctx = canvas.getContext('2d');
        if (!ctx) {
            return { left: 0, top: 0, right: w - 1, bottom: h - 1 };
        }
        canvas.width = w;
        canvas.height = h;
        ctx.drawImage(img, 0, 0);
        imgData = ctx.getImageData(0, 0, w, h);
        if (!imgData || !imgData.data) {
            return { left: 0, top: 0, right: w - 1, bottom: h - 1 };
        }
    } catch (e) {
        console.error("Không thể đọc dữ liệu ảnh để tự động cắt lề", e);
        return { left: 0, top: 0, right: w - 1, bottom: h - 1 };
    }

    const data = imgData.data;

    function getLuminance(x, y) {
        const idx = (y * w + x) * 4;
        const r = data[idx];
        const g = data[idx + 1];
        const b = data[idx + 2];
        const a = data[idx + 3];
        if (a < 50) return 255; // Trong suốt coi như màu sáng
        return 0.299 * r + 0.587 * g + 0.114 * b;
    }

    // Xác định nền sáng hay tối bằng cách lấy mẫu ở các góc ngoài rìa để thích ứng
    // Lấy mẫu tại 4 điểm cách góc 5% chiều rộng và 15% chiều cao
    const sampleX1 = Math.floor(w * 0.05);
    const sampleX2 = Math.floor(w * 0.95);
    const sampleY1 = Math.floor(h * 0.15);
    const sampleY2 = Math.floor(h * 0.85);

    const l1 = getLuminance(sampleX1, sampleY1);
    const l2 = getLuminance(sampleX2, sampleY1);
    const l3 = getLuminance(sampleX1, sampleY2);
    const l4 = getLuminance(sampleX2, sampleY2);
    
    const avgBackgroundLuminance = (l1 + l2 + l3 + l4) / 4;
    const isDarkBackground = avgBackgroundLuminance < 130;

    const yStart = Math.floor(h * 0.15);
    const yEnd = Math.floor(h * 0.85);
    const scanHeight = yEnd - yStart;

    let left = 0;
    let right = w - 1;
    let top = 0;
    let bottom = h - 1;

    if (isDarkBackground) {
        // --- TRƯỜNG HỢP NỀN TỐI (Quét tìm vùng màu SÁNG của hóa đơn) ---
        // 1. Quét tìm Biên Trái
        const maxScanX = Math.floor(w * 0.45);
        for (let x = 0; x < maxScanX; x++) {
            let lightPixels = 0;
            for (let y = yStart; y <= yEnd; y++) {
                if (getLuminance(x, y) > 160) { // Điểm sáng
                    lightPixels++;
                }
            }
            if (lightPixels / scanHeight > 0.40) {
                left = x;
                break;
            }
        }

        // 2. Quét tìm Biên Phải
        const minScanX = Math.floor(w * 0.55);
        for (let x = w - 1; x >= minScanX; x--) {
            let lightPixels = 0;
            for (let y = yStart; y <= yEnd; y++) {
                if (getLuminance(x, y) > 160) {
                    lightPixels++;
                }
            }
            if (lightPixels / scanHeight > 0.40) {
                right = x;
                break;
            }
        }

        if (left >= right || (right - left) < w * 0.3) {
            left = 0;
            right = w - 1;
        }

        // 3. Quét tìm Biên Trên
        const scanWidth = right - left;
        const xStart = left + Math.floor(scanWidth * 0.05);
        const xEnd = right - Math.floor(scanWidth * 0.05);
        const innerScanWidth = xEnd - xStart;

        const maxScanY = Math.floor(h * 0.5);
        for (let y = 0; y < maxScanY; y++) {
            let lightPixels = 0;
            for (let x = xStart; x <= xEnd; x++) {
                if (getLuminance(x, y) > 160) {
                    lightPixels++;
                }
            }
            if (lightPixels / innerScanWidth > 0.60) {
                top = y;
                break;
            }
        }

        // 4. Quét tìm Biên Dưới
        const minScanY = Math.floor(h * 0.5);
        for (let y = h - 1; y >= minScanY; y--) {
            let lightPixels = 0;
            for (let x = xStart; x <= xEnd; x++) {
                if (getLuminance(x, y) > 160) {
                    lightPixels++;
                }
            }
            if (lightPixels / innerScanWidth > 0.60) {
                bottom = y;
                break;
            }
        }

    } else {
        // --- TRƯỜNG HỢP NỀN SÁNG (Quét tìm đường viền màu TỐI của hóa đơn) ---
        const brightnessThreshold = 130;

        // 1. Quét tìm Biên Trái (Quét biên dọc tối)
        const maxScanX = Math.floor(w * 0.45);
        for (let x = 0; x < maxScanX; x++) {
            let darkPixels = 0;
            for (let y = yStart; y <= yEnd; y++) {
                if (getLuminance(x, y) < brightnessThreshold) {
                    darkPixels++;
                }
            }
            if (darkPixels / scanHeight > 0.40) {
                left = x;
                break;
            }
        }

        // 2. Quét tìm Biên Phải (Quét biên dọc tối)
        const minScanX = Math.floor(w * 0.55);
        for (let x = w - 1; x >= minScanX; x--) {
            let darkPixels = 0;
            for (let y = yStart; y <= yEnd; y++) {
                if (getLuminance(x, y) < brightnessThreshold) {
                    darkPixels++;
                }
            }
            if (darkPixels / scanHeight > 0.40) {
                right = x;
                break;
            }
        }

        if (left >= right || (right - left) < w * 0.3) {
            left = 0;
            right = w - 1;
        }

        // 3. Quét tìm Biên Trên (Quét biên ngang tối)
        // Nhích vào trong biên trái/phải 5% để không bị trùng vào nét vẽ biên dọc.
        const scanWidth = right - left;
        const xStart = left + Math.floor(scanWidth * 0.05);
        const xEnd = right - Math.floor(scanWidth * 0.05);
        const innerScanWidth = xEnd - xStart;

        const maxScanY = Math.floor(h * 0.5);
        for (let y = 0; y < maxScanY; y++) {
            let darkPixels = 0;
            for (let x = xStart; x <= xEnd; x++) {
                if (getLuminance(x, y) < brightnessThreshold) {
                    darkPixels++;
                }
            }
            // Tăng ngưỡng lên 0.70 để chỉ khớp với nét kẻ ngang liền mạch, bỏ qua các dòng chữ thưa thớt
            if (darkPixels / innerScanWidth > 0.70) {
                top = y;
                break;
            }
        }

        // 4. Quét tìm Biên Dưới (Quét biên ngang tối)
        const minScanY = Math.floor(h * 0.5);
        for (let y = h - 1; y >= minScanY; y--) {
            let darkPixels = 0;
            for (let x = xStart; x <= xEnd; x++) {
                if (getLuminance(x, y) < brightnessThreshold) {
                    darkPixels++;
                }
            }
            // Tăng ngưỡng lên 0.70 để chỉ khớp với nét kẻ ngang liền mạch, bỏ qua thanh Home indicator hoặc text thưa thớt
            if (darkPixels / innerScanWidth > 0.70) {
                bottom = y;
                break;
            }
        }
    }

    if (top >= bottom || (bottom - top) < h * 0.3) {
        top = 0;
        bottom = h - 1;
    }

    return { left, top, right, bottom };
}

// Tính toán và ghép ảnh vẽ lên Canvas
function updateStitchedImage() {
    if (imagesList.length === 0) {
        emptyState.style.display = 'flex';
        canvasWrapper.style.display = 'none';
        canvasSizeBadge.textContent = '0 x 0 px';
        downloadBtn.disabled = true;
        downloadPdfBtn.disabled = true;
        return;
    }

    emptyState.style.display = 'none';
    canvasWrapper.style.display = 'flex';
    downloadBtn.disabled = false;
    downloadPdfBtn.disabled = false;

    const ctx = mergeCanvas.getContext('2d');
    const preset = widthPresetSelect.value;
    const spacing = parseInt(spacingSelect.value, 10);
    const showCutLine = showCutLineCheckbox.checked;
    const autoCrop = autoCropCheckbox.checked;
    const padding = parseInt(cropPaddingSelect.value, 10);
    const monochromeMode = monochromeModeCheckbox.checked;

    // 1. Xác định chiều rộng canvas (Cw)
    let canvasWidth = 0;
    if (preset === 'auto') {
        canvasWidth = Math.max(...imagesList.map(item => {
            if (autoCrop && item.bounds) {
                const { left, right } = item.bounds;
                // Thêm padding cho cả 2 phía
                const w = Math.max(1, (right - left) + 2 * padding);
                return Math.min(item.img.naturalWidth, w);
            }
            return item.img.naturalWidth;
        }));
    } else {
        canvasWidth = parseInt(preset, 10);
    }

    // 2. Tính toán chiều cao từng ảnh khi scale và tổng chiều cao canvas (Ch)
    let totalHeight = 0;
    const scaledHeights = [];

    imagesList.forEach((item, index) => {
        let sx = 0, sy = 0;
        let sw = item.img.naturalWidth || 1;
        let sh = item.img.naturalHeight || 1;

        if (autoCrop && item.bounds) {
            let { left, top, right, bottom } = item.bounds;
            // Áp dụng lề thừa padding vào 4 cạnh
            left = Math.max(0, left - padding);
            top = Math.max(0, top - padding);
            right = Math.min(item.img.naturalWidth - 1, right + padding);
            bottom = Math.min(item.img.naturalHeight - 1, bottom + padding);

            sx = left;
            sy = top;
            sw = Math.max(1, right - left);
            sh = Math.max(1, bottom - top);
        }

        // Tỷ lệ scale chiều cao theo chiều rộng mới
        const scaleFactor = canvasWidth / sw;
        const h = Math.max(1, Math.round(sh * scaleFactor));
        
        item._drawRect = { sx, sy, sw, sh, h };
        
        scaledHeights.push(h);
        totalHeight += h;
        
        // Cộng thêm khoảng cách nếu không phải ảnh cuối
        if (index < imagesList.length - 1) {
            totalHeight += spacing;
        }
    });

    // 3. Khởi tạo kích thước Canvas
    mergeCanvas.width = canvasWidth;
    mergeCanvas.height = totalHeight;

    // Thiết lập chất lượng vẽ ảnh cao nhất để không bị mờ chữ khi scale down
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = 'high';

    // 4. Vẽ nền trắng (nền giấy in nhiệt)
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(0, 0, canvasWidth, totalHeight);

    // 5. Vẽ từng hình ảnh lên Canvas
    let currentY = 0;
    imagesList.forEach((item, index) => {
        const { sx, sy, sw, sh, h } = item._drawRect;
        
        // Vẽ ảnh
        ctx.drawImage(item.img, sx, sy, sw, sh, 0, currentY, canvasWidth, h);
        
        currentY += h;

        // Vẽ đường cắt nét đứt nếu được bật và không phải ảnh cuối cùng
        if (index < imagesList.length - 1) {
            if (showCutLine && spacing > 0) {
                const lineY = currentY + (spacing / 2);
                ctx.strokeStyle = '#000000';
                ctx.lineWidth = 1;
                ctx.setLineDash([6, 6]);
                ctx.beginPath();
                ctx.moveTo(0, lineY);
                ctx.lineTo(canvasWidth, lineY);
                ctx.stroke();
                ctx.setLineDash([]); // Reset nét đứt
            }
            currentY += spacing;
        }
    });

    // 6. Tối ưu đơn sắc (Monochrome Binarization) nếu bật
    if (monochromeMode) {
        try {
            const contrastThreshold = parseInt(textContrastSelect.value, 10) || 180;
            const canvasData = ctx.getImageData(0, 0, canvasWidth, totalHeight);
            const pixels = canvasData.data;
            for (let i = 0; i < pixels.length; i += 4) {
                const r = pixels[i];
                const g = pixels[i + 1];
                const b = pixels[i + 2];
                const a = pixels[i + 3];
                
                if (a < 50) {
                    // Trong suốt đưa về trắng hoàn toàn
                    pixels[i] = 255;
                    pixels[i + 1] = 255;
                    pixels[i + 2] = 255;
                    pixels[i + 3] = 255;
                } else {
                    const luminance = 0.299 * r + 0.587 * g + 0.114 * b;
                    // Sử dụng ngưỡng động từ cấu hình để đưa nét chữ xám/mờ về đen đậm
                    const val = luminance < contrastThreshold ? 0 : 255;
                    pixels[i] = val;
                    pixels[i + 1] = val;
                    pixels[i + 2] = val;
                    pixels[i + 3] = 255;
                }
            }
            ctx.putImageData(canvasData, 0, 0);
        } catch (e) {
            console.error("Lỗi khi tối ưu hóa đơn sắc:", e);
        }
    }

    // Cập nhật thông số kích thước trên giao diện
    canvasSizeBadge.textContent = `${canvasWidth} x ${totalHeight} px`;

    // Cảnh báo nếu chiều cao quá lớn có thể gây mờ hoặc giảm chất lượng in
    if (totalHeight > 8000) {
        canvasSizeBadge.style.backgroundColor = 'rgba(239, 68, 68, 0.2)';
        canvasSizeBadge.style.color = '#ef4444';
        canvasSizeBadge.title = "Chiều cao ảnh lớn có thể làm giảm chất lượng in. Hãy chia làm ít ảnh hơn nếu bị mờ.";
    } else {
        canvasSizeBadge.style.backgroundColor = 'rgba(79, 70, 229, 0.15)';
        canvasSizeBadge.style.color = 'var(--primary-color)';
        canvasSizeBadge.title = "";
    }
}

// Tự động kiểm tra đăng nhập và lưu dải đơn vào kho tra cứu
(async function checkMergerAuth() {
    try {
        const res = await fetch('/api/auth-status');
        if (res.ok) {
            const data = await res.json();
            if (data.auth_required && !data.authenticated) {
                window.location.href = '/';
            }
        }
    } catch (e) {}
})();

function saveCanvasToFinder(fileNameBase) {
    const autoSaveCb = document.getElementById('autoSaveToFinder');
    const statusEl = document.getElementById('autoSaveStatus');
    if (!autoSaveCb || !autoSaveCb.checked || imagesList.length === 0) return;

    if (statusEl) {
        statusEl.style.display = 'block';
        statusEl.style.color = '#fbbf24';
        statusEl.textContent = 'Đang tự động lưu & nhận diện mã đơn vào kho tra cứu...';
    }

    mergeCanvas.toBlob(async (blob) => {
        if (!blob) return;
        const form = new FormData();
        form.append('files', blob, `${fileNameBase}.jpg`);
        try {
            const res = await fetch('/api/upload', { method: 'POST', body: form });
            if (res.status === 401) {
                window.location.href = '/';
                return;
            }
            const data = await res.json();
            if (statusEl) {
                statusEl.style.color = '#4ade80';
                statusEl.textContent = `Đã lưu vào kho tra cứu! Nhận diện được ${data.added_count} phiếu (Tổng kho: ${data.total_labels} phiếu).`;
            }
        } catch (err) {
            if (statusEl) {
                statusEl.style.color = '#f87171';
                statusEl.textContent = 'Lưu vào kho tra cứu thất bại: ' + err;
            }
        }
    }, 'image/jpeg', 0.93);
}

// Tải xuống ảnh kết quả dưới dạng PNG
function downloadMergedImage() {
    if (imagesList.length === 0) return;

    // Tạo tên file ngẫu nhiên theo mốc thời gian
    const now = new Date();
    const timestamp = now.getFullYear() +
        String(now.getMonth() + 1).padStart(2, '0') +
        String(now.getDate()).padStart(2, '0') + '_' +
        String(now.getHours()).padStart(2, '0') +
        String(now.getMinutes()).padStart(2, '0') +
        String(now.getSeconds()).padStart(2, '0');
    
    const fileName = `don_hang_ghep_${timestamp}.png`;
    
    // Tạo link ảo để download
    const link = document.createElement('a');
    link.download = fileName;
    link.href = mergeCanvas.toDataURL('image/png');
    link.click();

    saveCanvasToFinder(`don_hang_ghep_${timestamp}`);
}

// Tải xuống file PDF kết quả
function downloadMergedPdf() {
    if (imagesList.length === 0) return;

    try {
        const { jsPDF } = window.jspdf;
        if (!jsPDF) {
            alert("Thư viện xuất PDF chưa được tải xong. Vui lòng thử lại sau giây lát.");
            return;
        }

        // Xác định khổ in vật lý (58mm hoặc 80mm) dựa trên chiều rộng canvas
        const pdfWidth = (mergeCanvas.width >= 576) ? 80 : 58;
        const pdfHeight = pdfWidth * (mergeCanvas.height / mergeCanvas.width);

        const doc = new jsPDF({
            orientation: 'portrait',
            unit: 'mm',
            format: [pdfWidth, pdfHeight]
        });

        // Xuất ảnh từ Canvas ở dạng PNG chất lượng cao
        const imgData = mergeCanvas.toDataURL('image/png');
        
        // Vẽ ảnh phủ kín toàn bộ trang PDF
        doc.addImage(imgData, 'PNG', 0, 0, pdfWidth, pdfHeight);

        // Tạo tên file ngẫu nhiên theo mốc thời gian
        const now = new Date();
        const timestamp = now.getFullYear() +
            String(now.getMonth() + 1).padStart(2, '0') +
            String(now.getDate()).padStart(2, '0') + '_' +
            String(now.getHours()).padStart(2, '0') +
            String(now.getMinutes()).padStart(2, '0') +
            String(now.getSeconds()).padStart(2, '0');
        
        const fileName = `don_hang_ghep_${timestamp}.pdf`;
        
        // Tạo file Blob từ tài liệu PDF
        const blob = doc.output('blob');
        const blobUrl = URL.createObjectURL(blob);
        
        // Tạo thẻ a ẩn để kích hoạt trình tải xuống của hệ điều hành di động (iOS/Android)
        // Điều này buộc Safari/Chrome hiển thị hộp thoại tải về thực tế thay vì mở xem trước trực tiếp trên tab
        const link = document.createElement('a');
        link.href = blobUrl;
        link.download = fileName;
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
        
        // Giải phóng URL bộ nhớ sau khi tải xong
        setTimeout(() => {
            URL.revokeObjectURL(blobUrl);
        }, 100);

        saveCanvasToFinder(`don_hang_ghep_${timestamp}`);
    } catch (e) {
        console.error("Lỗi khi tạo file PDF:", e);
        alert("Có lỗi xảy ra khi tạo file PDF: " + e.message);
    }
}

/* ==========================================================================
   NIMBUS CLOUD STORAGE SYSTEM - FRONTEND APPLICATION SCRIPT
   ========================================================================== */

document.addEventListener("DOMContentLoaded", () => {
    // --- STATE MANAGEMENT ---
    let token = localStorage.getItem("nimbus_token");
    let currentUser = null;
    let currentView = "all"; // 'all', 'starred', 'shares', 'trash'
    let currentCategory = "all";
    let displayMode = "grid"; // 'grid', 'list'
    let filesData = [];
    let selectedFilesToUpload = [];
    let activeFileForShare = null;
    let activeFileForPreview = null;

    // Check if on public share URL path: /share/{token}
    const pathParts = window.location.pathname.split("/");
    const isPublicSharePage = pathParts.includes("share") && pathParts.length >= 3;
    const publicShareToken = isPublicSharePage ? pathParts[pathParts.indexOf("share") + 1] : null;

    // --- DOM ELEMENTS ---
    const authScreen = document.getElementById("authScreen");
    const dashboardScreen = document.getElementById("dashboardScreen");
    const publicShareScreen = document.getElementById("publicShareScreen");
    
    // Auth
    const loginForm = document.getElementById("loginForm");
    const registerForm = document.getElementById("registerForm");
    const switchToRegister = document.getElementById("switchToRegister");
    const switchToLogin = document.getElementById("switchToLogin");
    const btnLogout = document.getElementById("btnLogout");

    // Dashboard & Navigation
    const currentViewTitle = document.getElementById("currentViewTitle");
    const fileCountBadge = document.getElementById("fileCountBadge");
    const searchInput = document.getElementById("searchInput");
    const filesContainer = document.getElementById("filesContainer");
    const emptyState = document.getElementById("emptyState");
    const viewGridBtn = document.getElementById("viewGridBtn");
    const viewListBtn = document.getElementById("viewListBtn");

    // Modals
    const uploadModal = document.getElementById("uploadModal");
    const previewModal = document.getElementById("previewModal");
    const shareModal = document.getElementById("shareModal");
    const btnUploadModal = document.getElementById("btnUploadModal");
    const modalDropzone = document.getElementById("modalDropzone");
    const fileInputSelect = document.getElementById("fileInputSelect");
    const selectedFilesList = document.getElementById("selectedFilesList");
    const btnSubmitUpload = document.getElementById("btnSubmitUpload");

    // Public Share Page Elements
    const shareFileName = document.getElementById("shareFileName");
    const shareFileMeta = document.getElementById("shareFileMeta");
    const shareFileIcon = document.getElementById("shareFileIcon");
    const sharePasswordArea = document.getElementById("sharePasswordArea");
    const sharePasswordInput = document.getElementById("sharePasswordInput");
    const btnPublicDownload = document.getElementById("btnPublicDownload");
    const shareErrorMsg = document.getElementById("shareErrorMsg");


    // --- INITIALIZATION ---
    if (isPublicSharePage && publicShareToken) {
        initPublicSharePage(publicShareToken);
    } else if (token) {
        loadUserProfile();
    } else {
        showAuthScreen();
    }

    // --- AUTHENTICATION FUNCTIONS ---
    async function loadUserProfile() {
        try {
            const user = await apiCall("/api/auth/me", "GET");
            currentUser = user;
            showDashboardScreen();
            updateUserStorageWidget();
            loadFiles();
        } catch (err) {
            localStorage.removeItem("nimbus_token");
            token = null;
            showAuthScreen();
        }
    }

    function showAuthScreen() {
        authScreen.classList.remove("hidden");
        dashboardScreen.classList.add("hidden");
        publicShareScreen.classList.add("hidden");
    }

    function showDashboardScreen() {
        authScreen.classList.add("hidden");
        dashboardScreen.classList.remove("hidden");
        publicShareScreen.classList.add("hidden");

        if (currentUser) {
            document.getElementById("userName").textContent = currentUser.username;
            document.getElementById("userAvatar").textContent = currentUser.username.charAt(0).toUpperCase();
            document.getElementById("userRole").textContent = currentUser.role === "admin" ? "Administrator" : "Cloud Account";
        }
    }

    // Auth Form Toggle
    switchToRegister.addEventListener("click", (e) => {
        e.preventDefault();
        loginForm.classList.remove("active");
        registerForm.classList.add("active");
        document.getElementById("authSubtitle").textContent = "Create your free Nimbus cloud storage account";
    });

    switchToLogin.addEventListener("click", (e) => {
        e.preventDefault();
        registerForm.classList.remove("active");
        loginForm.classList.add("active");
        document.getElementById("authSubtitle").textContent = "Securely store, manage, and share your cloud files";
    });

    // Login Submit
    loginForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const username = document.getElementById("loginUsername").value;
        const password = document.getElementById("loginPassword").value;

        try {
            const res = await apiCall("/api/auth/login", "POST", { username, password });
            token = res.access_token;
            localStorage.setItem("nimbus_token", token);
            currentUser = res.user;
            showToast("Logged in successfully!", "success");
            showDashboardScreen();
            updateUserStorageWidget();
            loadFiles();
        } catch (err) {
            showToast(err.detail || "Login failed.", "error");
        }
    });

    // Register Submit
    registerForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const username = document.getElementById("regUsername").value;
        const email = document.getElementById("regEmail").value;
        const password = document.getElementById("regPassword").value;

        try {
            await apiCall("/api/auth/register", "POST", { username, email, password });
            showToast("Account created! Logging in...", "success");
            
            // Auto login
            const loginRes = await apiCall("/api/auth/login", "POST", { username, password });
            token = loginRes.access_token;
            localStorage.setItem("nimbus_token", token);
            currentUser = loginRes.user;
            showDashboardScreen();
            updateUserStorageWidget();
            loadFiles();
        } catch (err) {
            showToast(err.detail || "Registration failed.", "error");
        }
    });

    btnLogout.addEventListener("click", () => {
        localStorage.removeItem("nimbus_token");
        token = null;
        currentUser = null;
        showToast("Logged out successfully.", "success");
        showAuthScreen();
    });


    // --- STORAGE & FILES MANAGEMENT ---
    async function updateUserStorageWidget() {
        try {
            const stats = await apiCall("/api/stats", "GET");
            const usedMB = (stats.storage_used_bytes / (1024 * 1024)).toFixed(1);
            const totalGB = (stats.storage_quota_bytes / (1024 * 1024 * 1024)).toFixed(1);
            
            document.getElementById("storagePercentText").textContent = `${stats.usage_percentage}%`;
            document.getElementById("storageProgressBar").style.width = `${Math.min(stats.usage_percentage, 100)}%`;
            document.getElementById("storageUsedText").textContent = `${usedMB} MB`;
            document.getElementById("storageTotalText").textContent = `${totalGB} GB`;
        } catch (err) {
            console.error("Failed to load storage stats", err);
        }
    }

    async function loadFiles() {
        try {
            let url = `/api/files?category=${currentCategory}`;
            if (currentView === "starred") url += "&starred=true";
            if (currentView === "trash") url += "&trashed=true";
            else url += "&trashed=false";

            if (searchInput.value.trim()) {
                url += `&search=${encodeURIComponent(searchInput.value.trim())}`;
            }

            filesData = await apiCall(url, "GET");
            renderFilesList();
        } catch (err) {
            showToast("Failed to load files.", "error");
        }
    }

    function renderFilesList() {
        filesContainer.innerHTML = "";
        fileCountBadge.textContent = `${filesData.length} file${filesData.length !== 1 ? 's' : ''}`;

        if (filesData.length === 0) {
            emptyState.classList.remove("hidden");
            return;
        }
        emptyState.classList.add("hidden");

        if (displayMode === "grid") {
            filesContainer.className = "files-container grid-view";
            filesData.forEach(file => {
                filesContainer.appendChild(createFileCard(file));
            });
        } else {
            filesContainer.className = "files-container list-view";
            filesData.forEach(file => {
                filesContainer.appendChild(createFileRow(file));
            });
        }
    }

    function createFileCard(file) {
        const card = document.createElement("div");
        card.className = "file-card glass-card";

        const isImg = file.category === "image";
        const iconClass = getCategoryIcon(file.category, file.mime_type);
        const previewUrl = isImg ? `/api/files/${file.id}/stream?token=${token}` : null;

        card.innerHTML = `
            <div class="file-card-preview">
                ${isImg ? `<img src="${previewUrl}" alt="${file.filename}" loading="lazy">` : `<i class="${iconClass}"></i>`}
            </div>
            <div class="file-card-info">
                <div class="file-card-name" title="${file.filename}">${file.filename}</div>
                <div class="file-card-sub">
                    <span>${formatBytes(file.file_size)}</span>
                    <span>${file.category.toUpperCase()}</span>
                </div>
            </div>
            <div class="file-card-actions">
                <button class="btn-icon star-btn ${file.is_starred ? 'active' : ''}" title="Star File">
                    <i class="fa-solid fa-star"></i>
                </button>
                <button class="btn-icon preview-btn" title="Preview File">
                    <i class="fa-solid fa-eye"></i>
                </button>
                <button class="btn-icon share-btn" title="Share Link">
                    <i class="fa-solid fa-share-nodes"></i>
                </button>
                <button class="btn-icon download-btn" title="Download">
                    <i class="fa-solid fa-download"></i>
                </button>
                <button class="btn-icon delete-btn" title="${file.is_trashed ? 'Permanently Delete' : 'Trash'}">
                    <i class="fa-solid ${file.is_trashed ? 'fa-xmark' : 'fa-trash-can'}"></i>
                </button>
            </div>
        `;

        // Event listeners
        card.querySelector(".star-btn").addEventListener("click", () => toggleStar(file));
        card.querySelector(".preview-btn").addEventListener("click", () => openPreviewModal(file));
        card.querySelector(".share-btn").addEventListener("click", () => openShareModal(file));
        card.querySelector(".download-btn").addEventListener("click", () => downloadFile(file));
        card.querySelector(".delete-btn").addEventListener("click", () => handleFileDelete(file));

        return card;
    }

    function createFileRow(file) {
        const row = document.createElement("div");
        row.className = "file-row glass-card";
        const iconClass = getCategoryIcon(file.category, file.mime_type);

        row.innerHTML = `
            <div class="file-row-left">
                <i class="${iconClass} file-row-icon"></i>
                <div class="file-row-details">
                    <div class="file-row-name">${file.filename}</div>
                    <div class="file-row-meta">${formatBytes(file.file_size)} • ${formatDate(file.created_at)}</div>
                </div>
            </div>
            <div class="file-row-actions">
                <button class="btn-icon star-btn ${file.is_starred ? 'active' : ''}"><i class="fa-solid fa-star"></i></button>
                <button class="btn-icon preview-btn"><i class="fa-solid fa-eye"></i></button>
                <button class="btn-icon share-btn"><i class="fa-solid fa-share-nodes"></i></button>
                <button class="btn-icon download-btn"><i class="fa-solid fa-download"></i></button>
                <button class="btn-icon delete-btn"><i class="fa-solid ${file.is_trashed ? 'fa-xmark' : 'fa-trash-can'}"></i></button>
            </div>
        `;

        row.querySelector(".star-btn").addEventListener("click", () => toggleStar(file));
        row.querySelector(".preview-btn").addEventListener("click", () => openPreviewModal(file));
        row.querySelector(".share-btn").addEventListener("click", () => openShareModal(file));
        row.querySelector(".download-btn").addEventListener("click", () => downloadFile(file));
        row.querySelector(".delete-btn").addEventListener("click", () => handleFileDelete(file));

        return row;
    }


    // --- FILE ACTIONS ---
    async function toggleStar(file) {
        try {
            await apiCall(`/api/files/${file.id}`, "PUT", { is_starred: !file.is_starred });
            file.is_starred = !file.is_starred;
            renderFilesList();
            showToast(file.is_starred ? "Added to Starred" : "Removed from Starred", "success");
        } catch (err) {
            showToast("Failed to update star state.", "error");
        }
    }

    async function downloadFile(file) {
        try {
            const res = await apiCall(`/api/files/${file.id}/download`, "GET");
            if (res && res.download_url) {
                window.open(res.download_url, "_blank");
            } else {
                // Direct blob download link creation
                const response = await fetch(`/api/files/${file.id}/stream?token=${token}`);
                const blob = await response.blob();
                const downloadUrl = window.URL.createObjectURL(blob);
                const a = document.createElement("a");
                a.href = downloadUrl;
                a.download = file.filename;
                document.body.appendChild(a);
                a.click();
                a.remove();
            }
            showToast(`Downloading ${file.filename}`, "success");
        } catch (err) {
            showToast("Download failed.", "error");
        }
    }

    async function handleFileDelete(file) {
        if (!file.is_trashed) {
            // Move to trash
            try {
                await apiCall(`/api/files/${file.id}`, "PUT", { is_trashed: true });
                showToast("File moved to Recycle Bin.", "success");
                loadFiles();
                updateUserStorageWidget();
            } catch (err) {
                showToast("Failed to move to trash.", "error");
            }
        } else {
            // Permanent Delete
            if (confirm(`Permanently delete "${file.filename}"? This action cannot be undone.`)) {
                try {
                    await apiCall(`/api/files/${file.id}`, "DELETE");
                    showToast("File permanently deleted.", "success");
                    loadFiles();
                    updateUserStorageWidget();
                } catch (err) {
                    showToast("Failed to delete file.", "error");
                }
            }
        }
    }


    // --- SIDEBAR NAV & FILTERS ---
    document.querySelectorAll(".sidebar-nav .nav-item").forEach(item => {
        item.addEventListener("click", (e) => {
            e.preventDefault();
            document.querySelectorAll(".sidebar-nav .nav-item").forEach(n => n.classList.remove("active"));
            item.classList.add("active");

            currentView = item.dataset.view;
            if (currentView === "all") currentViewTitle.textContent = "All Files";
            else if (currentView === "starred") currentViewTitle.textContent = "Starred Files";
            else if (currentView === "shares") currentViewTitle.textContent = "Shared Links";
            else if (currentView === "trash") currentViewTitle.textContent = "Recycle Bin";

            loadFiles();
        });
    });

    document.querySelectorAll(".category-pills .pill").forEach(pill => {
        pill.addEventListener("click", () => {
            document.querySelectorAll(".category-pills .pill").forEach(p => p.classList.remove("active"));
            pill.classList.add("active");

            currentCategory = pill.dataset.category;
            loadFiles();
        });
    });

    searchInput.addEventListener("input", () => {
        loadFiles();
    });

    viewGridBtn.addEventListener("click", () => {
        displayMode = "grid";
        viewGridBtn.classList.add("active");
        viewListBtn.classList.remove("active");
        renderFilesList();
    });

    viewListBtn.addEventListener("click", () => {
        displayMode = "list";
        viewListBtn.classList.add("active");
        viewGridBtn.classList.remove("active");
        renderFilesList();
    });


    // --- UPLOAD MODAL & DRAG/DROP ---
    btnUploadModal.addEventListener("click", () => {
        uploadModal.classList.remove("hidden");
    });

    modalDropzone.addEventListener("click", () => fileInputSelect.click());

    fileInputSelect.addEventListener("change", (e) => {
        handleFileSelection(e.target.files);
    });

    modalDropzone.addEventListener("dragover", (e) => {
        e.preventDefault();
        modalDropzone.style.borderColor = "var(--accent)";
    });

    modalDropzone.addEventListener("dragleave", () => {
        modalDropzone.style.borderColor = "var(--border-glow)";
    });

    modalDropzone.addEventListener("drop", (e) => {
        e.preventDefault();
        modalDropzone.style.borderColor = "var(--border-glow)";
        handleFileSelection(e.dataTransfer.files);
    });

    function handleFileSelection(files) {
        selectedFilesToUpload = Array.from(files);
        selectedFilesList.innerHTML = "";
        selectedFilesToUpload.forEach(f => {
            const item = document.createElement("div");
            item.className = "selected-file-item";
            item.innerHTML = `<span><i class="fa-solid fa-file"></i> ${f.name}</span> <span>${formatBytes(f.size)}</span>`;
            selectedFilesList.appendChild(item);
        });
    }

    btnSubmitUpload.addEventListener("click", async () => {
        if (selectedFilesToUpload.length === 0) {
            showToast("Please select at least one file to upload.", "error");
            return;
        }

        const progressBox = document.getElementById("uploadProgressBox");
        const progressBar = document.getElementById("uploadProgressBar");
        const statusText = document.getElementById("uploadStatusText");
        const percentText = document.getElementById("uploadPercentText");

        progressBox.classList.remove("hidden");

        for (let i = 0; i < selectedFilesToUpload.length; i++) {
            const file = selectedFilesToUpload[i];
            const formData = new FormData();
            formData.append("file", file);

            const percent = Math.round(((i + 1) / selectedFilesToUpload.length) * 100);
            progressBar.style.width = `${percent}%`;
            percentText.textContent = `${percent}%`;
            statusText.textContent = `Uploading ${file.name}...`;

            try {
                await apiCall("/api/files/upload", "POST", formData, true);
            } catch (err) {
                showToast(`Failed to upload ${file.name}: ${err.detail || 'Error'}`, "error");
            }
        }

        showToast("All files uploaded successfully!", "success");
        uploadModal.classList.add("hidden");
        progressBox.classList.add("hidden");
        selectedFilesToUpload = [];
        selectedFilesList.innerHTML = "";
        fileInputSelect.value = "";

        loadFiles();
        updateUserStorageWidget();
    });


    // --- PREVIEW MODAL ---
    async function openPreviewModal(file) {
        activeFileForPreview = file;
        document.getElementById("previewTitle").textContent = file.filename;
        document.getElementById("previewMeta").textContent = `${formatBytes(file.file_size)} • ${file.mime_type}`;
        
        const previewContainer = document.getElementById("previewContainer");
        previewContainer.innerHTML = `<div class="preview-media-container"><i class="fa-solid fa-spinner fa-spin fa-3x" style="color: var(--accent);"></i></div>`;
        previewModal.classList.remove("hidden");

        const streamUrl = `/api/files/${file.id}/stream?token=${token}`;

        if (file.category === "image") {
            previewContainer.innerHTML = `
                <div class="preview-media-container">
                    <img src="${streamUrl}" alt="${file.filename}">
                </div>
            `;
        } else if (file.category === "video") {
            previewContainer.innerHTML = `
                <div class="preview-media-container">
                    <video controls src="${streamUrl}" style="max-width: 100%; max-height: 450px;"></video>
                </div>
            `;
        } else if (file.category === "audio") {
            previewContainer.innerHTML = `
                <div class="preview-media-container" style="flex-direction: column; gap: 20px;">
                    <i class="fa-solid fa-compact-disc fa-5x" style="color: var(--accent);"></i>
                    <audio controls src="${streamUrl}" style="width: 80%;"></audio>
                </div>
            `;
        } else if (file.mime_type === "application/pdf") {
            previewContainer.innerHTML = `
                <iframe src="${streamUrl}" style="width: 100%; height: 500px; border: none; border-radius: var(--radius-sm);"></iframe>
            `;
        } else if (file.category === "code" || file.mime_type.startsWith("text/")) {
            try {
                const textRes = await fetch(streamUrl);
                const textContent = await textRes.text();
                previewContainer.innerHTML = `
                    <pre class="preview-text-box">${escapeHtml(textContent)}</pre>
                `;
            } catch (err) {
                previewContainer.innerHTML = `<div class="preview-media-container"><p>Unable to load text preview.</p></div>`;
            }
        } else {
            previewContainer.innerHTML = `
                <div class="preview-media-container" style="flex-direction: column; gap: 16px; color: var(--text-muted);">
                    <i class="${getCategoryIcon(file.category, file.mime_type)} fa-5x"></i>
                    <p>Direct preview unavailable for this file type. Please click Download.</p>
                </div>
            `;
        }
    }

    document.getElementById("btnPreviewDownload").addEventListener("click", () => {
        if (activeFileForPreview) downloadFile(activeFileForPreview);
    });


    // --- SHAREABLE LINK GENERATOR MODAL ---
    function openShareModal(file) {
        activeFileForShare = file;
        document.getElementById("shareModalFileName").textContent = `File: ${file.filename}`;
        document.getElementById("generatedShareResult").classList.add("hidden");
        document.getElementById("qrcode").innerHTML = "";
        shareModal.classList.remove("hidden");
    }

    document.getElementById("btnGenerateShare").addEventListener("click", async () => {
        if (!activeFileForShare) return;

        const expiresHours = document.getElementById("shareExpiresSelect").value;
        const maxDownloads = document.getElementById("shareMaxDownloads").value;
        const password = document.getElementById("sharePasswordOpt").value;

        try {
            const res = await apiCall("/api/shares", "POST", {
                file_id: activeFileForShare.id,
                expires_in_hours: expiresHours ? parseInt(expiresHours) : null,
                max_downloads: maxDownloads ? parseInt(maxDownloads) : -1,
                password: password || null
            });

            const fullShareUrl = `${window.location.origin}/share/${res.share_token}`;
            document.getElementById("shareLinkInput").value = fullShareUrl;
            document.getElementById("generatedShareResult").classList.remove("hidden");

            // Generate QR Code
            const qrBox = document.getElementById("qrcode");
            qrBox.innerHTML = "";
            new QRCode(qrBox, {
                text: fullShareUrl,
                width: 128,
                height: 128,
                colorDark : "#000000",
                colorLight : "#ffffff",
                correctLevel : QRCode.CorrectLevel.H
            });

            showToast("Shareable link generated!", "success");
        } catch (err) {
            showToast(err.detail || "Failed to generate share link.", "error");
        }
    });

    document.getElementById("btnCopyShareLink").addEventListener("click", () => {
        const linkInput = document.getElementById("shareLinkInput");
        linkInput.select();
        navigator.clipboard.writeText(linkInput.value);
        showToast("Link copied to clipboard!", "success");
    });


    // --- PUBLIC SHARE LANDING PAGE LOGIC ---
    async function initPublicSharePage(shareToken) {
        authScreen.classList.add("hidden");
        dashboardScreen.classList.add("hidden");
        publicShareScreen.classList.remove("hidden");

        try {
            const meta = await apiCall(`/api/shares/${shareToken}`, "GET");
            shareFileName.textContent = meta.file_name;
            shareFileMeta.textContent = `${formatBytes(meta.file_size)} • ${meta.category.toUpperCase()}`;
            shareFileIcon.innerHTML = `<i class="${getCategoryIcon(meta.category, meta.mime_type)}"></i>`;

            if (meta.has_password) {
                sharePasswordArea.classList.remove("hidden");
            } else {
                sharePasswordArea.classList.add("hidden");
            }

            btnPublicDownload.onclick = async () => {
                const password = sharePasswordInput.value;
                try {
                    const dlRes = await apiCall(`/api/shares/${shareToken}/download`, "POST", { password });
                    if (dlRes && dlRes.download_url) {
                        window.open(dlRes.download_url, "_blank");
                    } else {
                        // Handle stream download
                        const resp = await fetch(`/api/shares/${shareToken}/download`, {
                            method: "POST",
                            headers: { "Content-Type": "application/json" },
                            body: JSON.stringify({ password })
                        });
                        if (!resp.ok) {
                            const errData = await resp.json();
                            throw new Error(errData.detail || "Download failed.");
                        }
                        const blob = await resp.blob();
                        const dlUrl = window.URL.createObjectURL(blob);
                        const a = document.createElement("a");
                        a.href = dlUrl;
                        a.download = meta.file_name;
                        document.body.appendChild(a);
                        a.click();
                        a.remove();
                    }
                    showToast("Download started!", "success");
                } catch (err) {
                    shareErrorMsg.textContent = err.message || err.detail || "Incorrect password or link expired.";
                    shareErrorMsg.classList.remove("hidden");
                }
            };
        } catch (err) {
            shareFileName.textContent = "Invalid or Expired Link";
            shareFileMeta.textContent = "This share link is no longer available.";
            btnPublicDownload.classList.add("hidden");
            shareErrorMsg.textContent = err.detail || "Share link has expired or reached max downloads.";
            shareErrorMsg.classList.remove("hidden");
        }
    }


    // --- MODAL CLOSE BUTTONS ---
    document.querySelectorAll(".closeModal").forEach(btn => {
        btn.addEventListener("click", () => {
            uploadModal.classList.add("hidden");
            previewModal.classList.add("hidden");
            shareModal.classList.add("hidden");
        });
    });


    // --- API & UTILITY HELPERS ---
    async function apiCall(endpoint, method = "GET", body = null, isFormData = false) {
        const headers = {};
        if (token) {
            headers["Authorization"] = `Bearer ${token}`;
        }
        if (body && !isFormData) {
            headers["Content-Type"] = "application/json";
        }

        const options = {
            method,
            headers
        };

        if (body) {
            options.body = isFormData ? body : JSON.stringify(body);
        }

        const response = await fetch(endpoint, options);
        if (response.status === 401 && !endpoint.includes("/login")) {
            localStorage.removeItem("nimbus_token");
            token = null;
            showAuthScreen();
            throw { detail: "Session expired. Please login again." };
        }

        if (!response.ok) {
            const errorData = await response.json().catch(() => ({ detail: response.statusText }));
            throw errorData;
        }

        return response.json();
    }

    function showToast(message, type = "success") {
        const container = document.getElementById("toastContainer");
        const toast = document.createElement("div");
        toast.className = `toast toast-${type}`;
        toast.innerHTML = `
            <i class="fa-solid ${type === 'success' ? 'fa-circle-check' : 'fa-triangle-exclamation'}"></i>
            <span>${escapeHtml(message)}</span>
        `;
        container.appendChild(toast);
        setTimeout(() => toast.remove(), 4000);
    }

    function formatBytes(bytes) {
        if (bytes === 0) return "0 Bytes";
        const k = 1024;
        const sizes = ["Bytes", "KB", "MB", "GB", "TB"];
        const i = Math.floor(Math.log(bytes) / Math.log(k));
        return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + " " + sizes[i];
    }

    function formatDate(dateStr) {
        if (!dateStr) return "";
        const d = new Date(dateStr);
        return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
    }

    function getCategoryIcon(category, mimeType) {
        switch (category) {
            case "image": return "fa-solid fa-file-image";
            case "video": return "fa-solid fa-file-video";
            case "audio": return "fa-solid fa-file-audio";
            case "document": return "fa-solid fa-file-pdf";
            case "code": return "fa-solid fa-file-code";
            case "archive": return "fa-solid fa-file-zipper";
            default: return "fa-solid fa-file";
        }
    }

    function escapeHtml(str) {
        return str.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
    }
});

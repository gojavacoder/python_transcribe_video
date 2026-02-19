/* ═══════════════════════════════════════════════════════════════════════════
   VideoComment AI — Client-Side Application  (full pipeline UI)
   ═══════════════════════════════════════════════════════════════════════════ */

(() => {
    "use strict";

    const $ = (s) => document.querySelector(s);
    const $$ = (s) => document.querySelectorAll(s);

    // ─── DOM refs ────────────────────────────────────────────────────────
    const btnTheme = $("#btnTheme");
    const toastContainer = $("#toastContainer");

    // Pipeline tab
    const videoListEl = $("#videoList");
    const btnRunPipeline = $("#btnRunPipeline");
    const progressFill = $("#progressFill");
    const progressPct = $("#progressPct");
    const pipelineStatusLabel = $("#pipelineStatusLabel");
    const logConsole = $("#logConsole");
    const fileInput = $("#fileInput");
    const uploadZone = $("#uploadZone");

    // Results tab
    const outputSelect = $("#outputSelect");
    const btnRefreshOutputs = $("#btnRefreshOutputs");
    const resultsGrid = $("#resultsGrid");
    const resultsEmpty = $("#resultsEmpty");
    const transcriptViewer = $("#transcriptViewer");
    const transcriptMeta = $("#transcriptMeta");
    const commentsPlaceholder = $("#commentsPlaceholder");
    const commentsLoading = $("#commentsLoading");
    const commentsResults = $("#commentsResults");
    const btnRegenComments = $("#btnRegenComments");

    // ─── State ───────────────────────────────────────────────────────────
    let selectedVideo = "";
    let currentStem = "";
    let pollTimer = null;

    // ─── Theme ───────────────────────────────────────────────────────────
    const savedTheme = localStorage.getItem("vc-theme") || "dark";
    document.documentElement.setAttribute("data-theme", savedTheme);
    updateThemeIcon();

    btnTheme.addEventListener("click", () => {
        const cur = document.documentElement.getAttribute("data-theme");
        const next = cur === "dark" ? "light" : "dark";
        document.documentElement.setAttribute("data-theme", next);
        localStorage.setItem("vc-theme", next);
        updateThemeIcon();
    });

    function updateThemeIcon() {
        const dark = document.documentElement.getAttribute("data-theme") === "dark";
        btnTheme.innerHTML = dark ? '<i class="fas fa-sun"></i>' : '<i class="fas fa-moon"></i>';
    }

    // ─── Tabs ────────────────────────────────────────────────────────────
    $$(".tab").forEach((tab) => {
        tab.addEventListener("click", () => {
            $$(".tab").forEach((t) => t.classList.remove("active"));
            $$(".tab-content").forEach((c) => c.classList.remove("active"));
            tab.classList.add("active");
            $(`#tab-${tab.dataset.tab}`).classList.add("active");

            if (tab.dataset.tab === "results") loadOutputList();
        });
    });

    // ─── Tone Chips ──────────────────────────────────────────────────────
    $$(".tone-chip").forEach((chip) => {
        chip.addEventListener("click", () => {
            chip.classList.toggle("selected");
            chip.querySelector("input").checked = chip.classList.contains("selected");
        });
    });

    function getSelectedTones() {
        return Array.from($$(".tone-chip.selected")).map((c) => c.dataset.tone);
    }

    // ─── Toast ───────────────────────────────────────────────────────────
    function showToast(msg, type = "info") {
        const t = document.createElement("div");
        t.className = `toast ${type}`;
        const icon = type === "success" ? "fa-check-circle" : type === "error" ? "fa-circle-exclamation" : "fa-info-circle";
        t.innerHTML = `<i class="fas ${icon}"></i> ${esc(msg)}`;
        toastContainer.appendChild(t);
        setTimeout(() => t.remove(), 3000);
    }

    function esc(s) { const d = document.createElement("div"); d.textContent = s; return d.innerHTML; }
    function capitalize(s) { return s.charAt(0).toUpperCase() + s.slice(1); }

    // ═══════════════════════════════════════════════════════════════════════
    //  PIPELINE TAB
    // ═══════════════════════════════════════════════════════════════════════

    // ─── Load video list ─────────────────────────────────────────────────
    async function loadVideoList() {
        try {
            const res = await fetch("/api/videos");
            const videos = await res.json();
            if (videos.length === 0) {
                videoListEl.innerHTML = `<div class="placeholder-state small"><p>No video files in input/. Upload one below.</p></div>`;
                return;
            }
            videoListEl.innerHTML = "";
            videos.forEach((v) => {
                const el = document.createElement("div");
                el.className = "video-item" + (selectedVideo === v.filename ? " selected" : "");
                el.innerHTML = `
                    <i class="fas fa-file-video vi-icon"></i>
                    <span class="vi-name">${esc(v.filename)}</span>
                    <span class="vi-size">${v.size_mb} MB</span>
                `;
                el.addEventListener("click", () => {
                    selectedVideo = v.filename;
                    $$(".video-item").forEach((i) => i.classList.remove("selected"));
                    el.classList.add("selected");
                    btnRunPipeline.disabled = false;
                });
                videoListEl.appendChild(el);
            });
        } catch (err) {
            videoListEl.innerHTML = `<div class="placeholder-state small"><p>Error loading videos.</p></div>`;
        }
    }

    loadVideoList();

    // ─── Upload ──────────────────────────────────────────────────────────
    uploadZone.addEventListener("click", () => fileInput.click());
    uploadZone.addEventListener("dragover", (e) => { e.preventDefault(); uploadZone.style.borderColor = "var(--accent)"; });
    uploadZone.addEventListener("dragleave", () => { uploadZone.style.borderColor = ""; });
    uploadZone.addEventListener("drop", (e) => {
        e.preventDefault();
        uploadZone.style.borderColor = "";
        if (e.dataTransfer.files.length) uploadFile(e.dataTransfer.files[0]);
    });
    fileInput.addEventListener("change", () => {
        if (fileInput.files.length) uploadFile(fileInput.files[0]);
    });

    async function uploadFile(file) {
        const fd = new FormData();
        fd.append("video", file);
        try {
            const res = await fetch("/api/videos/upload", { method: "POST", body: fd });
            const data = await res.json();
            if (!res.ok) throw new Error(data.error);
            showToast(`Uploaded: ${data.filename}`, "success");
            selectedVideo = data.filename;
            loadVideoList();
            btnRunPipeline.disabled = false;
        } catch (err) {
            showToast(err.message, "error");
        }
    }

    // ─── Run Pipeline ────────────────────────────────────────────────────
    btnRunPipeline.addEventListener("click", async () => {
        if (!selectedVideo) { showToast("Select a video first.", "error"); return; }
        const tones = getSelectedTones();
        if (tones.length === 0) { showToast("Select at least one tone.", "error"); return; }

        btnRunPipeline.disabled = true;
        resetPipelineUI();

        try {
            const res = await fetch("/api/pipeline/start", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ video: selectedVideo, tones }),
            });
            const data = await res.json();
            if (!res.ok) throw new Error(data.error);
            showToast("Pipeline started!", "info");
            startPolling();
        } catch (err) {
            showToast(err.message, "error");
            btnRunPipeline.disabled = false;
        }
    });

    function resetPipelineUI() {
        progressFill.style.width = "0%";
        progressPct.textContent = "0%";
        pipelineStatusLabel.textContent = "Starting…";
        logConsole.innerHTML = '<div class="log-line muted">Starting pipeline…</div>';
        $$(".pipeline-steps .step").forEach((s) => {
            s.classList.remove("active", "done", "error");
        });
    }

    // ─── Poll pipeline status ────────────────────────────────────────────
    const STEP_ORDER = ["extracting", "transcribing", "building", "commenting"];

    function startPolling() {
        if (pollTimer) clearInterval(pollTimer);
        pollTimer = setInterval(pollStatus, 1200);
    }

    async function pollStatus() {
        try {
            const res = await fetch("/api/pipeline/status");
            const st = await res.json();

            // Progress bar
            const pct = Math.max(0, Math.min(100, st.progress));
            progressFill.style.width = pct + "%";
            progressPct.textContent = pct + "%";

            // Status label
            const stepLabels = { extracting: "Extracting audio…", transcribing: "Transcribing…", building: "Building transcript…", commenting: "Generating comments…", done: "Complete ✨", error: "Error ❌" };
            pipelineStatusLabel.textContent = stepLabels[st.step] || st.step;

            // Step indicators
            const activeIdx = STEP_ORDER.indexOf(st.step);
            STEP_ORDER.forEach((s, i) => {
                const el = $(`#step-${s}`);
                el.classList.remove("active", "done", "error");
                if (st.step === "done") {
                    el.classList.add("done");
                } else if (st.step === "error") {
                    if (i <= activeIdx) el.classList.add("error");
                } else if (i < activeIdx) {
                    el.classList.add("done");
                } else if (i === activeIdx) {
                    el.classList.add("active");
                }
            });

            // Logs
            logConsole.innerHTML = st.logs.map((l) => `<div class="log-line">${esc(l)}</div>`).join("");
            logConsole.scrollTop = logConsole.scrollHeight;

            // Done?
            if (!st.running) {
                clearInterval(pollTimer);
                pollTimer = null;
                btnRunPipeline.disabled = false;

                if (st.step === "done") {
                    showToast("Pipeline complete! Check Results tab.", "success");
                    // Auto-switch to results
                    setTimeout(() => {
                        $$(".tab")[1].click();
                    }, 800);
                } else if (st.error) {
                    showToast(`Pipeline error: ${st.error}`, "error");
                }
            }
        } catch (err) {
            // ignore transient fetch errors
        }
    }

    // ═══════════════════════════════════════════════════════════════════════
    //  RESULTS TAB
    // ═══════════════════════════════════════════════════════════════════════

    async function loadOutputList() {
        try {
            const res = await fetch("/api/outputs");
            const items = await res.json();

            // Preserve current selection
            const prev = outputSelect.value;
            outputSelect.innerHTML = '<option value="">— Select a processed video —</option>';
            items.forEach((item) => {
                const opt = document.createElement("option");
                opt.value = item.stem;
                opt.textContent = `${item.stem}  (${item.language} · ${item.duration} · ${item.segments} segs${item.has_comments ? " · 💬" : ""})`;
                outputSelect.appendChild(opt);
            });

            if (items.length > 0) {
                // If we had a previous selection, keep it; otherwise auto-select first
                if (prev && items.some((i) => i.stem === prev)) {
                    outputSelect.value = prev;
                } else {
                    outputSelect.value = items[0].stem;
                }
                loadOutput(outputSelect.value);
            } else {
                resultsGrid.style.display = "none";
                resultsEmpty.style.display = "";
            }
        } catch (err) {
            showToast("Failed to load outputs.", "error");
        }
    }

    outputSelect.addEventListener("change", () => {
        if (outputSelect.value) loadOutput(outputSelect.value);
    });

    btnRefreshOutputs.addEventListener("click", loadOutputList);

    async function loadOutput(stem) {
        currentStem = stem;
        resultsGrid.style.display = "";
        resultsEmpty.style.display = "none";

        // Load transcript
        try {
            const res = await fetch(`/api/outputs/${encodeURIComponent(stem)}/transcript`);
            const data = await res.json();
            renderTranscript(data);
        } catch (err) {
            transcriptViewer.innerHTML = `<div class="placeholder-state small"><p>Error loading transcript.</p></div>`;
        }

        // Load comments
        try {
            const res = await fetch(`/api/outputs/${encodeURIComponent(stem)}/comments`);
            if (res.ok) {
                const data = await res.json();
                renderComments(data);
            } else {
                showCommentsPlaceholder();
            }
        } catch {
            showCommentsPlaceholder();
        }
    }

    // ─── Render Transcript ───────────────────────────────────────────────
    function renderTranscript(data) {
        const meta = data.metadata || {};
        transcriptMeta.textContent = `${meta.language?.toUpperCase() || "?"} · ${meta.duration || "?"} · ${meta.total_segments || 0} segments · Whisper ${meta.model || "?"}`;

        let html = "";
        (data.segments || []).forEach((seg) => {
            html += `<div class="seg-row">
                <span class="seg-ts">${esc(seg.start)} → ${esc(seg.end)}</span>
                <span class="seg-text">${esc(seg.text)}</span>
            </div>`;
        });

        // Full text toggle
        html += `<div class="full-text-toggle" id="ftToggle">▼ Show Full Text</div>`;
        html += `<div class="full-text-box" id="ftBox">${esc(data.full_text || "")}</div>`;

        transcriptViewer.innerHTML = html;

        // Wire toggle
        const toggle = transcriptViewer.querySelector("#ftToggle");
        const box = transcriptViewer.querySelector("#ftBox");
        toggle.addEventListener("click", () => {
            box.classList.toggle("visible");
            toggle.textContent = box.classList.contains("visible") ? "▲ Hide Full Text" : "▼ Show Full Text";
        });
    }

    // ─── Render Comments ─────────────────────────────────────────────────
    const TONE_ICONS = { supportive: "fa-heart", critical: "fa-gavel", analytical: "fa-microscope", promotional: "fa-bullhorn" };

    function renderComments(comments) {
        commentsResults.innerHTML = "";
        commentsPlaceholder.classList.add("hidden");
        commentsLoading.classList.add("hidden");
        commentsResults.classList.remove("hidden");

        for (const [tone, list] of Object.entries(comments)) {
            const section = document.createElement("div");
            section.className = "tone-section";

            const badge = document.createElement("div");
            badge.className = `tone-badge ${tone}`;
            badge.innerHTML = `<i class="fas ${TONE_ICONS[tone] || "fa-comment"}"></i> ${capitalize(tone)}`;
            section.appendChild(badge);

            (list || []).forEach((text, i) => {
                const card = document.createElement("div");
                card.className = "comment-card";
                card.style.animationDelay = `${i * 0.06}s`;
                card.innerHTML = `${esc(text)}<button class="copy-btn" title="Copy"><i class="fas fa-copy"></i></button>`;
                card.querySelector(".copy-btn").addEventListener("click", (e) => {
                    e.stopPropagation();
                    navigator.clipboard.writeText(text).then(() => showToast("Copied!", "success"));
                });
                section.appendChild(card);
            });

            commentsResults.appendChild(section);
        }
    }

    function showCommentsPlaceholder() {
        commentsPlaceholder.classList.remove("hidden");
        commentsLoading.classList.add("hidden");
        commentsResults.classList.add("hidden");
    }

    // ─── Regenerate comments ─────────────────────────────────────────────
    btnRegenComments.addEventListener("click", async () => {
        if (!currentStem) { showToast("Load a transcript first.", "error"); return; }
        const tones = getSelectedTones();
        if (tones.length === 0) { showToast("Select at least one tone.", "error"); return; }

        commentsPlaceholder.classList.add("hidden");
        commentsResults.classList.add("hidden");
        commentsLoading.classList.remove("hidden");
        btnRegenComments.disabled = true;

        try {
            const res = await fetch(`/api/outputs/${encodeURIComponent(currentStem)}/generate-comments`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ tones }),
            });
            const data = await res.json();
            if (!res.ok) throw new Error(data.error || "Server error");
            renderComments(data.comments);
            showToast("Comments regenerated!", "success");
        } catch (err) {
            showToast(err.message, "error");
            showCommentsPlaceholder();
        } finally {
            btnRegenComments.disabled = false;
        }
    });

})();

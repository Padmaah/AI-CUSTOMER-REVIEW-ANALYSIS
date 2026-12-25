/**
 * script.js (Version 2)
 * ---------------------
 * Frontend controller for PATTENIZER – AI CUSTOMER REVIEW ANALYZER v2.
 * Supports multi-business/branch workspaces, duplicate-safe uploads,
 * English/Tamil/Thanglish sentiment & praise/complaint split, flagging,
 * dynamic topic discovery, date/topic/language filtering, pagination (200+),
 * complaint rankings, editable reply drafting, history reopening,
 * location & monthly comparisons, and CSV/Excel/HTML Report exports.
 */

(function () {
  "use strict";

  const PAGE_SIZE = 50;

  const state = {
    businesses: [],
    activeBusinessId: null,
    viewMode: "workspace", // 'workspace' | 'snapshot'
    analysisId: null,
    filename: null,
    business: null,
    summary: null,
    reviews: [],
    insights: {},
    recommendations: [],
    selectedFile: null,
    // Filters
    activeFilter: "ALL", // ALL | Positive | Mixed | Negative | Neutral | Flagged
    topicFilter: "ALL",
    languageFilter: "ALL",
    dateFrom: "",
    dateTo: "",
    searchQuery: "",
    sortBy: "row",
    currentPage: 1,
    // Active reply modal review
    activeReplyReview: null,
    // Chart.js instances
    charts: {
      pie: null,
      bar: null,
      lang: null,
      dashMonthly: null,
      theme: null,
      locCompare: null,
      compareMonthly: null,
    },
  };

  // ---------- DOM Helpers ----------
  const $ = (id) => document.getElementById(id);
  const qs = (sel) => document.querySelectorAll(sel);

  function escapeHtml(value) {
    return String(value ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function showAlert(message, type = "error") {
    const banner = $("alertBanner");
    banner.classList.remove("hidden", "alert-error", "alert-success");
    banner.classList.add(type === "success" ? "alert-success" : "alert-error");
    $("alertIcon").textContent = type === "success" ? "✓" : "!";
    $("alertMessage").textContent = message;
  }

  function hideAlert() {
    $("alertBanner").classList.add("hidden");
  }

  function setLoading(isLoading, text = "Analyzing reviews (English / Tamil / Thanglish)...") {
    $("loadingText").textContent = text;
    $("loadingOverlay").classList.toggle("hidden", !isLoading);
  }

  function formatBytes(bytes) {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  }

  function destroyChart(key) {
    if (state.charts[key]) {
      state.charts[key].destroy();
      state.charts[key] = null;
    }
  }

  function navigateTo(sectionName) {
    qs(".nav-item").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.section === sectionName);
    });
    qs(".page-section").forEach((sec) => {
      sec.classList.toggle("active", sec.id === `section-${sectionName}`);
    });
    $("sidebar").classList.remove("open");
    $("sidebarOverlay").classList.remove("active");

    if (sectionName === "compare") {
      loadCompareSection();
    }
  }

  // ---------- Navigation & Sidebar ----------
  qs(".nav-item").forEach((btn) => {
    btn.addEventListener("click", () => navigateTo(btn.dataset.section));
  });
  $("openSidebarBtn").addEventListener("click", () => {
    $("sidebar").classList.add("open");
    $("sidebarOverlay").classList.add("active");
  });
  $("closeSidebarBtn").addEventListener("click", () => {
    $("sidebar").classList.remove("open");
    $("sidebarOverlay").classList.remove("active");
  });
  $("sidebarOverlay").addEventListener("click", () => {
    $("sidebar").classList.remove("open");
    $("sidebarOverlay").classList.remove("active");
  });
  $("closeAlertBtn").addEventListener("click", hideAlert);
  $("topUploadBtn").addEventListener("click", () => navigateTo("upload"));
  $("emptyUploadBtn").addEventListener("click", () => navigateTo("upload"));
  $("topCompareBtn").addEventListener("click", () => navigateTo("compare"));

  $("kpiFlaggedCard").addEventListener("click", () => {
    if (!state.reviews.length) return;
    setSentimentFilter("Flagged");
    navigateTo("reviews");
  });

  $("backToLiveBtn").addEventListener("click", () => {
    if (state.activeBusinessId) {
      loadBusinessWorkspace(state.activeBusinessId);
    }
  });

  // ---------- Businesses / Workspaces ----------
  async function refreshBusinesses(selectId = null) {
    try {
      const res = await fetch("/api/businesses");
      const data = await res.json();
      state.businesses = data.businesses || [];

      const wsSelect = $("workspaceSelect");
      const uploadSelect = $("uploadBizSelect");
      const monthlySelect = $("monthlyBizSelect");

      if (!state.businesses.length) {
        wsSelect.innerHTML = `<option value="">No businesses yet</option>`;
        uploadSelect.innerHTML = `<option value="">No existing businesses</option>`;
        monthlySelect.innerHTML = `<option value="">All Businesses / Branches</option>`;
        $("workspaceMeta").textContent = "Create or load a sample workspace";
        showEmptyState();
        return;
      }

      const optsHtml = state.businesses
        .map(
          (b) =>
            `<option value="${escapeHtml(b.id)}">${escapeHtml(b.name)} (${b.total_reviews})</option>`
        )
        .join("");

      wsSelect.innerHTML = optsHtml;
      uploadSelect.innerHTML = optsHtml;
      monthlySelect.innerHTML = `<option value="">All Businesses / Branches</option>` + optsHtml;

      const targetId =
        selectId && state.businesses.some((b) => b.id === selectId)
          ? selectId
          : state.activeBusinessId && state.businesses.some((b) => b.id === state.activeBusinessId)
          ? state.activeBusinessId
          : state.businesses[0].id;

      wsSelect.value = targetId;
      uploadSelect.value = targetId;
      state.activeBusinessId = targetId;

      const activeBiz = state.businesses.find((b) => b.id === targetId);
      if (activeBiz) {
        $("workspaceMeta").textContent = `${activeBiz.location || activeBiz.business_type} • ${activeBiz.total_reviews} reviews`;
      }
    } catch (err) {
      showAlert("Could not load saved businesses from server.", "error");
    }
  }

  async function loadBusinessWorkspace(businessId, showToast = false) {
    if (!businessId) return;
    setLoading(true, "Loading business workspace...");
    try {
      const res = await fetch(`/api/businesses/${encodeURIComponent(businessId)}/data`);
      const data = await res.json();
      if (!res.ok) {
        showAlert(data.error || "Failed to load business workspace.", "error");
        return;
      }
      state.activeBusinessId = businessId;
      $("workspaceSelect").value = businessId;
      $("uploadBizSelect").value = businessId;
      applyAnalysisResult(data);
      if (showToast) {
        showAlert(`Loaded ${data.business.name} (${data.summary.total_reviews} reviews).`, "success");
      }
    } catch (err) {
      showAlert("Network error while loading workspace.", "error");
    } finally {
      setLoading(false);
    }
  }

  $("workspaceSelect").addEventListener("change", (e) => {
    if (e.target.value) loadBusinessWorkspace(e.target.value);
  });

  // New Business Modal
  $("openNewBizBtn").addEventListener("click", () => {
    $("modalBizName").value = "";
    $("modalBizLocation").value = "";
    $("newBizModal").classList.remove("hidden");
    $("modalBizName").focus();
  });
  function closeNewBizModal() {
    $("newBizModal").classList.add("hidden");
  }
  $("closeNewBizModalBtn").addEventListener("click", closeNewBizModal);
  $("cancelNewBizBtn").addEventListener("click", closeNewBizModal);

  $("newBizForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const name = $("modalBizName").value.trim();
    const location = $("modalBizLocation").value.trim();
    const business_type = $("modalBizType").value;
    if (!name) return;
    try {
      const res = await fetch("/api/businesses", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name, location, business_type }),
      });
      const data = await res.json();
      if (!res.ok) {
        showAlert(data.error || "Could not create workspace.", "error");
        return;
      }
      closeNewBizModal();
      await refreshBusinesses(data.business.id);
      await loadBusinessWorkspace(data.business.id);
      navigateTo("upload");
      showAlert(`Created workspace "${data.business.name}". Upload a review file to start.`, "success");
    } catch (err) {
      showAlert("Failed to create business workspace.", "error");
    }
  });

  // ---------- Empty State ----------
  function showEmptyState() {
    $("dashboardEmptyState").classList.remove("hidden");
    $("dashboardExportGroup").classList.add("hidden");
    $("sentimentRatioCard").classList.add("hidden");
    $("domainBadge").classList.add("hidden");
    $("navReviewsBadge").classList.add("hidden");
    $("kpiTotal").textContent = "--";
    $("kpiPositive").textContent = "--";
    $("kpiMixed").textContent = "--";
    $("kpiNegative").textContent = "--";
    $("kpiNeutral").textContent = "--";
    $("kpiFlagged").textContent = "--";
    $("reviewsTableBody").innerHTML = `<tr><td colspan="6" class="table-empty-cell">No reviews in this workspace yet. Upload a CSV or Excel file to begin.</td></tr>`;
    $("insightsEmptyBanner").classList.remove("hidden");
    $("insightsContent").classList.add("hidden");
    $("recsEmptyBanner").classList.remove("hidden");
    $("recommendationsGrid").innerHTML = "";
    qs(".export-csv-btn, .export-excel-btn, .export-report-btn").forEach((b) => (b.disabled = true));
  }

  // ---------- Upload Handling ----------
  qs('input[name="targetMode"]').forEach((radio) => {
    radio.addEventListener("change", (e) => {
      const isNew = e.target.value === "new";
      $("existingBizGroup").classList.toggle("hidden", isNew);
      $("newBizGroup").classList.toggle("hidden", !isNew);
    });
  });

  function validateClientFile(file) {
    if (!file) return "Please select a file.";
    const lower = file.name.toLowerCase();
    if (![".csv", ".xlsx", ".xls"].some((ext) => lower.endsWith(ext))) {
      return "Unsupported file format. Please upload a .csv, .xlsx, or .xls file.";
    }
    if (file.size === 0) return "The selected file is empty (0 bytes).";
    if (file.size > 10 * 1024 * 1024) return "File exceeds the 10 MB maximum upload limit.";
    return null;
  }

  async function handleFileSelected(file) {
    hideAlert();
    $("uploadReportCard").classList.add("hidden");
    const err = validateClientFile(file);
    if (err) {
      resetSelectedFile();
      showAlert(err, "error");
      return;
    }

    state.selectedFile = file;
    $("selectedFileName").textContent = file.name;
    $("selectedFileDetails").textContent = `${formatBytes(file.size)} • Inspecting columns...`;
    $("selectedFilePanel").classList.remove("hidden");
    $("analyzeSubmitBtn").disabled = false;

    const colSel = $("columnSelect");
    colSel.innerHTML = `<option value="">Auto-detect review column</option>`;

    try {
      const fd = new FormData();
      fd.append("file", file);
      const res = await fetch("/api/preview-columns", { method: "POST", body: fd });
      const data = await res.json();
      if (!res.ok) {
        $("selectedFileDetails").textContent = `${formatBytes(file.size)} • File issue detected`;
        showAlert(data.error || "Unable to inspect file.", "error");
        return;
      }
      $("selectedFileDetails").textContent = `${formatBytes(file.size)} • ${data.row_count} rows detected`;
      colSel.innerHTML = "";
      data.available_columns.forEach((col) => {
        const opt = document.createElement("option");
        opt.value = col;
        opt.textContent = col === data.detected_column ? `${col} (Auto-detected)` : col;
        if (col === data.detected_column) opt.selected = true;
        colSel.appendChild(opt);
      });
    } catch (e) {
      $("selectedFileDetails").textContent = formatBytes(file.size);
      showAlert("Network error while inspecting file columns.", "error");
    }
  }

  function resetSelectedFile() {
    state.selectedFile = null;
    $("fileInput").value = "";
    $("selectedFilePanel").classList.add("hidden");
    $("columnSelect").innerHTML = `<option value="">Auto-detect review column</option>`;
    $("analysisLabelInput").value = "";
    $("analyzeSubmitBtn").disabled = true;
  }

  const dropZone = $("dropZone");
  dropZone.addEventListener("click", () => $("fileInput").click());
  dropZone.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      $("fileInput").click();
    }
  });
  $("fileInput").addEventListener("change", (e) => {
    if (e.target.files?.[0]) handleFileSelected(e.target.files[0]);
  });
  dropZone.addEventListener("dragover", (e) => {
    e.preventDefault();
    dropZone.classList.add("drag-over");
  });
  dropZone.addEventListener("dragleave", () => dropZone.classList.remove("drag-over"));
  dropZone.addEventListener("drop", (e) => {
    e.preventDefault();
    dropZone.classList.remove("drag-over");
    if (e.dataTransfer.files?.[0]) handleFileSelected(e.dataTransfer.files[0]);
  });
  $("clearFileBtn").addEventListener("click", resetSelectedFile);

  $("uploadForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    hideAlert();
    if (!state.selectedFile) {
      showAlert("Please select a CSV or Excel file first.", "error");
      return;
    }

    const mode = document.querySelector('input[name="targetMode"]:checked').value;
    const fd = new FormData();
    fd.append("file", state.selectedFile);
    if ($("columnSelect").value) fd.append("text_column", $("columnSelect").value);
    if ($("analysisLabelInput").value.trim()) {
      fd.append("analysis_label", $("analysisLabelInput").value.trim());
    }

    if (mode === "new") {
      const newName = $("newBizNameInput").value.trim();
      if (!newName) {
        showAlert("Please enter a name for the new business or branch.", "error");
        return;
      }
      fd.append("new_business_name", newName);
      fd.append("branch_location", $("newBizLocInput").value.trim());
    } else if ($("uploadBizSelect").value) {
      fd.append("business_id", $("uploadBizSelect").value);
    }

    setLoading(true, `Analyzing "${state.selectedFile.name}" & removing duplicates...`);
    try {
      const res = await fetch("/api/upload", { method: "POST", body: fd });
      const data = await res.json();
      if (!res.ok) {
        showAlert(data.error || "Upload failed. Check your file format.", "error");
        return;
      }

      const rpt = data.upload_report;
      await refreshBusinesses(data.business.id);
      applyAnalysisResult(data);
      renderDedupeReport(rpt);
      resetSelectedFile();
      showAlert(
        `Processed "${rpt.filename}" for ${data.business.name}: Added ${rpt.new_added} new review(s), skipped ${rpt.duplicates_skipped} duplicate(s), ${rpt.empty_skipped} blank row(s).`,
        "success"
      );
      navigateTo("dashboard");
    } catch (err) {
      showAlert("Could not reach the Flask server. Ensure the backend is running.", "error");
    } finally {
      setLoading(false);
    }
  });

  function renderDedupeReport(rpt) {
    if (!rpt) return;
    const card = $("uploadReportCard");
    card.classList.remove("hidden");
    card.innerHTML = `
      <strong>Last Upload Summary: ${escapeHtml(rpt.filename)}</strong>
      <div class="dedupe-stats">
        <div class="dedupe-stat"><strong>${rpt.total_in_file}</strong>Rows in File</div>
        <div class="dedupe-stat"><strong class="text-positive">${rpt.new_added}</strong>Added New</div>
        <div class="dedupe-stat"><strong class="text-warn">${rpt.duplicates_skipped}</strong>Duplicates Skipped</div>
        <div class="dedupe-stat"><strong>${rpt.empty_skipped}</strong>Blank Skipped</div>
      </div>`;
  }

  // Sample dataset loaders
  async function loadSampleDataset(datasetKey) {
    hideAlert();
    setLoading(true, `Loading sample dataset (${datasetKey})...`);
    try {
      const res = await fetch("/api/analyze-sample", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ dataset: datasetKey }),
      });
      const data = await res.json();
      if (!res.ok) {
        showAlert(data.error || "Could not load sample dataset.", "error");
        return;
      }
      await refreshBusinesses(data.business.id);
      applyAnalysisResult(data);
      navigateTo("dashboard");
      const rpt = data.upload_report || {};
      showAlert(
        `Loaded ${data.business.name}: ${data.summary.total_reviews} unique reviews (${rpt.duplicates_skipped || 0} duplicates skipped).`,
        "success"
      );
    } catch (err) {
      showAlert("Network error loading sample dataset.", "error");
    } finally {
      setLoading(false);
    }
  }

  qs(".load-sample-btn").forEach((btn) => {
    btn.addEventListener("click", () => loadSampleDataset(btn.dataset.dataset));
  });
  $("emptySampleHospitalBtn").addEventListener("click", () => loadSampleDataset("hospital"));
  $("emptySampleInstituteBtn").addEventListener("click", () => loadSampleDataset("institute"));

  // ---------- Apply Complete Analysis State ----------
  function applyAnalysisResult(data) {
    state.viewMode = data.view_mode || "workspace";
    state.analysisId = data.analysis_id;
    state.filename = data.filename;
    state.business = data.business || null;
    state.summary = data.summary || {};
    state.reviews = data.reviews || [];
    state.insights = data.insights || {};
    state.recommendations = data.recommendations || [];

    if (state.business?.id) {
      state.activeBusinessId = state.business.id;
    }

    // Reset filters cleanly
    state.activeFilter = "ALL";
    state.topicFilter = "ALL";
    state.languageFilter = "ALL";
    state.dateFrom = "";
    state.dateTo = "";
    state.searchQuery = "";
    state.sortBy = "row";
    state.currentPage = 1;

    $("reviewSearchInput").value = "";
    $("languageFilterSelect").value = "ALL";
    $("dateFromInput").value = "";
    $("dateToInput").value = "";
    $("reviewSortSelect").value = "row";
    qs(".pill-btn").forEach((b) => b.classList.toggle("active", b.dataset.filter === "ALL"));

    // Populate Topic Filter Dropdown dynamically
    const topicSel = $("topicFilterSelect");
    const discovered = state.insights.discovered_topics || [];
    topicSel.innerHTML =
      `<option value="ALL">All Topics (${discovered.length})</option>` +
      discovered.map((t) => `<option value="${escapeHtml(t)}">${escapeHtml(t)}</option>`).join("");

    // Snapshot banner
    const snapBanner = $("snapshotBanner");
    if (state.viewMode === "snapshot") {
      snapBanner.classList.remove("hidden");
      $("snapshotBannerTitle").textContent = `${data.label || data.filename} (${data.analyzed_at})`;
    } else {
      snapBanner.classList.add("hidden");
    }

    // Sidebar status
    $("sidebarDatasetName").textContent = state.business ? state.business.name : state.filename;
    $("sidebarDatasetMeta").textContent = `${state.summary.total_reviews || 0} reviews • ${state.insights.detected_domain || "General Business"}`;
    const activeBiz = state.businesses.find((b) => b.id === state.activeBusinessId);
    if (activeBiz) {
      $("workspaceMeta").textContent = `${activeBiz.location || activeBiz.business_type} • ${state.summary.total_reviews || 0} reviews`;
    }

    if (!state.reviews.length) {
      showEmptyState();
      return;
    }

    $("navReviewsBadge").textContent = state.summary.total_reviews;
    $("navReviewsBadge").classList.remove("hidden");
    qs(".export-csv-btn, .export-excel-btn, .export-report-btn").forEach((b) => (b.disabled = false));

    renderDashboard();
    renderReviewsTable();
    renderInsights();
    renderRecommendations();
  }

  // ---------- 1. Dashboard ----------
  function renderDashboard() {
    const s = state.summary;
    if (!s || !s.total_reviews) return;

    $("dashboardEmptyState").classList.add("hidden");
    $("dashboardExportGroup").classList.remove("hidden");
    $("sentimentRatioCard").classList.remove("hidden");
    $("pieEmptyOverlay").classList.add("hidden");
    $("barEmptyOverlay").classList.add("hidden");

    const domain = state.insights.detected_domain || state.business?.business_type || "General Business";
    $("domainBadge").textContent = domain;
    $("domainBadge").classList.remove("hidden");
    $("dashboardHeading").textContent = state.business ? state.business.name : "Executive Sentiment Dashboard";
    $("dashboardDesc").textContent = state.business?.location
      ? `${state.business.location} • ${state.viewMode === "snapshot" ? "Reopened snapshot" : "Cumulative unique reviews"}`
      : "Real-time multilingual sentiment, praise/complaint separation, and monthly performance.";

    $("kpiTotal").textContent = s.total_reviews.toLocaleString();
    $("kpiTotalSub").textContent = s.date_min && s.date_max ? `${s.date_min} to ${s.date_max}` : "Unique saved reviews";

    $("kpiPositive").textContent = (s.positive_count || 0).toLocaleString();
    $("kpiPositivePct").textContent = `${s.positive_pct || 0}% of total`;

    $("kpiMixed").textContent = (s.mixed_count || 0).toLocaleString();
    $("kpiMixedPct").textContent = `${s.mixed_pct || 0}% praise + complaint`;

    $("kpiNegative").textContent = (s.negative_count || 0).toLocaleString();
    $("kpiNegativePct").textContent = `${s.negative_pct || 0}% of total`;

    $("kpiNeutral").textContent = (s.neutral_count || 0).toLocaleString();
    $("kpiNeutralPct").textContent = `${s.neutral_pct || 0}% of total`;

    $("kpiFlagged").textContent = (s.flagged_count || 0).toLocaleString();
    $("kpiFlaggedSub").textContent = s.flagged_count ? "Click to inspect" : "All clear";

    const dupNote = s.duplicate_count ? ` • Last upload duplicates skipped: ${s.duplicate_count}` : "";
    $("datasetColumnMeta").textContent = `Source: ${state.filename} • Column: "${s.detected_column || "review_text"}"${dupNote}`;
    $("avgCompoundValue").textContent = Number(s.average_compound || 0).toFixed(3);

    $("barPos").style.width = `${s.positive_pct || 0}%`;
    $("barMix").style.width = `${s.mixed_pct || 0}%`;
    $("barNeu").style.width = `${s.neutral_pct || 0}%`;
    $("barNeg").style.width = `${s.negative_pct || 0}%`;

    $("legendPosPct").textContent = `${s.positive_pct || 0}%`;
    $("legendMixPct").textContent = `${s.mixed_pct || 0}%`;
    $("legendNeuPct").textContent = `${s.neutral_pct || 0}%`;
    $("legendNegPct").textContent = `${s.negative_pct || 0}%`;

    renderDashboardCharts(s);
  }

  function renderDashboardCharts(s) {
    if (typeof Chart === "undefined") return;

    destroyChart("pie");
    state.charts.pie = new Chart($("sentimentPieChart").getContext("2d"), {
      type: "doughnut",
      data: {
        labels: ["Positive", "Mixed (Both)", "Neutral", "Negative"],
        datasets: [
          {
            data: [s.positive_count || 0, s.mixed_count || 0, s.neutral_count || 0, s.negative_count || 0],
            backgroundColor: ["#16a34a", "#7c3aed", "#64748b", "#dc2626"],
            borderColor: "#ffffff",
            borderWidth: 3,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: "56%",
        plugins: { legend: { position: "bottom" } },
      },
    });

    const dist = s.score_distribution || {};
    const barLabels = ["Very Negative", "Negative", "Neutral", "Positive", "Very Positive"];
    destroyChart("bar");
    state.charts.bar = new Chart($("sentimentBarChart").getContext("2d"), {
      type: "bar",
      data: {
        labels: barLabels,
        datasets: [
          {
            label: "Reviews",
            data: barLabels.map((l) => dist[l] || 0),
            backgroundColor: ["#b91c1c", "#ef4444", "#64748b", "#3b82f6", "#16a34a"],
            borderRadius: 8,
            maxBarThickness: 48,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: {
          y: { beginAtZero: true, ticks: { precision: 0 } },
          x: { grid: { display: false } },
        },
      },
    });

    // Language chart
    const langs = s.language_breakdown || {};
    const langLabels = Object.keys(langs);
    $("langEmptyOverlay").classList.toggle("hidden", langLabels.length > 0);
    destroyChart("lang");
    if (langLabels.length) {
      state.charts.lang = new Chart($("languageChart").getContext("2d"), {
        type: "doughnut",
        data: {
          labels: langLabels,
          datasets: [
            {
              data: langLabels.map((k) => langs[k]),
              backgroundColor: ["#2563eb", "#7c3aed", "#0d9488", "#d97706", "#64748b"],
              borderColor: "#ffffff",
              borderWidth: 2,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          cutout: "52%",
          plugins: { legend: { position: "bottom" } },
        },
      });
    }

    // Dashboard Monthly Trend chart
    const monthly = state.insights.monthly_breakdown || [];
    $("monthlyEmptyOverlay").classList.toggle("hidden", monthly.length > 0);
    destroyChart("dashMonthly");
    if (monthly.length) {
      state.charts.dashMonthly = new Chart($("dashboardMonthlyChart").getContext("2d"), {
        type: "line",
        data: {
          labels: monthly.map((m) => m.month),
          datasets: [
            { label: "Positive %", data: monthly.map((m) => m.positive_pct), borderColor: "#16a34a", backgroundColor: "#16a34a20", tension: 0.3, fill: false },
            { label: "Mixed %", data: monthly.map((m) => m.mixed_pct), borderColor: "#7c3aed", backgroundColor: "#7c3aed20", tension: 0.3, fill: false },
            { label: "Negative %", data: monthly.map((m) => m.negative_pct), borderColor: "#dc2626", backgroundColor: "#dc262620", tension: 0.3, fill: false },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: { legend: { position: "bottom" } },
          scales: {
            y: { beginAtZero: true, max: 100, ticks: { callback: (v) => `${v}%` } },
          },
        },
      });
    }
  }

  // ---------- 2. Review Analysis & Filtering ----------
  function setSentimentFilter(label) {
    state.activeFilter = label;
    state.currentPage = 1;
    qs(".pill-btn").forEach((b) => b.classList.toggle("active", b.dataset.filter === label));
    renderReviewsTable();
  }

  function getFilteredReviews() {
    let list = [...state.reviews];

    if (state.activeFilter === "Flagged") {
      list = list.filter((r) => r.needs_review);
    } else if (state.activeFilter !== "ALL") {
      list = list.filter((r) => r.sentiment === state.activeFilter);
    }

    if (state.topicFilter !== "ALL") {
      const tl = state.topicFilter.toLowerCase();
      list = list.filter(
        (r) =>
          (r.topics || []).some((t) => t.toLowerCase() === tl) ||
          String(r.category || "").toLowerCase() === tl
      );
    }

    if (state.languageFilter !== "ALL") {
      list = list.filter((r) => (r.language || "English") === state.languageFilter);
    }

    if (state.dateFrom) {
      list = list.filter((r) => (r.date_iso || "") >= state.dateFrom);
    }
    if (state.dateTo) {
      list = list.filter((r) => r.date_iso && r.date_iso <= state.dateTo);
    }

    const q = state.searchQuery.trim().toLowerCase();
    if (q) {
      list = list.filter(
        (r) =>
          r.review_text.toLowerCase().includes(q) ||
          String(r.author || "").toLowerCase().includes(q) ||
          String(r.category || "").toLowerCase().includes(q) ||
          (r.topics || []).join(" ").toLowerCase().includes(q) ||
          (r.praise_points || []).join(" ").toLowerCase().includes(q) ||
          (r.complaint_points || []).join(" ").toLowerCase().includes(q) ||
          String(r.reply_draft || "").toLowerCase().includes(q)
      );
    }

    if (state.sortBy === "compound_desc") list.sort((a, b) => b.compound - a.compound);
    else if (state.sortBy === "compound_asc") list.sort((a, b) => a.compound - b.compound);
    else if (state.sortBy === "date_desc") list.sort((a, b) => String(b.date_iso || "").localeCompare(String(a.date_iso || "")));
    else if (state.sortBy === "flagged") list.sort((a, b) => (b.needs_review ? 1 : 0) - (a.needs_review ? 1 : 0));
    else list.sort((a, b) => a.row_number - b.row_number);

    return list;
  }

  function renderReviewsTable() {
    if (!state.reviews.length) {
      $("reviewCountLabel").textContent = "No reviews loaded yet.";
      $("paginationBar").classList.add("hidden");
      return;
    }

    const filtered = getFilteredReviews();
    const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
    if (state.currentPage > totalPages) state.currentPage = totalPages;

    const startIdx = (state.currentPage - 1) * PAGE_SIZE;
    const pageRows = filtered.slice(startIdx, startIdx + PAGE_SIZE);

    $("reviewCountLabel").textContent = filtered.length
      ? `Showing ${startIdx + 1}–${Math.min(startIdx + PAGE_SIZE, filtered.length)} of ${filtered.length} matching reviews (${state.reviews.length} total)`
      : `0 matching reviews out of ${state.reviews.length} total`;

    const pBar = $("paginationBar");
    pBar.classList.toggle("hidden", totalPages <= 1);
    $("pageIndicator").textContent = `Page ${state.currentPage} of ${totalPages}`;
    $("prevPageBtn").disabled = state.currentPage <= 1;
    $("nextPageBtn").disabled = state.currentPage >= totalPages;

    if (!pageRows.length) {
      $("reviewsTableBody").innerHTML = `<tr><td colspan="6" class="table-empty-cell">No reviews match your current filters.</td></tr>`;
      return;
    }

    const html = pageRows
      .map((rev) => {
        const sClass =
          rev.sentiment === "Positive"
            ? "badge-positive"
            : rev.sentiment === "Negative"
            ? "badge-negative"
            : rev.sentiment === "Mixed"
            ? "badge-mixed"
            : "badge-neutral";

        const metaLines = [];
        if (rev.author) metaLines.push(`<strong>${escapeHtml(rev.author)}</strong>`);
        if (rev.date_iso || rev.date) metaLines.push(escapeHtml(rev.date_iso || rev.date));
        if (rev.rating !== "" && rev.rating !== undefined) metaLines.push(`★ ${escapeHtml(rev.rating)}`);
        if (rev.category) metaLines.push(escapeHtml(rev.category));

        const topicChips = (rev.topics || [])
          .map((t) => `<span class="badge-topic">${escapeHtml(t)}</span>`)
          .join("");

        const flagChip = rev.needs_review
          ? `<span class="badge-flag" title="${escapeHtml((rev.flag_reasons || []).join("; "))}">⚠ Needs Review: ${escapeHtml((rev.flag_reasons || [])[0] || "Check")}</span>`
          : "";

        const praiseHtml =
          rev.praise_points?.length && (rev.has_mixed_sentiment || rev.sentiment === "Mixed")
            ? `<div class="extract-line extract-praise"><strong>Praise:</strong> ${escapeHtml(rev.praise_points.join(" • "))}</div>`
            : "";

        const compHtml =
          rev.complaint_points?.length && (rev.has_mixed_sentiment || rev.sentiment === "Mixed")
            ? `<div class="extract-line extract-complaint"><strong>Complaint:</strong> ${escapeHtml(rev.complaint_points.join(" • "))}</div>`
            : "";

        const hasReply = Boolean((rev.reply_draft || "").trim());

        return `
          <tr>
            <td><strong>${rev.row_number}</strong></td>
            <td style="min-width:130px;font-size:0.78rem;">${metaLines.join("<br>") || `Row #${rev.row_number}`}</td>
            <td class="review-text-cell">
              <div>${escapeHtml(rev.review_text)}</div>
              ${praiseHtml}
              ${compHtml}
              <div class="cell-chips">
                <span class="badge-lang">${escapeHtml(rev.language || "English")}</span>
                ${topicChips}
                ${flagChip}
              </div>
            </td>
            <td>
              <span class="badge ${sClass}">${escapeHtml(rev.sentiment)}</span>
              <div class="meta-sub">${escapeHtml(rev.confidence || "High")} conf.</div>
            </td>
            <td class="score-cell">${Number(rev.compound || 0).toFixed(3)}</td>
            <td style="min-width:110px;">
              <button class="btn ${hasReply ? "btn-secondary" : "btn-outline"} btn-xs reply-open-btn" type="button" data-review-id="${escapeHtml(rev.review_id || "")}" data-row="${rev.row_number}">
                ${hasReply ? "Edit Reply" : "Draft Reply"}
              </button>
              ${hasReply ? `<span class="badge-replied">✓ Draft Saved</span>` : ""}
            </td>
          </tr>`;
      })
      .join("");

    $("reviewsTableBody").innerHTML = html;

    qs(".reply-open-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const rid = btn.dataset.reviewId;
        const rowNum = Number(btn.dataset.row);
        const rev = state.reviews.find((r) => (rid && r.review_id === rid) || r.row_number === rowNum);
        if (rev) openReplyModal(rev);
      });
    });
  }

  $("reviewSearchInput").addEventListener("input", (e) => {
    state.searchQuery = e.target.value;
    state.currentPage = 1;
    renderReviewsTable();
  });
  $("topicFilterSelect").addEventListener("change", (e) => {
    state.topicFilter = e.target.value;
    state.currentPage = 1;
    renderReviewsTable();
  });
  $("languageFilterSelect").addEventListener("change", (e) => {
    state.languageFilter = e.target.value;
    state.currentPage = 1;
    renderReviewsTable();
  });
  $("dateFromInput").addEventListener("change", (e) => {
    state.dateFrom = e.target.value;
    state.currentPage = 1;
    renderReviewsTable();
  });
  $("dateToInput").addEventListener("change", (e) => {
    state.dateTo = e.target.value;
    state.currentPage = 1;
    renderReviewsTable();
  });
  $("reviewSortSelect").addEventListener("change", (e) => {
    state.sortBy = e.target.value;
    state.currentPage = 1;
    renderReviewsTable();
  });
  qs(".pill-btn").forEach((btn) => {
    btn.addEventListener("click", () => setSentimentFilter(btn.dataset.filter));
  });
  $("clearFiltersBtn").addEventListener("click", () => {
    state.activeFilter = "ALL";
    state.topicFilter = "ALL";
    state.languageFilter = "ALL";
    state.dateFrom = "";
    state.dateTo = "";
    state.searchQuery = "";
    state.sortBy = "row";
    state.currentPage = 1;
    $("reviewSearchInput").value = "";
    $("topicFilterSelect").value = "ALL";
    $("languageFilterSelect").value = "ALL";
    $("dateFromInput").value = "";
    $("dateToInput").value = "";
    $("reviewSortSelect").value = "row";
    qs(".pill-btn").forEach((b) => b.classList.toggle("active", b.dataset.filter === "ALL"));
    renderReviewsTable();
  });
  $("prevPageBtn").addEventListener("click", () => {
    if (state.currentPage > 1) {
      state.currentPage--;
      renderReviewsTable();
    }
  });
  $("nextPageBtn").addEventListener("click", () => {
    state.currentPage++;
    renderReviewsTable();
  });

  // ---------- Reply Drafting Modal ----------
  function openReplyModal(rev) {
    state.activeReplyReview = rev;
    $("replyModalMeta").textContent = `${rev.author || "Customer"} • ${rev.language} • ${rev.sentiment} • ${rev.date_iso || rev.date || "Undated"}`;
    $("replyReviewText").textContent = rev.review_text;

    const extracts = [];
    if (rev.praise_points?.length) {
      extracts.push(`<div class="extract-line extract-praise"><strong>Praise:</strong> ${escapeHtml(rev.praise_points.join(" • "))}</div>`);
    }
    if (rev.complaint_points?.length) {
      extracts.push(`<div class="extract-line extract-complaint"><strong>Complaint:</strong> ${escapeHtml(rev.complaint_points.join(" • "))}</div>`);
    }
    if (rev.needs_review && rev.flag_reasons?.length) {
      extracts.push(`<div class="meta-sub" style="margin-top:6px;color:#b45309;">⚠ ${escapeHtml(rev.flag_reasons.join("; "))}</div>`);
    }
    $("replyReviewExtracts").innerHTML = extracts.join("");

    $("replyToneSelect").value = ["Tamil", "Thanglish", "Tamil + English"].includes(rev.language)
      ? "bilingual"
      : "professional";

    $("replyTextarea").value = rev.reply_draft || "";
    $("replySavedHint").textContent = rev.reply_updated_at
      ? `Last saved: ${rev.reply_updated_at}`
      : "Click 'Generate Smart Draft' or type your custom response.";

    $("saveReplyBtn").disabled = !rev.review_id;
    $("replyModal").classList.remove("hidden");
  }

  function closeReplyModal() {
    $("replyModal").classList.add("hidden");
    state.activeReplyReview = null;
  }
  $("closeReplyModalBtn").addEventListener("click", closeReplyModal);

  $("generateDraftBtn").addEventListener("click", async () => {
    const rev = state.activeReplyReview;
    if (!rev || !rev.review_id) {
      showAlert("Cannot generate server draft for this review.", "error");
      return;
    }
    const tone = $("replyToneSelect").value;
    $("generateDraftBtn").disabled = true;
    try {
      const res = await fetch(`/api/reviews/${encodeURIComponent(rev.review_id)}/draft-reply`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ tone }),
      });
      const data = await res.json();
      if (!res.ok) {
        showAlert(data.error || "Could not generate draft.", "error");
        return;
      }
      $("replyTextarea").value = data.draft;
      $("replySavedHint").textContent = "Smart draft generated — edit as needed and click Save Reply.";
    } catch (e) {
      showAlert("Failed to generate reply draft.", "error");
    } finally {
      $("generateDraftBtn").disabled = false;
    }
  });

  $("saveReplyBtn").addEventListener("click", async () => {
    const rev = state.activeReplyReview;
    if (!rev || !rev.review_id) return;
    const reply_draft = $("replyTextarea").value;
    try {
      const res = await fetch(`/api/reviews/${encodeURIComponent(rev.review_id)}/reply`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ reply_draft }),
      });
      const data = await res.json();
      if (!res.ok) {
        showAlert(data.error || "Could not save reply.", "error");
        return;
      }
      rev.reply_draft = data.review.reply_draft;
      rev.reply_updated_at = data.review.reply_updated_at;
      $("replySavedHint").textContent = rev.reply_updated_at
        ? `✓ Saved to workspace at ${rev.reply_updated_at}`
        : "Reply cleared.";
      renderReviewsTable();
      showAlert("Reply draft saved permanently to this review.", "success");
    } catch (e) {
      showAlert("Network error while saving reply.", "error");
    }
  });

  $("copyReplyBtn").addEventListener("click", async () => {
    const txt = $("replyTextarea").value;
    if (!txt.trim()) return;
    try {
      await navigator.clipboard.writeText(txt);
      showAlert("Reply copied to clipboard.", "success");
    } catch (e) {
      $("replyTextarea").select();
      document.execCommand("copy");
      showAlert("Reply copied.", "success");
    }
  });

  // ---------- 3. Customer Insights & Complaint Rankings ----------
  function renderInsights() {
    const ins = state.insights;
    if (!ins || !state.reviews.length) return;

    $("insightsEmptyBanner").classList.add("hidden");
    $("insightsContent").classList.remove("hidden");
    $("insightDomainLabel").textContent = ins.detected_domain || "General Business";

    const topics = ins.discovered_topics || [];
    $("discoveredTopicsChips").innerHTML = topics
      .map((t) => `<span class="kw-chip kw-chip-topic">${escapeHtml(t)}</span>`)
      .join("");

    renderThemeChart(ins.theme_breakdown || []);
    renderKeywordCloud($("positiveKeywordsList"), ins.positive_keywords || [], "kw-chip-pos", "No praise keywords found.");
    renderKeywordCloud($("negativeKeywordsList"), ins.negative_keywords || [], "kw-chip-neg", "No complaint keywords found.");
    renderRankedComplaints(ins.common_complaints || []);
    renderStrengthCards(ins.appreciated_services || []);
    renderImprovementTable(ins.improvement_areas || []);
  }

  function renderThemeChart(themes) {
    if (typeof Chart === "undefined") return;
    destroyChart("theme");
    const labels = themes.length ? themes.map((t) => t.theme) : ["No Topics"];
    state.charts.theme = new Chart($("themeBarChart").getContext("2d"), {
      type: "bar",
      data: {
        labels,
        datasets: [
          { label: "Praise Mentions", data: themes.map((t) => t.positive_mentions), backgroundColor: "#16a34a", borderRadius: 4 },
          { label: "Neutral", data: themes.map((t) => t.neutral_mentions), backgroundColor: "#94a3b8", borderRadius: 4 },
          { label: "Complaint Mentions", data: themes.map((t) => t.negative_mentions), backgroundColor: "#dc2626", borderRadius: 4 },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { position: "top" } },
        scales: {
          x: { stacked: true, grid: { display: false } },
          y: { stacked: true, beginAtZero: true, ticks: { precision: 0 } },
        },
      },
    });
  }

  function renderKeywordCloud(container, items, chipClass, emptyText) {
    if (!items.length) {
      container.innerHTML = `<p class="card-subtitle">${escapeHtml(emptyText)}</p>`;
      return;
    }
    container.innerHTML = items
      .map((item) => `<span class="kw-chip ${chipClass}">${escapeHtml(item.word)} <span class="kw-count">${item.count}</span></span>`)
      .join("");
  }

  function renderRankedComplaints(items) {
    const container = $("complaintsList");
    if (!items.length) {
      container.innerHTML = `<p class="card-subtitle">No recurring complaints detected in this dataset.</p>`;
      return;
    }
    container.innerHTML = items
      .map((item, idx) => {
        const rank = item.rank || idx + 1;
        const quotesHtml = (item.sample_reviews || [])
          .map(
            (q) =>
              `<div class="quote-box">“${escapeHtml(q.excerpt || q.text)}” <span class="meta-sub">Row #${q.row_number} • ${escapeHtml(q.language || "")} • ${escapeHtml(q.date || "")} • Score ${Number(q.compound || 0).toFixed(2)}</span></div>`
          )
          .join("");
        const kwHtml = item.keywords?.length
          ? `<div class="meta-sub">Keywords: ${item.keywords.map(escapeHtml).join(", ")}</div>`
          : "";

        return `
          <div class="insight-item">
            <div class="insight-item-header">
              <span class="insight-item-title"><span class="rank-badge">#${rank}</span>${escapeHtml(item.theme)}</span>
              <span class="badge badge-negative">${item.count} review${item.count === 1 ? "" : "s"} (${item.share_of_negative_pct}%)</span>
            </div>
            <p class="insight-item-summary">${escapeHtml(item.summary)}</p>
            ${kwHtml}
            ${quotesHtml}
            <button class="btn-link-jump jump-topic-btn" type="button" data-topic="${escapeHtml(item.theme)}">View all matching reviews &rarr;</button>
          </div>`;
      })
      .join("");

    qs(".jump-topic-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.topicFilter = btn.dataset.topic;
        $("topicFilterSelect").value = btn.dataset.topic;
        state.currentPage = 1;
        navigateTo("reviews");
        renderReviewsTable();
      });
    });
  }

  function renderStrengthCards(items) {
    const container = $("appreciatedList");
    if (!items.length) {
      container.innerHTML = `<p class="card-subtitle">No appreciated topics found.</p>`;
      return;
    }
    container.innerHTML = items
      .map((item) => {
        const quotesHtml = (item.sample_reviews || [])
          .map(
            (q) =>
              `<div class="quote-box">“${escapeHtml(q.excerpt || q.text)}” <span class="meta-sub">Row #${q.row_number} • ${escapeHtml(q.language || "")}</span></div>`
          )
          .join("");
        return `
          <div class="insight-item">
            <div class="insight-item-header">
              <span class="insight-item-title">${escapeHtml(item.theme)}</span>
              <span class="badge badge-positive">${item.count} review${item.count === 1 ? "" : "s"} (${item.share_of_positive_pct}%)</span>
            </div>
            <p class="insight-item-summary">${escapeHtml(item.summary)}</p>
            ${quotesHtml}
          </div>`;
      })
      .join("");
  }

  function renderImprovementTable(areas) {
    if (!areas.length) {
      $("improvementTableBody").innerHTML = `<tr><td colspan="5" class="table-empty-cell">No complaint areas detected.</td></tr>`;
      return;
    }
    $("improvementTableBody").innerHTML = areas
      .map((a) => {
        const sevClass = a.severity === "High" ? "badge-high" : a.severity === "Medium" ? "badge-medium" : "badge-neutral";
        return `
          <tr>
            <td><strong>${escapeHtml(a.area)}</strong></td>
            <td>${escapeHtml(a.focus)}</td>
            <td><strong>${a.negative_mentions}</strong> of ${a.total_mentions}</td>
            <td>${a.negative_rate}%</td>
            <td><span class="badge ${sevClass}">${escapeHtml(a.severity)}</span></td>
          </tr>`;
      })
      .join("");
  }

  // ---------- 4. History & Compare ----------
  async function loadCompareSection() {
    await refreshBusinesses();
    await Promise.all([loadLocationComparison(), loadMonthlyComparison(), loadAnalysisHistory()]);
  }

  $("refreshCompareBtn").addEventListener("click", loadCompareSection);

  async function loadLocationComparison() {
    try {
      const res = await fetch("/api/compare/locations");
      const data = await res.json();
      const locs = data.locations || [];

      $("locationCompareBody").innerHTML = locs.length
        ? locs
            .map(
              (l) => `
              <tr>
                <td><strong>${escapeHtml(l.name)}</strong><br><span class="meta-sub">${escapeHtml(l.location || l.business_type)}</span></td>
                <td>${l.total_reviews}</td>
                <td class="text-positive"><strong>${l.positive_pct}%</strong></td>
                <td class="text-mixed">${l.mixed_pct}%</td>
                <td class="text-negative"><strong>${l.negative_pct}%</strong></td>
                <td>${Number(l.average_compound || 0).toFixed(3)}</td>
                <td>${escapeHtml(l.top_complaint)} ${l.top_complaint_count ? `(${l.top_complaint_count})` : ""}</td>
                <td>
                  <button class="btn btn-outline btn-xs open-biz-btn" data-id="${escapeHtml(l.id)}" type="button">Open</button>
                  <button class="btn btn-ghost btn-xs del-biz-btn" data-id="${escapeHtml(l.id)}" data-name="${escapeHtml(l.name)}" type="button" style="color:#dc2626;">Delete</button>
                </td>
              </tr>`
            )
            .join("")
        : `<tr><td colspan="8" class="table-empty-cell">No businesses saved yet.</td></tr>`;

      qs(".open-biz-btn").forEach((b) =>
        b.addEventListener("click", () => {
          loadBusinessWorkspace(b.dataset.id, true);
          navigateTo("dashboard");
        })
      );
      qs(".del-biz-btn").forEach((b) =>
        b.addEventListener("click", async () => {
          if (!confirm(`Delete workspace "${b.dataset.name}" and all its saved reviews?`)) return;
          const delRes = await fetch(`/api/businesses/${encodeURIComponent(b.dataset.id)}`, { method: "DELETE" });
          if (delRes.ok) {
            if (state.activeBusinessId === b.dataset.id) state.activeBusinessId = null;
            await loadCompareSection();
            if (state.businesses.length) loadBusinessWorkspace(state.businesses[0].id);
            else showEmptyState();
            showAlert(`Deleted "${b.dataset.name}".`, "success");
          }
        })
      );

      if (typeof Chart !== "undefined") {
        destroyChart("locCompare");
        state.charts.locCompare = new Chart($("locationCompareChart").getContext("2d"), {
          type: "bar",
          data: {
            labels: locs.map((l) => l.name),
            datasets: [
              { label: "Positive %", data: locs.map((l) => l.positive_pct), backgroundColor: "#16a34a", borderRadius: 5 },
              { label: "Mixed %", data: locs.map((l) => l.mixed_pct), backgroundColor: "#7c3aed", borderRadius: 5 },
              { label: "Negative %", data: locs.map((l) => l.negative_pct), backgroundColor: "#dc2626", borderRadius: 5 },
            ],
          },
          options: {
            responsive: true,
            maintainAspectRatio: false,
            scales: { y: { beginAtZero: true, max: 100, ticks: { callback: (v) => `${v}%` } } },
          },
        });
      }
    } catch (e) {
      showAlert("Could not load location comparison.", "error");
    }
  }

  async function loadMonthlyComparison() {
    const bizId = $("monthlyBizSelect").value;
    const monthA = $("monthASelect").value;
    const monthB = $("monthBSelect").value;
    const params = new URLSearchParams();
    if (bizId) params.set("business_id", bizId);
    if (monthA) params.set("month_a", monthA);
    if (monthB) params.set("month_b", monthB);

    try {
      const res = await fetch(`/api/compare/monthly?${params.toString()}`);
      const data = await res.json();
      const months = data.months || [];
      const avail = data.available_months || [];

      const selA = $("monthASelect");
      const selB = $("monthBSelect");
      if (avail.length) {
        const opts = avail.map((m) => `<option value="${escapeHtml(m)}">${escapeHtml(m)}</option>`).join("");
        selA.innerHTML = opts;
        selB.innerHTML = opts;
        if (data.delta) {
          selA.value = data.delta.month_a;
          selB.value = data.delta.month_b;
        } else {
          selA.value = avail[0];
          selB.value = avail[avail.length - 1];
        }
      } else {
        selA.innerHTML = `<option value="">--</option>`;
        selB.innerHTML = `<option value="">--</option>`;
      }

      if (data.delta) {
        const d = data.delta;
        const fmt = (n, suf = "") => `${n > 0 ? "+" : ""}${n}${suf}`;
        $("monthlyDeltaGrid").innerHTML = `
          <div class="delta-card">
            <div class="delta-label">Volume Change</div>
            <div class="delta-value">${fmt(d.total_diff)}</div>
            <div class="delta-sub">${d.month_a}: ${d.month_a_data.total_reviews} → ${d.month_b}: ${d.month_b_data.total_reviews}</div>
          </div>
          <div class="delta-card">
            <div class="delta-label">Positive % Change</div>
            <div class="delta-value ${d.positive_pct_diff >= 0 ? "text-positive" : "text-negative"}">${fmt(d.positive_pct_diff, "%")}</div>
            <div class="delta-sub">${d.month_a_data.positive_pct}% → ${d.month_b_data.positive_pct}%</div>
          </div>
          <div class="delta-card">
            <div class="delta-label">Negative % Change</div>
            <div class="delta-value ${d.negative_pct_diff <= 0 ? "text-positive" : "text-negative"}">${fmt(d.negative_pct_diff, "%")}</div>
            <div class="delta-sub">${d.month_a_data.negative_pct}% → ${d.month_b_data.negative_pct}%</div>
          </div>
          <div class="delta-card">
            <div class="delta-label">Avg Score Shift</div>
            <div class="delta-value ${d.avg_compound_diff >= 0 ? "text-positive" : "text-negative"}">${fmt(d.avg_compound_diff)}</div>
            <div class="delta-sub">${d.month_a_data.average_compound.toFixed(3)} → ${d.month_b_data.average_compound.toFixed(3)}</div>
          </div>`;
      } else {
        $("monthlyDeltaGrid").innerHTML = `<div class="delta-card" style="grid-column:1/-1;">Upload dated reviews across at least 2 months to compare monthly deltas.</div>`;
      }

      $("monthlyTableBody").innerHTML = months.length
        ? months
            .map(
              (m) => `
              <tr>
                <td><strong>${escapeHtml(m.month)}</strong></td>
                <td>${m.total_reviews}</td>
                <td class="text-positive">${m.positive_count} (${m.positive_pct}%)</td>
                <td class="text-mixed">${m.mixed_count} (${m.mixed_pct}%)</td>
                <td class="text-negative">${m.negative_count} (${m.negative_pct}%)</td>
                <td>${Number(m.average_compound || 0).toFixed(3)}</td>
                <td>${escapeHtml(m.top_complaint)}</td>
              </tr>`
            )
            .join("")
        : `<tr><td colspan="7" class="table-empty-cell">No dated monthly data available.</td></tr>`;

      if (typeof Chart !== "undefined") {
        destroyChart("compareMonthly");
        state.charts.compareMonthly = new Chart($("compareMonthlyChart").getContext("2d"), {
          type: "line",
          data: {
            labels: months.map((m) => m.month),
            datasets: [
              { label: "Positive %", data: months.map((m) => m.positive_pct), borderColor: "#16a34a", tension: 0.3 },
              { label: "Mixed %", data: months.map((m) => m.mixed_pct), borderColor: "#7c3aed", tension: 0.3 },
              { label: "Negative %", data: months.map((m) => m.negative_pct), borderColor: "#dc2626", tension: 0.3 },
            ],
          },
          options: {
            responsive: true,
            maintainAspectRatio: false,
            scales: { y: { beginAtZero: true, max: 100, ticks: { callback: (v) => `${v}%` } } },
          },
        });
      }
    } catch (e) {
      showAlert("Could not load monthly comparison.", "error");
    }
  }

  $("monthlyBizSelect").addEventListener("change", () => {
    $("monthASelect").value = "";
    $("monthBSelect").value = "";
    loadMonthlyComparison();
  });
  $("monthASelect").addEventListener("change", loadMonthlyComparison);
  $("monthBSelect").addEventListener("change", loadMonthlyComparison);

  async function loadAnalysisHistory() {
    try {
      const res = await fetch("/api/analyses");
      const data = await res.json();
      const items = data.analyses || [];
      $("historyTableBody").innerHTML = items.length
        ? items
            .map(
              (a) => `
              <tr>
                <td style="font-size:0.78rem;">${escapeHtml(a.created_at)}</td>
                <td><strong>${escapeHtml(a.business_name)}</strong><br><span class="meta-sub">${escapeHtml(a.business_location)}</span></td>
                <td>${escapeHtml(a.label)}<br><span class="meta-sub">${escapeHtml(a.filename)}</span></td>
                <td><span class="text-positive">+${a.new_added_count}</span> / <span class="text-warn">${a.duplicate_skipped_count} dup</span></td>
                <td>${a.positive_pct}% / ${a.negative_pct}% / ${a.mixed_pct || 0}%</td>
                <td>
                  <button class="btn btn-primary btn-xs reopen-analysis-btn" data-id="${escapeHtml(a.id)}" type="button">Reopen</button>
                  <button class="btn btn-ghost btn-xs del-analysis-btn" data-id="${escapeHtml(a.id)}" type="button" style="color:#dc2626;">Delete</button>
                </td>
              </tr>`
            )
            .join("")
        : `<tr><td colspan="6" class="table-empty-cell">No saved analyses yet.</td></tr>`;

      qs(".reopen-analysis-btn").forEach((btn) => {
        btn.addEventListener("click", async () => {
          setLoading(true, "Reopening saved analysis snapshot...");
          try {
            const r = await fetch(`/api/analyses/${encodeURIComponent(btn.dataset.id)}`);
            const snap = await r.json();
            if (!r.ok) {
              showAlert(snap.error || "Could not reopen snapshot.", "error");
              return;
            }
            applyAnalysisResult(snap);
            navigateTo("dashboard");
            showAlert(`Reopened snapshot "${snap.label || snap.filename}".`, "success");
          } finally {
            setLoading(false);
          }
        });
      });

      qs(".del-analysis-btn").forEach((btn) => {
        btn.addEventListener("click", async () => {
          if (!confirm("Delete this saved analysis snapshot? (Reviews already saved in the workspace stay intact.)")) return;
          const r = await fetch(`/api/analyses/${encodeURIComponent(btn.dataset.id)}`, { method: "DELETE" });
          if (r.ok) {
            loadAnalysisHistory();
            showAlert("Snapshot removed from history.", "success");
          }
        });
      });
    } catch (e) {
      showAlert("Could not load analysis history.", "error");
    }
  }

  // ---------- 5. Recommendations ----------
  function renderRecommendations() {
    if (!state.recommendations.length) {
      $("recsEmptyBanner").classList.remove("hidden");
      $("recommendationsGrid").innerHTML = "";
      return;
    }
    $("recsEmptyBanner").classList.add("hidden");
    $("recommendationsGrid").innerHTML = state.recommendations
      .map((rec) => {
        let pClass = "badge-medium";
        if (rec.priority === "High") pClass = "badge-high";
        else if (rec.priority === "Strength") pClass = "badge-strength";
        else if (rec.priority === "Maintain") pClass = "badge-maintain";

        const steps = (rec.action_steps || []).map((s) => `<li>${escapeHtml(s)}</li>`).join("");
        const quote = rec.sample_quote
          ? `<div class="quote-box"><strong>Customer Evidence:</strong> “${escapeHtml(rec.sample_quote)}”</div>`
          : "";

        return `
          <article class="rec-card">
            <div class="rec-top">
              <span class="rec-theme-tag">${escapeHtml(rec.theme)}</span>
              <span class="badge ${pClass}">${escapeHtml(rec.priority)} Priority</span>
            </div>
            <h3 class="rec-title">${escapeHtml(rec.title)}</h3>
            <p class="rec-evidence">${escapeHtml(rec.evidence)}</p>
            ${quote}
            <ul class="rec-actions-list">${steps}</ul>
          </article>`;
      })
      .join("");
  }

  // ---------- 6. Exports (CSV, Excel, HTML/PDF Report) ----------
  function triggerExport(format) {
    if (!state.reviews.length) {
      showAlert("Please load or analyze a dataset before exporting.", "error");
      return;
    }
    const params = new URLSearchParams({
      view_mode: state.viewMode,
      business_id: state.activeBusinessId || "",
      analysis_id: state.analysisId || "",
      sentiment: state.activeFilter,
      topic: state.topicFilter,
      language: state.languageFilter,
      date_from: state.dateFrom,
      date_to: state.dateTo,
      search: state.searchQuery.trim(),
    });
    const endpoint =
      format === "excel"
        ? "/api/export/excel"
        : format === "report"
        ? "/api/export/report"
        : "/api/export/csv";
    window.location.href = `${endpoint}?${params.toString()}`;
  }

  qs(".export-csv-btn").forEach((b) => b.addEventListener("click", () => triggerExport("csv")));
  qs(".export-excel-btn").forEach((b) => b.addEventListener("click", () => triggerExport("excel")));
  qs(".export-report-btn").forEach((b) => b.addEventListener("click", () => triggerExport("report")));

  // ---------- App Initialization ----------
  async function initApp() {
    await refreshBusinesses();
    if (state.activeBusinessId) {
      await loadBusinessWorkspace(state.activeBusinessId);
    }
  }

  initApp();
})();

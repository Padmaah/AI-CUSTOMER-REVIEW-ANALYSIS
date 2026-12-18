/**
 * script.js
 * ---------
 * Frontend controller for PATTENIZER – AI CUSTOMER REVIEW ANALYZER.
 * Manages navigation, file validation/upload, Flask JSON API communication,
 * Chart.js visualizations, review search/filtering, and CSV/Excel exports.
 */

(function () {
  "use strict";

  const state = {
    analysisId: null,
    filename: null,
    summary: null,
    reviews: [],
    insights: null,
    recommendations: [],
    selectedFile: null,
    activeFilter: "ALL",
    searchQuery: "",
    sortBy: "row",
    charts: {
      pie: null,
      bar: null,
      theme: null,
    },
  };

  // ---------- DOM References ----------
  const sidebar = document.getElementById("sidebar");
  const sidebarOverlay = document.getElementById("sidebarOverlay");
  const openSidebarBtn = document.getElementById("openSidebarBtn");
  const closeSidebarBtn = document.getElementById("closeSidebarBtn");
  const navItems = document.querySelectorAll(".nav-item");
  const pageSections = document.querySelectorAll(".page-section");

  const alertBanner = document.getElementById("alertBanner");
  const alertIcon = document.getElementById("alertIcon");
  const alertMessage = document.getElementById("alertMessage");
  const closeAlertBtn = document.getElementById("closeAlertBtn");
  const loadingOverlay = document.getElementById("loadingOverlay");
  const loadingText = document.getElementById("loadingText");

  const sidebarDatasetName = document.getElementById("sidebarDatasetName");
  const sidebarDatasetMeta = document.getElementById("sidebarDatasetMeta");
  const navReviewsBadge = document.getElementById("navReviewsBadge");

  // Dashboard elements
  const dashboardEmptyState = document.getElementById("dashboardEmptyState");
  const dashboardExportGroup = document.getElementById("dashboardExportGroup");
  const sentimentRatioCard = document.getElementById("sentimentRatioCard");
  const datasetColumnMeta = document.getElementById("datasetColumnMeta");
  const avgCompoundValue = document.getElementById("avgCompoundValue");

  const kpiTotal = document.getElementById("kpiTotal");
  const kpiTotalSub = document.getElementById("kpiTotalSub");
  const kpiPositive = document.getElementById("kpiPositive");
  const kpiPositivePct = document.getElementById("kpiPositivePct");
  const kpiNegative = document.getElementById("kpiNegative");
  const kpiNegativePct = document.getElementById("kpiNegativePct");
  const kpiNeutral = document.getElementById("kpiNeutral");
  const kpiNeutralPct = document.getElementById("kpiNeutralPct");

  const barPos = document.getElementById("barPos");
  const barNeu = document.getElementById("barNeu");
  const barNeg = document.getElementById("barNeg");
  const legendPosPct = document.getElementById("legendPosPct");
  const legendNeuPct = document.getElementById("legendNeuPct");
  const legendNegPct = document.getElementById("legendNegPct");
  const pieEmptyOverlay = document.getElementById("pieEmptyOverlay");
  const barEmptyOverlay = document.getElementById("barEmptyOverlay");

  // Upload elements
  const uploadForm = document.getElementById("uploadForm");
  const dropZone = document.getElementById("dropZone");
  const fileInput = document.getElementById("fileInput");
  const selectedFilePanel = document.getElementById("selectedFilePanel");
  const selectedFileName = document.getElementById("selectedFileName");
  const selectedFileDetails = document.getElementById("selectedFileDetails");
  const clearFileBtn = document.getElementById("clearFileBtn");
  const columnSelect = document.getElementById("columnSelect");
  const analyzeSubmitBtn = document.getElementById("analyzeSubmitBtn");

  // Quick action buttons
  const topLoadSampleBtn = document.getElementById("topLoadSampleBtn");
  const topUploadBtn = document.getElementById("topUploadBtn");
  const emptyUploadBtn = document.getElementById("emptyUploadBtn");
  const emptySampleBtn = document.getElementById("emptySampleBtn");
  const uploadSampleBtn = document.getElementById("uploadSampleBtn");
  const exportCsvBtns = document.querySelectorAll(".export-csv-btn");
  const exportExcelBtns = document.querySelectorAll(".export-excel-btn");

  // Reviews Explorer elements
  const reviewSearchInput = document.getElementById("reviewSearchInput");
  const filterPillBtns = document.querySelectorAll(".pill-btn");
  const reviewSortSelect = document.getElementById("reviewSortSelect");
  const reviewCountLabel = document.getElementById("reviewCountLabel");
  const reviewsTableBody = document.getElementById("reviewsTableBody");

  // Insights & Recommendations elements
  const insightsEmptyBanner = document.getElementById("insightsEmptyBanner");
  const insightsContent = document.getElementById("insightsContent");
  const positiveKeywordsList = document.getElementById("positiveKeywordsList");
  const negativeKeywordsList = document.getElementById("negativeKeywordsList");
  const complaintsList = document.getElementById("complaintsList");
  const appreciatedList = document.getElementById("appreciatedList");
  const improvementTableBody = document.getElementById("improvementTableBody");

  const recsEmptyBanner = document.getElementById("recsEmptyBanner");
  const recommendationsGrid = document.getElementById("recommendationsGrid");

  // ---------- Utility Helpers ----------
  function escapeHtml(value) {
    return String(value ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function showAlert(message, type = "error") {
    alertBanner.classList.remove("hidden", "alert-error", "alert-success");
    alertBanner.classList.add(type === "success" ? "alert-success" : "alert-error");
    alertIcon.textContent = type === "success" ? "✓" : "!";
    alertMessage.textContent = message;
  }

  function hideAlert() {
    alertBanner.classList.add("hidden");
  }

  function setLoading(isLoading, text = "Analyzing customer reviews with VADER NLP...") {
    loadingText.textContent = text;
    loadingOverlay.classList.toggle("hidden", !isLoading);
  }

  function formatBytes(bytes) {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  }

  function navigateTo(sectionName) {
    navItems.forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.section === sectionName);
    });
    pageSections.forEach((sec) => {
      sec.classList.toggle("active", sec.id === `section-${sectionName}`);
    });
    closeMobileSidebar();
  }

  function openMobileSidebar() {
    sidebar.classList.add("open");
    sidebarOverlay.classList.add("active");
  }

  function closeMobileSidebar() {
    sidebar.classList.remove("open");
    sidebarOverlay.classList.remove("active");
  }

  // ---------- Navigation Events ----------
  navItems.forEach((btn) => {
    btn.addEventListener("click", () => navigateTo(btn.dataset.section));
  });

  openSidebarBtn.addEventListener("click", openMobileSidebar);
  closeSidebarBtn.addEventListener("click", closeMobileSidebar);
  sidebarOverlay.addEventListener("click", closeMobileSidebar);
  closeAlertBtn.addEventListener("click", hideAlert);

  topUploadBtn.addEventListener("click", () => navigateTo("upload"));
  emptyUploadBtn.addEventListener("click", () => navigateTo("upload"));

  // ---------- File Selection & Column Inspection ----------
  function validateClientFile(file) {
    if (!file) return "Please select a file.";
    const allowed = [".csv", ".xlsx", ".xls"];
    const lower = file.name.toLowerCase();
    const validExt = allowed.some((ext) => lower.endsWith(ext));
    if (!validExt) {
      return "Unsupported file format. Please upload a .csv, .xlsx, or .xls file.";
    }
    if (file.size === 0) {
      return "The selected file is empty (0 bytes).";
    }
    if (file.size > 10 * 1024 * 1024) {
      return "File exceeds the 10 MB maximum upload limit.";
    }
    return null;
  }

  async function handleFileSelected(file) {
    hideAlert();
    const errorMsg = validateClientFile(file);
    if (errorMsg) {
      resetSelectedFile();
      showAlert(errorMsg, "error");
      return;
    }

    state.selectedFile = file;
    selectedFileName.textContent = file.name;
    selectedFileDetails.textContent = `${formatBytes(file.size)} • Inspecting columns...`;
    selectedFilePanel.classList.remove("hidden");
    analyzeSubmitBtn.disabled = false;

    columnSelect.innerHTML = `<option value="">Auto-detect review column</option>`;

    try {
      const formData = new FormData();
      formData.append("file", file);
      const response = await fetch("/api/preview-columns", {
        method: "POST",
        body: formData,
      });
      const data = await response.json();

      if (!response.ok) {
        selectedFileDetails.textContent = `${formatBytes(file.size)}`;
        showAlert(data.error || "Unable to inspect file columns.", "error");
        return;
      }

      selectedFileDetails.textContent = `${formatBytes(file.size)} • ${data.row_count} rows detected`;
      columnSelect.innerHTML = "";
      data.available_columns.forEach((col) => {
        const opt = document.createElement("option");
        opt.value = col;
        opt.textContent = col === data.detected_column ? `${col} (Auto-detected)` : col;
        if (col === data.detected_column) {
          opt.selected = true;
        }
        columnSelect.appendChild(opt);
      });
    } catch (err) {
      selectedFileDetails.textContent = formatBytes(file.size);
      showAlert("Network error while inspecting file columns.", "error");
    }
  }

  function resetSelectedFile() {
    state.selectedFile = null;
    fileInput.value = "";
    selectedFilePanel.classList.add("hidden");
    columnSelect.innerHTML = `<option value="">Auto-detect review column</option>`;
    analyzeSubmitBtn.disabled = true;
  }

  dropZone.addEventListener("click", () => fileInput.click());
  dropZone.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      fileInput.click();
    }
  });

  fileInput.addEventListener("change", (e) => {
    if (e.target.files && e.target.files[0]) {
      handleFileSelected(e.target.files[0]);
    }
  });

  dropZone.addEventListener("dragover", (e) => {
    e.preventDefault();
    dropZone.classList.add("drag-over");
  });

  dropZone.addEventListener("dragleave", () => {
    dropZone.classList.remove("drag-over");
  });

  dropZone.addEventListener("drop", (e) => {
    e.preventDefault();
    dropZone.classList.remove("drag-over");
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      handleFileSelected(e.dataTransfer.files[0]);
    }
  });

  clearFileBtn.addEventListener("click", resetSelectedFile);

  // ---------- Upload & Sample API Calls ----------
  uploadForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    hideAlert();
    if (!state.selectedFile) {
      showAlert("Please select a CSV or Excel file first.", "error");
      return;
    }

    const formData = new FormData();
    formData.append("file", state.selectedFile);
    if (columnSelect.value) {
      formData.append("text_column", columnSelect.value);
    }

    setLoading(true, `Analyzing "${state.selectedFile.name}"...`);
    try {
      const response = await fetch("/api/upload", {
        method: "POST",
        body: formData,
      });
      const data = await response.json();
      if (!response.ok) {
        showAlert(data.error || "Analysis failed. Please check your file.", "error");
        return;
      }
      applyAnalysisResult(data);
      navigateTo("dashboard");
      showAlert(
        `Successfully analyzed ${data.summary.total_reviews} reviews from "${data.filename}".`,
        "success"
      );
    } catch (err) {
      showAlert("Could not reach the Flask server. Ensure the backend is running.", "error");
    } finally {
      setLoading(false);
    }
  });

  async function runSampleAnalysis() {
    hideAlert();
    setLoading(true, "Analyzing built-in sample dataset...");
    try {
      const response = await fetch("/api/analyze-sample", { method: "POST" });
      const data = await response.json();
      if (!response.ok) {
        showAlert(data.error || "Failed to load sample dataset.", "error");
        return;
      }
      applyAnalysisResult(data);
      navigateTo("dashboard");
      showAlert(
        `Sample dataset loaded: ${data.summary.total_reviews} customer reviews analyzed.`,
        "success"
      );
    } catch (err) {
      showAlert("Could not connect to the backend to load sample data.", "error");
    } finally {
      setLoading(false);
    }
  }

  topLoadSampleBtn.addEventListener("click", runSampleAnalysis);
  emptySampleBtn.addEventListener("click", runSampleAnalysis);
  uploadSampleBtn.addEventListener("click", runSampleAnalysis);

  // ---------- Render Complete State ----------
  function applyAnalysisResult(data) {
    state.analysisId = data.analysis_id;
    state.filename = data.filename;
    state.summary = data.summary;
    state.reviews = data.reviews || [];
    state.insights = data.insights || {};
    state.recommendations = data.recommendations || [];
    state.activeFilter = "ALL";
    state.searchQuery = "";
    state.sortBy = "row";

    reviewSearchInput.value = "";
    reviewSortSelect.value = "row";
    filterPillBtns.forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.filter === "ALL");
    });

    // Enable export buttons
    exportCsvBtns.forEach((btn) => (btn.disabled = false));
    exportExcelBtns.forEach((btn) => (btn.disabled = false));

    // Sidebar status
    sidebarDatasetName.textContent = state.filename;
    sidebarDatasetMeta.textContent = `${state.summary.total_reviews} reviews • ${data.analyzed_at}`;
    navReviewsBadge.textContent = state.summary.total_reviews;
    navReviewsBadge.classList.remove("hidden");

    renderDashboard();
    renderReviewsTable();
    renderInsights();
    renderRecommendations();
  }

  // ---------- 1. Dashboard & Charts ----------
  function renderDashboard() {
    const s = state.summary;
    if (!s) return;

    dashboardEmptyState.classList.add("hidden");
    dashboardExportGroup.classList.remove("hidden");
    sentimentRatioCard.classList.remove("hidden");
    pieEmptyOverlay.classList.add("hidden");
    barEmptyOverlay.classList.add("hidden");

    kpiTotal.textContent = s.total_reviews.toLocaleString();
    kpiTotalSub.textContent =
      s.skipped_rows > 0
        ? `${s.skipped_rows} blank row${s.skipped_rows === 1 ? "" : "s"} skipped`
        : "All rows contained valid text";

    kpiPositive.textContent = s.positive_count.toLocaleString();
    kpiPositivePct.textContent = `${s.positive_pct}% of total`;

    kpiNegative.textContent = s.negative_count.toLocaleString();
    kpiNegativePct.textContent = `${s.negative_pct}% of total`;

    kpiNeutral.textContent = s.neutral_count.toLocaleString();
    kpiNeutralPct.textContent = `${s.neutral_pct}% of total`;

    datasetColumnMeta.textContent = `Source: ${state.filename} • Analyzed column: "${s.detected_column}"`;
    avgCompoundValue.textContent = s.average_compound.toFixed(3);

    barPos.style.width = `${s.positive_pct}%`;
    barNeu.style.width = `${s.neutral_pct}%`;
    barNeg.style.width = `${s.negative_pct}%`;

    legendPosPct.textContent = `${s.positive_pct}%`;
    legendNeuPct.textContent = `${s.neutral_pct}%`;
    legendNegPct.textContent = `${s.negative_pct}%`;

    renderDashboardCharts(s);
  }

  function renderDashboardCharts(s) {
    if (typeof Chart === "undefined") {
      showAlert("Chart.js failed to load. Please refresh the page.", "error");
      return;
    }

    // Destroy existing charts before re-drawing
    if (state.charts.pie) state.charts.pie.destroy();
    if (state.charts.bar) state.charts.bar.destroy();

    const pieCtx = document.getElementById("sentimentPieChart").getContext("2d");
    state.charts.pie = new Chart(pieCtx, {
      type: "doughnut",
      data: {
        labels: ["Positive", "Neutral", "Negative"],
        datasets: [
          {
            data: [s.positive_count, s.neutral_count, s.negative_count],
            backgroundColor: ["#16a34a", "#64748b", "#dc2626"],
            borderColor: "#ffffff",
            borderWidth: 3,
            hoverOffset: 8,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: "58%",
        plugins: {
          legend: {
            position: "bottom",
            labels: {
              padding: 18,
              usePointStyle: true,
              color: "#0f172a",
              font: { family: "Inter, sans-serif", size: 12, weight: "600" },
            },
          },
          tooltip: {
            callbacks: {
              label: (ctx) => {
                const count = ctx.parsed;
                const pct = s.total_reviews ? ((count / s.total_reviews) * 100).toFixed(1) : "0.0";
                return ` ${ctx.label}: ${count} (${pct}%)`;
              },
            },
          },
        },
      },
    });

    const dist = s.score_distribution || {};
    const barLabels = ["Very Negative", "Negative", "Neutral", "Positive", "Very Positive"];
    const barValues = barLabels.map((lbl) => dist[lbl] || 0);

    const barCtx = document.getElementById("sentimentBarChart").getContext("2d");
    state.charts.bar = new Chart(barCtx, {
      type: "bar",
      data: {
        labels: barLabels,
        datasets: [
          {
            label: "Reviews",
            data: barValues,
            backgroundColor: ["#b91c1c", "#ef4444", "#64748b", "#3b82f6", "#7c3aed"],
            borderRadius: 8,
            maxBarThickness: 48,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { display: false },
        },
        scales: {
          y: {
            beginAtZero: true,
            ticks: { precision: 0, color: "#475569" },
            grid: { color: "#f1f5f9" },
          },
          x: {
            ticks: { color: "#0f172a", font: { size: 11, weight: "600" } },
            grid: { display: false },
          },
        },
      },
    });
  }

  // ---------- 2. Review Explorer ----------
  function getFilteredReviews() {
    let list = [...state.reviews];

    if (state.activeFilter !== "ALL") {
      list = list.filter((r) => r.sentiment === state.activeFilter);
    }

    const q = state.searchQuery.trim().toLowerCase();
    if (q) {
      list = list.filter(
        (r) =>
          r.review_text.toLowerCase().includes(q) ||
          String(r.author || "").toLowerCase().includes(q) ||
          String(r.category || "").toLowerCase().includes(q)
      );
    }

    if (state.sortBy === "compound_desc") {
      list.sort((a, b) => b.compound - a.compound);
    } else if (state.sortBy === "compound_asc") {
      list.sort((a, b) => a.compound - b.compound);
    } else {
      list.sort((a, b) => a.row_number - b.row_number);
    }

    return list;
  }

  function renderReviewsTable() {
    if (!state.reviews.length) {
      reviewCountLabel.textContent = "No reviews loaded yet.";
      return;
    }

    const filtered = getFilteredReviews();
    reviewCountLabel.textContent = `Showing ${filtered.length} of ${state.reviews.length} analyzed reviews`;

    if (!filtered.length) {
      reviewsTableBody.innerHTML = `
        <tr>
          <td colspan="6" class="table-empty-cell">
            No reviews match the current search or sentiment filter.
          </td>
        </tr>`;
      return;
    }

    const rowsHtml = filtered
      .map((rev) => {
        const badgeClass =
          rev.sentiment === "Positive"
            ? "badge-positive"
            : rev.sentiment === "Negative"
            ? "badge-negative"
            : "badge-neutral";

        const metaParts = [];
        if (rev.author) metaParts.push(escapeHtml(rev.author));
        if (rev.category) metaParts.push(escapeHtml(rev.category));
        if (rev.date) metaParts.push(escapeHtml(rev.date));
        if (rev.rating !== "" && rev.rating !== undefined) metaParts.push(`★ ${escapeHtml(rev.rating)}`);

        const metaMain = metaParts.length ? metaParts[0] : `Row #${rev.row_number}`;
        const metaSub = metaParts.slice(1).join(" • ");

        return `
          <tr>
            <td><strong>${rev.row_number}</strong></td>
            <td>
              <span>${metaMain}</span>
              ${metaSub ? `<span class="meta-sub">${metaSub}</span>` : ""}
            </td>
            <td class="review-text-cell">${escapeHtml(rev.review_text)}</td>
            <td><span class="badge ${badgeClass}">${escapeHtml(rev.sentiment)}</span></td>
            <td class="score-cell">${rev.compound.toFixed(4)}</td>
            <td class="score-breakdown">
              +${rev.pos_score.toFixed(2)} / ${rev.neu_score.toFixed(2)} / -${rev.neg_score.toFixed(2)}
            </td>
          </tr>`;
      })
      .join("");

    reviewsTableBody.innerHTML = rowsHtml;
  }

  reviewSearchInput.addEventListener("input", (e) => {
    state.searchQuery = e.target.value;
    renderReviewsTable();
  });

  filterPillBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      state.activeFilter = btn.dataset.filter;
      filterPillBtns.forEach((b) => b.classList.toggle("active", b === btn));
      renderReviewsTable();
    });
  });

  reviewSortSelect.addEventListener("change", (e) => {
    state.sortBy = e.target.value;
    renderReviewsTable();
  });

  // ---------- 3. Customer Insights ----------
  function renderInsights() {
    const ins = state.insights;
    if (!ins || !state.reviews.length) return;

    insightsEmptyBanner.classList.add("hidden");
    insightsContent.classList.remove("hidden");

    renderThemeChart(ins.theme_breakdown || []);
    renderKeywordCloud(positiveKeywordsList, ins.positive_keywords || [], "kw-chip-pos", "No positive keywords found.");
    renderKeywordCloud(negativeKeywordsList, ins.negative_keywords || [], "kw-chip-neg", "No negative keywords found.");
    renderInsightCards(
      complaintsList,
      ins.common_complaints || [],
      "badge-negative",
      "share_of_negative_pct",
      "of negative",
      "No customer complaints detected in this dataset."
    );
    renderInsightCards(
      appreciatedList,
      ins.appreciated_services || [],
      "badge-positive",
      "share_of_positive_pct",
      "of positive",
      "No positive service themes detected in this dataset."
    );
    renderImprovementTable(ins.improvement_areas || []);
  }

  function renderThemeChart(themes) {
    if (typeof Chart === "undefined") return;
    if (state.charts.theme) state.charts.theme.destroy();

    const ctx = document.getElementById("themeBarChart").getContext("2d");
    const labels = themes.length ? themes.map((t) => t.theme) : ["No Predefined Themes Matched"];
    const posData = themes.length ? themes.map((t) => t.positive_mentions) : [0];
    const neuData = themes.length ? themes.map((t) => t.neutral_mentions) : [0];
    const negData = themes.length ? themes.map((t) => t.negative_mentions) : [0];

    state.charts.theme = new Chart(ctx, {
      type: "bar",
      data: {
        labels,
        datasets: [
          { label: "Positive", data: posData, backgroundColor: "#16a34a", borderRadius: 4 },
          { label: "Neutral", data: neuData, backgroundColor: "#64748b", borderRadius: 4 },
          { label: "Negative", data: negData, backgroundColor: "#dc2626", borderRadius: 4 },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { position: "top" },
        },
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
      .map(
        (item) => `
          <span class="kw-chip ${chipClass}">
            ${escapeHtml(item.word)}
            <span class="kw-count">${item.count}</span>
          </span>`
      )
      .join("");
  }

  function renderInsightCards(container, items, badgeClass, shareField, shareSuffix, emptyText) {
    if (!items.length) {
      container.innerHTML = `<p class="card-subtitle">${escapeHtml(emptyText)}</p>`;
      return;
    }

    container.innerHTML = items
      .map((item) => {
        const keywordsText =
          item.keywords && item.keywords.length
            ? `<div class="meta-sub">Keywords: ${item.keywords.map(escapeHtml).join(", ")}</div>`
            : "";

        const quotesHtml = (item.sample_reviews || [])
          .map(
            (q) =>
              `<div class="quote-box">“${escapeHtml(q.text)}” <span class="meta-sub">Row #${q.row_number} • Score ${q.compound.toFixed(2)}</span></div>`
          )
          .join("");

        return `
          <div class="insight-item">
            <div class="insight-item-header">
              <span class="insight-item-title">${escapeHtml(item.theme)}</span>
              <span class="badge ${badgeClass}">${item.count} mention${item.count === 1 ? "" : "s"} (${item[shareField]}% ${shareSuffix})</span>
            </div>
            <p class="insight-item-summary">${escapeHtml(item.summary)}</p>
            ${keywordsText}
            ${quotesHtml}
          </div>`;
      })
      .join("");
  }

  function renderImprovementTable(areas) {
    if (!areas.length) {
      improvementTableBody.innerHTML = `
        <tr>
          <td colspan="5" class="table-empty-cell">No negative-theme improvement areas detected in the uploaded reviews.</td>
        </tr>`;
      return;
    }

    improvementTableBody.innerHTML = areas
      .map((area) => {
        const sevClass = area.severity === "High" ? "badge-high" : "badge-medium";
        return `
          <tr>
            <td><strong>${escapeHtml(area.area)}</strong></td>
            <td>${escapeHtml(area.focus)}</td>
            <td>${area.negative_mentions} of ${area.total_mentions}</td>
            <td><strong>${area.negative_rate}%</strong></td>
            <td><span class="badge ${sevClass}">${escapeHtml(area.severity)}</span></td>
          </tr>`;
      })
      .join("");
  }

  // ---------- 4. Business Recommendations ----------
  function renderRecommendations() {
    if (!state.recommendations.length) {
      recsEmptyBanner.classList.remove("hidden");
      recommendationsGrid.innerHTML = "";
      return;
    }

    recsEmptyBanner.classList.add("hidden");
    recommendationsGrid.innerHTML = state.recommendations
      .map((rec) => {
        let priorityClass = "badge-medium";
        if (rec.priority === "High") priorityClass = "badge-high";
        else if (rec.priority === "Strength") priorityClass = "badge-strength";
        else if (rec.priority === "Maintain") priorityClass = "badge-maintain";

        const stepsHtml = (rec.action_steps || [])
          .map((step) => `<li>${escapeHtml(step)}</li>`)
          .join("");

        const quoteHtml = rec.sample_quote
          ? `<div class="quote-box"><strong>Customer Evidence:</strong> “${escapeHtml(rec.sample_quote)}”</div>`
          : "";

        return `
          <article class="rec-card">
            <div class="rec-top">
              <span class="rec-theme-tag">${escapeHtml(rec.theme)}</span>
              <span class="badge ${priorityClass}">${escapeHtml(rec.priority)} Priority</span>
            </div>
            <h3 class="rec-title">${escapeHtml(rec.title)}</h3>
            <p class="rec-evidence">${escapeHtml(rec.evidence)}</p>
            ${quoteHtml}
            <ul class="rec-actions-list">${stepsHtml}</ul>
          </article>`;
      })
      .join("");
  }

  // ---------- 5. CSV & Excel Exports ----------
  function triggerExport(format) {
    if (!state.analysisId) {
      showAlert("Please analyze a dataset before exporting.", "error");
      return;
    }

    const params = new URLSearchParams({
      analysis_id: state.analysisId,
      sentiment: state.activeFilter,
      search: state.searchQuery.trim(),
    });
    const endpoint = format === "excel" ? "/api/export/excel" : "/api/export/csv";
    window.location.href = `${endpoint}?${params.toString()}`;
  }

  exportCsvBtns.forEach((btn) => {
    btn.addEventListener("click", () => triggerExport("csv"));
  });

  exportExcelBtns.forEach((btn) => {
    btn.addEventListener("click", () => triggerExport("excel"));
  });
})();

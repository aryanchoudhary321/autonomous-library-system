// Admin Management Dashboard Controller
document.addEventListener("DOMContentLoaded", () => {
  // DOM References
  const addBookForm = document.getElementById("add-book-form");
  const addBookBtn = document.getElementById("add-book-btn");
  const inventoryTbody = document.getElementById("inventory-table-body");
  const issuedAccordionContainer = document.getElementById("issued-accordion-container") || document.getElementById("issued-table-body");
  const forecastTbody = document.getElementById("forecast-table-body");
  const forecastTargetMonth = document.getElementById("forecast-target-month");
  const inventorySearch = document.getElementById("inventory-search");
  const refreshAllBtn = document.getElementById("refresh-all-btn");
  const toastContainer = document.getElementById("toast-container");

  // Stat Elements
  const statTotalTitles = document.getElementById("stat-total-titles");
  const statAvailableCopies = document.getElementById("stat-available-copies");
  const statActiveIssued = document.getElementById("stat-active-issued");

  // In-memory cache for search filtering and accordion state
  let allBooks = [];
  let allIssuedRecords = [];
  const expandedStudentEmails = new Set();

  // Toast Notification Helper
  function showToast(message, type = "success") {
    if (!toastContainer) return;
    const toast = document.createElement("div");
    toast.className = `toast toast-${type}`;
    toast.innerHTML = `
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        ${type === "success" 
          ? '<polyline points="20 6 9 17 4 12"></polyline>' 
          : '<circle cx="12" cy="12" r="10"></circle><line x1="12" y1="8" x2="12" y2="12"></line><line x1="12" y1="16" x2="12.01" y2="16"></line>'}
      </svg>
      <span>${message}</span>
    `;
    toastContainer.appendChild(toast);
    setTimeout(() => {
      toast.style.opacity = "0";
      toast.style.transform = "translateX(20px)";
      toast.style.transition = "all 0.3s ease";
      setTimeout(() => toast.remove(), 300);
    }, 3500);
  }

  // ==========================================
  // FETCH & RENDER BOOK INVENTORY
  // ==========================================
  async function loadBooks() {
    try {
      const response = await fetch("/api/books");
      const data = await response.json();
      allBooks = Array.isArray(data) ? data : (data.books || []);
      renderInventoryTable(allBooks);
      updateStats();
    } catch (err) {
      console.error("Error fetching books:", err);
      inventoryTbody.innerHTML = `
        <tr>
          <td colspan="7" class="table-empty-state" style="color: var(--danger);">
            Failed to load books. Please check network or backend connection.
          </td>
        </tr>
      `;
    }
  }

  function renderInventoryTable(books) {
    if (!books || books.length === 0) {
      inventoryTbody.innerHTML = `
        <tr>
          <td colspan="8" class="table-empty-state">
            No books found in the library catalog. Add one above!
          </td>
        </tr>
      `;
      return;
    }

    inventoryTbody.innerHTML = books.map(book => {
      const available = Number(book.available_copies ?? 0);
      const total = Number(book.total_copies ?? 0);
      const isAvailable = available > 0;

      const badgeHtml = isAvailable
        ? `<span class="badge badge-success">Available</span>`
        : `<span class="badge badge-danger">Out of Stock</span>`;

      return `
        <tr data-id="${book.id || ''}">
          <td style="font-weight: 600; color: var(--text-main);">${escapeHtml(book.title || 'Untitled')}</td>
          <td>${escapeHtml(book.author || 'Unknown')}</td>
          <td><code>${escapeHtml(book.isbn || '—')}</code></td>
          <td><code>${escapeHtml(book.rfid_tag || '—')}</code></td>
          <td style="text-align: center; font-weight: 600;">${total}</td>
          <td style="text-align: center; font-weight: 700; color: ${isAvailable ? 'var(--success)' : 'var(--danger)'};">
            ${available}
          </td>
          <td style="text-align: center;">${badgeHtml}</td>
          <td style="text-align: center;">
            <button 
              type="button" 
              class="btn btn-sm btn-danger delete-book-btn"
              data-book-id="${book.id || ''}"
              data-book-title="${escapeHtml(book.title || 'Untitled')}"
            >
              Delete
            </button>
          </td>
        </tr>
      `;
    }).join("");

    // Attach listeners to Delete buttons
    document.querySelectorAll(".delete-book-btn").forEach(btn => {
      btn.addEventListener("click", handleDeleteBook);
    });
  }

  // ==========================================
  // ACTION: DELETE BOOK
  // ==========================================
  async function handleDeleteBook(e) {
    const btn = e.currentTarget;
    const bookId = btn.getAttribute("data-book-id");
    const bookTitle = btn.getAttribute("data-book-title") || "this book";

    if (!bookId) return;

    if (!confirm(`Are you sure you want to delete "${bookTitle}"?`)) {
      return;
    }

    btn.disabled = true;
    btn.textContent = "Deleting...";

    try {
      const response = await fetch(`/api/books/${encodeURIComponent(bookId)}`, {
        method: "DELETE"
      });

      const data = await response.json();

      if (response.ok && data.success) {
        showToast(data.message || `Book deleted successfully.`, "success");
        await Promise.all([loadBooks(), loadIssuedRecords(), loadDemandForecast()]);
      } else {
        showToast(data.message || "Failed to delete book.", "error");
        btn.disabled = false;
        btn.textContent = "Delete";
      }
    } catch (err) {
      console.error("Error deleting book:", err);
      showToast("Network error while deleting book.", "error");
      btn.disabled = false;
      btn.textContent = "Delete";
    }
  }

  // ==========================================
  // FETCH & RENDER ACTIVE ISSUED RECORDS (GROUPED ACCORDION)
  // ==========================================
  async function loadIssuedRecords() {
    try {
      const response = await fetch("/api/admin/records");
      const data = await response.json();
      allIssuedRecords = Array.isArray(data) ? data : (data.records || []);
      renderIssuedAccordion(allIssuedRecords);
      updateStats();
    } catch (err) {
      console.error("Error fetching issued records:", err);
      if (issuedAccordionContainer) {
        issuedAccordionContainer.innerHTML = `
          <div class="table-empty-state" style="color: var(--danger);">
            Failed to load active issued records.
          </div>
        `;
      }
    }
  }

  function renderIssuedAccordion(records) {
    if (!issuedAccordionContainer) return;

    if (!records || records.length === 0) {
      expandedStudentEmails.clear();
      issuedAccordionContainer.innerHTML = `
        <div class="table-empty-state">
          <svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" style="margin: 0 auto 0.75rem; display: block; color: #94a3b8;">
            <circle cx="12" cy="12" r="10"></circle>
            <polyline points="12 6 12 12 14 14"></polyline>
          </svg>
          <p style="font-weight: 500; font-size: 0.95rem; color: var(--text-muted); margin-bottom: 0;">
            No active issued books right now. All borrowed books are returned!
          </p>
        </div>
      `;
      return;
    }

    // 1. Group records by student_email
    const studentGroups = {};
    for (const record of records) {
      const email = (record.student_email || "Unknown Student").trim();
      if (!studentGroups[email]) {
        studentGroups[email] = [];
      }
      studentGroups[email].push(record);
    }

    // Clean up any email in expandedStudentEmails that no longer has active loans
    for (const email of Array.from(expandedStudentEmails)) {
      if (!studentGroups[email]) {
        expandedStudentEmails.delete(email);
      }
    }

    const studentEmails = Object.keys(studentGroups).sort();

    issuedAccordionContainer.innerHTML = studentEmails.map(email => {
      const loans = studentGroups[email];
      const loanCount = loans.length;
      const isOpen = expandedStudentEmails.has(email);

      // Total pending fine for this student
      const totalFine = loans.reduce((sum, r) => sum + (Number(r.fine_amount) || 0), 0);
      const fineBadge = totalFine > 0
        ? `<span class="badge badge-danger">Fine: ₹${totalFine}</span>`
        : `<span class="badge badge-success">Fine: ₹0</span>`;

      // Highest risk badge across this student's loans
      const riskWeight = { "High": 3, "Medium": 2, "Low": 1 };
      let highestRisk = "Low";
      let highestScore = 0;

      loans.forEach(loan => {
        const level = loan.risk_level || "Low";
        const score = Number(loan.risk_score) || 0;
        if (score > highestScore) highestScore = score;
        if ((riskWeight[level] || 1) > (riskWeight[highestRisk] || 1)) {
          highestRisk = level;
        }
      });

      let highestRiskClass = "badge-risk-low";
      if (highestRisk === "High") {
        highestRiskClass = "badge-risk-high";
      } else if (highestRisk === "Medium") {
        highestRiskClass = "badge-risk-medium";
      }

      const highestRiskBadge = `<span class="badge ${highestRiskClass}" title="Highest Estimated Overdue Risk: ${highestScore}%">Highest Risk: ${highestRisk}</span>`;

      // Render nested table rows for this student's books
      const rowsHtml = loans.map(record => {
        const fine = Number(record.fine_amount || 0);
        const overdue = Number(record.overdue_days || 0);
        const bookFineBadge = fine > 0
          ? `<span class="badge badge-danger" title="${overdue} days overdue">₹${fine} (${overdue}d)</span>`
          : `<span class="badge badge-success">₹0</span>`;

        const riskLevel = record.risk_level || "Low";
        const riskScore = record.risk_score !== undefined ? `${record.risk_score}%` : "";
        let itemRiskClass = "badge-risk-low";
        if (riskLevel === "High") {
          itemRiskClass = "badge-risk-high";
        } else if (riskLevel === "Medium") {
          itemRiskClass = "badge-risk-medium";
        }
        const riskBadge = `<span class="badge ${itemRiskClass}" title="Estimated Overdue Risk: ${riskScore}">${riskLevel} (${riskScore})</span>`;

        return `
          <tr>
            <td style="font-weight: 600; color: var(--text-main);">${escapeHtml(record.book_title || 'Untitled')}</td>
            <td>${escapeHtml(record.issue_date || '—')}</td>
            <td>${escapeHtml(record.due_date || '—')}</td>
            <td style="text-align: center;">${bookFineBadge}</td>
            <td style="text-align: center;">${riskBadge}</td>
            <td style="text-align: center;">
              <button 
                type="button" 
                class="btn btn-sm btn-action-return checkout-return-btn"
                data-record-id="${record.id}"
                data-book-id="${record.book_id || ''}"
                data-student-email="${escapeHtml(email)}"
              >
                Checkout / Return Book
              </button>
            </td>
          </tr>
        `;
      }).join("");

      return `
        <div class="accordion-item ${isOpen ? 'is-open' : ''}" data-student-email="${escapeHtml(email)}">
          <div class="accordion-header" role="button" tabindex="0" aria-expanded="${isOpen ? 'true' : 'false'}">
            <div class="accordion-student-info">
              <span class="accordion-avatar-icon">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                  <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"></path>
                  <circle cx="12" cy="7" r="4"></circle>
                </svg>
              </span>
              <span class="accordion-student-email">${escapeHtml(email)}</span>
            </div>
            <div class="accordion-meta-group">
              <span class="badge badge-student">${loanCount} Active Book${loanCount === 1 ? '' : 's'}</span>
              ${fineBadge}
              ${highestRiskBadge}
              <span class="accordion-chevron">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                  <polyline points="6 9 12 15 18 9"></polyline>
                </svg>
              </span>
            </div>
          </div>
          <div class="accordion-collapse">
            <div class="accordion-body">
              <div class="table-responsive">
                <table class="custom-table nested-table">
                  <thead>
                    <tr>
                      <th>Book Title</th>
                      <th>Issue Date</th>
                      <th>Due Date</th>
                      <th style="text-align: center;">Fine (₹)</th>
                      <th style="text-align: center;">Return Risk</th>
                      <th style="text-align: center;">Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    ${rowsHtml}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </div>
      `;
    }).join("");

    // Attach listeners to Accordion Headers for smooth toggle
    document.querySelectorAll(".accordion-header").forEach(header => {
      header.addEventListener("click", (e) => {
        if (e.target.closest("button") || e.target.closest("a")) return;
        const item = header.closest(".accordion-item");
        if (!item) return;
        const email = item.getAttribute("data-student-email");
        const isCurrentlyOpen = item.classList.contains("is-open");

        if (isCurrentlyOpen) {
          item.classList.remove("is-open");
          header.setAttribute("aria-expanded", "false");
          if (email) expandedStudentEmails.delete(email);
        } else {
          item.classList.add("is-open");
          header.setAttribute("aria-expanded", "true");
          if (email) expandedStudentEmails.add(email);
        }
      });

      // Keyboard accessibility (Enter or Space toggles)
      header.addEventListener("keydown", (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          header.click();
        }
      });
    });

    // Attach listeners to Return buttons
    document.querySelectorAll(".checkout-return-btn").forEach(btn => {
      btn.addEventListener("click", handleReturnBook);
    });
  }

  // ==========================================
  // ACTION: RETURN BOOK / CLEARANCE
  // ==========================================
  async function handleReturnBook(e) {
    e.stopPropagation();
    const btn = e.currentTarget;
    const recordId = btn.getAttribute("data-record-id");
    const bookId = btn.getAttribute("data-book-id");
    const studentEmail = btn.getAttribute("data-student-email");

    if (!recordId) return;

    // Keep this student's accordion open after return
    if (studentEmail) {
      expandedStudentEmails.add(studentEmail);
    }

    btn.disabled = true;
    btn.textContent = "Returning...";

    try {
      const response = await fetch("/api/admin/checkout-return", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          record_id: recordId,
          book_id: bookId
        })
      });

      const data = await response.json();

      if (response.ok && data.success) {
        showToast("Book returned and inventory updated successfully!", "success");
        // Immediately refresh all tables
        await Promise.all([loadBooks(), loadIssuedRecords(), loadDemandForecast()]);
      } else {
        showToast(data.message || "Failed to return book.", "error");
        btn.disabled = false;
        btn.textContent = "Checkout / Return Book";
      }
    } catch (err) {
      console.error("Error returning book:", err);
      showToast("Network error while returning book.", "error");
      btn.disabled = false;
      btn.textContent = "Checkout / Return Book";
    }
  }

  // ==========================================
  // ACTION: ADD NEW BOOK
  // ==========================================
  if (addBookForm) {
    addBookForm.addEventListener("submit", async (e) => {
      e.preventDefault();

      const title = document.getElementById("book-title").value.trim();
      const author = document.getElementById("book-author").value.trim();
      const isbn = document.getElementById("book-isbn").value.trim();
      const rfidTag = document.getElementById("book-rfid").value.trim();
      const totalCopies = parseInt(document.getElementById("book-copies").value, 10) || 1;

      if (!title || !author) {
        showToast("Please provide both book title and author.", "error");
        return;
      }

      addBookBtn.disabled = true;
      addBookBtn.classList.add("loading");

      try {
        const response = await fetch("/api/books", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            title: title,
            author: author,
            isbn: isbn,
            rfid_tag: rfidTag,
            total_copies: totalCopies
          })
        });

        const data = await response.json();

        if (response.ok && data.success) {
          showToast(`"${title}" added to inventory!`, "success");
          addBookForm.reset();
          document.getElementById("book-copies").value = "5";
          // Immediately reload books and forecast
          await Promise.all([loadBooks(), loadDemandForecast()]);
        } else {
          showToast(data.message || "Failed to add book.", "error");
        }
      } catch (err) {
        console.error("Error adding book:", err);
        showToast("Network error while adding book.", "error");
      } finally {
        addBookBtn.disabled = false;
        addBookBtn.classList.remove("loading");
      }
    });
  }

  // ==========================================
  // INVENTORY SEARCH FILTER
  // ==========================================
  if (inventorySearch) {
    inventorySearch.addEventListener("input", (e) => {
      const q = e.target.value.toLowerCase().trim();
      if (!q) {
        renderInventoryTable(allBooks);
        return;
      }

      const filtered = allBooks.filter(b => 
        (b.title && b.title.toLowerCase().includes(q)) ||
        (b.author && b.author.toLowerCase().includes(q)) ||
        (b.isbn && b.isbn.toLowerCase().includes(q)) ||
        (b.rfid_tag && b.rfid_tag.toLowerCase().includes(q))
      );
      renderInventoryTable(filtered);
    });
  }

  // ==========================================
  // FETCH & RENDER AI INVENTORY DEMAND FORECAST
  // ==========================================
  async function loadDemandForecast() {
    if (!forecastTbody) return;
    try {
      const response = await fetch("/api/admin/demand-forecast");
      const data = await response.json();
      const items = Array.isArray(data) ? data : (data.forecast || []);
      renderForecastTable(items);
    } catch (err) {
      console.error("Error fetching demand forecast:", err);
      forecastTbody.innerHTML = `
        <tr>
          <td colspan="4" class="table-empty-state" style="color: var(--danger);">
            Failed to load AI demand forecast.
          </td>
        </tr>
      `;
    }
  }

  function renderForecastTable(items) {
    if (!forecastTbody) return;
    if (!items || items.length === 0) {
      forecastTbody.innerHTML = `
        <tr>
          <td colspan="4" class="table-empty-state">
            No demand forecast data available.
          </td>
        </tr>
      `;
      return;
    }

    if (items[0] && items[0].target_month_name && forecastTargetMonth) {
      forecastTargetMonth.textContent = `Forecast for ${items[0].target_month_name}`;
    }

    forecastTbody.innerHTML = items.map(item => {
      const category = escapeHtml(item.category || "General");
      const totalCopies = Number(item.current_total_copies || 0);
      const availCopies = Number(item.current_available_copies || 0);
      const predictedDemand = Number(item.predicted_demand || 0).toFixed(1);
      const recommendedOrder = Number(item.recommended_order || 0);

      const orderBadge = recommendedOrder > 0
        ? `<span class="badge badge-procure-alert">+${recommendedOrder} Copies Needed</span>`
        : `<span class="badge badge-success">Stock Adequate (0)</span>`;

      return `
        <tr>
          <td style="font-weight: 600; color: var(--text-main);">
            ${category}
          </td>
          <td style="text-align: center; font-weight: 600;">
            ${totalCopies} <span style="font-size: 0.8rem; color: var(--text-muted); font-weight: 400;">(${availCopies} avail)</span>
          </td>
          <td style="text-align: center; font-weight: 700; color: #2563eb;">
            ${predictedDemand} <span style="font-size: 0.8rem; font-weight: 400; color: var(--text-muted);">borrows</span>
          </td>
          <td style="text-align: center;">
            ${orderBadge}
          </td>
        </tr>
      `;
    }).join("");
  }

  // ==========================================
  // STATS COUNTER UPDATE
  // ==========================================
  function updateStats() {
    if (statTotalTitles) statTotalTitles.textContent = allBooks.length;
    if (statAvailableCopies) {
      const totalAvail = allBooks.reduce((sum, b) => sum + (Number(b.available_copies) || 0), 0);
      statAvailableCopies.textContent = totalAvail;
    }
    if (statActiveIssued) statActiveIssued.textContent = allIssuedRecords.length;
  }

  // Manual refresh button
  if (refreshAllBtn) {
    refreshAllBtn.addEventListener("click", async () => {
      refreshAllBtn.disabled = true;
      await Promise.all([loadBooks(), loadIssuedRecords(), loadDemandForecast()]);
      showToast("Dashboard synchronized with Firebase Firestore.", "success");
      refreshAllBtn.disabled = false;
    });
  }

  // Utility to escape HTML and prevent XSS
  function escapeHtml(str) {
    if (str === null || str === undefined) return "";
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#039;");
  }

  // Initial Data Load
  Promise.all([loadBooks(), loadIssuedRecords(), loadDemandForecast()]);
});

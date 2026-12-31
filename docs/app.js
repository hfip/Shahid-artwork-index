const TYPE_LABELS = {
  SERIES: "مسلسل",
  PROGRAM: "برنامج",
  MOVIE: "فيلم",
};

const PAGE_SIZE = 48;

const state = {
  titles: [],
  updates: [],
  stats: {},
  recentIds: new Set(),
  details: {},
  visibleCount: PAGE_SIZE,
  activeModalId: null,
};

const SEARCH_DEBOUNCE_MS = 200;
let searchTimer = null;

const els = {
  statsGrid: document.getElementById("statsGrid"),
  catalogGrid: document.getElementById("catalogGrid"),
  updatesList: document.getElementById("updatesList"),
  searchInput: document.getElementById("searchInput"),
  typeFilter: document.getElementById("typeFilter"),
  originalFilter: document.getElementById("originalFilter"),
  artFilter: document.getElementById("artFilter"),
  recentFilter: document.getElementById("recentFilter"),
  tmdbFilter: document.getElementById("tmdbFilter"),
  genreFilter: document.getElementById("genreFilter"),
  dialectFilter: document.getElementById("dialectFilter"),
  sortFilter: document.getElementById("sortFilter"),
  resultCount: document.getElementById("resultCount"),
  modeBanner: document.getElementById("modeBanner"),
  modal: document.getElementById("detailModal"),
  modalBody: document.getElementById("modalBody"),
  loadMoreBtn: document.getElementById("loadMoreBtn"),
};

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function safeHttpUrl(value) {
  const url = String(value ?? "").trim();
  return /^https?:\/\//i.test(url) ? url : "";
}

function normalizeSearchText(value) {
  return String(value ?? "")
    .toLowerCase()
    .normalize("NFKC")
    .replace(/[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED]/g, "")
    .replace(/\u0640/g, "")
    .replace(/[أإآٱ]/g, "ا")
    .replace(/ة/g, "ه")
    .replace(/ى/g, "ي")
    .replace(/ؤ/g, "و")
    .replace(/ئ/g, "ي")
    .replace(/\s+/g, " ")
    .trim();
}

function catalogSearchText(item) {
  return normalizeSearchText(
    [item.title_ar, item.title_en, item.id, item.tmdb_id, item.year, item.dialect, ...(item.genres || [])]
      .filter(Boolean)
      .join(" ")
  );
}

async function loadJson(path, cache = "no-store") {
  const response = await fetch(path, { cache });
  if (!response.ok) throw new Error(`تعذر تحميل ${path}`);
  return response.json();
}

function formatDate(value) {
  if (!value) return "غير معروف";
  try {
    return new Intl.DateTimeFormat("ar-SA", {
      dateStyle: "medium",
      timeStyle: "short",
    }).format(new Date(value));
  } catch {
    return value;
  }
}

function titleOf(item) {
  return item.title_ar || item.title_en || "بدون عنوان";
}

function fillSelect(select, values) {
  const current = select.value;
  const first = select.querySelector("option");
  select.innerHTML = "";
  select.appendChild(first);
  [...values].sort((a, b) => a.localeCompare(b, "ar")).forEach((value) => {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = value;
    select.appendChild(option);
  });
  if ([...select.options].some((option) => option.value === current)) {
    select.value = current;
  }
}

function renderStats() {
  const stats = state.stats || {};
  const cards = [
    ["إجمالي العناوين", stats.total_titles ?? 0],
    ["مسلسلات / برامج / أفلام", `${stats.series ?? 0} / ${stats.programs ?? 0} / ${stats.movies ?? 0}`],
    ["الحلقات", stats.episodes ?? 0],
    ["أعمال شاهد الأصلية", stats.shahid_originals ?? 0],
    ["تغطية البوستر", `${stats.poster_coverage ?? 0} (${stats.poster_coverage_pct ?? 0}%)`],
    ["تغطية الشعار", `${stats.logo_coverage ?? 0} (${stats.logo_coverage_pct ?? 0}%)`],
    ["تغطية الخلفية", `${stats.backdrop_coverage ?? 0} (${stats.backdrop_coverage_pct ?? 0}%)`],
    ["مطابقات TMDB", stats.tmdb_enabled ? (stats.tmdb_matched ?? 0) : "غير مفعّل"],
  ];
  els.statsGrid.innerHTML = cards
    .map(([label, value]) => `<article class="stat"><span>${escapeHtml(label)}</span><strong>${escapeHtml(value)}</strong></article>`)
    .join("");
  const mode = stats.tmdb_enabled
    ? "مطابقة TMDB مفعّلة لهذا الفهرس."
    : "الفهرس يعمل من بيانات شاهد العامة. مطابقة TMDB اختيارية بعد إضافة المفتاح.";
  els.modeBanner.textContent = `${mode} آخر تحديث: ${formatDate(stats.last_updated)}`;
}

function matchesSearch(item, query) {
  if (!query) return true;
  const hay = item._search || catalogSearchText(item);
  return hay.includes(query);
}

function filteredTitles() {
  const query = normalizeSearchText(els.searchInput.value);
  const type = els.typeFilter.value;
  const original = els.originalFilter.value;
  const art = els.artFilter.value;
  const recent = els.recentFilter.value;
  const tmdb = els.tmdbFilter.value;
  const genre = els.genreFilter.value;
  const dialect = els.dialectFilter.value;
  const sort = els.sortFilter.value;

  const items = state.titles.filter((item) => {
    if (!matchesSearch(item, query)) return false;
    if (type !== "all" && item.type !== type) return false;
    if (original === "yes" && !item.shahid_original) return false;
    if (original === "no" && item.shahid_original) return false;
    if (art === "poster" && !item.has_poster) return false;
    if (art === "logo" && !item.has_logo) return false;
    if (art === "backdrop" && !item.has_backdrop) return false;
    if (art === "missing" && item.artwork_complete) return false;
    if (recent === "recent" && !(item.recent || state.recentIds.has(item.id))) return false;
    if (tmdb === "matched" && !item.tmdb_matched) return false;
    if (tmdb === "unmatched" && item.tmdb_matched) return false;
    if (genre !== "all" && !(item.genres || []).includes(genre)) return false;
    if (dialect !== "all" && item.dialect !== dialect) return false;
    return true;
  });

  items.sort((a, b) => {
    if (sort === "year_desc") return (b.year || 0) - (a.year || 0);
    if (sort === "year_asc") return (a.year || 9999) - (b.year || 9999);
    if (sort === "recent") return String(b.first_seen || "").localeCompare(String(a.first_seen || ""));
    if (sort === "episodes") return (b.episode_count || 0) - (a.episode_count || 0);
    return titleOf(a).localeCompare(titleOf(b), "ar");
  });
  return items;
}

function badge(text, kind) {
  return `<span class="badge ${kind}">${escapeHtml(text)}</span>`;
}

function renderCatalog() {
  const items = filteredTitles();
  const visible = items.slice(0, state.visibleCount);
  els.resultCount.textContent = `${items.length} نتيجة`;
  if (!items.length) {
    els.catalogGrid.innerHTML = `<p class="empty">لا توجد نتائج مطابقة للبحث أو التصفية الحالية.</p>`;
    if (els.loadMoreBtn) els.loadMoreBtn.hidden = true;
    return;
  }
  els.catalogGrid.innerHTML = visible
    .map((item) => {
      const posterUrl = safeHttpUrl(item.poster);
      const logoUrl = safeHttpUrl(item.logo_png);
      const poster = posterUrl
        ? `<img class="poster-img" src="${escapeHtml(posterUrl)}" alt="بوستر ${escapeHtml(titleOf(item))}" loading="lazy" decoding="async" />`
        : "";
      return `
        <button class="card" type="button" data-id="${escapeHtml(item.id)}">
          <div class="poster">
            ${poster}
            <div class="badges">
              ${badge(TYPE_LABELS[item.type] || item.type, "warn")}
              ${item.shahid_original ? badge("أصلي", "ok") : ""}
              ${item.has_poster ? badge("بوستر", "ok") : badge("بدون بوستر", "miss")}
              ${item.has_logo ? badge("Logo", "ok") : badge("بدون Logo", "miss")}
              ${item.available === false ? badge("غير متاح", "miss") : ""}
            </div>
          </div>
          <div class="card-body">
            <h3>${escapeHtml(titleOf(item))}</h3>
            <div class="meta">${escapeHtml(item.title_en || "")} ${item.year ? "· " + escapeHtml(item.year) : ""}</div>
            <div class="meta">${escapeHtml(item.dialect || "")}${item.episode_count ? " · " + escapeHtml(item.episode_count) + " حلقة" : ""}</div>
            <div class="logo-row">${logoUrl ? `<img src="${escapeHtml(logoUrl)}" alt="شعار ${escapeHtml(titleOf(item))}" loading="lazy" decoding="async" />` : "<span class='meta'>لا يوجد شعار</span>"}</div>
          </div>
        </button>
      `;
    })
    .join("");
  if (els.loadMoreBtn) {
    const remaining = items.length - visible.length;
    els.loadMoreBtn.hidden = remaining <= 0;
    els.loadMoreBtn.textContent = remaining > 0 ? `عرض المزيد (${remaining})` : "عرض المزيد";
  }
}

function resetVisibleAndRender() {
  state.visibleCount = PAGE_SIZE;
  renderCatalog();
}

function renderUpdates() {
  if (!state.updates.length) {
    els.updatesList.innerHTML = `<li class="update">لا توجد تحديثات بعد.</li>`;
    return;
  }
  els.updatesList.innerHTML = state.updates
    .slice(0, 30)
    .map(
      (item) => `
      <li class="update">
        <strong>${escapeHtml(item.title_ar || item.title_en || item.id)}</strong>
        <div class="meta">${escapeHtml(item.message_ar || item.kind)} · ${escapeHtml(formatDate(item.detected_at))}</div>
      </li>`
    )
    .join("");
}

function assetBlock(label, url, previewHtml) {
  const safeUrl = safeHttpUrl(url);
  if (!safeUrl) {
    return `<div class="asset-block"><strong>${escapeHtml(label)}</strong><p class="meta">غير متوفر</p></div>`;
  }
  return `
    <div class="asset-block">
      <strong>${escapeHtml(label)}</strong>
      ${previewHtml}
      <div class="asset-actions">
        <button type="button" class="action-btn" data-copy="${escapeHtml(safeUrl)}">نسخ الرابط</button>
        <a class="action-btn" href="${escapeHtml(safeUrl)}" target="_blank" rel="noreferrer">فتح الدقة الكاملة</a>
      </div>
      <p class="meta">${escapeHtml(safeUrl)}</p>
    </div>
  `;
}

function externalLink(url, label) {
  const safeUrl = safeHttpUrl(url);
  if (!safeUrl) return "";
  return `<a class="action-btn" href="${escapeHtml(safeUrl)}" target="_blank" rel="noreferrer">${escapeHtml(label)}</a>`;
}

function peopleLine(people, role) {
  const names = (people || [])
    .filter((person) => person.role === role)
    .map((person) => person.name_ar || person.name_en)
    .filter(Boolean);
  return names.length ? names.join("، ") : "—";
}

async function loadTitleDetails(id) {
  const key = Number(id);
  if (state.details[key]) return state.details[key];
  try {
    const details = await loadJson(`data/titles/${key}.json`, "no-cache");
    state.details[key] = details;
    return details;
  } catch {
    return state.titles.find((item) => Number(item.id) === key) || {};
  }
}

async function openModal(id) {
  const numericId = Number(id);
  const item = state.titles.find((entry) => Number(entry.id) === numericId);
  if (!item) return;
  state.activeModalId = numericId;
  els.modalBody.innerHTML = `<p class="meta">جاري تحميل التفاصيل…</p>`;
  els.modal.showModal();
  const details = await loadTitleDetails(numericId);
  if (state.activeModalId !== numericId) return;
  const seasons = details.seasons || item.seasons || [];
  const seasonsHtml = seasons.length
    ? seasons
        .map((season) => {
          const episodes = season.episodes || [];
          const episodeHtml = episodes.length
            ? `<div class="episodes">${episodes
                .map(
                  (episode) => `
                    <div class="episode">
                      <strong>${escapeHtml(episode.title_ar || ("الحلقة " + (episode.number ?? "")))}</strong>
                      <div class="meta">الموسم ${escapeHtml(season.season_number || "")} · حلقة ${escapeHtml(episode.number ?? "—")}${episode.duration ? " · " + escapeHtml(episode.duration) + " ث" : ""}</div>
                      ${safeHttpUrl(episode.url) ? `<a href="${escapeHtml(safeHttpUrl(episode.url))}" target="_blank" rel="noreferrer">مشاهدة على شاهد</a>` : ""}
                    </div>`
                )
                .join("")}</div>`
            : `<p class="meta">${escapeHtml(season.episode_count || 0)} حلقة</p>`;
          return `<h3 class="season-title">الموسم ${escapeHtml(season.season_number || "")} ${escapeHtml(season.title_ar || "")}</h3>${episodeHtml}`;
        })
        .join("")
    : `<p class="meta">${item.type === "MOVIE" ? "هذا عنوان فيلم بلا مواسم." : "لا توجد مواسم مفهرسة بعد."}</p>`;

  const posterUrl = safeHttpUrl(item.poster);
  const logoUrl = safeHttpUrl(item.logo_png || item.logo);
  const backdropUrl = safeHttpUrl(item.backdrop);
  els.modalBody.innerHTML = `
    <div class="detail-hero">
      ${posterUrl ? `<img class="detail-poster" src="${escapeHtml(posterUrl)}" alt="بوستر ${escapeHtml(titleOf(item))}" />` : `<div class="detail-poster"></div>`}
      <div>
        <h2>${escapeHtml(titleOf(item))}</h2>
        <p class="meta">${escapeHtml(item.title_en || "")} ${item.year ? "· " + escapeHtml(item.year) : ""} · ${escapeHtml(TYPE_LABELS[item.type] || item.type)}</p>
        <p>${escapeHtml(details.description_ar || "لا يوجد وصف.")}</p>
        <div class="meta-grid">
          <div><strong>اللهجة</strong><div class="meta">${escapeHtml(item.dialect || "—")}</div></div>
          <div><strong>التصنيف</strong><div class="meta">${escapeHtml((item.genres || []).join("، ") || "—")}</div></div>
          <div><strong>طاقم العمل</strong><div class="meta">${escapeHtml(peopleLine(details.people, "cast"))}</div></div>
          <div><strong>الإخراج / التقديم</strong><div class="meta">${escapeHtml(peopleLine(details.people, "director"))} / ${escapeHtml(peopleLine(details.people, "presenter"))}</div></div>
          <div><strong>شاهد الأصلية</strong><div class="meta">${item.shahid_original ? "نعم" : "لا"}</div></div>
          <div><strong>محتوى صريح</strong><div class="meta">${item.explicit_content ? "18+" : "لا"}</div></div>
        </div>
        <div class="asset-actions">
          ${externalLink(item.shahid_url, "صفحة شاهد")}
          ${externalLink(item.tmdb_url, "TMDB")}
        </div>
      </div>
    </div>
    ${assetBlock("البوستر العمودي", posterUrl, "")}
    ${assetBlock("الشعار الشفاف", logoUrl, logoUrl ? `<div class="logo-row logo-row-lg"><img src="${escapeHtml(logoUrl)}" alt="" /></div>` : "")}
    ${assetBlock("الخلفية الأفقية", backdropUrl, backdropUrl ? `<div class="backdrop-box"><img src="${escapeHtml(backdropUrl)}" alt="" /></div>` : "")}
    <div class="asset-block">
      <strong>المواسم والحلقات</strong>
      ${seasonsHtml}
    </div>
  `;
}

function renderAll() {
  renderStats();
  renderCatalog();
  renderUpdates();
}

async function boot() {
  try {
    const [catalog, stats, recent] = await Promise.all([
      loadJson("data/catalog.json", "no-cache"),
      loadJson("data/stats.json"),
      loadJson("data/recent.json"),
    ]);
    state.titles = (catalog.titles || []).map((item) => {
      item._search = catalogSearchText(item);
      return item;
    });
    state.stats = stats || {};
    state.updates = recent.items || recent.updates || [];
    state.recentIds = new Set(
      state.updates.filter((item) => item.kind === "title").map((item) => item.id).filter(Boolean)
    );
    fillSelect(
      els.genreFilter,
      new Set(state.titles.flatMap((item) => item.genres || []).filter(Boolean))
    );
    fillSelect(
      els.dialectFilter,
      new Set(state.titles.map((item) => item.dialect).filter(Boolean))
    );
    renderAll();
  } catch (error) {
    els.modeBanner.textContent = error.message;
  }
}

els.catalogGrid.addEventListener("click", (event) => {
  const card = event.target.closest("[data-id]");
  if (card) openModal(card.getAttribute("data-id"));
});

els.modalBody.addEventListener("click", async (event) => {
  const button = event.target.closest("[data-copy]");
  if (!button) return;
  const value = button.getAttribute("data-copy");
  try {
    await navigator.clipboard.writeText(value);
    button.textContent = "تم النسخ";
    setTimeout(() => {
      button.textContent = "نسخ الرابط";
    }, 1200);
  } catch {
    button.textContent = "تعذر النسخ";
  }
});

els.searchInput.addEventListener("input", () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(resetVisibleAndRender, SEARCH_DEBOUNCE_MS);
});

els.modal.addEventListener("click", (event) => {
  if (event.target === els.modal) {
    els.modal.close();
  }
});

els.modal.addEventListener("close", () => {
  state.activeModalId = null;
});
[
  els.typeFilter,
  els.originalFilter,
  els.artFilter,
  els.recentFilter,
  els.tmdbFilter,
  els.genreFilter,
  els.dialectFilter,
  els.sortFilter,
].forEach((el) => el.addEventListener("change", resetVisibleAndRender));

if (els.loadMoreBtn) {
  els.loadMoreBtn.addEventListener("click", () => {
    state.visibleCount += PAGE_SIZE;
    renderCatalog();
  });
}

boot();

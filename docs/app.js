const PAGE_SIZE = 48;
const WEEK_MS = 7 * 24 * 60 * 60 * 1000;
const LANG_KEY = "shahid-index-lang";

const I18N = {
  ar: {
    pageTitle: "فهرس شاهد للأعمال الفنية",
    pageLede:
      "فهرس مفتوح لمسلسلات وبرامج وأفلام شاهد، يجمع العناوين العربية والإنجليزية والبوستر العمودي والشعار الشفاف والخلفية الأفقية، مع المواسم والحلقات.",
    loading: "جاري تحميل حالة الفهرس…",
    searchLabel: "بحث فوري بالعربية أو الإنجليزية",
    searchPlaceholder: "ابحث بالعنوان أو السنة أو الرقم",
    filters: "التصفية",
    close: "إغلاق",
    reset: "إعادة التعيين",
    apply: "عرض النتائج",
    type: "النوع",
    originals: "أعمال شاهد الأصلية",
    artwork: "الأعمال الفنية",
    added: "الإضافة",
    tmdb: "مطابقة TMDB",
    genre: "التصنيف",
    dialect: "اللهجة / البلد",
    sort: "الترتيب",
    all: "الكل",
    series: "مسلسلات",
    programs: "برامج",
    movies: "أفلام",
    originalsOnly: "أصلية فقط",
    notOriginal: "غير أصلية",
    poster: "بوستر",
    logo: "Logo شفاف",
    backdrop: "خلفية",
    missingArt: "ناقص صور",
    recentlyAdded: "أُضيف حديثاً",
    tmdbMatched: "مطابق",
    tmdbUnmatched: "غير موجود على TMDB",
    tmdbMissingTitle: "بدون عنوان عربي",
    tmdbMissingOverview: "بدون وصف عربي",
    tmdbMissingPoster: "بدون بوستر عربي",
    allGenres: "كل التصنيفات",
    sortNewest: "الأحدث إضافة",
    sortTitle: "العنوان",
    sortYearDesc: "الأحدث سنة",
    sortYearAsc: "الأقدم سنة",
    sortEpisodes: "عدد الحلقات",
    weekTitle: "جديد هذا الأسبوع",
    weekLede: "عناوين أُضيفت أو صدرت خلال الأيام السبعة الأخيرة.",
    updatesTitle: "أُضيف حديثاً",
    updatesLede: "عناوين ومواسم وحلقات رُصدت في آخر تشغيل للفهرس.",
    loadMore: "عرض المزيد",
    results: (n) => `${n} نتيجة`,
    empty: "لا توجد نتائج مطابقة للبحث أو التصفية الحالية.",
    noUpdates: "لا توجد تحديثات بعد.",
    untitled: "بدون عنوان",
    unknownDate: "غير معروف",
    original: "أصلي",
    noPoster: "بدون بوستر",
    noLogo: "بدون Logo",
    unavailable: "غير متاح",
    noLogoText: "لا يوجد شعار",
    episodes: (n) => `${n} حلقة`,
    tmdbOn: "مطابقة TMDB مفعّلة لهذا الفهرس.",
    tmdbOff: "الفهرس يعمل من بيانات شاهد العامة. مطابقة TMDB اختيارية بعد إضافة المفتاح.",
    tmdbDisabledNote: "فلتر TMDB يظهر بعد إضافة TMDB_API_KEY وتشغيل المطابقة.",
    lastUpdated: "آخر تحديث",
    statsTotal: "إجمالي العناوين",
    statsTypes: "مسلسلات / برامج / أفلام",
    statsEpisodes: "الحلقات",
    statsOriginals: "أعمال شاهد الأصلية",
    statsPoster: "تغطية البوستر",
    statsLogo: "تغطية الشعار",
    statsBackdrop: "تغطية الخلفية",
    statsTmdb: "مطابقات TMDB",
    loadingDetails: "جاري تحميل التفاصيل…",
    noDescription: "لا يوجد وصف.",
    dialectLabel: "اللهجة",
    genreLabel: "التصنيف",
    cast: "طاقم العمل",
    crew: "الإخراج / التقديم",
    shahidOriginal: "شاهد الأصلية",
    explicit: "محتوى صريح",
    yes: "نعم",
    no: "لا",
    shahidPage: "صفحة شاهد",
    posterAsset: "البوستر العمودي",
    logoAsset: "الشعار الشفاف",
    backdropAsset: "الخلفية الأفقية",
    seasons: "المواسم والحلقات",
    movieNoSeasons: "هذا عنوان فيلم بلا مواسم.",
    noSeasons: "لا توجد مواسم مفهرسة بعد.",
    season: "الموسم",
    episode: "حلقة",
    episodeFallback: "الحلقة",
    seconds: "ث",
    watch: "مشاهدة على شاهد",
    copy: "نسخ الرابط",
    copied: "تم النسخ",
    copyFailed: "تعذر النسخ",
    openFull: "فتح الدقة الكاملة",
    missing: "غير متوفر",
    loadError: (path) => `تعذر تحميل ${path}`,
    footer:
      "البيانات وصفية وروابط صور رسمية من شاهد. المشروع لا يستضيف ملفات فيديو ولا ينسخ الصور. الملفات المفتوحة:",
    langToggle: "English",
    langToggleAria: "Switch to English",
    typeMovie: "فيلم",
    typeSeries: "مسلسل",
    typeProgram: "برنامج",
    updateTitle: "عنوان جديد أُضيف إلى الفهرس",
    updateSeason: "موسم جديد",
    updateEpisode: "حلقة جديدة",
    updateUnavailable: "العنوان لم يعد ظاهراً في خرائط الموقع",
  },
  en: {
    pageTitle: "Shahid artwork and metadata index",
    pageLede:
      "An open index of Shahid series, programs, and movies, with Arabic and English titles, posters, transparent logos, backdrops, seasons, and episodes.",
    loading: "Loading catalog status…",
    searchLabel: "Search in Arabic or English",
    searchPlaceholder: "Search by title, year, or id",
    filters: "Filters",
    close: "Close",
    reset: "Reset",
    apply: "Show results",
    type: "Type",
    originals: "Shahid originals",
    artwork: "Artwork",
    added: "Added",
    tmdb: "TMDB match",
    genre: "Genre",
    dialect: "Dialect / country",
    sort: "Sort",
    all: "All",
    series: "Series",
    programs: "Programs",
    movies: "Movies",
    originalsOnly: "Originals only",
    notOriginal: "Not original",
    poster: "Poster",
    logo: "Transparent logo",
    backdrop: "Backdrop",
    missingArt: "Missing artwork",
    recentlyAdded: "Recently added",
    tmdbMatched: "Matched",
    tmdbUnmatched: "Not on TMDB",
    tmdbMissingTitle: "Missing Arabic title",
    tmdbMissingOverview: "Missing Arabic overview",
    tmdbMissingPoster: "Missing Arabic poster",
    allGenres: "All genres",
    sortNewest: "Newest first",
    sortTitle: "Title",
    sortYearDesc: "Newest year",
    sortYearAsc: "Oldest year",
    sortEpisodes: "Episode count",
    weekTitle: "New this week",
    weekLede: "Titles added or released in the last seven days.",
    updatesTitle: "Recently added",
    updatesLede: "Titles, seasons, and episodes detected in the latest index run.",
    loadMore: "Load more",
    results: (n) => `${n} results`,
    empty: "No titles match the current search or filters.",
    noUpdates: "No updates yet.",
    untitled: "Untitled",
    unknownDate: "Unknown",
    original: "Original",
    noPoster: "No poster",
    noLogo: "No logo",
    unavailable: "Unavailable",
    noLogoText: "No logo",
    episodes: (n) => `${n} episodes`,
    tmdbOn: "TMDB matching is enabled for this catalog.",
    tmdbOff: "The catalog is built from public Shahid metadata. TMDB matching is optional after a key is added.",
    tmdbDisabledNote: "The TMDB filter appears after TMDB_API_KEY is added and matching has run.",
    lastUpdated: "Last updated",
    statsTotal: "Total titles",
    statsTypes: "Series / programs / movies",
    statsEpisodes: "Episodes",
    statsOriginals: "Shahid originals",
    statsPoster: "Poster coverage",
    statsLogo: "Logo coverage",
    statsBackdrop: "Backdrop coverage",
    statsTmdb: "TMDB matches",
    loadingDetails: "Loading details…",
    noDescription: "No description.",
    dialectLabel: "Dialect",
    genreLabel: "Genres",
    cast: "Cast",
    crew: "Director / presenter",
    shahidOriginal: "Shahid original",
    explicit: "Explicit content",
    yes: "Yes",
    no: "No",
    shahidPage: "Shahid page",
    posterAsset: "Portrait poster",
    logoAsset: "Transparent logo",
    backdropAsset: "Landscape backdrop",
    seasons: "Seasons and episodes",
    movieNoSeasons: "This movie has no seasons.",
    noSeasons: "No seasons indexed yet.",
    season: "Season",
    episode: "Episode",
    episodeFallback: "Episode",
    seconds: "s",
    watch: "View on Shahid",
    copy: "Copy URL",
    copied: "Copied",
    copyFailed: "Copy failed",
    openFull: "Open full size",
    missing: "Unavailable",
    loadError: (path) => `Could not load ${path}`,
    footer:
      "This project stores metadata and official artwork reference URLs only. It does not host video files or copy images. Open files:",
    langToggle: "العربية",
    langToggleAria: "التبديل إلى العربية",
    typeMovie: "Movie",
    typeSeries: "Series",
    typeProgram: "Program",
    updateTitle: "New title added to the index",
    updateSeason: "New season",
    updateEpisode: "New episode",
    updateUnavailable: "Title is no longer listed in the sitemaps",
  },
};

const TYPE_KEYS = {
  SERIES: "typeSeries",
  PROGRAM: "typeProgram",
  MOVIE: "typeMovie",
};

const state = {
  titles: [],
  updates: [],
  stats: {},
  recentIds: new Set(),
  details: {},
  visibleCount: PAGE_SIZE,
  activeModalId: null,
  lang: "ar",
  genreMap: {},
  dialectMap: {},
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
  tmdbFilterNote: document.getElementById("tmdbFilterNote"),
  genreFilter: document.getElementById("genreFilter"),
  dialectFilter: document.getElementById("dialectFilter"),
  sortFilter: document.getElementById("sortFilter"),
  resultCount: document.getElementById("resultCount"),
  modeBanner: document.getElementById("modeBanner"),
  modal: document.getElementById("detailModal"),
  modalBody: document.getElementById("modalBody"),
  loadMoreBtn: document.getElementById("loadMoreBtn"),
  langToggle: document.getElementById("langToggle"),
  filtersToggle: document.getElementById("filtersToggle"),
  filtersPanel: document.getElementById("filtersPanel"),
  filterBadge: document.getElementById("filterBadge"),
  sheetBackdrop: document.getElementById("sheetBackdrop"),
  weekPanel: document.getElementById("weekPanel"),
  weekRow: document.getElementById("weekRow"),
  resetFiltersBtn: document.getElementById("resetFiltersBtn"),
  resetFiltersSheetBtn: document.getElementById("resetFiltersSheetBtn"),
  applyFiltersBtn: document.getElementById("applyFiltersBtn"),
  filtersCloseBtn: document.getElementById("filtersCloseBtn"),
};

function t(key, ...args) {
  const pack = I18N[state.lang] || I18N.ar;
  const value = pack[key] ?? I18N.ar[key] ?? key;
  return typeof value === "function" ? value(...args) : value;
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function bdi(value) {
  return `<bdi dir="auto">${escapeHtml(value)}</bdi>`;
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
    [
      item.title_ar,
      item.title_en,
      item.id,
      item.tmdb_id,
      item.year,
      item.dialect,
      item.dialect_en,
      ...(item.genres || []),
      ...(item.genres_en || []),
    ]
      .filter(Boolean)
      .join(" ")
  );
}

function parseDate(value) {
  if (!value) return null;
  const text = String(value).trim().replace("+0000", "+00:00");
  const date = new Date(text);
  return Number.isNaN(date.getTime()) ? null : date;
}

function isWithinLastWeek(value) {
  const date = parseDate(value);
  return Boolean(date && Date.now() - date.getTime() <= WEEK_MS && date.getTime() <= Date.now() + 2 * 24 * 60 * 60 * 1000);
}

async function loadJson(path, cache = "no-store") {
  const response = await fetch(path, { cache });
  if (!response.ok) throw new Error(t("loadError", path));
  return response.json();
}

function formatDate(value) {
  if (!value) return t("unknownDate");
  try {
    return new Intl.DateTimeFormat(state.lang === "en" ? "en-GB" : "ar-SA", {
      dateStyle: "medium",
      timeStyle: "short",
    }).format(parseDate(value) || new Date(value));
  } catch {
    return value;
  }
}

function pickText(primary, fallback) {
  const first = String(primary ?? "").trim();
  if (first) return first;
  return String(fallback ?? "").trim();
}

function titleOf(item) {
  if (state.lang === "en") return pickText(item.title_en, item.title_ar) || t("untitled");
  return pickText(item.title_ar, item.title_en) || t("untitled");
}

function altTitleOf(item) {
  if (state.lang === "en") return pickText(item.title_ar, "");
  return pickText(item.title_en, "");
}

function typeLabel(item) {
  return t(TYPE_KEYS[item.type] || "typeSeries");
}

function genresOf(item) {
  if (state.lang === "en") {
    const english = (item.genres_en || []).filter(Boolean);
    if (english.length) return english;
  }
  return (item.genres || []).filter(Boolean);
}

function dialectOf(item) {
  if (state.lang === "en") return pickText(item.dialect_en, item.dialect);
  return pickText(item.dialect, item.dialect_en);
}

function newestStamp(item) {
  return item.created_date || item.first_seen || "";
}

function normalizeSortValue(value) {
  return value === "recent" ? "newest" : value;
}

function applySortValue(value) {
  const mapped = normalizeSortValue(value);
  const allowed = [...els.sortFilter.options].map((option) => option.value);
  els.sortFilter.value = allowed.includes(mapped) ? mapped : "newest";
}

function requestedSortValue() {
  try {
    const params = new URLSearchParams(window.location.search);
    const fromUrl = params.get("sort");
    if (fromUrl) return fromUrl;
  } catch {
    /* ignore malformed URLs */
  }
  try {
    const stored = localStorage.getItem("shahid-index-sort");
    if (stored) return stored;
  } catch {
    /* ignore quota / private mode */
  }
  return els.sortFilter.value || "newest";
}

function fillSelect(select, values, labelFor) {
  const current = select.value;
  const first = select.querySelector("option");
  select.innerHTML = "";
  select.appendChild(first);
  [...values]
    .sort((a, b) => String(labelFor ? labelFor(a) : a).localeCompare(String(labelFor ? labelFor(b) : b), state.lang === "en" ? "en" : "ar"))
    .forEach((value) => {
      const option = document.createElement("option");
      option.value = value;
      option.textContent = labelFor ? labelFor(value) : value;
      option.setAttribute("dir", "auto");
      select.appendChild(option);
    });
  if ([...select.options].some((option) => option.value === current)) {
    select.value = current;
  }
}

function setOptionLabels() {
  const maps = [
    [els.typeFilter, { all: "all", SERIES: "series", PROGRAM: "programs", MOVIE: "movies" }],
    [els.originalFilter, { all: "all", yes: "originalsOnly", no: "notOriginal" }],
    [els.artFilter, { all: "all", poster: "poster", logo: "logo", backdrop: "backdrop", missing: "missingArt" }],
    [els.recentFilter, { all: "all", recent: "recentlyAdded" }],
    [
      els.tmdbFilter,
      {
        all: "all",
        matched: "tmdbMatched",
        unmatched: "tmdbUnmatched",
        missing_title: "tmdbMissingTitle",
        missing_overview: "tmdbMissingOverview",
        missing_poster: "tmdbMissingPoster",
      },
    ],
    [els.sortFilter, { newest: "sortNewest", title: "sortTitle", year_desc: "sortYearDesc", year_asc: "sortYearAsc", episodes: "sortEpisodes" }],
  ];
  maps.forEach(([select, labels]) => {
    [...select.options].forEach((option) => {
      if (labels[option.value]) option.textContent = t(labels[option.value]);
    });
  });
  const genreFirst = els.genreFilter.querySelector("option[value='all']");
  if (genreFirst) genreFirst.textContent = t("allGenres");
  const dialectFirst = els.dialectFilter.querySelector("option[value='all']");
  if (dialectFirst) dialectFirst.textContent = t("all");
}

function applyStaticText() {
  document.documentElement.lang = state.lang;
  document.documentElement.dir = state.lang === "en" ? "ltr" : "rtl";
  document.title = t("pageTitle");
  document.getElementById("pageTitle").textContent = t("pageTitle");
  document.getElementById("pageLede").textContent = t("pageLede");
  document.getElementById("searchLabel").textContent = t("searchLabel");
  els.searchInput.placeholder = t("searchPlaceholder");
  document.getElementById("filtersToggleLabel").textContent = t("filters");
  document.getElementById("filtersSheetTitle").textContent = t("filters");
  els.filtersCloseBtn.textContent = t("close");
  els.resetFiltersBtn.textContent = t("reset");
  els.resetFiltersSheetBtn.textContent = t("reset");
  els.applyFiltersBtn.textContent = t("apply");
  document.getElementById("weekTitle").textContent = t("weekTitle");
  document.getElementById("weekLede").textContent = t("weekLede");
  document.getElementById("updatesTitle").textContent = t("updatesTitle");
  document.getElementById("updatesLede").textContent = t("updatesLede");
  document.getElementById("modalCloseBtn").textContent = t("close");
  document.getElementById("modalCloseBtn").setAttribute("aria-label", t("close"));
  els.langToggle.textContent = t("langToggle");
  els.langToggle.setAttribute("aria-label", t("langToggleAria"));
  document.querySelectorAll("[data-i18n]").forEach((node) => {
    node.textContent = t(node.getAttribute("data-i18n"));
  });
  document.getElementById("footerText").innerHTML = `${escapeHtml(t("footer"))}
        <a href="data/catalog.json">catalog.json</a> ·
        <a href="data/stats.json">stats.json</a> ·
        <a href="data/recent.json">recent.json</a> ·
        <a href="https://github.com/hfip/Shahid-artwork-index/releases/download/data-latest/shahid.sqlite.gz">SQLite.gz</a> ·
        <a href="feed.xml">feed.xml</a> ·
        <a href="llms.txt">llms.txt</a>`;
  setOptionLabels();
}

function tmdbEnabled() {
  return Boolean(state.stats && state.stats.tmdb_enabled);
}

function syncTmdbFilter() {
  const enabled = tmdbEnabled();
  els.tmdbFilter.disabled = !enabled;
  if (!enabled) {
    els.tmdbFilter.value = "all";
    els.tmdbFilterNote.hidden = false;
    els.tmdbFilterNote.textContent = t("tmdbDisabledNote");
  } else {
    els.tmdbFilterNote.hidden = true;
    els.tmdbFilterNote.textContent = "";
  }
}

function renderStats() {
  const stats = state.stats || {};
  const cards = [
    [t("statsTotal"), stats.total_titles ?? 0],
    [t("statsTypes"), `${stats.series ?? 0} / ${stats.programs ?? 0} / ${stats.movies ?? 0}`],
    [t("statsEpisodes"), stats.episodes ?? 0],
    [t("statsOriginals"), stats.shahid_originals ?? 0],
    [t("statsPoster"), `${stats.poster_coverage ?? 0} (${stats.poster_coverage_pct ?? 0}%)`],
    [t("statsLogo"), `${stats.logo_coverage ?? 0} (${stats.logo_coverage_pct ?? 0}%)`],
    [t("statsBackdrop"), `${stats.backdrop_coverage ?? 0} (${stats.backdrop_coverage_pct ?? 0}%)`],
  ];
  if (stats.tmdb_enabled) {
    cards.push([t("statsTmdb"), stats.tmdb_matched ?? 0]);
  }
  els.statsGrid.innerHTML = cards
    .map(([label, value]) => `<article class="stat"><span>${escapeHtml(label)}</span><strong>${bdi(value)}</strong></article>`)
    .join("");
  const mode = stats.tmdb_enabled ? t("tmdbOn") : t("tmdbOff");
  els.modeBanner.innerHTML = `${escapeHtml(mode)} ${escapeHtml(t("lastUpdated"))}: ${bdi(formatDate(stats.last_updated))}`;
}

function matchesSearch(item, query) {
  if (!query) return true;
  const hay = item._search || catalogSearchText(item);
  return hay.includes(query);
}

function activeFilterCount() {
  let count = 0;
  if (els.typeFilter.value !== "all") count += 1;
  if (els.originalFilter.value !== "all") count += 1;
  if (els.artFilter.value !== "all") count += 1;
  if (els.recentFilter.value !== "all") count += 1;
  if (tmdbEnabled() && els.tmdbFilter.value !== "all") count += 1;
  if (els.genreFilter.value !== "all") count += 1;
  if (els.dialectFilter.value !== "all") count += 1;
  if (els.sortFilter.value !== "newest") count += 1;
  return count;
}

function updateFilterBadge() {
  const count = activeFilterCount();
  els.filterBadge.hidden = count <= 0;
  els.filterBadge.textContent = String(count);
}

function filteredTitles() {
  const query = normalizeSearchText(els.searchInput.value);
  const type = els.typeFilter.value;
  const original = els.originalFilter.value;
  const art = els.artFilter.value;
  const recent = els.recentFilter.value;
  const tmdb = tmdbEnabled() ? els.tmdbFilter.value : "all";
  const genre = els.genreFilter.value;
  const dialect = els.dialectFilter.value;
  const sort = normalizeSortValue(els.sortFilter.value);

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
    if (tmdb === "missing_title" && !(item.tmdb_matched && item.missing_arabic_title)) return false;
    if (tmdb === "missing_overview" && !(item.tmdb_matched && item.missing_arabic_overview)) return false;
    if (tmdb === "missing_poster" && !(item.tmdb_matched && item.missing_arabic_poster)) return false;
    if (genre !== "all" && !(item.genres || []).includes(genre)) return false;
    if (dialect !== "all" && item.dialect !== dialect) return false;
    return true;
  });

  const locale = state.lang === "en" ? "en" : "ar";
  items.sort((a, b) => {
    if (sort === "year_desc") return (b.year || 0) - (a.year || 0);
    if (sort === "year_asc") return (a.year || 9999) - (b.year || 9999);
    if (sort === "episodes") return (b.episode_count || 0) - (a.episode_count || 0);
    if (sort === "newest") {
      const first = String(b.first_seen || "").localeCompare(String(a.first_seen || ""));
      if (first) return first;
      return String(newestStamp(b)).localeCompare(String(newestStamp(a)));
    }
    return titleOf(a).localeCompare(titleOf(b), locale);
  });
  return items;
}

function badge(text, kind) {
  return `<span class="badge ${kind}">${escapeHtml(text)}</span>`;
}

function weekTitles() {
  const firstSeenWeek = state.titles.filter((item) => isWithinLastWeek(item.first_seen));
  const useFirstSeen = firstSeenWeek.length > 0 && firstSeenWeek.length <= Math.max(40, Math.floor(state.titles.length * 0.05));
  const picked = [];
  const seen = new Set();
  const add = (item) => {
    if (!item || seen.has(item.id)) return;
    seen.add(item.id);
    picked.push(item);
  };
  state.titles.forEach((item) => {
    if (item.recent || state.recentIds.has(item.id)) add(item);
    if (isWithinLastWeek(item.created_date)) add(item);
    if (useFirstSeen && isWithinLastWeek(item.first_seen)) add(item);
  });
  picked.sort((a, b) => String(newestStamp(b)).localeCompare(String(newestStamp(a))));
  return picked.slice(0, 24);
}

function renderWeekRow() {
  const items = weekTitles();
  if (!items.length) {
    els.weekPanel.hidden = true;
    els.weekRow.innerHTML = "";
    return;
  }
  els.weekPanel.hidden = false;
  els.weekRow.innerHTML = items
    .map((item) => {
      const posterUrl = safeHttpUrl(item.poster);
      const image = posterUrl
        ? `<img src="${escapeHtml(posterUrl)}" alt="" loading="lazy" decoding="async" />`
        : `<div class="week-fallback"></div>`;
      return `<button class="week-card" type="button" data-id="${escapeHtml(item.id)}">${image}<strong>${bdi(titleOf(item))}</strong></button>`;
    })
    .join("");
}

function renderCatalog() {
  const items = filteredTitles();
  const visible = items.slice(0, state.visibleCount);
  els.resultCount.textContent = t("results", items.length);
  updateFilterBadge();
  if (!items.length) {
    els.catalogGrid.innerHTML = `<p class="empty">${escapeHtml(t("empty"))}</p>`;
    if (els.loadMoreBtn) els.loadMoreBtn.hidden = true;
    return;
  }
  els.catalogGrid.innerHTML = visible
    .map((item) => {
      const posterUrl = safeHttpUrl(item.poster);
      const logoUrl = safeHttpUrl(item.logo_png);
      const poster = posterUrl
        ? `<img class="poster-img" src="${escapeHtml(posterUrl)}" alt="" loading="lazy" decoding="async" />`
        : "";
      const dialect = dialectOf(item);
      return `
        <button class="card" type="button" data-id="${escapeHtml(item.id)}">
          <div class="poster">
            ${poster}
            <div class="badges">
              ${badge(typeLabel(item), "warn")}
              ${item.shahid_original ? badge(t("original"), "ok") : ""}
              ${item.has_poster ? badge(t("poster"), "ok") : badge(t("noPoster"), "miss")}
              ${item.has_logo ? badge("Logo", "ok") : badge(t("noLogo"), "miss")}
              ${item.available === false ? badge(t("unavailable"), "miss") : ""}
            </div>
          </div>
          <div class="card-body">
            <h3 dir="auto">${bdi(titleOf(item))}</h3>
            <div class="meta" dir="auto">${bdi(altTitleOf(item))} ${item.year ? "· " + bdi(item.year) : ""}</div>
            <div class="meta" dir="auto">${bdi(dialect || "")}${item.episode_count ? " · " + escapeHtml(t("episodes", item.episode_count)) : ""}</div>
            <div class="logo-row">${logoUrl ? `<img src="${escapeHtml(logoUrl)}" alt="" loading="lazy" decoding="async" />` : `<span class="meta">${escapeHtml(t("noLogoText"))}</span>`}</div>
          </div>
        </button>
      `;
    })
    .join("");
  if (els.loadMoreBtn) {
    const remaining = items.length - visible.length;
    els.loadMoreBtn.hidden = remaining <= 0;
    els.loadMoreBtn.textContent = remaining > 0 ? `${t("loadMore")} (${remaining})` : t("loadMore");
  }
}

function resetVisibleAndRender() {
  state.visibleCount = PAGE_SIZE;
  renderCatalog();
}

function updateMessage(item) {
  if (state.lang === "ar" && item.message_ar) return item.message_ar;
  if (item.kind === "title") return t("updateTitle");
  if (item.kind === "season") return t("updateSeason");
  if (item.kind === "episode") return t("updateEpisode");
  if (item.kind === "unavailable") return t("updateUnavailable");
  return item.message_ar || item.kind;
}

function renderUpdates() {
  if (!state.updates.length) {
    els.updatesList.innerHTML = `<li class="update">${escapeHtml(t("noUpdates"))}</li>`;
    return;
  }
  els.updatesList.innerHTML = state.updates
    .slice(0, 30)
    .map((item) => {
      const title = state.lang === "en" ? pickText(item.title_en, item.title_ar) : pickText(item.title_ar, item.title_en);
      return `
      <li class="update">
        <strong dir="auto">${bdi(title || item.id)}</strong>
        <div class="meta" dir="auto">${bdi(updateMessage(item))} · ${bdi(formatDate(item.detected_at))}</div>
      </li>`;
    })
    .join("");
}

function assetBlock(label, url, previewHtml) {
  const safeUrl = safeHttpUrl(url);
  if (!safeUrl) {
    return `<div class="asset-block"><strong>${escapeHtml(label)}</strong><p class="meta">${escapeHtml(t("missing"))}</p></div>`;
  }
  return `
    <div class="asset-block">
      <strong>${escapeHtml(label)}</strong>
      ${previewHtml}
      <div class="asset-actions">
        <button type="button" class="action-btn" data-copy="${escapeHtml(safeUrl)}">${escapeHtml(t("copy"))}</button>
        <a class="action-btn" href="${escapeHtml(safeUrl)}" target="_blank" rel="noreferrer">${escapeHtml(t("openFull"))}</a>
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

function personName(person) {
  if (state.lang === "en") return pickText(person.name_en, person.name_ar);
  return pickText(person.name_ar, person.name_en);
}

function peopleLine(people, role) {
  const names = (people || [])
    .filter((person) => person.role === role)
    .map(personName)
    .filter(Boolean);
  return names.length ? names.join(state.lang === "en" ? ", " : "، ") : "—";
}

function localizedDescription(details) {
  if (state.lang === "en") return pickText(details.description_en, details.description_ar) || t("noDescription");
  return pickText(details.description_ar, details.description_en) || t("noDescription");
}

function localizedGenres(item, details) {
  const records = details.genres || [];
  if (records.length) {
    return records
      .map((genre) => (state.lang === "en" ? pickText(genre.title_en, genre.title_ar) : pickText(genre.title_ar, genre.title_en)))
      .filter(Boolean)
      .join(state.lang === "en" ? ", " : "، ");
  }
  return genresOf(item).join(state.lang === "en" ? ", " : "، ") || "—";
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
  els.modalBody.innerHTML = `<p class="meta">${escapeHtml(t("loadingDetails"))}</p>`;
  if (!els.modal.open) els.modal.showModal();
  const details = await loadTitleDetails(numericId);
  if (state.activeModalId !== numericId) return;
  const seasons = details.seasons || item.seasons || [];
  const seasonsHtml = seasons.length
    ? seasons
        .map((season) => {
          const episodes = season.episodes || [];
          const seasonTitle = state.lang === "en" ? pickText(season.title_en, season.title_ar) : pickText(season.title_ar, season.title_en);
          const episodeHtml = episodes.length
            ? `<div class="episodes">${episodes
                .map((episode) => {
                  const episodeTitle =
                    state.lang === "en"
                      ? pickText(episode.title_en, episode.title_ar) || `${t("episodeFallback")} ${episode.number ?? ""}`
                      : pickText(episode.title_ar, episode.title_en) || `${t("episodeFallback")} ${episode.number ?? ""}`;
                  return `
                    <div class="episode">
                      <strong dir="auto">${bdi(episodeTitle)}</strong>
                      <div class="meta">${escapeHtml(t("season"))} ${bdi(season.season_number || "")} · ${escapeHtml(t("episode"))} ${bdi(episode.number ?? "—")}${episode.duration ? " · " + bdi(episode.duration) + " " + escapeHtml(t("seconds")) : ""}</div>
                      ${safeHttpUrl(episode.url) ? `<a href="${escapeHtml(safeHttpUrl(episode.url))}" target="_blank" rel="noreferrer">${escapeHtml(t("watch"))}</a>` : ""}
                    </div>`;
                })
                .join("")}</div>`
            : `<p class="meta">${escapeHtml(t("episodes", season.episode_count || 0))}</p>`;
          return `<h3 class="season-title" dir="auto">${escapeHtml(t("season"))} ${bdi(season.season_number || "")} ${bdi(seasonTitle || "")}</h3>${episodeHtml}`;
        })
        .join("")
    : `<p class="meta">${item.type === "MOVIE" ? escapeHtml(t("movieNoSeasons")) : escapeHtml(t("noSeasons"))}</p>`;

  const posterUrl = safeHttpUrl(item.poster);
  const logoUrl = safeHttpUrl(item.logo_png || item.logo);
  const backdropUrl = safeHttpUrl(item.backdrop);
  const dialect = state.lang === "en" ? pickText(details.dialect_en, dialectOf(item)) : pickText(details.dialect_ar, dialectOf(item));
  els.modalBody.innerHTML = `
    <div class="detail-hero">
      ${posterUrl ? `<img class="detail-poster" src="${escapeHtml(posterUrl)}" alt="" />` : `<div class="detail-poster"></div>`}
      <div>
        <h2 dir="auto">${bdi(titleOf(item))}</h2>
        <p class="meta" dir="auto">${bdi(altTitleOf(item))} ${item.year ? "· " + bdi(item.year) : ""} · ${escapeHtml(typeLabel(item))}</p>
        <p dir="auto">${bdi(localizedDescription(details))}</p>
        <div class="meta-grid">
          <div><strong>${escapeHtml(t("dialectLabel"))}</strong><div class="meta" dir="auto">${bdi(dialect || "—")}</div></div>
          <div><strong>${escapeHtml(t("genreLabel"))}</strong><div class="meta" dir="auto">${bdi(localizedGenres(item, details) || "—")}</div></div>
          <div><strong>${escapeHtml(t("cast"))}</strong><div class="meta" dir="auto">${bdi(peopleLine(details.people, "cast"))}</div></div>
          <div><strong>${escapeHtml(t("crew"))}</strong><div class="meta" dir="auto">${bdi(peopleLine(details.people, "director"))} / ${bdi(peopleLine(details.people, "presenter"))}</div></div>
          <div><strong>${escapeHtml(t("shahidOriginal"))}</strong><div class="meta">${item.shahid_original ? escapeHtml(t("yes")) : escapeHtml(t("no"))}</div></div>
          <div><strong>${escapeHtml(t("explicit"))}</strong><div class="meta">${item.explicit_content ? "18+" : escapeHtml(t("no"))}</div></div>
        </div>
        <div class="asset-actions">
          ${externalLink(item.shahid_url, t("shahidPage"))}
          ${externalLink(item.tmdb_url, "TMDB")}
        </div>
      </div>
    </div>
    ${assetBlock(t("posterAsset"), posterUrl, "")}
    ${assetBlock(t("logoAsset"), logoUrl, logoUrl ? `<div class="logo-row logo-row-lg"><img src="${escapeHtml(logoUrl)}" alt="" /></div>` : "")}
    ${assetBlock(t("backdropAsset"), backdropUrl, backdropUrl ? `<div class="backdrop-box"><img src="${escapeHtml(backdropUrl)}" alt="" /></div>` : "")}
    <div class="asset-block">
      <strong>${escapeHtml(t("seasons"))}</strong>
      ${seasonsHtml}
    </div>
  `;
}

function fillDynamicFilters() {
  const genres = new Set();
  const dialects = new Set();
  state.genreMap = {};
  state.dialectMap = {};
  state.titles.forEach((item) => {
    (item.genres || []).forEach((genre, index) => {
      if (!genre) return;
      genres.add(genre);
      const english = (item.genres_en || [])[index];
      if (english && !state.genreMap[genre]) state.genreMap[genre] = english;
    });
    if (item.dialect) {
      dialects.add(item.dialect);
      if (item.dialect_en && !state.dialectMap[item.dialect]) state.dialectMap[item.dialect] = item.dialect_en;
    }
  });
  fillSelect(els.genreFilter, genres, (value) => (state.lang === "en" ? state.genreMap[value] || value : value));
  fillSelect(els.dialectFilter, dialects, (value) => (state.lang === "en" ? state.dialectMap[value] || value : value));
}

function renderAll() {
  applyStaticText();
  syncTmdbFilter();
  fillDynamicFilters();
  renderStats();
  renderWeekRow();
  renderCatalog();
  renderUpdates();
}

function setLanguage(lang) {
  state.lang = lang === "en" ? "en" : "ar";
  try {
    localStorage.setItem(LANG_KEY, state.lang);
  } catch {
    /* ignore quota / private mode */
  }
  renderAll();
  if (state.activeModalId) openModal(state.activeModalId);
}

function resetFilters() {
  els.typeFilter.value = "all";
  els.originalFilter.value = "all";
  els.artFilter.value = "all";
  els.recentFilter.value = "all";
  els.tmdbFilter.value = "all";
  els.genreFilter.value = "all";
  els.dialectFilter.value = "all";
  applySortValue("newest");
  resetVisibleAndRender();
}

function openFilters() {
  els.filtersPanel.classList.add("open");
  els.filtersToggle.setAttribute("aria-expanded", "true");
  els.sheetBackdrop.hidden = false;
}

function closeFilters() {
  els.filtersPanel.classList.remove("open");
  els.filtersToggle.setAttribute("aria-expanded", "false");
  els.sheetBackdrop.hidden = true;
}

async function boot() {
  try {
    const stored = localStorage.getItem(LANG_KEY);
    state.lang = stored === "en" ? "en" : "ar";
  } catch {
    state.lang = "ar";
  }
  applyStaticText();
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
    applySortValue(requestedSortValue());
    renderAll();
  } catch (error) {
    els.modeBanner.textContent = error.message;
  }
}

els.catalogGrid.addEventListener("click", (event) => {
  const card = event.target.closest("[data-id]");
  if (card) openModal(card.getAttribute("data-id"));
});

els.weekRow.addEventListener("click", (event) => {
  const card = event.target.closest("[data-id]");
  if (card) openModal(card.getAttribute("data-id"));
});

els.modalBody.addEventListener("click", async (event) => {
  const button = event.target.closest("[data-copy]");
  if (!button) return;
  const value = button.getAttribute("data-copy");
  try {
    await navigator.clipboard.writeText(value);
    button.textContent = t("copied");
    setTimeout(() => {
      button.textContent = t("copy");
    }, 1200);
  } catch {
    button.textContent = t("copyFailed");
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

els.langToggle.addEventListener("click", () => {
  setLanguage(state.lang === "en" ? "ar" : "en");
});
els.filtersToggle.addEventListener("click", () => {
  if (els.filtersPanel.classList.contains("open")) closeFilters();
  else openFilters();
});
els.filtersCloseBtn.addEventListener("click", closeFilters);
els.applyFiltersBtn.addEventListener("click", closeFilters);
els.sheetBackdrop.addEventListener("click", closeFilters);
els.resetFiltersBtn.addEventListener("click", resetFilters);
els.resetFiltersSheetBtn.addEventListener("click", resetFilters);

boot();

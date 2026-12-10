
const API_BASE = "";

let currentEmail = "";
let chatHistory = [];
let searchPage = 1;
let searchTotalPages = 1;
let currentSearchMode = "search";
let currentSearchQuery = "";
let selectedMovieForDetails = null;
let lastAssistantMovies = [];
let genreList = [];
let quizPage = 1;

const $ = (id) => document.getElementById(id);

const LANGUAGE_CODES = {
  "Any Language": "",
  English: "en",
  Kannada: "kn",
  Hindi: "hi",
  Tamil: "ta",
  Telugu: "te",
  Malayalam: "ml"
};

const safe = (value) =>
  String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;"
  }[char]));

async function api(url, options = {}) {
  const response = await fetch(`${API_BASE}${url}`, {
    ...options,
    headers: {
      ...(options.body ? { "Content-Type": "application/json" } : {}),
      ...(options.headers || {})
    }
  });

  const data = await response.json().catch(() => ({}));

  if (!response.ok) {
    throw new Error(
      data.detail || data.message || `Request failed (${response.status})`
    );
  }

  return data;
}

function renderStatus(target, message) {
  const element = $(target);
  if (element) {
    element.innerHTML = `<p class="muted">${safe(message)}</p>`;
  }
}

function getMovieId(movie) {
  return Number(movie?.tmdb_id ?? movie?.id ?? 0);
}

function getMoviePoster(movie) {
  const poster = movie?.poster_url || movie?.poster_path || "";

  if (poster.startsWith("/")) {
    return `https://image.tmdb.org/t/p/w500${poster}`;
  }

  return poster;
}

function posterMarkup(movie, className = "poster") {
  const url = getMoviePoster(movie);

  if (!url) {
    return `<div class="${className} poster-placeholder">No poster</div>`;
  }

  return `
    <img
      class="${className}"
      src="${safe(url)}"
      alt="${safe(movie.title || "Movie")} poster"
      loading="lazy"
      onerror="this.outerHTML='<div class=&quot;poster-placeholder&quot;>Poster unavailable</div>'"
    >
  `;
}

function movieCard(movie) {
  const id = getMovieId(movie);

  return `
    <article class="movie-card">
      ${posterMarkup(movie)}

      <div class="movie-info">
        <h3>${safe(movie.title || "Untitled")}</h3>
        <p>${safe(movie.release_date || "Release date unknown")}</p>
        <p class="rating">★ ${Number(movie.rating ?? movie.vote_average ?? 0).toFixed(1)} / 10</p>

        <div class="card-actions">
          <button class="small primary" data-action="details" data-id="${id}">
            Details
          </button>

          <button class="small secondary" data-action="save" data-id="${id}">
            ＋ Watchlist
          </button>
        </div>
      </div>
    </article>
  `;
}

function localMovieCard(movie) {
  const id = Number(movie.id);

  return `
    <article class="movie-card">
      ${posterMarkup(movie)}

      <div class="movie-info">
        <h3>${safe(movie.title || "Untitled")}</h3>
        <p>${safe(movie.genre || "")} · ${safe(movie.language || "")}</p>
        <p class="rating">★ ${Number(movie.rating || 0).toFixed(1)} / 10</p>

        <button class="small primary" data-action="local-details" data-id="${id}">
          Details
        </button>
      </div>
    </article>
  `;
}

function renderMovies(target, movies, emptyText = "No movies found.") {
  const element = $(target);
  if (!element) return;

  element.innerHTML = movies?.length
    ? movies.map(movieCard).join("")
    : `<p class="muted">${safe(emptyText)}</p>`;
}

function extractMovies(data, fallbackKey = "") {
  if (Array.isArray(data)) return data;

  return data?.results || data?.[fallbackKey] || [];
}

function getCardMovie(button) {
  const card = button.closest(".movie-card");

  if (card) {
    const title = card.querySelector("h3")?.textContent || "Untitled";

    return {
      title,
      poster_url: card.querySelector("img")?.src || ""
    };
  }

  return selectedMovieForDetails;
}

function emailQuery() {
  return `user_email=${encodeURIComponent(currentEmail)}`;
}

function youtubeEmbedUrl(url) {
  if (!url) return "";

  try {
    const parsed = new URL(url);

    if (parsed.hostname.includes("youtu.be")) {
      return `https://www.youtube.com/embed/${parsed.pathname.slice(1)}`;
    }

    if (parsed.hostname.includes("youtube.com")) {
      if (parsed.pathname === "/watch") {
        const videoId = parsed.searchParams.get("v");
        return videoId
          ? `https://www.youtube.com/embed/${videoId}`
          : "";
      }

      if (parsed.pathname.startsWith("/embed/")) {
        return url;
      }
    }

    return "";
  } catch {
    return "";
  }
}

/* ---------------- SCROLLING AND NAVIGATION ---------------- */

function scrollToSection(sectionId) {
  const section = $(sectionId);
  if (!section) return;

  history.replaceState(null, "", `#${sectionId}`);

  const navbar = document.querySelector(".navbar");
  const navHeight = navbar?.offsetHeight || 0;

  const top =
    section.getBoundingClientRect().top +
    window.scrollY -
    navHeight -
    12;

  window.scrollTo({
    top: Math.max(0, top),
    behavior: "smooth"
  });
}

document.addEventListener("click", (event) => {
  const link = event.target.closest('a[href^="#"]');
  if (!link) return;

  const sectionId = link.getAttribute("href").slice(1);
  if (!$(sectionId)) return;

  event.preventDefault();
  scrollToSection(sectionId);
});

/* ---------------- LOGIN ---------------- */

$("loginForm").addEventListener("submit", (event) => {
  event.preventDefault();

  currentEmail = $("email").value.trim().toLowerCase();

  if (!currentEmail) return;

  $("loginPage").hidden = true;
  $("mainWebsite").hidden = false;
  $("userLabel").textContent = currentEmail;

  loadHome();
});

$("logoutBtn").addEventListener("click", () => {
  $("mainWebsite").hidden = true;
  $("loginPage").hidden = false;
  $("loginForm").reset();

  currentEmail = "";
  chatHistory = [];
  lastAssistantMovies = [];
  selectedMovieForDetails = null;

  $("chatMessages").innerHTML = `
    <div class="bubble assistant">
      Hi! I'm your CineMatch assistant. Tell me what kind of movie you're in the mood for. 🍿
    </div>
  `;

  window.scrollTo({ top: 0, behavior: "smooth" });
});

/* ---------------- THEME TOGGLE ---------------- */

const themeButton = $("themeToggle");

if (themeButton) {
  themeButton.addEventListener("click", () => {
    document.body.classList.toggle("light-theme");

    const isLight = document.body.classList.contains("light-theme");

    themeButton.textContent = isLight
      ? "☾ Dark mode"
      : "☀ Light mode";

    localStorage.setItem("cinematch-theme", isLight ? "light" : "dark");
  });

  if (localStorage.getItem("cinematch-theme") === "light") {
    document.body.classList.add("light-theme");
    themeButton.textContent = "☾ Dark mode";
  }
}

/* ---------------- HOME DATA ---------------- */

async function loadHome() {
  const tasks = [
    ["trendingResults", "/api/tmdb/trending?page=1"],
    ["popularResults", "/api/tmdb/popular?page=1"],
    ["upcomingResults", "/api/tmdb/upcoming?page=1"],
    ["nowPlayingResults", "/api/tmdb/now-playing?page=1"]
  ];

  await Promise.all(tasks.map(async ([elementId, endpoint]) => {
    try {
      const data = await api(endpoint);
      renderMovies(elementId, data.results || []);
    } catch (error) {
      renderStatus(elementId, error.message);
    }
  }));

  await loadGenres();
  await loadWatchlist();
  await loadForYou();
}

async function loadGenres() {
  try {
    const data = await api("/api/tmdb/genres");
    genreList = data.genres || [];

    $("genreFilter").innerHTML =
      `<option value="">All genres</option>` +
      genreList.map((genre) =>
        `<option value="${genre.id}">${safe(genre.name)}</option>`
      ).join("");

  } catch (error) {
    console.error("Could not load genres:", error);
  }
}

$("refreshTrending").addEventListener("click", async () => {
  try {
    const data = await api("/api/tmdb/trending?page=1");
    renderMovies("trendingResults", data.results || []);
  } catch (error) {
    renderStatus("trendingResults", error.message);
  }
});

$("refreshPopular").addEventListener("click", async () => {
  try {
    const data = await api("/api/tmdb/popular?page=1");
    renderMovies("popularResults", data.results || []);
  } catch (error) {
    renderStatus("popularResults", error.message);
  }
});

/* ---------------- SEARCH AND FILTERS ---------------- */

$("searchForm").addEventListener("submit", async (event) => {
  event.preventDefault();

  currentSearchMode = "search";
  currentSearchQuery = $("movieSearch").value.trim();
  searchPage = 1;

  await runSearch(false);
});

$("applyFilters").addEventListener("click", async () => {
  currentSearchMode = "discover";
  currentSearchQuery = "";
  searchPage = 1;

  await runSearch(false);
});

$("loadMoreSearch").addEventListener("click", async () => {
  if (searchPage < searchTotalPages) {
    searchPage++;
    await runSearch(true);
  }
});

async function runSearch(append) {
  if (!append) {
    renderStatus("searchResults", "Searching the TMDB catalogue…");
  }

  const params = new URLSearchParams({
    page: String(searchPage)
  });

  let endpoint;

  if (currentSearchMode === "search") {
    if (!currentSearchQuery) {
      renderStatus("searchResults", "Enter a movie title to search.");
      return;
    }

    params.set("query", currentSearchQuery);
    endpoint = `/api/tmdb/search?${params.toString()}`;

  } else {
    const genre = $("genreFilter").value;
    const language = $("languageFilter").value;
    const year = $("yearFilter").value;
    const sort = $("sortFilter").value;

    if (genre) params.set("genre_ids", genre);
    if (language) params.set("language", language);
    if (year) params.set("year", year);

    params.set("sort_by", sort);
    endpoint = `/api/tmdb/discover?${params.toString()}`;
  }

  try {
    const data = await api(endpoint);
    const movies = data.results || [];

    searchTotalPages = data.total_pages || 1;

    if (append) {
      $("searchResults").insertAdjacentHTML(
        "beforeend",
        movies.map(movieCard).join("")
      );
    } else {
      renderMovies("searchResults", movies);
    }

    $("loadMoreSearch").hidden =
      searchPage >= searchTotalPages || movies.length === 0;

  } catch (error) {
    renderStatus("searchResults", error.message);
    $("loadMoreSearch").hidden = true;
  }
}

/* ---------------- MOVIE CARD ACTIONS ---------------- */

document.addEventListener("click", async (event) => {
  const button = event.target.closest("[data-action]");
  if (!button) return;

  const id = Number(button.dataset.id);
  const action = button.dataset.action;

  if (!id) return;

  if (action === "details") {
    await showTmdbDetails(id);
    return;
  }

  if (action === "local-details") {
    await showLocalDetails(id);
    return;
  }

  if (action === "save") {
    const movie = getCardMovie(button);

    if (!movie) {
      alert("Could not identify this movie.");
      return;
    }

    try {
      await api("/api/watchlist", {
        method: "POST",
        body: JSON.stringify({
          user_email: currentEmail,
          tmdb_id: id,
          title: movie.title,
          poster_url: movie.poster_url || ""
        })
      });

      button.textContent = "Saved ✓";
      await loadWatchlist();

    } catch (error) {
      alert(error.message);
    }

    return;
  }

  if (action === "watched") {
    const movie = getCardMovie(button);

    if (!movie) {
      alert("Could not identify this movie.");
      return;
    }

    try {
      await api("/api/watched", {
        method: "POST",
        body: JSON.stringify({
          user_email: currentEmail,
          tmdb_id: id,
          title: movie.title,
          poster_url: movie.poster_url || ""
        })
      });

      button.textContent = "Watched ✓";
      await loadWatchlist();

    } catch (error) {
      alert(error.message);
    }

    return;
  }

  if (action === "remove") {
    try {
      await api(
        `/api/watchlist/${id}?${emailQuery()}`,
        { method: "DELETE" }
      );

      await loadWatchlist();

    } catch (error) {
      alert(error.message);
    }

    return;
  }

  if (action === "rate") {
    const rating = Number(button.dataset.rating);
    const movie = getCardMovie(button);

    if (!movie || rating < 1 || rating > 5) return;

    try {
      await api("/api/feedback", {
        method: "POST",
        body: JSON.stringify({
          user_email: currentEmail,
          tmdb_id: id,
          title: movie.title,
          poster_url: movie.poster_url || "",
          rating
        })
      });

      alert("Your rating has been saved.");
      await loadForYou();

    } catch (error) {
      alert(error.message);
    }
  }
});

/* ---------------- TMDB MOVIE DETAILS ---------------- */

function getMovieGenres(movie) {
  if (Array.isArray(movie.genres)) {
    return movie.genres.map((genre) =>
      typeof genre === "string" ? genre : genre.name
    ).filter(Boolean);
  }

  return [];
}

function getMovieMood(genres) {
  const moodMap = {
    Action: "Exciting",
    Adventure: "Adventurous",
    Thriller: "Suspenseful",
    Horror: "Dark",
    Romance: "Romantic",
    Comedy: "Feel-good",
    Family: "Feel-good",
    Animation: "Light-hearted",
    Drama: "Emotional",
    Mystery: "Suspenseful",
    Fantasy: "Imaginative",
    "Science Fiction": "Futuristic"
  };

  return [...new Set(genres.map((genre) => moodMap[genre]).filter(Boolean))];
}

async function showTmdbDetails(id) {
  scrollToSection("details");

  $("detailsContent").innerHTML =
    `<p class="muted">Loading movie details…</p>`;

  $("similarMovies").innerHTML = "";

  try {
    const movie = await api(`/api/tmdb/movie/${id}`);

    selectedMovieForDetails = {
      id: Number(movie.id || id),
      tmdb_id: Number(movie.id || id),
      title: movie.title || "Untitled",
      poster_url: getMoviePoster(movie),
      release_date: movie.release_date || ""
    };

    const genres = getMovieGenres(movie);
    const moods = getMovieMood(genres);

    const languageNames = (movie.spoken_languages || [])
      .map((language) => language.english_name || language.name)
      .filter(Boolean);

    const languageText = languageNames.length
      ? languageNames.join(", ")
      : movie.original_language || "Not available";

    const metadata = [
      movie.release_date || "Release date unavailable",
      movie.runtime ? `${movie.runtime} minutes` : "Runtime unavailable",
      languageText
    ];

    $("detailsContent").innerHTML = `
      <div class="detail-loading">
        <p class="muted">Loading trailer and similar movies…</p>
      </div>

      <div class="detail-layout">
        ${posterMarkup(movie, "detail-poster")}

        <div class="detail-copy">
          <p class="eyebrow">${safe(movie.release_date || "Release date unavailable")}</p>
          <h2>${safe(movie.title || "Untitled")}</h2>

          <p class="rating">
            ★ ${Number(movie.rating ?? movie.vote_average ?? 0).toFixed(1)} / 10
          </p>

          <div class="detail-tags">
            ${genres.map((genre) =>
              `<span class="detail-tag">${safe(genre)}</span>`
            ).join("")}

            ${moods.map((mood) =>
              `<span class="detail-tag mood-tag">${safe(mood)}</span>`
            ).join("")}
          </div>

          <p class="detail-metadata">${metadata.map(safe).join(" · ")}</p>

          <h3>Overview</h3>
          <p>${safe(movie.overview || "No overview available.")}</p>

          <div class="actions">
            <button class="primary" data-action="save" data-id="${id}">
              ＋ Add to watchlist
            </button>

            <button class="secondary" data-action="watched" data-id="${id}">
              Mark watched
            </button>
          </div>

          <div class="rating-actions">
            <span>Rate this movie:</span>
            ${[1, 2, 3, 4, 5].map((number) => `
              <button
                class="rate-btn"
                data-action="rate"
                data-id="${id}"
                data-rating="${number}">
                ${number}★
              </button>
            `).join("")}
          </div>

          <button class="secondary" id="bookThisMovie">
            Find tickets
          </button>
        </div>
      </div>

      <div id="movieTrailerArea" class="movie-trailer-area">
        <p class="muted">Checking for an available trailer…</p>
      </div>
    `;

    $("bookThisMovie").addEventListener("click", async () => {
      $("bookingTitle").value = movie.title || "";
      $("bookingCity").value ||= "Bengaluru";
      scrollToSection("booking");
      await performBookingSearch();
    });

    // Trailer and similar movies load independently.
    const [videosResult, similarResult] = await Promise.allSettled([
      api(`/api/tmdb/movie/${id}/videos`),
      api(`/api/tmdb/movie/${id}/similar?page=1`)
    ]);

    if (videosResult.status === "fulfilled") {
      const videoData = videosResult.value;
      const trailerUrl = videoData.trailer_url || "";
      const embedUrl = youtubeEmbedUrl(trailerUrl);

      $("movieTrailerArea").innerHTML = embedUrl
        ? `
          <h3>Official trailer</h3>

          <div class="video-wrap">
            <iframe
              src="${safe(embedUrl)}"
              title="${safe(movie.title || "Movie")} trailer"
              allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share"
              allowfullscreen>
            </iframe>
          </div>

          <a
            class="secondary button-link trailer-link"
            href="${safe(trailerUrl)}"
            target="_blank"
            rel="noopener noreferrer">
            Watch directly on YouTube ↗
          </a>
        `
        : `<p class="muted">No trailer is currently available for this movie.</p>`;

    } else {
      $("movieTrailerArea").innerHTML =
        `<p class="muted">Trailer could not be loaded. You can still view the movie details.</p>`;
    }

    if (similarResult.status === "fulfilled") {
      renderMovies(
        "similarMovies",
        similarResult.value.results || [],
        "No similar movies found."
      );
    } else {
      renderStatus("similarMovies", "Similar movies could not be loaded.");
    }

    const loading = $("detailsContent").querySelector(".detail-loading");
    if (loading) loading.remove();

  } catch (error) {
    $("detailsContent").innerHTML =
      `<p class="muted">Could not load movie details: ${safe(error.message)}</p>`;
  }
}

/* ---------------- ORIGINAL CSV MOVIE DETAILS ---------------- */

async function showLocalDetails(id) {
  scrollToSection("details");

  $("detailsContent").innerHTML =
    `<p class="muted">Loading your original CineMatch catalogue movie…</p>`;

  $("similarMovies").innerHTML = "";

  try {
    const data = await api(`/api/movies/${id}`);
    const movie = data.movie;

    if (!movie) {
      throw new Error("Movie details were not returned by the server.");
    }

    const video = movie.video_url ? movie.video_url.trim() : "";
    const embed = youtubeEmbedUrl(video);

    const videoMarkup = embed
      ? `
        <h3>Movie trailer</h3>
        <div class="video-wrap">
          <iframe src="${safe(embed)}" title="Movie trailer" allowfullscreen></iframe>
        </div>
        <a class="secondary button-link trailer-link"
           href="${safe(video)}" target="_blank" rel="noopener noreferrer">
          Watch directly on YouTube ↗
        </a>
      `
      : "";

    $("detailsContent").innerHTML = `
      ${videoMarkup}

      <div class="detail-layout">
        ${posterMarkup(movie, "detail-poster")}

        <div class="detail-copy">
          <h2>${safe(movie.title)}</h2>
          <p>${safe(movie.genre || "")} · ${safe(movie.language || "")}</p>
          <p class="rating">★ ${Number(movie.rating || 0).toFixed(1)} / 10</p>
          <p>${safe(movie.overview || "No overview available.")}</p>
        </div>
      </div>
    `;

    $("similarMovies").innerHTML = (data.similar || [])
      .map(localMovieCard)
      .join("");

  } catch (error) {
    $("detailsContent").innerHTML =
      `<p class="muted">${safe(error.message)}</p>`;
  }
}

/* ---------------- TASTE QUIZ: TMDB RECOMMENDATIONS ---------------- */

$("preferenceForm").addEventListener("submit", async (event) => {
  event.preventDefault();

  const form = new FormData(event.currentTarget);
  const selectedGenres = form.getAll("genre");
  const languageName = form.get("language") || "";
  const mood = form.get("mood") || "";
  const duration = form.get("duration") || "";

  const language = LANGUAGE_CODES[languageName] ?? "";

  const genreIds = selectedGenres
    .map((name) => genreList.find((genre) =>
      genre.name.toLowerCase() === name.toLowerCase()
    )?.id)
    .filter(Boolean);

  if (selectedGenres.length && !genreIds.length) {
    renderStatus(
      "recommendationResults",
      "The selected genres could not be matched. Please refresh and try again."
    );
    return;
  }

  renderStatus("recommendationResults", "Finding movies that match your taste…");
  scrollToSection("recommendationResults");

  const params = new URLSearchParams({ page: "1" });

  if (genreIds.length) {
    params.set("genre_ids", genreIds.join(","));
  }

  if (language) {
    params.set("language", language);
  }

  const moodSort = {
    Exciting: "popularity.desc",
    Suspense: "vote_average.desc",
    Emotional: "vote_average.desc",
    "Feel Good": "popularity.desc"
  };

  params.set("sort_by", moodSort[mood] || "popularity.desc");

  // TMDB's discover endpoint supports a maximum runtime filter.
  // Exact duration ranges are verified using each movie's details.
  if (duration === "Below 2 hours") {
    params.set("max_runtime", "119");
  } else if (duration === "2-3 hours") {
    params.set("max_runtime", "180");
  }

  try {
    const data = await api(`/api/tmdb/discover?${params.toString()}`);
    let recommendations = data.results || [];

    if (!recommendations.length) {
      renderStatus(
        "recommendationResults",
        "No movies matched those preferences. Try changing your filters."
      );
      return;
    }

    // Verify runtime for strict duration ranges.
    if (duration) {
      renderStatus(
        "recommendationResults",
        "Checking movie runtimes against your duration preference…"
      );

      const checked = await Promise.all(
        recommendations.slice(0, 20).map(async (movie) => {
          try {
            const id = getMovieId(movie);
            if (!id) return null;

            const details = await api(`/api/tmdb/movie/${id}`);

            return {
              ...movie,
              runtime: Number(details.runtime || 0)
            };
          } catch {
            return null;
          }
        })
      );

      recommendations = checked.filter((movie) => {
        if (!movie || !movie.runtime) return false;

        if (duration === "Below 2 hours") {
          return movie.runtime < 120;
        }

        if (duration === "2-3 hours") {
          return movie.runtime >= 120 && movie.runtime <= 180;
        }

        if (duration === "Above 3 hours") {
          return movie.runtime > 180;
        }

        return true;
      });
    }

    $("recommendationResults").innerHTML = recommendations.length
      ? recommendations.map(movieCard).join("")
      : `<p class="muted">No movies matched all your selected preferences. Try a different duration or genre.</p>`;

  } catch (error) {
    renderStatus("recommendationResults", error.message);
  }
});

/* ---------------- GEMINI AI CHATBOT ---------------- */

function addChatBubble(message, role) {
  const bubble = document.createElement("div");

  bubble.className = `bubble ${role}`;
  bubble.textContent = message;

  $("chatMessages").appendChild(bubble);
  $("chatMessages").scrollTop = $("chatMessages").scrollHeight;
}

function isBookingIntent(message) {
  return /\b(book(?:ing)?|tickets?|ticket links?|box office|buy tickets?)\b/i.test(message);
}

function extractBookingTitle(message) {
  const match = message.match(/\b(?:for|of)\s+(.+)$/i);

  if (!match) return "";

  let title = match[1]
    .replace(/[?.!,]+$/g, "")
    .replace(/\s+(?:in|at)\s+(?:Bengaluru|Bangalore|Mumbai|Delhi|Chennai|Hyderabad|Pune|Kolkata).*$/i, "")
    .trim();

  title = title.replace(/^(?:the movie|movie)\s+/i, "").trim();

  return title;
}

async function handleBookingIntent(message) {
  const extractedTitle = extractBookingTitle(message);

  const title =
    extractedTitle ||
    selectedMovieForDetails?.title ||
    "";

  $("bookingTitle").value = title;
  $("bookingCity").value ||= "Bengaluru";

  scrollToSection("booking");

  if (!title) {
    addChatBubble(
      "Sure! I can take you to the ticket booking section. Which movie do you want tickets for?",
      "assistant"
    );

    $("bookingTitle").focus();
    return;
  }

  addChatBubble(
    `I'll find ticket options for ${title}. I've opened the Book Tickets section below.`,
    "assistant"
  );

  await performBookingSearch();
}

$("chatForm").addEventListener("submit", async (event) => {
  event.preventDefault();

  const message = $("chatInput").value.trim();
  if (!message) return;

  addChatBubble(message, "user");
  $("chatInput").value = "";

  // Booking requests use the existing booking API instead of relying on
  // Gemini to generate or guess external ticket URLs.
  if (isBookingIntent(message)) {
    await handleBookingIntent(message);
    return;
  }

  renderStatus("chatMovieResults", "CineMatch is thinking…");

  const sendButton = event.currentTarget.querySelector("button");
  sendButton.disabled = true;
  sendButton.textContent = "Thinking…";

  try {
    const data = await api("/api/agent/chat", {
      method: "POST",
      body: JSON.stringify({
        message,
        history: chatHistory
      })
    });

    addChatBubble(
      data.reply || "I couldn't generate a response.",
      "assistant"
    );

    chatHistory.push(
      { role: "user", content: message },
      { role: "assistant", content: data.reply || "" }
    );

    chatHistory = chatHistory.slice(-10);

    lastAssistantMovies = data.movies || data.results || [];

    renderMovies(
      "chatMovieResults",
      lastAssistantMovies,
      "No matching catalogue titles were returned."
    );

  } catch (error) {
    addChatBubble(
      `Sorry, I couldn't respond: ${error.message}`,
      "assistant"
    );

    renderStatus("chatMovieResults", "Try sending your message again.");

  } finally {
    sendButton.disabled = false;
    sendButton.textContent = "Send";
  }
});

/* ---------------- WATCHLIST AND WATCHED HISTORY ---------------- */

async function loadWatchlist() {
  if (!currentEmail) return;

  try {
    const data = await api(`/api/watchlist?${emailQuery()}`);
    const watchlist = extractMovies(data, "watchlist");

    $("watchlistResults").innerHTML = watchlist.length
      ? watchlist.map((movie) => {
          const id = getMovieId(movie);

          return `
            <article class="movie-card">
              ${posterMarkup(movie)}

              <div class="movie-info">
                <h3>${safe(movie.title || "Untitled")}</h3>

                <div class="card-actions">
                  <button class="small primary" data-action="details" data-id="${id}">
                    Details
                  </button>

                  <button class="small secondary" data-action="watched" data-id="${id}">
                    Mark watched
                  </button>

                  <button class="small danger" data-action="remove" data-id="${id}">
                    Remove
                  </button>
                </div>
              </div>
            </article>
          `;
        }).join("")
      : `<p class="muted">Your watchlist is empty. Save a movie to see it here.</p>`;

  } catch (error) {
    renderStatus("watchlistResults", error.message);
  }

  try {
    const data = await api(`/api/watched?${emailQuery()}`);
    const watched = extractMovies(data, "watched");

    $("watchedResults").innerHTML = watched.length
      ? watched.map((movie) => {
          const id = getMovieId(movie);

          return `
            <article class="movie-card">
              ${posterMarkup(movie)}

              <div class="movie-info">
                <h3>${safe(movie.title || "Untitled")}</h3>
                <p class="muted">Watched</p>
                <button class="small primary" data-action="details" data-id="${id}">
                  Details
                </button>
              </div>
            </article>
          `;
        }).join("")
      : `<p class="muted">Movies you mark as watched will appear here.</p>`;

  } catch (error) {
    renderStatus("watchedResults", error.message);
  }
}

$("refreshWatchlist").addEventListener("click", loadWatchlist);

/* ---------------- PERSONALIZED RECOMMENDATIONS ---------------- */

async function loadForYou() {
  if (!currentEmail) return;

  try {
    const data = await api(`/api/for-you?${emailQuery()}`);

    renderMovies(
      "forYouResults",
      data.results || [],
      "Rate some movies to improve your recommendations."
    );

  } catch (error) {
    renderStatus("forYouResults", error.message);
  }
}

$("refreshForYou").addEventListener("click", loadForYou);

/* ---------------- EXTERNAL TICKET SEARCH ---------------- */

async function performBookingSearch() {
  const title = $("bookingTitle").value.trim();
  const city = $("bookingCity").value.trim() || "Bengaluru";

  if (!title) {
    renderStatus("bookingResults", "Enter a movie title first.");
    $("bookingTitle").focus();
    return;
  }

  $("bookingCity").value = city;

  renderStatus("bookingResults", "Finding external booking options…");

  try {
    const data = await api("/api/booking/search", {
      method: "POST",
      body: JSON.stringify({ title, city })
    });

    const providers = data.results || data.providers || [];

    const safeProviders = providers.filter((provider) => {
      try {
        const url = new URL(provider.url);
        return url.protocol === "https:" || url.protocol === "http:";
      } catch {
        return false;
      }
    });

    $("bookingResults").innerHTML = `
      <h3>${safe(title)} in ${safe(city)}</h3>

      ${
        safeProviders.length
          ? `
            <div class="actions">
              ${safeProviders.map((provider) => `
                <a
                  class="primary button-link"
                  href="${safe(provider.url)}"
                  target="_blank"
                  rel="noopener noreferrer">
                  ${safe(provider.name)} ↗
                </a>
              `).join("")}
            </div>
          `
          : `<p class="muted">No booking links were returned. Try searching the movie title and city again.</p>`
      }

      <p class="tiny muted">
        ${safe(data.notice || "Ticket availability and prices are confirmed by the external provider.")}
      </p>
    `;

  } catch (error) {
    renderStatus("bookingResults", error.message);
  }
}

$("bookingForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  await performBookingSearch();
});

// Lights up the BLOG link when there are recent posts this browser hasn't seen yet.
// "Seen" posts are remembered in this browser only (localStorage), nothing is sent anywhere.
(function () {
    var link = document.querySelector(".nav-news");
    if (!link) return;

    // Slugs of posts this browser has already seen
    var seen = [];
    try {
        seen = JSON.parse(localStorage.getItem("newsSeen")) || [];
    } catch (e) {}

    fetch("/api/news")
        .then(function (r) { return r.json(); })
        .then(function (data) {
            var recent = data.posts; // newest first, only posts from the last few weeks
            var path = location.pathname;

            function isUnread(p) { return seen.indexOf(p.slug) === -1; }

            if (path === "/blog/") {
                // On the News list: tag the unread posts with "New", then count them all as seen
                recent.filter(isUnread).forEach(function (p) {
                    var item = document.querySelector('.news-item[data-slug="' + p.slug + '"] .news-date');
                    if (item) item.insertAdjacentHTML("beforeend", ' <span class="news-new-tag">New</span>');
                });
                seen = recent.map(function (p) { return p.slug; });
            } else if (path.indexOf("/blog/") === 0) {
                // On a post: count just that post as seen
                var slug = path.split("/")[2];
                if (seen.indexOf(slug) === -1) seen.push(slug);
            }

            // Only keep slugs of recent posts, so this list never grows forever
            seen = seen.filter(function (s) {
                return recent.some(function (p) { return p.slug === s; });
            });
            localStorage.setItem("newsSeen", JSON.stringify(seen));

            var unread = recent.filter(isUnread);
            if (!unread.length) return;

            // Soft glow on the BLOG link; screen readers hear "Blog, new posts"
            link.classList.add("has-new");
            link.setAttribute("aria-label", "Blog, new posts");
        })
        .catch(function () {}); // if this fails, the page just shows no glow
})();

// Lights up the PLAY link in orange when a game is new, until this browser has opened
// the games page or the game itself.
// For a new game, set PLAY_NEW_SINCE to its launch date. The glow ends by itself after three weeks.
(function () {
    var PLAY_NEW_SINCE = "2026-12-22";
    var PLAY_GLOW_DAYS = 21;

    var link = document.querySelector(".nav-play");
    if (!link) return;

    if (location.pathname === "/play/") {
        try {
            localStorage.setItem("playSeen", new Date().toISOString().slice(0, 10));
        } catch (e) {}
    }

    function update() {
        var lastPlayed = "";
        try {
            lastPlayed = localStorage.getItem("playSeen") || ""; // date saved here or by the game page
        } catch (e) {}
        var age = (Date.now() - Date.parse(PLAY_NEW_SINCE)) / 86400000; // in days
        var glow = age < PLAY_GLOW_DAYS && lastPlayed < PLAY_NEW_SINCE;
        link.classList.toggle("has-new", glow);
        if (glow) link.setAttribute("aria-label", "Play, new game");
        else link.removeAttribute("aria-label");
    }
    update();
    window.addEventListener("pageshow", update); // also when coming back with the back button
})();

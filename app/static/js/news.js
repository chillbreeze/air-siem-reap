// Lights up the NEWS link when there are recent posts this browser hasn't seen yet.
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

            // Glow + number badge on the NEWS link
            link.classList.add("has-new");
            var badge = link.querySelector(".news-badge");
            badge.textContent = unread.length;
            badge.hidden = false;
            link.setAttribute("aria-label", "News, " + unread.length + " new");
        })
        .catch(function () {}); // if this fails, the page just shows no glow
})();

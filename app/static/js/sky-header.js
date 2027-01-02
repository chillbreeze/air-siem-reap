// Sky header: paints the scene for an AQI value. skyHeader.set(147) fades to it.
const skyHeader = (() => {
    // [AQI, color at the top, color at the horizon]; values in between are blended
    const DAY = [
        [0,   [22, 100, 176],  [190, 230, 248]],
        [50,  [44, 110, 160],  [222, 234, 226]],
        [100, [92, 106, 112],  [240, 216, 164]],
        [150, [142, 88, 46],   [240, 184, 116]],
        [200, [142, 62, 44],   [226, 140, 96]],
        [250, [96, 50, 88],    [184, 106, 118]],
        [300, [58, 22, 34],    [122, 56, 54]],
    ];
    const NIGHT = [
        [0,   [8, 16, 44],     [44, 84, 132]],
        [50,  [14, 22, 44],    [66, 90, 116]],
        [100, [28, 28, 38],    [112, 98, 82]],
        [150, [44, 28, 22],    [134, 86, 48]],
        [200, [48, 18, 16],    [126, 56, 38]],
        [250, [34, 16, 42],    [90, 46, 78]],
        [300, [20, 7, 11],     [70, 28, 28]],
    ];
    // name: [day color, night color, how strongly smoke hides it (far = 1, near = low)]
    const LAYERS = {
        far:    [[122, 164, 158], [26, 48, 72],  1],
        temple: [[84, 88, 92],    [12, 18, 34],  0],      // the temple fades by opacity instead (see paint)
        gaps:   [[150, 156, 156], [132, 102, 68], 0],
        trees:  [[62, 112, 70],   [12, 28, 34],  .86],
        field:  [[116, 160, 76],  [22, 42, 36],  .55],
        lawn:   [[130, 174, 84],  [26, 48, 40],  .55],
        trunk:  [[88, 72, 54],    [8, 12, 18],   .42],
        leaf:   [[40, 88, 50],    [6, 16, 18],   .42],
    };
    const el = document.querySelector('.sky-header');
    const clear = 'clear' in el.dataset;    // <header data-clear>: always a clean sky, only day/night changes (Blog, About)
    const calm = matchMedia('(prefers-reduced-motion: reduce)');
    const mix = (a, b, t) => a.map((v, i) => Math.round(v + (b[i] - v) * t));
    let shown = null, timer = 0;

    // 0 = day, 1 = night, in between = dusk or dawn. Worked out from the sun's height over
    // Siem Reap, so it follows the seasons and is the same for visitors in any time zone.
    function nightAmount() {
        const now = Date.now();
        const LAT = 13.36, LON = 103.86, rad = Math.PI / 180;
        const date = new Date(now), year = Date.UTC(date.getUTCFullYear(), 0, 0);
        const n = (now - year) / 864e5, b = 2 * Math.PI * (n - 81) / 364;
        const tilt = -23.44 * Math.cos(2 * Math.PI * (n + 10) / 365.24) * rad;
        const clockFix = 9.87 * Math.sin(2 * b) - 7.53 * Math.cos(b) - 1.5 * Math.sin(b);   // minutes
        const solarHour = (now % 864e5) / 36e5 + LON / 15 + clockFix / 60;
        const height = Math.asin(Math.sin(LAT * rad) * Math.sin(tilt) +
            Math.cos(LAT * rad) * Math.cos(tilt) * Math.cos((solarHour - 12) * 15 * rad)) / rad;
        return Math.min(Math.max((1 - height) / 8, 0), 1);   // starts at sunset, full night ~30 min later
    }

    function paint(aqi) {
        shown = aqi;
        const night = nightAmount(), a = Math.min(Math.max(aqi, 0), 300);
        const i = Math.min(Math.floor(a / 50), 5), t = (a - i * 50) / 50;
        const sky = part => mix(mix(DAY[i][part], DAY[i + 1][part], t), mix(NIGHT[i][part], NIGHT[i + 1][part], t), night);
        const top = sky(1), low = sky(2);
        // Rises fastest at low AQI, because most days here are between 20 and 100
        const haze = Math.min((a / 260) ** .75, 1);
        const put = (name, v) => el.style.setProperty(name, v);
        const color = (name, c) => put('--c-' + name, `rgb(${c})`);
        color('top', top); color('low', low);
        for (const [name, [day, dark, hide]] of Object.entries(LAYERS))
            color(name, mix(mix(day, dark, night), low, haze * hide));
        const sun = mix(mix([255, 248, 214], [255, 122, 66], haze), mix([244, 240, 220], [214, 120, 70], haze), night);
        color('sun', mix(sun, low, Math.max(0, haze - .35) * 1.1));
        put('--temple', 1 - haze * .93);            // see-through, so it melts into the sky behind it
        put('--stars', Math.max(0, .9 - haze * 1.7) * night);
        put('--sun', Math.max(0, 1 - night * 2));   // sun fades out, then the moon fades in
        put('--moon', Math.max(0, night * 2 - 1));
        put('--veil', haze * .6);
        put('--smoke', haze * .75);
    }
    function set(aqi) {
        if (clear) return;
        aqi = parseFloat(aqi);
        if (!Number.isFinite(aqi)) return;
        localStorage.setItem('lastAqi', aqi);       // next visit starts with the right sky
        cancelAnimationFrame(timer);
        if (calm.matches) return paint(aqi);
        const from = shown, start = performance.now();
        (function step(now) {
            const t = Math.min(Math.max((now - start) / 1200, 0), 1);
            paint(from + (aqi - from) * t);
            if (t < 1) timer = requestAnimationFrame(step);
        })(start);
    }
    paint(clear ? 0 : Number(localStorage.getItem('lastAqi')) || 40);
    setInterval(() => paint(shown), 60000);         // keep up with dusk and dawn
    return { set };
})();

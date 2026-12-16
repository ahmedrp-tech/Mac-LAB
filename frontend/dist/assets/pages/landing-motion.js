const artworkWidth = 1536;
const artworkHeight = 1024;
const vehicle = new Path2D('M743 620 Q741 560 754 544 Q768 523 797 516 L783 513 Q771 510 776 497 Q785 484 811 486 L822 496 Q855 449 891 421 Q929 395 1002 394 L1124 393 Q1149 384 1158 389 L1164 398 Q1246 403 1318 448 L1385 477 Q1427 488 1448 506 Q1460 516 1457 532 L1468 593 Q1475 638 1464 680 Q1458 699 1429 701 Q1417 739 1384 743 Q1337 748 1299 710 L1017 716 Q993 722 976 721 Q966 748 945 749 Q922 746 908 695 L813 674 Q798 695 777 692 Q752 692 748 660 Z');
const wheels = [[759, 620, 10, 48], [944, 646, 20, 63]];
/** Composite the original photographic car onto the empty track artwork. */
export function landingMotion(hero, canvas) {
    const context = canvas.getContext('2d');
    if (!context)
        return () => { };
    const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');
    const original = new Image();
    const track = new Image();
    const drops = Array.from({ length: 62 }, (_, i) => ({ x: i * .61803 % 1, y: i * .43858 % 1, speed: .09 + i % 5 * .025 }));
    let live = true, visible = false, loaded = false, loading = false, raf = 0, last = 0, elapsed = 0;
    function draw(time) {
        raf = requestAnimationFrame(draw);
        if (last && time - last < 31)
            return;
        elapsed += last ? Math.min(60, time - last) / 1000 : 0;
        last = time;
        const phase = elapsed % 9;
        const progress = Math.max(0, phase - .3) / 8.7;
        const distance = 1.45 * progress ** 1.55;
        const scale = 1 / (1 + distance);
        const width = canvas.width, height = canvas.height;
        if (!width || !height)
            return;
        const zoom = Math.max(width / artworkWidth, height / artworkHeight);
        const mobile = hero.clientWidth <= 530;
        const x = (width - artworkWidth * zoom) * (mobile ? .64 : .5);
        const y = (height - artworkHeight * zoom) * .62;
        const ctx = context;
        ctx.save();
        ctx.translate(x, y);
        ctx.scale(zoom, zoom);
        // At each cycle boundary the untouched original covers the transition.
        ctx.drawImage(track, 0, 0, artworkWidth, artworkHeight);
        ctx.save();
        ctx.translate(440 * (1 - scale), 555 * (1 - scale));
        ctx.scale(scale, scale);
        ctx.save();
        ctx.translate(1250, 782);
        ctx.scale(1, .53);
        const glow = ctx.createRadialGradient(0, 0, 4, 0, 0, 142);
        glow.addColorStop(0, 'rgba(208, 32, 48, .32)');
        glow.addColorStop(1, 'rgba(208, 32, 48, 0)');
        ctx.fillStyle = glow;
        ctx.fillRect(-142, -142, 284, 284);
        ctx.restore();
        ctx.fillStyle = 'rgba(3, 7, 12, .48)';
        ctx.filter = 'blur(11px)';
        ctx.beginPath();
        ctx.ellipse(1120, 706, 315, 35, .1, 0, Math.PI * 2);
        ctx.fill();
        ctx.filter = 'none';
        for (const [cx, cy, extent] of [[766, 688, 28], [944, 745, 52], [1378, 738, 60]]) {
            ctx.save();
            ctx.translate(cx, cy);
            ctx.scale(1, .27);
            const contact = ctx.createRadialGradient(0, 0, 4, 0, 0, extent);
            contact.addColorStop(0, 'rgba(2, 5, 9, .88)');
            contact.addColorStop(1, 'rgba(2, 5, 9, 0)');
            ctx.fillStyle = contact;
            ctx.fillRect(-extent, -extent, extent * 2, extent * 2);
            ctx.restore();
        }
        ctx.clip(vehicle);
        ctx.drawImage(original, 0, 0);
        for (const [cx, cy, rx, ry] of wheels) {
            ctx.save();
            ctx.translate(cx, cy);
            ctx.scale(rx, ry);
            ctx.beginPath();
            ctx.arc(0, 0, 1, 0, Math.PI * 2);
            ctx.clip();
            ctx.rotate(distance * 31);
            ctx.drawImage(original, cx - rx, cy - ry, rx * 2, ry * 2, -1, -1, 2, 2);
            ctx.restore();
        }
        ctx.restore();
        const blend = Math.min(1, phase / .8, (9 - phase) / .65);
        ctx.globalAlpha = 1 - blend;
        ctx.drawImage(original, 0, 0);
        ctx.globalAlpha = 1;
        ctx.strokeStyle = 'rgba(193, 216, 235, .16)';
        ctx.lineWidth = 1;
        ctx.beginPath();
        for (const drop of drops) {
            const y = ((drop.y + elapsed * drop.speed) % 1) * artworkHeight;
            const x = drop.x * artworkWidth + y * .08;
            ctx.moveTo(x, y);
            ctx.lineTo(x + 4, y + 17);
        }
        ctx.stroke();
        ctx.restore();
    }
    function update() {
        const active = live && visible && !document.hidden && !reducedMotion.matches;
        if (active && !loading) {
            loading = true;
            original.src = '/assets/media/test-track.webp';
            track.src = '/assets/media/test-track-clear.webp';
            void Promise.all([original.decode(), track.decode()]).then(() => { loaded = true; update(); }).catch(() => { });
        }
        canvas.hidden = !(active && loaded);
        if (active && loaded) {
            if (!raf)
                raf = requestAnimationFrame(draw);
        }
        else {
            cancelAnimationFrame(raf);
            raf = 0;
            last = 0;
        }
    }
    const resize = new ResizeObserver(([entry]) => {
        const ratio = Math.min(devicePixelRatio, 1.25);
        canvas.width = Math.round(entry.contentRect.width * ratio);
        canvas.height = Math.round(entry.contentRect.height * ratio);
    });
    const intersection = new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; update(); });
    resize.observe(hero);
    intersection.observe(hero);
    reducedMotion.addEventListener('change', update);
    document.addEventListener('visibilitychange', update);
    return () => {
        live = false;
        resize.disconnect();
        intersection.disconnect();
        cancelAnimationFrame(raf);
        reducedMotion.removeEventListener('change', update);
        document.removeEventListener('visibilitychange', update);
    };
}

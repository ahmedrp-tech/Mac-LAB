/** Index of the last actual sample at or before the requested time. */
export function frameIndex(frames, time) {
    let first = 0, end = frames.length;
    while (first < end) {
        const mid = Math.floor((first + end) / 2);
        if (frames[mid].t_ms <= time)
            first = mid + 1;
        else
            end = mid;
    }
    return frames.length ? Math.max(0, first - 1) : -1;
}

import { api } from '../api/client.js';
import { $, brand, icon, esc, terminal, errorText } from '../ui/dom.js';
export function workspaceShell(app, path, registered, navigate, runs) {
    const link = (href, label, aria, symbol) => `<a href="${href}" aria-label="${aria}" title="${aria}" ${path === href ? 'aria-current="page"' : ''}>${icon(symbol)}<span>${label}</span></a>`;
    app.innerHTML = `<a class="skip-link" href="#page">Skip to content</a><div class="workspace-shell" data-sidebar="closed">
    <header class="workspace-bar">
      <a href="${registered ? '/dashboard' : '/lab'}" class="compact-brand" aria-label="MAC LAB home">${brand}</a>
      <nav class="workspace-links" aria-label="Workspace views">
        ${link('/lab', 'Simulation', 'Simulation', 'lab')}
        ${link('/history', 'Experiments', 'Experiment History', 'results')}
        ${path.startsWith('/results/') ? link(path, 'Results', 'Results', 'event') : ''}
      </nav>
      <details class="workspace-account"><summary>${icon('account')} <span>${registered ? 'Account' : 'Examiner'}</span>${icon('chevron')}</summary>
        <div class="account-menu">${registered ? '<a href="/profile">Profile</a>' : ''}<button id="logout" type="button">Log out</button></div>
      </details>
      <button class="secondary icon-button" id="sidebar-toggle" aria-label="Toggle sidebar" title="Toggle sidebar" aria-controls="workspace-sidebar" aria-expanded="false">${icon('side')}</button>
    </header>
    <aside class="workspace-sidebar" id="workspace-sidebar" aria-label="Workspace sidebar" hidden>
      <nav aria-label="Main navigation">
        ${registered ? link('/dashboard', 'Dashboard', 'User Dashboard', 'top') : ''}
        ${link('/lab', 'Simulation', 'Simulation', 'lab')}
        ${link('/history', 'Experiments', 'Experiment History', 'results')}
        ${link('/architecture', 'Architecture', 'System Architecture', 'agents')}
        ${path.startsWith('/results/') ? link(path, 'Results', 'Results', 'event') : ''}
      </nav>
      <section class="sidebar-recent" aria-label="Recent experiments"><h2>Recent experiments</h2><div id="sidebar-runs"><p class="muted mini">Loading experiments…</p></div></section>
      ${registered ? `<div class="sidebar-settings">${link('/profile', 'Profile settings', 'Profile settings', 'adjust')}</div>` : ''}
    </aside>
    <main class="workspace" id="page" tabindex="-1"></main>
  </div>`;
    const shell = $(app, '.workspace-shell');
    const sidebar = $(app, '#workspace-sidebar');
    const toggle = $(app, '#sidebar-toggle');
    const account = $(app, '.workspace-account');
    let expanded = false;
    function set(open) {
        expanded = open;
        shell.dataset.sidebar = open ? 'open' : 'closed';
        toggle.setAttribute('aria-expanded', String(open));
        sidebar.hidden = !open;
    }
    set(expanded);
    toggle.onclick = () => set(!expanded);
    const keyboard = (event) => {
        if (event.key !== 'Escape')
            return;
        if (account.open) {
            account.open = false;
            $(account, 'summary').focus();
        }
        else if (expanded) {
            set(false);
            toggle.focus();
        }
    };
    const clickOutside = (event) => {
        if (account.open && !account.contains(event.target))
            account.open = false;
        if (expanded && !sidebar.contains(event.target) && !toggle.contains(event.target))
            set(false);
    };
    shell.addEventListener('keydown', keyboard);
    shell.addEventListener('click', clickOutside);
    $(app, '#logout').onclick = async () => {
        try {
            await api.logout();
            navigate('/login');
        }
        catch (error) {
            alert(errorText(error));
        }
    };
    const page = $(app, '#page');
    $(app, '.skip-link').onclick = event => { event.preventDefault(); page.focus(); };
    let applied = false;
    function showRuns(rows) {
        if (!shell.isConnected)
            return;
        applied = true;
        const recent = (registered ? rows : [...rows].reverse()).slice(0, 4);
        const html = recent.map(row => `<a href="${terminal(row.state) ? `/results/${esc(row.id)}` : `/lab?run=${esc(row.id)}`}">
      <span>${esc(row.config.scenario)} · ${esc(row.config.seed)}</span><small>${esc(row.state)}</small></a>`).join('') || '<p class="muted mini">No runs in this workspace.</p>';
        const list = $(shell, '#sidebar-runs');
        if (list.innerHTML !== html)
            list.innerHTML = html;
    }
    void runs.then(rows => { if (!applied)
        showRuns(rows); }).catch(() => { if (shell.isConnected && !applied)
        $(shell, '#sidebar-runs').textContent = 'Run list unavailable.'; });
    return { page, showRuns, dispose: () => {
            shell.removeEventListener('keydown', keyboard);
            shell.removeEventListener('click', clickOutside);
        } };
}

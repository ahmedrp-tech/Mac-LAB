import { api, ApiError } from './api/client.js';
import { mountLogin } from './pages/login.js';
import { mountLab } from './pages/lab.js';
import { mountResults } from './pages/results.js';
import { mountCredentials, mountProfile, mountWorkspace } from './pages/account.js';
import { mountArchitecture } from './pages/architecture.js';
import { $, errorText, esc } from './ui/dom.js';
import { workspaceShell } from './pages/workspace-shell.js';
const app = $(document, '#app');
let cleanup;
let version = 0;
function navigate(path) {
    if (location.pathname + location.search !== path)
        history.pushState(null, '', path);
    void route();
}
async function route() {
    const current = ++version;
    cleanup?.();
    cleanup = undefined;
    app.innerHTML = '<main class="loading"><p role="status">Connecting to the local engine…</p></main>';
    try {
        const session = await api.session();
        if (current !== version)
            return;
        if (!session.authenticated) {
            document.title = 'MAC LAB | Automotive Safety Simulation';
            const path = location.pathname;
            if (path === '/signin' || path === '/signup')
                mountCredentials(app, path === '/signup', () => navigate('/dashboard'));
            else {
                if (path !== '/login' && path !== '/')
                    history.replaceState(null, '', '/login');
                cleanup = mountLogin(app, () => navigate('/lab'));
            }
            return;
        }
        const registered = session.role === 'user';
        if (['/', '/login', '/signin', '/signup'].includes(location.pathname))
            history.replaceState(null, '', registered ? '/dashboard' : '/lab');
        const path = location.pathname;
        const match = path.match(/^\/results\/([a-f0-9]+)$/);
        const titles = { '/dashboard': 'User Dashboard', '/profile': 'User Profile', '/history': 'Experiment History', '/architecture': 'System Architecture' };
        document.title = `${match ? 'Results' : titles[path] ?? 'Simulation'} | MAC LAB`;
        const runs = api.runs();
        const { page, dispose, showRuns } = workspaceShell(app, path, registered, navigate, runs);
        let disposePage;
        cleanup = () => { disposePage?.(); dispose(); };
        if (match) {
            disposePage = mountResults(page, match[1], () => navigate('/lab'));
        }
        else if (path === '/architecture') {
            const [catalog, items] = await Promise.all([api.catalog(), runs]);
            if (current === version)
                disposePage = mountArchitecture(page, catalog, items);
        }
        else if (path === '/history' || (registered && path === '/dashboard')) {
            const [items, saved, profile, catalog] = await Promise.all([runs, registered ? api.configurations() : [], registered ? api.profile() : undefined,
                path === '/dashboard' ? api.catalog() : undefined]);
            if (current === version)
                mountWorkspace(page, path === '/history', items, saved, navigate, profile, catalog);
        }
        else if (registered && path === '/profile') {
            const profile = await api.profile();
            if (current === version)
                mountProfile(page, profile);
        }
        else {
            const params = new URLSearchParams(location.search);
            const [catalog, configurations] = await Promise.all([api.catalog(), registered && params.has('config') ? api.configurations() : []]);
            if (current !== version)
                return;
            disposePage = mountLab(page, catalog, id => navigate('/results/' + id), { registered, selectedRun: params.get('run'),
                fresh: params.has('new') || params.has('config') || params.has('scenario'), presetId: params.get('scenario'),
                onRuns: showRuns,
                configuration: configurations.find(item => item.id === params.get('config'))?.config });
        }
    }
    catch (error) {
        if (current !== version)
            return;
        if (error instanceof ApiError && error.status === 401) {
            navigate('/login');
            return;
        }
        app.innerHTML = `<main class="loading"><h1>Unable to reach the lab</h1><p class="muted">${esc(errorText(error))}</p><button class="primary" id="retry">Try again</button></main>`;
        $(app, '#retry').onclick = () => void route();
    }
}
window.addEventListener('popstate', () => void route());
app.addEventListener('click', event => {
    const link = event.target.closest('a[href^="/"]');
    if (!link || link.hasAttribute('download') || link.target || link.pathname.startsWith('/api/') || link.pathname.startsWith('/assets/')
        || event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey)
        return;
    event.preventDefault();
    navigate(link.pathname + link.search);
});
window.addEventListener('mac:session-expired', () => { if (location.pathname !== '/login')
    navigate('/login'); });
void route();

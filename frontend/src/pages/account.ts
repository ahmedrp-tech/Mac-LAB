import {api} from '../api/client';
import {brand, $, esc, errorText, notice, terminal, fmt} from '../ui/dom';
import type {Catalog, Profile, RunStatus, SavedConfiguration} from '../api/types.generated';

export function mountCredentials(root: HTMLElement, signup: boolean, done: () => void) {
  const action = signup ? 'Create account' : 'Sign In';
  root.innerHTML = `<main class="account-entry"><a class="brand-link" href="/">${brand}</a>
    <section class="panel account-form" aria-labelledby="account-title"><h1 id="account-title">${signup ? 'Sign Up' : action}</h1>
      <p class="muted">${signup ? 'Save experiment configurations and keep results across sessions.' : 'Open your experiments and saved configurations.'}</p>
      <form><p class="notice" role="alert" hidden></p>
        ${signup ? '<label class="field"><span>Display name</span><input name="name" autocomplete="nickname" maxlength="80" required></label>' : ''}
        <label class="field"><span>Email</span><input name="email" type="email" autocomplete="username" maxlength="254" required></label>
        <label class="field"><span>Password</span><input name="password" type="password" autocomplete="${signup ? 'new-password' : 'current-password'}" ${signup ? 'minlength="15" aria-describedby="password-help"' : ''} maxlength="128" required></label>
        ${signup ? '<p class="mini muted" id="password-help">Use at least 15 characters.</p>' : ''}
        <button class="primary" type="submit">${action}</button>
      </form>
      <p><a href="${signup ? '/signin' : '/signup'}">${signup ? 'Already registered? Sign in' : 'Create an account'}</a></p>
      <p><a href="/">Return to Examiner Access</a></p>
    </section></main>`;
  const form = $<HTMLFormElement>(root, 'form');
  const button = $<HTMLButtonElement>(form, 'button');
  form.onsubmit = async event => {
    event.preventDefault();
    const input = new FormData(form);
    const credentials = {email: String(input.get('email')), password: String(input.get('password'))};
    button.disabled = true;
    notice($(form, '[role=alert]'), '');
    try {
      if (signup) await api.register({...credentials, name: String(input.get('name'))});
      else await api.signIn(credentials);
      done();
    } catch (error) {
      notice($(form, '[role=alert]'), errorText(error), 'danger');
      button.disabled = false;
    }
  };
}

export function mountProfile(root: HTMLElement, profile: Profile) {
  root.innerHTML = `<section class="panel account-form"><h1>User Profile</h1><form>
    <label class="field"><span>Email</span><input type="email" value="${esc(profile.email)}" readonly></label>
    <label class="field"><span>Display name</span><input name="name" value="${esc(profile.name)}" maxlength="80" required></label>
    <button class="primary" type="submit">Save profile</button><p class="notice" role="status" hidden></p></form></section>`;
  const form = $<HTMLFormElement>(root, 'form');
  form.onsubmit = async event => {
    event.preventDefault();
    const button = $<HTMLButtonElement>(form, 'button');
    button.disabled = true;
    try {
      const updated = await api.updateProfile(String(new FormData(form).get('name')));
      $<HTMLInputElement>(form, '[name=name]').value = updated.name;
      notice($(form, '[role=status]'), 'Profile saved.');
    } catch (error) { notice($(form, '[role=status]'), errorText(error), 'danger'); }
    finally { button.disabled = false; }
  };
}

export function mountWorkspace(root: HTMLElement, history: boolean, runs: RunStatus[], saved: SavedConfiguration[], navigate: (path: string) => void, profile?: Profile, catalog?: Catalog) {
  const rows = profile ? runs : [...runs].reverse();
  const list = (items: RunStatus[]) => items.map(run => `<div class="run-row"><div>
    <strong>Scenario ${esc(run.config.scenario)} · Seed ${esc(run.config.seed)}</strong>
    <small>${esc(run.state)} · ${fmt(run.elapsed_ms / 1000, 2)} s${run.latest && terminal(run.state) ? ` · ${run.latest.metrics.collision?'Collision recorded':'No contact recorded'} · ${fmt(run.latest.metrics.min_distance_m,2)} m min. gap` : ''}</small></div><div class="button-row">
    <a class="secondary small" href="/lab?run=${esc(run.id)}">${terminal(run.state) ? 'Replay' : 'Open lab'}</a>
    ${terminal(run.state) ? `<a class="secondary small" href="/results/${esc(run.id)}">Results</a>` : ''}</div></div>`).join('')
    || '<p class="muted">No experiments to show.</p>';
  root.innerHTML = `<div class="product-workspace"><div class="results-heading"><div><h1>${history ? 'Experiment History' : 'User Dashboard'}</h1>
    <p class="muted">${history ? 'Open a run or review its recorded telemetry.' : `Your test course, ${esc(profile?.name)}.`}</p></div>
    <a class="primary" href="/lab?new=1">New experiment</a></div>
    ${catalog?`<section class="launch-grid" aria-label="Scenario presets">${catalog.scenarios.map(s=>`<a class="panel preset-card" href="/lab?scenario=${esc(s.id)}"><span>${esc(s.id)}</span><strong>${esc(s.title)}</strong><small>${fmt(s.speed_kmh,0)} km/h · ${fmt(s.duration_ms/1000,1)} s</small></a>`).join('')}</section>`:''}
    <div class="workspace-columns">
    <section class="panel workspace-list"><div class="section-heading"><h2>${history ? 'All experiments' : 'Recent results'}</h2>
    ${history ? '' : '<a href="/history">View experiment history</a>'}</div>
    ${list(history ? rows : rows.filter(run => terminal(run.state)).slice(0, 5))}</section>
    ${profile ? `<section class="panel workspace-list"><div class="section-heading"><h2>Saved configurations</h2></div>
      ${saved.map(entry => `<div class="run-row"><div><strong>${esc(entry.name)}</strong><small>Scenario ${esc(entry.config.scenario)}</small></div>
      <div class="button-row"><a class="secondary small" href="/lab?config=${esc(entry.id)}">Load setup</a>
      <button class="secondary small" data-remove="${esc(entry.id)}">Delete</button></div></div>`).join('') || '<p class="muted">Save a configuration from the Simulation.</p>'}
      <p class="notice" role="alert" hidden></p></section>` : ''}</div></div>`;
  root.querySelectorAll<HTMLButtonElement>('[data-remove]').forEach(button => {
    button.onclick = async () => {
      if (!confirm('Delete this saved configuration?')) return;
      button.disabled = true;
      try { await api.removeConfiguration(button.dataset.remove!); navigate(history ? '/history' : '/dashboard'); }
      catch (error) { notice($(root, '[role=alert]'), errorText(error), 'danger'); button.disabled = false; }
    };
  });
}

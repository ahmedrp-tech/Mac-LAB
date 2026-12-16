import { api } from '../api/client.js';
import { brand, icon, $, notice, errorText } from '../ui/dom.js';
import { landingMotion } from './landing-motion.js';
export function mountLogin(root, done) {
    const access = `Open simulation ${icon('arrow')}`;
    root.innerHTML = `<a class="skip-link" href="#examiner">Skip to examiner access</a>
    <div class="landing">
      <header class="landing-header">${brand}<nav class="landing-links" aria-label="Account">
        <a href="/signin">Sign in</a><a class="secondary" href="/signup">Create account</a>
      </nav></header>
      <main class="landing-hero" id="examiner" tabindex="-1">
        <canvas class="hero-motion" aria-hidden="true" hidden></canvas>
        <div class="hero-copy">
          <h1>Automotive<br>safety simulation.</h1>
          <p class="hero-intro">Run driving experiments, inject faults and compare how the safety controller responds.</p>
          <button id="demo" class="primary hero-action">${access}</button>
          <p id="login-notice" class="notice" hidden role="alert"></p>
        </div>
      </main>
      <footer class="app-footer"><span>Educational simulation</span><details class="landing-about"><summary>About MAC LAB</summary>
        <p>MAC LAB models five specialist agents and compares an arbitrated controller with a baseline. The opening scene is an illustration. The simulation does not provide automotive safety certification.</p>
      </details></footer>
    </div>`;
    const button = $(root, '#demo');
    $(root, '.skip-link').onclick = event => { event.preventDefault(); $(root, '#examiner').focus(); };
    button.onclick = async () => {
        button.disabled = true;
        button.textContent = 'Opening session…';
        notice($(root, '#login-notice'), '');
        try {
            await api.loginDemo();
            done();
        }
        catch (error) {
            notice($(root, '#login-notice'), errorText(error), 'danger');
            button.disabled = false;
            button.innerHTML = access;
        }
    };
    return landingMotion($(root, '#examiner'), $(root, '.hero-motion'));
}

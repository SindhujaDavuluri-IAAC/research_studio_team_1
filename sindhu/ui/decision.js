/* Local-only interaction drafts; no lookup or analysis is claimed. */
(() => {
  'use strict';
  const form = document.getElementById('property-form');
  form.addEventListener('submit', event => {
    event.preventDefault();
    const address = document.getElementById('property-address').value.trim();
    if (!address) return;
    const url = new URL('https://www.openstreetmap.org/search');
    url.searchParams.set('query', `${address}, Barcelona, Spain`);
    window.open(url.toString(), '_blank', 'noopener,noreferrer');
  });
  document.querySelectorAll('[data-case]').forEach(button => button.addEventListener('click', () => {
    const a160 = button.dataset.case === 'a160';
    document.getElementById('case-message').textContent = a160
      ? 'A160 rooftop and modeled solar evidence are available in Solar potential. Existing installed capacity is unknown.'
      : 'CEP9 is our sharing research case. Its reported panels are on the Institut roof; demand data are under review and results are not connected here yet.';
    document.querySelectorAll('[data-case]').forEach(item => item.setAttribute('aria-pressed', String(item === button)));
  }));

  // Keep the research views and their data bindings intact while presenting a
  // shorter owner-facing journey. These controls navigate; they do not simulate.
  const steps = [
    {view:'property',label:'Your roof'}, {view:'roof',label:'Solar potential'},
    {view:'demand',label:'Your energy'}, {view:'sharing',label:'Your neighbours'},
    {view:'investment',label:'Compare options'}, {view:'decision',label:'Your next step'}
  ];
  const navigate = view => document.querySelector(`.nav-btn[data-view="${view}"]`)?.click();
  const overview = document.getElementById('view-overview');
  const existingWelcome = overview.querySelector('.decision-welcome');
  existingWelcome.innerHTML = `<div class="owner-hero-copy"><span class="owner-eyebrow"><span class="owner-sun">☀</span> A LITTLE MORE SUNSHINE FOR YOUR ROOF</span><h1>Could your roof<br>do more?</h1><p>Find out what solar could look like for your building — and what happens when you share.</p><button class="owner-button" type="button" data-owner-go="property">Let's explore</button><div class="owner-note">A friendly first look at solar in Barcelona</div></div><div class="owner-art" aria-hidden="true"><div class="owner-orbit orbit-one"></div><div class="owner-orbit orbit-two"></div><div class="owner-sun-disc">✳</div><div class="owner-roof"><div class="roof-panels"><i></i><i></i><i></i><i></i><i></i><i></i></div></div><div class="owner-art-label">YOUR ROOF<br><strong>A brighter possibility.</strong></div><div class="owner-sparkle">✦</div></div>`;
  const overviewDetails = document.createElement('details');
  overviewDetails.className = 'owner-details overview-research';
  const overviewSummary = document.createElement('summary');
  overviewSummary.textContent = 'Explore the A160 research case';
  overviewDetails.append(overviewSummary);
  while (existingWelcome.nextSibling) overviewDetails.append(existingWelcome.nextSibling);
  overview.append(overviewDetails);
  const promise = document.createElement('div');
  promise.className = 'owner-promise';
  promise.innerHTML = `<div class="owner-promise-heading"><span>YOUR SOLAR JOURNEY</span><h2>Big questions, small steps.</h2><p>Start with your building. We'll guide you through the rest.</p></div><div class="owner-promise-grid"><button type="button" data-owner-go="property"><span class="promise-icon yellow">⌂</span><b>Is my roof suitable?</b><small>Find your property and explore its potential.</small><em>Find your roof</em></button><button type="button" data-owner-go="demand"><span class="promise-icon blue">☼</span><b>Will I use the energy?</b><small>See when solar could meet your needs.</small><em>Explore your energy</em></button><button type="button" data-owner-go="sharing"><span class="promise-icon green">♡</span><b>What about my neighbours?</b><small>Consider where extra energy could go.</small><em>Explore sharing</em></button></div><p class="owner-expectation">Research prototype · Some answers are still being developed.</p>`;
  existingWelcome.after(promise);
  const dayExplorer = document.createElement('section');
  dayExplorer.className = 'day-explorer';
  dayExplorer.setAttribute('aria-labelledby', 'day-explorer-title');
  dayExplorer.innerHTML = `<div class="day-copy"><span class="day-kicker">A DAY IN THE LIFE OF YOUR ROOF</span><h2 id="day-explorer-title">Follow the sun.</h2><p>Move through the day and imagine when your roof could be working for you.</p><div class="day-time"><span id="day-hour">12:00</span><span id="day-period">Midday</span></div><label for="day-slider">Explore the time of day</label><input id="day-slider" type="range" min="0" max="23" value="12" step="1"><div class="day-ticks" aria-hidden="true"><span>00</span><span>06</span><span>12</span><span>18</span><span>23</span></div><button type="button" class="day-play" aria-pressed="false">Play the day</button><p class="day-caption">A playful illustration, not a solar or demand forecast.</p></div><div class="day-scene" aria-hidden="true"><div class="day-sky"><div class="day-cloud cloud-a"></div><div class="day-cloud cloud-b"></div><div class="day-path"></div><div class="day-sun">✳</div><div class="day-city"><i></i><i></i><i></i><i></i><i></i><i></i><i></i></div><div class="day-building"><div class="day-building-roof"><div class="day-panels"><i></i><i></i><i></i><i></i><i></i><i></i></div></div><div class="day-windows"><i></i><i></i><i></i><i></i><i></i><i></i></div></div><div class="day-ground"></div><div class="day-scene-label">BARCELONA <span>✦</span> YOUR ROOF</div></div></div>`;
  promise.after(dayExplorer);
  const daySlider = dayExplorer.querySelector('#day-slider');
  const daySun = dayExplorer.querySelector('.day-sun');
  const dayPlay = dayExplorer.querySelector('.day-play');
  let dayTimer = null;
  function renderDay() {
    const hour = Number(daySlider.value);
    dayExplorer.querySelector('#day-hour').textContent = `${String(hour).padStart(2,'0')}:00`;
    dayExplorer.querySelector('#day-period').textContent = hour < 6 ? 'Night' : hour < 12 ? 'Morning' : hour < 17 ? 'Afternoon' : hour < 21 ? 'Evening' : 'Night';
    const daylight = Math.max(0, Math.sin(Math.PI * (hour - 6) / 12));
    daySun.style.left = `${10 + Math.min(1,Math.max(0,(hour-6)/12))*76}%`;
    daySun.style.top = `${71-daylight*54}%`;
    daySun.style.opacity = hour >= 6 && hour <= 18 ? '1' : '.25';
    dayExplorer.classList.toggle('is-night', hour < 6 || hour >= 20);
    daySlider.style.setProperty('--day-position', `${hour/23*100}%`);
  }
  function stopDay() { if (dayTimer) clearInterval(dayTimer); dayTimer=null;dayPlay.textContent='Play the day';dayPlay.setAttribute('aria-pressed','false'); }
  daySlider.addEventListener('input', () => {stopDay();renderDay();});
  dayPlay.addEventListener('click', () => {
    if(dayTimer) {stopDay();return;}
    dayPlay.textContent='Pause';dayPlay.setAttribute('aria-pressed','true');
    dayTimer=setInterval(()=>{daySlider.value=(Number(daySlider.value)+1)%24;renderDay();},600);
  });
  document.addEventListener('visibilitychange',()=>{if(document.hidden)stopDay();});
  document.querySelectorAll('.nav-btn').forEach(button=>button.addEventListener('click',stopDay));
  renderDay();

  const copy = {
    property:['Let’s find your building.','Start with an address or explore one of our research cases.'],
    roof:['What could fit on the roof?','Explore an example roof and the possibilities for solar panels.'],
    demand:['When do you need energy?','Your schedule helps us understand how much solar you might use yourself.'],
    sharing:['Could your neighbours use the rest?','Explore sharing possibilities — or stay with using solar yourself.'],
    investment:['Which option feels right?','Compare the paths you could investigate, from self-use to sharing.'],
    decision:['What would you like to do next?','A clear comparison will appear here once the required information is ready.']
  };
  steps.forEach((step,index) => {
    const section = document.getElementById(`view-${step.view}`);
    const intro = section.querySelector(':scope > .intro');
    if (intro) {
      const heading = intro.querySelector('h1'), lead = intro.querySelector('.lead');
      if (heading) heading.textContent = copy[step.view][0];
      if (lead) lead.textContent = copy[step.view][1];
    }
    const progress = document.createElement('div');
    progress.className = 'owner-progress';
    progress.setAttribute('aria-label',`Solar journey: step ${index+1} of ${steps.length}`);
    progress.innerHTML = `<div class="owner-progress-caption"><span>YOUR SOLAR JOURNEY</span><b>Step ${index+1} of ${steps.length}</b></div><div class="owner-progress-track">${steps.map((s,i)=>`<button type="button" data-owner-go="${s.view}" class="${i<=index?'filled':''}" aria-label="Go to ${s.label}" ${i===index?'aria-current="step"':''}></button>`).join('')}</div>`;
    section.prepend(progress);
    const footer = document.createElement('div');
    footer.className = 'owner-next';
    const previous = index ? `<button type="button" class="owner-back" data-owner-go="${steps[index-1].view}">Back</button>` : '';
    const next = index < steps.length-1 ? `<button type="button" class="owner-button" data-owner-go="${steps[index+1].view}">Continue</button>` : `<button type="button" class="owner-back" data-owner-sources>View sources</button>`;
    footer.innerHTML = `<div><b>${index === steps.length-1 ? 'Keep exploring at your own pace.' : `Up next: ${steps[index+1].label}`}</b><small>This is a research prototype; results may be pending.</small></div><div class="owner-actions">${previous}${next}</div>`;
    section.append(footer);
  });
  // Supporting material belongs inside the relevant step, not another page.
  function foldInto(view, target, label, detailsId) {
    const content = document.getElementById(`view-${view}`);
    const destination = document.getElementById(`view-${target}`);
    const details = document.createElement('details');
    details.className = 'owner-details';
    details.id = detailsId;
    const summary = document.createElement('summary');
    summary.textContent = label;
    details.append(summary);
    content.classList.remove('view', 'active');
    details.append(content);
    destination.insertBefore(details, destination.querySelector(':scope > .owner-next'));
    return details;
  }
  foldInto('solar', 'roof', 'See solar production for the A160 example', 'solar-details');
  foldInto('impact', 'decision', 'Explore community impact', 'impact-details');
  const sourceDetails = foldInto('evidence', 'decision', 'Review sources and evidence', 'source-details');
  // Technical detail remains accessible, but does not compete with the main task.
  const demand = document.getElementById('view-demand');
  const demandIntro = demand.querySelector(':scope > .intro');
  const overlap = demand.querySelector(':scope > .decision-block');
  if (demandIntro && overlap) {
    demand.insertBefore(demandIntro, overlap);
    const branch = document.createElement('div');
    branch.className = 'owner-branch';
    branch.innerHTML = `<div><b>What would you like to explore?</b><p>You can start with your own building, even if sharing isn't right for you.</p></div><div class="owner-actions"><button type="button" class="owner-back" data-owner-go="investment">Just my building</button><button type="button" class="owner-button" data-owner-go="sharing">Explore sharing</button></div>`;
    overlap.append(branch);
    const technical = document.createElement('details'); technical.className = 'owner-details';
    const summary = document.createElement('summary'); summary.textContent = 'Curious about the research behind demand?'; technical.append(summary);
    let node = overlap.nextSibling;
    while (node && !node.classList?.contains('owner-next')) {const next = node.nextSibling; technical.append(node); node = next;}
    overlap.after(technical);
  }
  const sharing = document.getElementById('view-sharing');
  const sharingIntro = sharing.querySelector(':scope > .intro');
  const sharingFirst = sharing.querySelector(':scope > .decision-block');
  if (sharingIntro && sharingFirst) sharing.insertBefore(sharingIntro, sharingFirst);
  const labels = {overview:'Home',property:'Find your roof',roof:'Solar potential',solar:'Solar production',demand:'Your energy',sharing:'Your neighbours',investment:'Compare options',decision:'Your next step',impact:'Community impact',evidence:'Sources'};
  document.querySelectorAll('.nav-btn').forEach(button => {
    const text = button.querySelector('span:nth-child(2)');
    if (text && labels[button.dataset.view]) text.textContent = labels[button.dataset.view];
  });
  document.addEventListener('click', event => {
    if (event.target.closest('[data-owner-sources]')) {
      navigate('decision');
      sourceDetails.open = true;
      sourceDetails.scrollIntoView({block:'start', behavior:'smooth'});
      return;
    }
    const target = event.target.closest('[data-owner-go]');
    if (target) {stopDay();navigate(target.dataset.ownerGo);}
  });
  const art = document.querySelector('.owner-art');
  if (window.matchMedia('(pointer: fine) and (prefers-reduced-motion: no-preference)').matches) {
    art.addEventListener('pointermove', event => {
      const bounds=art.getBoundingClientRect();
      art.style.setProperty('--pointer-x', `${(event.clientX-bounds.left)/bounds.width*2-1}`);
      art.style.setProperty('--pointer-y', `${(event.clientY-bounds.top)/bounds.height*2-1}`);
    });
    art.addEventListener('pointerleave',()=>{art.style.setProperty('--pointer-x','0');art.style.setProperty('--pointer-y','0');});
  }
})();

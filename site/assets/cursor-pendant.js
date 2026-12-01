(() => {
  const grid = document.querySelector('.cursor-demo-grid');
  const toggle = document.querySelector('[data-cursor-pendant-toggle]');
  const pendant = document.querySelector('[data-cursor-pendant]');
  const swing = pendant?.querySelector('.cursor-pendant-swing');
  const sprite = swing?.querySelector('img');
  if (!grid || !toggle || !pendant || !swing || !sprite) return;

  const tokens = getComputedStyle(document.documentElement);
  const arrivalDuration = parseFloat(tokens.getPropertyValue('--motion-feedback')) || 120;
  const arrivalEasing = tokens.getPropertyValue('--motion-ease').trim() || 'cubic-bezier(.23, 1, .32, 1)';
  const blinkAsset = new Image();
  const followTransition = 'transform 40ms ease-out';
  const maxSwing = 20;
  const settleSpeed = 1.2;
  const springLimit = 25;
  const maxStep = 0.032;
  const minimumClearance = 4;
  const preferredSideReturnClearance = 12;
  const dragDistance = 5;
  const availability = [
    matchMedia('(hover: hover) and (pointer: fine)'),
    matchMedia('(prefers-reduced-motion: no-preference)'),
    matchMedia('(forced-colors: none)'),
  ];
  let enabled = false;
  let previousX = null;
  let angle = 0;
  let velocity = 0;
  let frame = 0;
  let followFrame = 0;
  let pointer;
  let lastTime = 0;
  let horizontalSide = 1;
  let verticalSide = 1;
  let dragStart = null;
  let dragged = false;
  let blinkTimer = 0;
  let reactionTimer = 0;
  let reaction = null;
  let blinkReady = false;
  let arrivalAnimation = null;

  function setSprite(name) {
    if (sprite.getAttribute('src') !== sprite.dataset[name]) sprite.src = sprite.dataset[name];
  }

  function clearReactions() {
    clearTimeout(blinkTimer);
    clearTimeout(reactionTimer);
    blinkTimer = 0;
    reactionTimer = 0;
    reaction = null;
    setSprite('idle');
  }

  function scheduleBlink(delay = 1500) {
    clearTimeout(blinkTimer);
    if (!blinkReady) return;
    blinkTimer = setTimeout(() => {
      if (pendant.hidden || frame || dragStart || reactionTimer) return;
      reaction = 'blink';
      setSprite('blink');
      reactionTimer = setTimeout(() => {
        reactionTimer = 0;
        reaction = null;
        setSprite('idle');
        scheduleBlink(4000);
      }, 120);
    }, delay);
  }

  function loadBlink() {
    if (blinkAsset.hasAttribute('src')) return;
    blinkAsset.src = sprite.dataset.blink;
    blinkAsset.decode().then(() => {
      blinkReady = true;
      if (!pendant.hidden) scheduleBlink();
    }, () => blinkAsset.removeAttribute('src'));
  }

  function fitAxis(point, size, limit, offset, side, startInset, endInset) {
    const min = Math.min(startInset, Math.max(0, limit - size));
    const max = Math.max(min, limit - size - endInset);
    const positiveRoom = max - point;
    const negativeRoom = point - (min + size);
    if (side === 1 && positiveRoom < minimumClearance && negativeRoom >= minimumClearance) side = -1;
    else if (side === -1 && positiveRoom >= preferredSideReturnClearance) side = 1;
    else if (side === -1 && negativeRoom < minimumClearance && positiveRoom >= minimumClearance) side = 1;
    const desired = side === 1 ? point + offset : point - offset - size;
    return { position: Math.max(min, Math.min(max, desired)), side };
  }

  function drawAngle() {
    swing.style.transform = `rotate(${angle * maxSwing / springLimit}deg)`;
  }

  function hide() {
    pendant.hidden = true;
    arrivalAnimation?.cancel();
    arrivalAnimation = null;
    clearReactions();
    dragStart = null;
    dragged = false;
    horizontalSide = 1;
    verticalSide = 1;
    if (frame) cancelAnimationFrame(frame);
    if (followFrame) cancelAnimationFrame(followFrame);
    frame = 0;
    followFrame = 0;
    pointer = null;
    previousX = null;
    angle = 0;
    velocity = 0;
    lastTime = 0;
    drawAngle();
  }

  function syncAvailability() {
    enabled = false;
    toggle.setAttribute('aria-pressed', 'false');
    toggle.hidden = !availability.every(query => query.matches);
    hide();
  }

  function animate(time) {
    const elapsed = lastTime ? Math.min((time - lastTime) / 1000, maxStep) : 0;
    lastTime = time;
    const scaledTime = elapsed * settleSpeed;
    const steps = Math.max(1, Math.ceil(scaledTime / maxStep));
    const step = scaledTime / steps;
    for (let index = 0; index < steps; index++) {
      velocity = (velocity - angle * 55 * step) * Math.exp(-9 * step);
      angle = Math.max(-springLimit, Math.min(springLimit, angle + velocity * step));
    }
    if (Math.abs(angle) < 0.08 && Math.abs(velocity) < 0.08) {
      angle = 0;
      velocity = 0;
      lastTime = 0;
      frame = 0;
      scheduleBlink();
    } else {
      frame = requestAnimationFrame(animate);
    }
    drawAngle();
  }

  function paintPointer() {
    followFrame = 0;
    const event = pointer;
    pointer = null;
    const bounds = grid.getBoundingClientRect();
    const x = event.clientX - bounds.left - grid.clientLeft;
    const y = event.clientY - bounds.top - grid.clientTop;
    const gridWidth = grid.clientWidth;
    const gridHeight = grid.clientHeight;
    const arriving = pendant.hidden;
    pendant.hidden = false;
    if (arriving && typeof pendant.animate === 'function') {
      arrivalAnimation?.cancel();
      arrivalAnimation = pendant.animate(
        [{ opacity: 0 }, { opacity: 1 }],
        { duration: arrivalDuration, easing: arrivalEasing }
      );
    }
    const width = pendant.offsetWidth;
    const height = pendant.offsetHeight;
    const horizontal = fitAxis(x, width, gridWidth, 22, horizontalSide, 18, 18);
    const vertical = fitAxis(y, height, gridHeight, 18, verticalSide, 1, 4);
    horizontalSide = horizontal.side;
    verticalSide = vertical.side;
    pendant.style.transition = arriving ? 'none' : followTransition;
    pendant.style.transform = `translate(${horizontal.position}px, ${vertical.position}px)`;
    if (reaction === 'blink') clearReactions();
    if (!reactionTimer) {
      setSprite('idle');
      scheduleBlink();
    }
    if (previousX !== null) {
      velocity = Math.max(-180, Math.min(180, velocity - (x - previousX) * 3));
      if (!frame && Math.abs(velocity) > 0.08) frame = requestAnimationFrame(animate);
    }
    previousX = x;
  }

  function follow(event) {
    if (!enabled || event.pointerType !== 'mouse') return;
    if (dragStart && crossedDragDistance(event)) dragged = true;
    pointer = event;
    if (!followFrame) followFrame = requestAnimationFrame(paintPointer);
  }

  function crossedDragDistance(event) {
    return Math.hypot(event.clientX - dragStart.x, event.clientY - dragStart.y) >= dragDistance;
  }

  toggle.addEventListener('click', () => {
    enabled = !enabled;
    toggle.setAttribute('aria-pressed', String(enabled));
    hide();
    if (enabled) loadBlink();
  });
  grid.addEventListener('pointerenter', follow);
  grid.addEventListener('pointermove', follow);
  grid.addEventListener('pointerdown', event => {
    if (!enabled || event.pointerType !== 'mouse' || event.button !== 0) return;
    dragStart = { x: event.clientX, y: event.clientY };
    dragged = false;
    clearReactions();
  });
  grid.addEventListener('mouseup', event => {
    if (event.button !== 0 || !dragStart) return;
    const shouldHug = (!pendant.hidden || followFrame !== 0) && (dragged || crossedDragDistance(event));
    dragStart = null;
    dragged = false;
    if (!shouldHug) {
      scheduleBlink();
      return;
    }
    clearReactions();
    reaction = 'hug';
    setSprite('hug');
    reactionTimer = setTimeout(() => {
      reactionTimer = 0;
      reaction = null;
      setSprite('idle');
      scheduleBlink();
    }, 500);
  });
  grid.addEventListener('pointerleave', hide);
  grid.addEventListener('pointercancel', hide);
  window.addEventListener('scroll', hide, { passive: true, capture: true });
  window.addEventListener('blur', hide);
  window.addEventListener('resize', hide);
  for (const query of availability) query.addEventListener('change', syncAvailability);
  syncAvailability();
})();
